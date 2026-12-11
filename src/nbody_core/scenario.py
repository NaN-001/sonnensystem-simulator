"""Szenario-Format (JSON) laden, prüfen und speichern.

Ein Szenario beschreibt eine Simulation vollständig: Epoche, Integrator,
Standardkörper, bis zu fünf eigene Körper und Manöver. Dasselbe Format soll
später die Web-App lesen.

Optional: ``description`` (Lehrtext) und ``view`` (Ansicht beim Öffnen: Fokus,
Abstandsmodus, Zeitraffer …; nur für die Oberfläche, der Kern reicht es durch),
``translations`` (Name und Beschreibung in weiteren Sprachen, z. B.
``{"en": {"name": "…", "description": "…"}}``; ``name``/``description`` sind die Grundfassung).

``physics`` schaltet zusätzliche Physik ein (siehe ``physics.py``): ``{"moons": true}`` rechnet die
13 großen Monde als eigene Körper (die Planeten dann als Körper statt als Systemschwerpunkt),
``"relativity"`` das relativistische Periheldrehung um die Sonne, ``"oblateness"`` die Abplattung
(J₂, J₄) von Sonne, Erde, Mond und Planeten. Fehlt ein Schlüssel, ist er aus.

Manöver können eine Kurshaltung ``guidance`` tragen (``stateAu``: geplanter Zustand vor dem
Manöver relativ zum Bezugskörper, ``gain``: 3 × 6-Matrix) – siehe ``forecast.guided_dv``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .constants import MAX_CUSTOM_BODIES, iso_to_jd
from .ephemeris import MOON_PLANET, STANDARD_BODIES
from .physics import PHYSICS_KEYS

INIT_TYPES = ("circularOrbit", "keplerElements", "stateVector")
BODY_KINDS = ("spacecraft", "asteroid", "planet", "star", "blackhole")
MANEUVER_FRAMES = ("prograde-radial-normal",)


class ScenarioError(ValueError):
    """Szenario ist unvollständig oder widersprüchlich."""


@dataclass
class CustomBody:
    id: str
    name: str
    kind: str
    init: dict[str, Any]
    mass_kg: float = 0.0
    radius_km: float = 0.0
    dry_mass_kg: float | None = None
    fuel_kg: float | None = None
    isp_s: float | None = None
    model: str | None = None       # 3D-Modell einer echten Sonde (App: spacecraft_models.MODELS)

    @property
    def massive(self) -> bool:
        return self.mass_kg > 0.0

    @property
    def center(self) -> str:
        default = "Barycenter" if self.init.get("type") == "stateVector" else "Sun"
        return self.init.get("center", default)


@dataclass
class Maneuver:
    body: str
    time: str
    delta_v_kms: tuple[float, ...]                # drei Komponenten (validate prüft das)
    center: str | None = None              # None: Zentralkörper aus der Anfangsbedingung
    frame: str = "prograde-radial-normal"
    guidance: dict[str, Any] | None = None  # Kurshaltung, siehe forecast.guided_dv


@dataclass
class Scenario:
    epoch: str
    standard_bodies: list[str] = field(default_factory=lambda: list(STANDARD_BODIES))
    custom_bodies: list[CustomBody] = field(default_factory=list)
    maneuvers: list[Maneuver] = field(default_factory=list)
    integrator: dict[str, Any] = field(default_factory=lambda: {"type": "IAS15"})
    name: str = ""
    description: str = ""                  # Lehrtext (Was zeigt das Szenario? Worauf achten?)
    view: dict[str, Any] = field(default_factory=dict)   # Ansicht der Oberfläche, für den Kern ohne Bedeutung
    translations: dict[str, dict[str, str]] = field(default_factory=dict)   # Sprache -> {name, description}
    physics: dict[str, bool] = field(default_factory=dict)  # Zusatzphysik: moons, relativity, oblateness

    def uses(self, key: str) -> bool:
        """Ist die Zusatzphysik ``key`` (``moons``, ``relativity``, ``oblateness``) eingeschaltet?"""
        return bool(self.physics.get(key, False))

    @property
    def moons(self) -> list[str]:
        """Die großen Monde, die als eigene Körper mitrechnen (leer, wenn ``moons`` aus ist)."""
        if not self.uses("moons"):
            return []
        return [m for m, p in MOON_PLANET.items() if p in self.standard_bodies]

    @property
    def body_names(self) -> list[str]:
        """Standardkörper und mitgerechnete Monde – alles, was als Zentralkörper taugt."""
        return list(self.standard_bodies) + self.moons

    def localized(self, key: str, lang: str) -> str:
        """``name`` oder ``description`` in der Sprache ``lang``, sonst die Grundfassung."""
        return self.translations.get(lang, {}).get(key) or getattr(self, key)

    @property
    def epoch_jd(self) -> float:
        return iso_to_jd(self.epoch)

    # ------------------------------------------------------------------ Prüfung
    def validate(self) -> "Scenario":
        try:
            iso_to_jd(self.epoch)
        except (TypeError, ValueError):
            raise ScenarioError(f"epoch ist kein gültiges Datum: {self.epoch!r}") from None
        unknown = [b for b in self.standard_bodies if b not in STANDARD_BODIES]
        if unknown:
            raise ScenarioError(f"Unbekannte Standardkörper: {unknown}")
        if not isinstance(self.view, dict):
            raise ScenarioError("view muss ein Objekt sein")
        if not (isinstance(self.translations, dict) and all(
                isinstance(v, dict) and all(k in ("name", "description") and isinstance(s, str) for k, s in v.items())
                for v in self.translations.values())):
            raise ScenarioError("translations muss {Sprache: {name, description}} sein")
        if not (isinstance(self.physics, dict) and all(k in PHYSICS_KEYS and isinstance(v, bool)
                                                         for k, v in self.physics.items())):
            raise ScenarioError(f"physics: erlaubt sind {', '.join(PHYSICS_KEYS)} mit true/false")
        if "Sun" not in self.standard_bodies:
            raise ScenarioError("Die Sonne muss Teil der Simulation sein")
        if len(self.custom_bodies) > MAX_CUSTOM_BODIES:
            raise ScenarioError(
                f"Höchstens {MAX_CUSTOM_BODIES} eigene Körper erlaubt, "
                f"angegeben sind {len(self.custom_bodies)}"
            )
        ids = [b.id for b in self.custom_bodies]
        if len(set(ids)) != len(ids):
            raise ScenarioError("Die ids der eigenen Körper müssen eindeutig sein")
        clash = set(ids) & (set(STANDARD_BODIES) | set(MOON_PLANET))
        if clash:
            raise ScenarioError(f"ids dürfen nicht wie Standardkörper heißen: {sorted(clash)}")
        allowed_centers = set(self.body_names) | {"Barycenter"}
        for b in self.custom_bodies:
            if b.kind not in BODY_KINDS:
                raise ScenarioError(f"{b.id}: unbekannter Typ {b.kind!r}")
            t = b.init.get("type")
            if t not in INIT_TYPES:
                raise ScenarioError(f"{b.id}: init.type muss einer von {INIT_TYPES} sein")
            if b.center not in allowed_centers:
                raise ScenarioError(f"{b.id}: Zentralkörper {b.center!r} ist nicht in der Simulation")
            if t != "stateVector" and b.center == "Barycenter":
                raise ScenarioError(f"{b.id}: Bahnelemente brauchen einen Zentralkörper")
            if b.model is not None and not isinstance(b.model, str):
                raise ScenarioError(f"{b.id}: model muss ein Text sein")
            if b.mass_kg < 0 or b.radius_km < 0:
                raise ScenarioError(f"{b.id}: Masse und Radius dürfen nicht negativ sein")
            _check_init_fields(b)
        epoch_jd = self.epoch_jd
        for m in self.maneuvers:
            if m.body not in ids:
                raise ScenarioError(f"Manöver für unbekannten Körper {m.body!r}")
            if m.frame not in MANEUVER_FRAMES:
                raise ScenarioError(f"Manöver-Bezugssystem {m.frame!r} wird nicht unterstützt")
            if iso_to_jd(m.time) < epoch_jd:
                raise ScenarioError(f"Manöver um {m.time} liegt vor der Epoche {self.epoch}")
            if m.center is not None and m.center not in self.body_names:
                raise ScenarioError(f"Manöver-Zentralkörper {m.center!r} ist nicht in der Simulation")
            if len(m.delta_v_kms) != 3:
                raise ScenarioError("deltaVKmS braucht genau drei Komponenten")
            if m.guidance is not None:
                g = m.guidance
                try:
                    ok = len(g["stateAu"]) == 6 and len(g["gain"]) == 3 and all(len(r) == 6 for r in g["gain"])
                except (KeyError, TypeError):
                    ok = False
                if not ok:
                    raise ScenarioError("guidance braucht stateAu (6 Zahlen) und gain (3 × 6)")
        return self

    # ---------------------------------------------------------- JSON <-> Objekt
    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Scenario":
        if not isinstance(d, dict):
            raise ScenarioError("Ein Szenario muss ein JSON-Objekt sein")
        # Form der obersten Felder prüfen: sonst wird z. B. aus "Earth" eine Liste von Buchstaben,
        # und eine Liste statt eines Objekts endet in einem TypeError statt einer verständlichen Meldung
        for key, typ, what in (("standardBodies", list, "eine Liste"), ("customBodies", list, "eine Liste"),
                               ("maneuvers", list, "eine Liste"), ("integrator", dict, "ein Objekt"),
                               ("view", dict, "ein Objekt"), ("translations", dict, "ein Objekt"),
                               ("physics", dict, "ein Objekt"), ("epoch", str, "ein Text (ISO-Datum)")):
            if key in d and not isinstance(d[key], typ):
                raise ScenarioError(f"{key} muss {what} sein")
        try:
            bodies = [
                CustomBody(
                    id=b["id"],
                    name=b.get("name", b["id"]),
                    kind=b.get("kind", "asteroid"),
                    init=dict(b["init"]),
                    mass_kg=float(b.get("massKg", 0.0)),
                    radius_km=float(b.get("radiusKm", 0.0)),
                    dry_mass_kg=b.get("dryMassKg"),
                    fuel_kg=b.get("fuelKg"),
                    isp_s=b.get("ispS"),
                    model=b.get("model"),
                )
                for b in d.get("customBodies", [])
            ]
            maneuvers = [
                Maneuver(
                    body=m["body"],
                    time=m["time"],
                    delta_v_kms=tuple(float(x) for x in m["deltaVKmS"]),
                    center=m.get("center"),
                    frame=m.get("frame", "prograde-radial-normal"),
                    guidance=m.get("guidance"),
                )
                for m in d.get("maneuvers", [])
            ]
            sc = cls(
                epoch=d["epoch"],
                standard_bodies=list(d.get("standardBodies", STANDARD_BODIES)),
                custom_bodies=bodies,
                maneuvers=maneuvers,
                integrator=dict(d.get("integrator", {"type": "IAS15"})),
                name=d.get("name", ""),
                description=d.get("description", ""),
                view=dict(d.get("view", {})),
                translations={k: dict(v) for k, v in d.get("translations", {}).items()},
                physics=dict(d.get("physics", {})),
            )
        except KeyError as e:
            raise ScenarioError(f"Pflichtfeld fehlt: {e}") from None
        except (TypeError, ValueError, AttributeError) as e:     # z. B. Zahl als Text, Objekt statt Liste
            raise ScenarioError(f"Ungültiger Wert im Szenario: {e}") from None
        return sc.validate()

    def to_dict(self) -> dict[str, Any]:
        def body(b: CustomBody) -> dict[str, Any]:
            out: dict[str, Any] = {"id": b.id, "name": b.name, "kind": b.kind,
                                   "massKg": b.mass_kg, "radiusKm": b.radius_km, "init": b.init}
            for key, val in (("dryMassKg", b.dry_mass_kg), ("fuelKg", b.fuel_kg), ("ispS", b.isp_s),
                             ("model", b.model)):
                if val is not None:
                    out[key] = val
            return out

        def man(m: Maneuver) -> dict[str, Any]:
            out: dict[str, Any] = {"body": m.body, "time": m.time, "frame": m.frame,
                                   "deltaVKmS": list(m.delta_v_kms)}
            if m.center is not None:
                out["center"] = m.center
            if m.guidance is not None:
                out["guidance"] = m.guidance
            return out

        out = {
            "version": 1,
            "name": self.name,
        }
        if self.description:
            out["description"] = self.description
        if self.translations:                         # direkt hinter Name und Beschreibung (lesbar)
            out["translations"] = self.translations
        out.update({
            "epoch": self.epoch,
            "frame": "ICRF-ecliptic-J2000-barycentric",
            "units": {"length": "au", "time": "day"},
            "integrator": self.integrator,
            **({"physics": self.physics} if self.physics else {}),
            "standardBodies": self.standard_bodies,
            "customBodies": [body(b) for b in self.custom_bodies],
            "maneuvers": [man(m) for m in self.maneuvers],
        })
        if self.view:
            out["view"] = self.view
        return out


def _check_init_fields(b: CustomBody) -> None:
    need = {
        "circularOrbit": ("altitudeKm",),
        "keplerElements": ("aAu", "e"),
        "stateVector": ("positionAu", "velocityAuPerDay"),
    }[b.init["type"]]
    missing = [k for k in need if k not in b.init]
    if missing:
        raise ScenarioError(f"{b.id}: in init fehlen {missing}")
    if b.init.get("reference", "ecliptic") not in ("ecliptic", "equator"):
        raise ScenarioError(f"{b.id}: init.reference muss \"ecliptic\" oder \"equator\" sein")
    if b.init["type"] == "stateVector":
        for k in need:
            if len(b.init[k]) != 3:
                raise ScenarioError(f"{b.id}: {k} braucht drei Komponenten")


def load_scenario(path: str | Path) -> Scenario:
    return Scenario.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def save_scenario(scenario: Scenario, path: str | Path) -> None:
    Path(path).write_text(json.dumps(scenario.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
