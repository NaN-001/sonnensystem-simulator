"""Erzeugt die Missionsszenarien Voyager 1 und 2, Galileo, Cassini und New Horizons.

Vorgehen
  1. Anfangszustand der Sonde kurz nach dem Einschuss in die Fluchtbahn aus JPL Horizons
     (rekonstruierte Flugbahn, baryzentrisch, Ekliptik J2000) – relativ zur Erde gespeichert.
  2. Zielpunkte aus Horizons: die nächsten Annäherungen an Planeten und Kleinkörper sowie
     die Orte zu den Zeitpunkten großer Bahnmanöver.
  3. Für jede Kurskorrektur ein Schießverfahren (Newton mit numerischer Jacobi-Matrix):
     Δv so, dass die Sonde im N-Körper-Modell der App zur Zielzeit am Zielort relativ zum
     Bezugskörper steht. Die Korrekturen fassen die vielen kleinen echten Manöver und die
     Grenzen des Modells (Monde, Abplattung, Strahlungsdruck …) zusammen.

Aufruf:  .venv/bin/python tools/make_missions.py [mission …]   (ohne Angabe: alle)
Horizons-Antworten werden in ``tools/missions_horizons.json`` zwischengespeichert (nicht im
Repository, rund 8 MB); mit dieser Datei läuft das Skript ohne Netz erneut. Ohne sie fragt es Horizons
neu ab – geringe Änderungen der Horizons-Daten verschieben dann die Zahlen leicht.
"""
from __future__ import annotations

import dataclasses
import json
import math
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from fetch_ephemerides import API, BODIES  # noqa: E402
from mission_texts import TEXTS  # noqa: E402
from nbody_core import AU_KM, CustomBody, Maneuver, Scenario, iso_to_jd, jd_to_iso, save_scenario  # noqa: E402
from nbody_core.constants import AU_PER_DAY_TO_KMS  # noqa: E402
from nbody_core.ephemeris import STANDARD_BODIES, Ephemeris  # noqa: E402
from nbody_core.forecast import impulse_vector  # noqa: E402
from nbody_core.simulation import CollisionError, SolarSystemSimulation  # noqa: E402

CACHE = ROOT / "tools" / "missions_horizons.json"
OUT = ROOT / "scenarios"
HID = {name: hid for name, (hid, _gm, _r) in BODIES.items()}


# ----------------------------------------------------------------- Horizons
class Horizons:
    def __init__(self) -> None:
        self.cache: dict[str, list] = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.is_file() else {}
        self.dirty = False

    def _query(self, command: str, times: dict[str, str]) -> list[tuple[float, np.ndarray]]:
        key = command + "|" + "|".join(f"{k}={v}" for k, v in sorted(times.items()))
        if key not in self.cache:
            params = {"format": "json", "COMMAND": f"'{command}'", "OBJ_DATA": "'NO'", "MAKE_EPHEM": "'YES'",
                      "EPHEM_TYPE": "'VECTORS'", "CENTER": "'500@0'", "REF_PLANE": "'ECLIPTIC'",
                      "REF_SYSTEM": "'ICRF'", "OUT_UNITS": "'AU-D'", "VEC_TABLE": "'2'", "VEC_CORR": "'NONE'",
                      "CSV_FORMAT": "'YES'", "TIME_TYPE": "'TDB'"}
            params.update({k: f"'{v}'" for k, v in times.items()})
            url = API + "?" + urllib.parse.urlencode(params)
            with urllib.request.urlopen(url, timeout=120) as resp:
                text = json.load(resp).get("result", "")
            if "$$SOE" not in text:
                raise RuntimeError(f"Horizons ohne Daten für {command}:\n{text[:1500]}")
            block = text.split("$$SOE", 1)[1].split("$$EOE", 1)[0]
            rows = []
            for line in block.strip().splitlines():
                cols = [c.strip() for c in line.split(",")]
                rows.append([float(cols[0])] + [float(v) for v in cols[2:8]])
            self.cache[key] = rows
            self.dirty = True
        return [(r[0], np.array(r[1:])) for r in self.cache[key]]

    def save(self) -> None:
        if self.dirty:
            CACHE.write_text(json.dumps(self.cache, indent=0) + "\n", encoding="utf-8")

    def at(self, command: str, jd: float) -> np.ndarray:
        """Baryzentrischer Zustand (AE, AE/Tag) zum Zeitpunkt jd (TDB)."""
        return self._query(command, {"TLIST": f"{jd:.9f}", "TLIST_TYPE": "JD"})[0][1]

    def series(self, command: str, jd0: float, jd1: float, n: int) -> list[tuple[float, np.ndarray]]:
        return self._query(command, {"START_TIME": f"JD{jd0:.9f}", "STOP_TIME": f"JD{jd1:.9f}",
                                     "STEP_SIZE": str(n)})

    def rel(self, command: str, ref: str, jd: float) -> np.ndarray:
        return self.at(command, jd) - self.at(ref, jd)

    def closest(self, command: str, ref: str, day: str) -> float:
        """Zeitpunkt (JD, auf die Sekunde gerundet) der nächsten Annäherung um den Tag ``day``."""
        jd0 = iso_to_jd(day)
        lo, hi, n = jd0 - 3.0, jd0 + 3.0, 864                    # 10-Minuten-Raster
        for _ in range(2):
            a = self.series(command, lo, hi, n)
            b = self.series(ref, lo, hi, n)
            d = [np.linalg.norm(x[1][:3] - y[1][:3]) for x, y in zip(a, b)]
            k = int(np.argmin(d))
            if k in (0, len(d) - 1):
                raise RuntimeError(f"Annäherung {command}–{ref} nicht im Fenster um {day}")
            step = (hi - lo) / n
            lo, hi, n = a[k][0] - step, a[k][0] + step, 240
        r = a[k][1] - b[k][1]                                     # lineare Feinkorrektur
        jd = a[k][0] - float(r[:3] @ r[3:]) / float(r[3:] @ r[3:])
        return iso_to_jd(jd_to_iso(jd))


# ------------------------------------------------------------ Beschreibung
@dataclass
class Target:
    kind: str                    # siehe flyby, ca, arrive, at, burn
    ref: str                     # Bezugskörper (Standardkörper oder id eines Kleinkörpers)
    when: str                    # Tag der Annäherung/des Manövers bzw. ISO-Zeitpunkt
    label: str = ""


@dataclass
class Leg:
    burn: str | float            # ISO-Zeitpunkt, Tage nach dem vorigen Ziel oder "periapsis" (engste Annäherung
                                 # an ``center`` in der Simulation, innerhalb von zwei Tagen nach dem vorigen Ziel)
    target: Target
    center: str = "Sun"          # Bezugskörper für prograd/radial/normal
    capture: bool = False        # Einschuss in eine Umlaufbahn um ``center`` (Startwert aus der Bahnenergie)


# 3D-Modell der Sonde in der App (sonnensystem_app.spacecraft_models)
MODEL = {"voyager1": "voyager", "voyager2": "voyager", "galileo": "galileo", "cassini": "cassini",
         "new_horizons": "new_horizons"}


@dataclass
class Mission:
    key: str
    hid: str
    name: str
    start: str
    legs: list[Leg]
    dry_kg: float
    fuel_kg: float
    isp_s: float
    small: list[tuple[str, str, str, float]] = field(default_factory=list)   # (id, Horizons, Name, Radius km)
    view: dict = field(default_factory=dict)


def flyby(ref: str, day: str, label: str = "") -> Target:
    """Vorbeiflug an einem Planeten: Ziel ist der Ort einige Tage *danach*. Horizons interpoliert
    die alten Bahnen um die engste Annäherung zu grob (Bahnenergie dort nicht erhalten); die
    Abweichung wird so vom Vorbeiflug selbst ausgeglichen, wie bei der echten Zielsteuerung."""
    return Target("flyby", ref, day, label or ref)


def ca(ref: str, day: str, label: str = "") -> Target:
    """Engste Annäherung an einen masselosen Kleinkörper (Ort zur Annäherungszeit)."""
    return Target("ca", ref, day, label or ref)


def arrive(ref: str, day: str, label: str = "") -> Target:
    """Ankunft zum Einschuss in eine Umlaufbahn: Ort einen Tag vor der engsten Annäherung."""
    return Target("arrive", ref, day, label or ref)


def at(ref: str, when: str, label: str) -> Target:
    return Target("at", ref, when, label)


def after(ref: str, days: float, label: str) -> Target:
    """Ort ``days`` Tage nach dem Manöver (nach einem Einschuss: nicht gleich den sonnenfernsten
    Punkt anpeilen – Bögen von fast 180° sind schlecht bestimmt)."""
    return Target("after", ref, str(days), label)


def burn(ref: str, day: str, label: str) -> Target:
    """Ort zum Zeitpunkt eines großen echten Manövers (Zeitpunkt aus Horizons ermittelt)."""
    return Target("burn", ref, day, label)


MISSIONS = [
    Mission("voyager1", "-31", "Voyager 1", "1977-09-05T17:00:00Z", [
        Leg(6.0, flyby("Jupiter", "1979-03-05")),
        Leg(20.0, flyby("Saturn", "1980-11-12")),
        Leg(30.0, at("Sun", "2012-08-25T00:00:00Z", "Heliopause")),
    ], 722.0, 104.0, 220.0, view={"focus": "Sun", "daysPerSecond": 30.0, "forecastDays": 1500}),
    Mission("voyager2", "-32", "Voyager 2", "1977-08-20T18:33:00Z", [
        Leg(14.0, flyby("Jupiter", "1979-07-09")),
        Leg(20.0, flyby("Saturn", "1981-08-26")),
        Leg(30.0, flyby("Uranus", "1986-01-24")),
        Leg(30.0, flyby("Neptune", "1989-08-25")),
        Leg(30.0, at("Sun", "2018-11-05T00:00:00Z", "Heliopause")),
    ], 722.0, 104.0, 220.0, view={"focus": "Sun", "daysPerSecond": 40.0, "forecastDays": 1500}),
    Mission("galileo", "-77", "Galileo", "1989-10-19T04:30:00Z", [
        Leg(20.0, flyby("Venus", "1990-02-10")),
        Leg(20.0, flyby("Earth", "1990-12-08")),
        Leg(30.0, ca("gaspra", "1991-10-29", "Gaspra")),
        Leg(30.0, flyby("Earth", "1992-12-08")),
        Leg(30.0, ca("ida", "1993-08-28", "Ida")),
        Leg(30.0, burn("Jupiter", "1995-07-27", "ODM")),
        Leg(0.0, arrive("Jupiter", "1995-12-07")),
        Leg("periapsis", after("Jupiter", 5.0, "JOI + 5 d"), center="Jupiter", capture=True),
        Leg(0.0, burn("Jupiter", "1996-03-14", "PJR"), center="Jupiter"),
        Leg(0.0, at("Jupiter", "1996-06-27T06:29:00Z", "G1"), center="Jupiter"),
    ], 1298.0, 925.0, 312.0,
        small=[("gaspra", "951;", "(951) Gaspra", 6.1), ("ida", "243;", "(243) Ida", 15.7)],
        view={"focus": "Sun", "daysPerSecond": 10.0, "forecastDays": 400}),
    Mission("cassini", "-82", "Cassini", "1997-10-15T12:28:00Z", [
        Leg(25.0, flyby("Venus", "1998-04-26")),
        Leg(30.0, burn("Sun", "1998-12-03", "DSM")),
        Leg(0.0, flyby("Venus", "1999-06-24")),
        Leg(10.0, flyby("Earth", "1999-08-18")),
        Leg(30.0, flyby("Jupiter", "2000-12-30")),
        Leg(40.0, arrive("Saturn", "2004-07-01")),
        Leg("2004-07-01T02:01:00Z", burn("Saturn", "2004-08-23", "PRM"), center="Saturn", capture=True),
        Leg(0.0, at("Saturn", "2004-10-26T15:30:00Z", "Titan A"), center="Saturn"),
    ], 2580.0, 3132.0, 308.0, view={"focus": "Sun", "daysPerSecond": 15.0, "forecastDays": 400}),
    Mission("new_horizons", "-98", "New Horizons", "2006-01-19T19:52:00Z", [
        Leg(10.0, flyby("Jupiter", "2007-02-28")),
        Leg(30.0, flyby("Pluto", "2015-07-14")),
        Leg("2015-10-28T00:00:00Z", ca("arrokoth", "2019-01-01", "Arrokoth")),
        Leg(30.0, at("Sun", "2026-12-01T00:00:00Z", "heute")),
    ], 401.0, 77.0, 220.0,
        small=[("arrokoth", "486958;", "(486958) Arrokoth", 18.0)],
        view={"focus": "Sun", "daysPerSecond": 30.0, "forecastDays": 1500}),
]


# ------------------------------------------------------------- Rechnung
def kms(x: float) -> float:
    return x * AU_PER_DAY_TO_KMS


def rtn_matrix(rel: np.ndarray) -> np.ndarray:
    """Spalten: Δv-Vektor (AE/Tag) je km/s prograd, radial, normal."""
    return np.column_stack([impulse_vector(rel[:3], rel[3:], e) for e in np.eye(3)])


VERBOSE = False
FLYBY_AFTER = 3.0               # Tage nach der engsten Annäherung


class Builder:
    def __init__(self, m: Mission, hz: Horizons, eph: Ephemeris):
        self.m, self.hz, self.eph = m, hz, eph
        self.cmd = {**HID, "probe": m.hid, **{sid: h for sid, h, _n, _r in m.small}}
        jd0 = iso_to_jd(m.start)
        bodies = [self._probe(jd0)]
        for sid, h, name, radius in m.small:
            s = hz.rel(h, HID["Sun"], jd0)
            bodies.append(CustomBody(id=sid, name=name, kind="asteroid", mass_kg=0.0, radius_km=radius,
                                     init={"type": "stateVector", "center": "Sun", "positionAu": list(s[:3]),
                                           "velocityAuPerDay": list(s[3:])}))
        self.sc = Scenario(epoch=m.start, standard_bodies=list(STANDARD_BODIES), custom_bodies=bodies,
                           name=m.name)
        self.jd0 = jd0
        self.events: list[tuple[Target, float]] = []        # (Ziel, JD)
        self.burns: dict[float, np.ndarray] = {}            # JD → geschätztes Δv (AE/Tag, baryzentrisch)

    def _probe(self, jd: float, center: str = "Earth") -> CustomBody:
        rel = self.hz.rel(self.m.hid, HID[center], jd)
        return CustomBody(
            id="probe", name=self.m.name, kind="spacecraft", mass_kg=0.0, radius_km=0.0,
            init={"type": "stateVector", "center": center, "positionAu": list(rel[:3]),
                  "velocityAuPerDay": list(rel[3:])},
            dry_mass_kg=self.m.dry_kg, fuel_kg=self.m.fuel_kg, isp_s=self.m.isp_s,
            model=MODEL.get(self.m.key))

    def detect_burn(self, day: str) -> float:
        """Zeitpunkt eines großen Manövers: Horizons-Bahn ab dem Vortag frei weiterrechnen und
        sehen, wann die Geschwindigkeit davonläuft (Mitte des Sprungs); merkt sich das Δv."""
        jd0 = iso_to_jd(day) - 0.5
        jd0 = iso_to_jd(jd_to_iso(jd0))
        sc = dataclasses.replace(self.sc, epoch=jd_to_iso(jd0), custom_bodies=[self._probe(jd0, "Sun")])
        sim = SolarSystemSimulation(sc, self.eph)
        rows = self.hz.series(self.m.hid, jd0, jd0 + 2.0, 576)            # 5-Minuten-Raster
        dev = []
        for jd, state in rows:
            sim.integrate_to(jd - jd0)
            dev.append(state[3:] - sim.state("probe")[3:])
        size = np.array([np.linalg.norm(d) for d in dev])
        k = int(np.argmax(size >= 0.5 * size[-1]))
        f = (0.5 * size[-1] - size[k - 1]) / (size[k] - size[k - 1])
        jd = iso_to_jd(jd_to_iso(rows[k - 1][0] + f * (rows[k][0] - rows[k - 1][0])))
        self.burns[jd] = dev[-1]
        print(f"    Manöver {day}: Mitte {jd_to_iso(jd)}, Δv ≈ {kms(size[-1]) * 1000:.1f} m/s")
        return jd

    def points(self, t: Target, jd_b: float) -> tuple[float, list[float]]:
        """(Zeitpunkt des Ereignisses, Zielzeitpunkte der Fortsetzung bis zum endgültigen Ziel)."""
        if t.kind == "after":
            jd = iso_to_jd(jd_to_iso(jd_b + float(t.when)))
            return jd, [jd]
        if t.kind in ("flyby", "ca", "arrive"):
            jd = self.hz.closest(self.m.hid, self.cmd[t.ref], t.when)
            if t.kind == "flyby":
                return jd, [jd - 20.0, jd - 5.0, jd - 1.0, jd + 1.0, jd + FLYBY_AFTER]
            if t.kind == "arrive":
                return jd, [jd - 20.0, jd - 5.0, jd - 1.0]
            return jd, [jd - 20.0, jd - 5.0, jd - 1.0, jd]
        jd = self.detect_burn(t.when) if t.kind == "burn" else iso_to_jd(t.when)
        return jd, [jd]

    def solve(self) -> Scenario:
        maneuvers: list[Maneuver] = []
        prev = self.jd0
        for leg in self.m.legs:
            if leg.burn == "periapsis":
                probe = SolarSystemSimulation(dataclasses.replace(self.sc, maneuvers=list(maneuvers)), self.eph)
                probe.integrate_to(prev - self.jd0)
                jd_b = self.jd0 + probe.closest_approach("probe", leg.center, prev - self.jd0 + 2.0, dt=0.01)[0]
            else:
                jd_b = iso_to_jd(leg.burn) if isinstance(leg.burn, str) else prev + leg.burn
            jd_b = iso_to_jd(jd_to_iso(jd_b))
            jd_ev, chain = self.points(leg.target, jd_b)
            if leg.capture:             # nach dem Einschuss: erst kurze Bögen der Umlaufbahn
                chain = [jd_b + d for d in (0.5, 1.0, 2.0) if jd_b + d < chain[-1] - 0.5] + chain
            chain = [jd for jd in chain[:-1] if jd > jd_b + 0.5] + chain[-1:]
            base = SolarSystemSimulation(dataclasses.replace(self.sc, maneuvers=list(maneuvers)), self.eph)
            base.integrate_to(jd_b - self.jd0)
            pre = base.state("probe") - base.state(leg.center)
            guess = np.zeros(3)
            if jd_b in self.burns:                                    # großes Manöver: Schätzung aus Horizons
                guess = np.linalg.lstsq(rtn_matrix(pre), self.burns[jd_b], rcond=None)[0]
            elif leg.capture:                                         # Einschuss: Bahnenergie danach aus Horizons
                mu = self.eph.bodies[leg.center].gm
                later = self.hz.rel(self.m.hid, HID[leg.center], jd_b + 20.0)
                energy = 0.5 * float(later[3:] @ later[3:]) - mu / float(np.linalg.norm(later[:3]))
                v_new = math.sqrt(2.0 * (energy + mu / float(np.linalg.norm(pre[:3]))))
                guess = np.array([kms(v_new - float(np.linalg.norm(pre[3:]))), 0.0, 0.0])
            dv = guess
            for jd in chain:            # Fortsetzung: Ziel Schritt für Schritt näher an das Ereignis
                goal = self.hz.rel(self.m.hid, self.cmd[leg.target.ref], jd)[:3]
                dv, miss, jac = self._shoot(base, leg.center, jd - self.jd0, leg.target.ref, goal, dv)
                if VERBOSE:
                    print(f"      Zwischenziel {jd_to_iso(jd)[:16]}: Δv {dv * 1000} m/s, Restfehler {miss:.3f} km")
            jd_t = chain[-1]
            gain = self._gain(base, leg.center, jd_t - self.jd0, leg.target.ref, dv, jac)
            maneuvers.append(Maneuver(body="probe", time=jd_to_iso(jd_b), delta_v_kms=tuple(float(x) for x in dv),
                                      center=leg.center,
                                      guidance={"stateAu": [float(x) for x in pre],
                                                "gain": [[float(x) for x in row] for row in gain]}))
            self.events.append((leg.target, jd_ev))
            print(f"  {jd_to_iso(jd_b)[:16]} Δv {np.linalg.norm(dv) * 1000:8.2f} m/s ({leg.center:7s}) → "
                  f"{leg.target.label:10s} {jd_to_iso(jd_t)[:16]}  Restfehler {miss:7.3f} km")
            prev = jd_t
        return dataclasses.replace(self.sc, maneuvers=maneuvers)

    @staticmethod
    def _run(base, center, dv, t_t, ref, dx=None) -> np.ndarray:
        s = base.clone()
        if dx is not None:
            p = s.sim.particles["probe"]
            p.xyz = np.array(p.xyz) + dx[:3]
            p.vxyz = np.array(p.vxyz) + dx[3:]
        s.apply_impulse("probe", center, tuple(dv))
        s.integrate_to(t_t)
        return (s.state("probe") - s.state(ref))[:3]

    def _shoot(self, base, center, t_t, ref, goal, dv):
        def resid(dv: np.ndarray) -> np.ndarray:
            try:
                return (self._run(base, center, dv, t_t, ref) - goal) * AU_KM
            except CollisionError:                       # Versuch durch den Planeten: zurückweisen
                return np.full(3, 1e15)

        r = resid(dv)
        jac = None
        for _ in range(40):
            h = 1e-6
            jac = np.column_stack([(resid(dv + h * e) - r) / h for e in np.eye(3)])
            if np.linalg.norm(r) < 0.01:
                break
            step = np.linalg.solve(jac, -r)
            lam = 1.0
            while True:
                trial = dv + lam * step
                rt = resid(trial)
                if np.linalg.norm(rt) < np.linalg.norm(r) or lam < 1e-4:
                    break
                lam *= 0.5
            dv, r = trial, rt
        return dv, float(np.linalg.norm(r)), jac

    def _gain(self, base, center, t_t, ref, dv, jac) -> np.ndarray:
        """Kurshaltung: Änderung des Δv (km/s) je Abweichung des Zustands vor dem Manöver."""
        r0 = self._run(base, center, dv, t_t, ref) * AU_KM
        cols = []
        for i, h in enumerate([1e-8] * 3 + [1e-9] * 3):              # 1,5 km bzw. 1,7 mm/s
            dx = np.zeros(6)
            dx[i] = h
            cols.append((self._run(base, center, dv, t_t, ref, dx) * AU_KM - r0) / h)
        return -np.linalg.solve(jac, np.column_stack(cols))

    def report(self, sc: Scenario, label: str, step: float | None) -> list[dict]:
        """Ereignisse im fertigen Szenario, gerechnet wie in der App (``step``: Takt in Tagen mit
        exakten Halten wie die Oberfläche) oder in einem Zug (``step=None``). Bei Vorbeiflügen
        wird die engste Annäherung in der Simulation gesucht."""
        out = []
        sim = SolarSystemSimulation(sc, self.eph)
        print(f"  Kontrolle ({label}):")

        def go(t: float) -> None:
            if step:
                while sim.t + step < t:
                    sim.integrate_to(sim.t + step)
            sim.integrate_to(t)

        burns = sorted(iso_to_jd(m.time) - self.jd0 for m in sc.maneuvers)
        for target, jd in self.events:
            t = jd - self.jd0
            ref = target.ref
            if target.kind in ("flyby", "ca", "arrive"):
                go(t - 2.0)
                end = min([b - 1e-6 for b in burns if b > sim.t] + [t + 2.0])
                t, _d = sim.closest_approach("probe", ref, end, dt=0.01)
            else:
                go(t)
            rel = sim.state("probe") - sim.state(ref)
            truth = self.hz.rel(self.m.hid, self.cmd[ref], jd)
            radius = (self.eph.bodies[ref].radius * AU_KM if ref in self.eph.bodies
                      else next(r for sid, _h, _n, r in self.m.small if sid == ref))
            helio = sim.state("probe") - sim.state("Sun")
            row = {"label": target.label, "kind": target.kind, "date": jd_to_iso(self.jd0 + t),
                   "dist_km": np.linalg.norm(rel[:3]) * AU_KM, "truth_km": np.linalg.norm(truth[:3]) * AU_KM,
                   "radius_km": radius, "alt_km": np.linalg.norm(rel[:3]) * AU_KM - radius,
                   "v_rel": kms(np.linalg.norm(rel[3:])), "v_helio": kms(np.linalg.norm(helio[3:])),
                   "r_helio_au": float(np.linalg.norm(helio[:3]))}
            out.append(row)
            print(f"    {row['label']:10s} {row['date'][:16]}  Abstand {row['dist_km']:14,.0f} km "
                  f"(Höhe {row['alt_km']:12,.0f}; Horizons {row['truth_km']:14,.0f})  v_rel {row['v_rel']:6.2f} km/s  "
                  f"v_Sonne {row['v_helio']:6.2f}  r {row['r_helio_au']:6.2f} AE")
        used = sim.delta_v_used_kms["probe"]
        print(f"    Summe der ausgeführten Korrekturen {used * 1000:.1f} m/s")
        return out


def main(keys: list[str]) -> None:
    eph = Ephemeris.load()
    hz = Horizons()
    try:
        for m in MISSIONS:
            if keys and m.key not in keys:
                continue
            print(f"{m.name}:")
            b = Builder(m, hz, eph)
            sc = b.solve()
            b.report(sc, "in einem Zug", None)
            b.report(sc, "wie in der App, Takt 0,37 Tage", 0.37)
            b.report(sc, "Takt 1,1 Tage", 1.1)
            text = TEXTS[m.key]
            sc = dataclasses.replace(
                sc, name=text["de"]["name"], description=text["de"]["description"],
                translations={lang: text[lang] for lang in ("en", "fr") if lang in text},
                view={"distanceMode": "komprimiert", "forecastBody": "probe", **m.view})
            save_scenario(sc, OUT / f"mission_{m.key}.json")
            dv = sum(np.linalg.norm(x.delta_v_kms) for x in sc.maneuvers)
            print(f"  Summe der Korrekturen {dv * 1000:.1f} m/s → scenarios/mission_{m.key}.json")
    finally:
        hz.save()


if __name__ == "__main__":
    main(sys.argv[1:])
