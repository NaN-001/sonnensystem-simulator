"""Eigene Körper anlegen: Einheiten, Vorlagen, Anfangszustand und Bahnvorschau (Qt-frei).

Die Anfangsbedingungen eines eigenen Körpers gelten zum Startdatum (Epoche) des Szenarios.
``relative_state`` rechnet sie genauso um wie die Simulation (REBOUND), damit die Vorschau
exakt die Bahn zeigt, auf die der Körper gesetzt wird.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import rebound

from nbody_core.constants import (AU_KM, KMS_TO_AU_PER_DAY, MAX_CUSTOM_BODIES, gm_km3_s2_to_internal,
                                  mass_kg_to_internal)
from nbody_core.kepler import OrbitalElements, elements_from_state
from nbody_core.scenario import CustomBody
from nbody_core.simulation import orbit_kwargs
from .i18n import num, thousands, tr

# Masseneinheiten (kg)
MASS_UNITS = {
    "kg": 1.0,
    "Mondmassen": 7.342e22,
    "Erdmassen": 5.9722e24,
    "Jupitermassen": 1.89813e27,
    "Sonnenmassen": 1.98847e30,
}

KINDS = {                         # Szenario-Typ -> Anzeigename
    "asteroid": "Asteroid / Komet",
    "planet": "Planet (hypothetisch)",
    "star": "Stern",
    "spacecraft": "Raumschiff",
}


GM_SUN = gm_km3_s2_to_internal(1.32712440041e11)     # heliozentrische Bahnelemente (JPL)


@dataclass(frozen=True)
class Preset:
    label: str
    body: CustomBody
    mass_unit: str = "kg"
    tip: str = ""
    tp_jd: float | None = None    # Periheldurchgang (TDB): reale Bahn, M folgt aus dem Startdatum

    def body_for(self, epoch_jd: float) -> CustomBody:
        """Körper für ein Szenario mit Startdatum ``epoch_jd``.

        Bei realen Objekten (``tp_jd`` gesetzt) wird die mittlere Anomalie aus dem
        Periheldurchgang berechnet, sodass der Körper zu jedem Startdatum an seinem echten
        Ort steht (Zweikörpernäherung um die Sonne). Bei Hyperbeln ist M unbeschränkt und vor
        dem Perihel negativ."""
        if self.tp_jd is None:
            return self.body
        init = self.body.init
        n = math.sqrt(GM_SUN / abs(init["aAu"]) ** 3)          # rad/Tag
        M = math.degrees(n * (epoch_jd - self.tp_jd))
        if init["e"] < 1.0:
            M %= 360.0
        return replace(self.body, init={**init, "MDeg": M})


PRESETS = [
    Preset("Zweiter Jupiter bei 3,5 AE", CustomBody(
        id="", name="Jupiter II", kind="planet", mass_kg=1.89813e27, radius_km=69911.0,
        init={"type": "keplerElements", "center": "Sun", "aAu": 3.5, "e": 0.05, "incDeg": 2.0,
              "OmegaDeg": 0.0, "omegaDeg": 0.0, "MDeg": 120.0}),
        "Jupitermassen", "Stört die Bahnen von Mars und Asteroiden sichtbar – Planetenbahnen sind nicht ewig stabil."),
    Preset("Erdbahnkreuzender Asteroid", CustomBody(
        id="", name="Asteroid X", kind="asteroid", mass_kg=0.0, radius_km=1.0,
        init={"type": "keplerElements", "center": "Sun", "aAu": 1.6, "e": 0.45, "incDeg": 6.0,
              "OmegaDeg": 70.0, "omegaDeg": 150.0, "MDeg": 300.0}),
        "kg", "Masselos (Testteilchen); Periapsis innerhalb der Erdbahn wie bei Apollo-Asteroiden."),
    Preset("Langperiodischer Komet", CustomBody(
        id="", name="Komet K", kind="asteroid", mass_kg=0.0, radius_km=5.0,
        init={"type": "keplerElements", "center": "Sun", "aAu": 18.0, "e": 0.967, "incDeg": 162.0,
              "OmegaDeg": 59.0, "omegaDeg": 112.0, "MDeg": 355.0}),
        "kg", "Ähnlich Halley: rückläufig, sehr exzentrisch, schnell im Perihel."),
    # JPL Small-Body Database, Lösung vom 26.06.2018 (heliozentrisch, Ekliptik J2000)
    Preset("Interstellarer Besucher 1I/ʻOumuamua", CustomBody(
        id="", name="1I/ʻOumuamua", kind="asteroid", mass_kg=0.0, radius_km=0.1,
        init={"type": "keplerElements", "center": "Sun", "aAu": -1.272345007, "e": 1.201133796,
              "incDeg": 122.7417063, "OmegaDeg": 24.59690956, "omegaDeg": 241.8105360, "MDeg": 0.0}),
        "kg", "Erster bekannter interstellarer Körper (entdeckt 19.10.2017): Hyperbel mit e ≈ 1,2, "
              "v∞ ≈ 26 km/s, Perihel am 9.9.2017 in 0,256 AE. Der Ort folgt aus dem Startdatum – "
              "liegt es weit von 2017 entfernt, ist er schon weit draußen (≈ 5,5 AE pro Jahr).",
        tp_jd=2458006.007321375),
    Preset("Roter Zwergstern bei 60 AE", CustomBody(
        id="", name="Nemesis", kind="star", mass_kg=0.1 * 1.98847e30, radius_km=100_000.0,
        init={"type": "keplerElements", "center": "Sun", "aAu": 60.0, "e": 0.3, "incDeg": 10.0,
              "OmegaDeg": 0.0, "omegaDeg": 0.0, "MDeg": 180.0}),
        "Sonnenmassen", "0,1 Sonnenmassen: Doppelsternsystem – die äußeren Planeten geraten durcheinander."),
    Preset("Raumschiff in 300 km Erdumlaufbahn", CustomBody(
        id="", name="Raumschiff", kind="spacecraft", mass_kg=0.0, radius_km=0.0,
        init={"type": "circularOrbit", "center": "Earth", "altitudeKm": 300.0, "inclinationDeg": 0.0,
              "ascendingNodeDeg": 0.0, "longitudeDeg": 0.0},
        dry_mass_kg=5000.0, fuel_kg=15000.0, isp_s=450.0),
        "kg", "Kreisbahn ≈ 7,73 km/s, Umlauf ≈ 90 min. Für einen Flug zu einem Planeten: „Raumschiff starten …“ (Startassistent)."),
]


def new_id(existing: list[str]) -> str:
    """Freie, stabile Kennung „body1“, „body2“, …"""
    k = 1
    while f"body{k}" in existing:
        k += 1
    return f"body{k}"


def can_add(n_custom: int) -> bool:
    return n_custom < MAX_CUSTOM_BODIES


def true_to_mean_anomaly(nu_deg: float, e: float) -> float:
    """Wahre → mittlere Anomalie (Grad), Ellipse und Hyperbel."""
    nu = math.radians(nu_deg)
    if e < 1.0:
        E = 2.0 * math.atan2(math.sqrt(1 - e) * math.sin(nu / 2), math.sqrt(1 + e) * math.cos(nu / 2))
        return math.degrees(E - e * math.sin(E)) % 360.0
    if e > 1.0:
        F = 2.0 * math.atanh(math.sqrt((e - 1) / (e + 1)) * math.tan(nu / 2))
        return math.degrees(e * math.sinh(F) - F)
    raise ValueError(tr("Parabelbahnen (e = 1) werden nicht unterstützt"))


def relative_state(body: CustomBody, center_gm: float, center_radius_au: float) -> np.ndarray:
    """Zustand (AE, AE/Tag) relativ zum Zentralkörper zur Epoche – wie in der Simulation.

    Beim Zustandsvektor mit Bezug „Barycenter“ ist das Ergebnis baryzentrisch."""
    init = body.init
    kind = init["type"]
    if kind == "stateVector":
        return np.concatenate([np.asarray(init["positionAu"], float), np.asarray(init["velocityAuPerDay"], float)])
    sim = rebound.Simulation()
    sim.G = 1.0
    sim.add(m=center_gm)
    sim.add(primary=sim.particles[0], m=mass_kg_to_internal(body.mass_kg), **orbit_kwargs(init, center_radius_au))
    p, c = sim.particles[1], sim.particles[0]
    return np.array([p.x - c.x, p.y - c.y, p.z - c.z, p.vx - c.vx, p.vy - c.vy, p.vz - c.vz])


def orbit_summary(rel: np.ndarray, mu: float) -> OrbitalElements | None:
    try:
        return elements_from_state(rel, mu)
    except ValueError:
        return None


def conic_points(rel: np.ndarray, mu: float, n: int = 360, r_max: float | None = None) -> np.ndarray:
    """(k, 3) Punkte der Kepler-Bahn relativ zum Zentralkörper (Ellipse geschlossen,
    Hyperbel bis ``r_max``, Standard 30 × Periapsis)."""
    r = np.asarray(rel[:3], float)
    v = np.asarray(rel[3:], float)
    h = np.cross(r, v)
    hn = np.linalg.norm(h)
    if hn == 0 or mu <= 0:
        return np.empty((0, 3))
    e_vec = np.cross(v, h) / mu - r / np.linalg.norm(r)
    e = float(np.linalg.norm(e_vec))
    p = hn * hn / mu                                     # Halbparameter
    z = h / hn
    x = e_vec / e if e > 1e-10 else r / np.linalg.norm(r)
    y = np.cross(z, x)
    if e < 1.0:
        nu = np.linspace(-np.pi, np.pi, n + 1)
    else:
        q = p / (1 + e)
        rm = r_max if r_max is not None else 30.0 * q
        nu_max = min(math.acos(max(-1.0, min(1.0, (p / rm - 1) / e))), math.acos(-1 / e) - 1e-6)
        nu = np.linspace(-nu_max, nu_max, n)
    rr = p / (1 + e * np.cos(nu))
    return (rr * np.cos(nu))[:, None] * x + (rr * np.sin(nu))[:, None] * y


def describe(el: OrbitalElements | None, center_radius_au: float, center_name: str) -> tuple[str, str]:
    """(Kennwerte als Text, Warnung) für die Anzeige im Dialog."""
    if el is None:
        return tr("Radiale Bahn – keine Kepler-Bahn definiert"), tr("Bewegung genau auf den Zentralkörper zu")

    def dist(x: float) -> str:
        return num(f"{x:.4g}") + " " + tr("AE") if x > 0.01 else thousands(x * AU_KM) + " km"

    def de(x: float, spec: str) -> str:
        return num(format(x, spec))

    if el.bound:
        per = el.period
        period = (de(per * 24, ".3g") + " h" if per < 2 else de(per, ".4g") + " " + tr("Tage") if per < 1000
                  else de(per / 365.25, ".4g") + " " + tr("Jahre"))
        text = (tr('Ellipse, e = {0} · Periapsis {1} · Apoapsis {2} · Umlaufzeit {3}').format(de(el.e, '.4f'), dist(el.periapsis), dist(el.apoapsis), period))
    else:
        v_inf = math.sqrt(2 * el.specific_energy) / KMS_TO_AU_PER_DAY
        text = (tr('{0}, e = {1} · Periapsis {2} · v∞ = {3} km/s (ungebunden)').format(tr('Hyperbel') if el.e > 1 else tr('Parabel'), de(el.e, '.4f'), dist(el.periapsis), de(v_inf, '.3g')))
    warn = ""
    if el.periapsis < center_radius_au:
        warn = tr('Die Bahn schneidet {0}: Die Simulation hält bei der Kollision an.').format(center_name)
    return text, warn
