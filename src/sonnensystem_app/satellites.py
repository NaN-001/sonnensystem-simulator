"""Die großen Planetenmonde als kinematische Körper (nicht Teil der N-Körper-Rechnung).

Ihre Umläufe sind zu schnell für die Schrittweiten der Simulation (Phobos: 7,7 h). Sie
laufen daher auf präzedierenden Keplerbahnen nach den mittleren Bahnelementen von JPL
(data/satellites.json, erzeugt von tools/fetch_assets.py):

* Bezugsebene: Laplace-Ebene (Pol als RA/Dec gegeben) oder Äquator des Planeten
  (Pol aus dem IAU-Rotationsmodell). Die x-Achse der Ebene ist ihr aufsteigender Knoten
  auf dem Himmelsäquator (ICRF).
  Beim Planetenäquator zählt der Pol nach der Rechte-Hand-Regel (Drehimpuls), bei Uranus
  also der IAU-Südpol.
* Der Knoten wandert rückläufig (Periode P_node), das Argument des Perizentrums ω
  rechtläufig (P_apsis); die mittlere Anomalie wächst mit der Umlaufperiode P.
* Mittlere Anomalie zur Epoche und Umlaufperiode sind an die JPL-Ephemeriden 1950–2100
  angepasst (Ausgleichsgerade der Bahnlängen-Abweichung, siehe fetch_assets.py): Die
  Tabellenwerte allein laufen über Jahrzehnte um viele Grad davon. Bei geneigten Bahnen
  (Iapetus, Triton) sind auch Knoten und Neigung angepasst. Mimas pendelt in der
  4:2-Resonanz mit Tethys um ≈ ±43° (Periode ≈ 70 Jahre); dafür gibt es einen Zusatzterm.

* Janus und Epimetheus teilen sich eine Bahn und tauschen alle vier Jahre die Plätze (Hufeisenbahn, siehe
  ``coorbital.py``); Bahnlänge und große Halbachse schwanken entsprechend. Angepasst an 1950–2050 (weiter
  reicht ihre JPL-Ephemeride nicht), danach fortgeschrieben.

Abweichung von den JPL-Ephemeriden 1950–2100: meist unter 1°, höchstens 8° (Phobos) in
der Bahnlänge (Feld "fit" in satellites.json) – für die Anschauung reichlich, für
Raumfahrtplanung nicht.

Die N-Körper-Rechnung führt ab Mars die Schwerpunkte der Planetensysteme (Planet + Monde).
``place_system`` verteilt Planet und Monde massengewichtet um diesen Schwerpunkt; bei
Pluto–Charon liegt er sichtbar außerhalb von Pluto.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nbody_core.constants import AU_KM, gm_km3_s2_to_internal

from .coorbital import CoOrbital
from .orientation import _EQ_TO_ECL, pole_and_meridian
from nbody_core.resources import DATA_DIR

DATA = DATA_DIR / "satellites.json"
YEAR = 365.25


@dataclass(frozen=True)
class Satellite:
    name: str                     # englischer JPL-Name, zugleich interne Kennung
    name_de: str
    planet: str
    frame: str                    # "Laplace" oder "equatorial"
    epoch_jd: float
    a: float                      # AE
    e: float
    omega0: float                 # Argument des Perizentrums [rad]
    M0: float                     # mittlere Anomalie [rad]
    inc: float                    # [rad] gegen die Bezugsebene
    node0: float                  # [rad]
    n: float                      # mittlere Bewegung [rad/Tag]
    node_rate: float              # dΩ/dt [rad/Tag] (≤ 0)
    apsis_rate: float             # dω/dt [rad/Tag] (≥ 0)
    pole: tuple[float, float] | None   # (RA, Dec) der Laplace-Ebene in Grad; None: Planetenäquator
    gm: float                     # AE³/Tag²
    radius: float                 # AE
    lib_amp: float = 0.0          # [rad] Libration in einer Bahnresonanz (Mimas–Tethys 4:2)
    lib_freq: float = 0.0         # [rad/Tag]
    lib_phase: float = 0.0        # [rad]
    coorbital: CoOrbital | None = None    # Bahntausch (Janus, Epimetheus)

    @classmethod
    def from_json(cls, name: str, d: dict) -> "Satellite":
        def rate(period_yr):
            return 2 * math.pi / (period_yr * YEAR) if period_yr else 0.0

        pole = (d["pole_ra_deg"], d["pole_dec_deg"]) if d.get("pole_ra_deg") is not None else None
        lib = d.get("libration") or {}
        co = d.get("coorbital")
        return cls(name=name, name_de=d.get("name_de", name), planet=d["planet"], frame=d["frame"],
                   epoch_jd=d["epoch_jd"], a=d["a_km"] / AU_KM, e=d["e"],
                   omega0=math.radians(d["omega_deg"]), M0=math.radians(d["M_deg"]),
                   inc=math.radians(d["i_deg"]), node0=math.radians(d["node_deg"]),
                   n=2 * math.pi / d["P_days"], node_rate=-rate(d.get("P_node_yr")),
                   apsis_rate=rate(d.get("P_apsis_yr")), pole=pole,
                   gm=gm_km3_s2_to_internal(d["gm_km3_s2"]), radius=d["radius_km"] / AU_KM,
                   lib_amp=math.radians(lib.get("amp_deg", 0.0)),
                   lib_freq=2 * math.pi / (lib["period_yr"] * YEAR) if lib else 0.0,
                   lib_phase=math.radians(lib.get("phase_deg", 0.0)),
                   coorbital=CoOrbital(partner=co["partner"], share=co["share"], period=co["period_yr"] * YEAR,
                                       phi_min=math.radians(co["phi_min_deg"]), t_min=co["t_min_jd"]) if co else None)

    # ------------------------------------------------------------------ Bahn
    def reference_frame(self, jd: float) -> np.ndarray:
        """3×3-Matrix Bezugsebene → Ekliptik J2000 (Spalten: Knoten, 90° weiter, Pol)."""
        if self.pole is not None:
            ra, dec = self.pole
        else:
            ra, dec, w0 = pole_and_meridian(self.planet, self.epoch_jd)
            if pole_and_meridian(self.planet, self.epoch_jd + 0.01)[2] < w0:   # rückläufig: Drehimpulspol
                ra, dec = ra + 180.0, -dec
        a0, d0 = math.radians(ra), math.radians(dec)
        pole = np.array([math.cos(d0) * math.cos(a0), math.cos(d0) * math.sin(a0), math.sin(d0)])
        node = np.array([-math.sin(a0), math.cos(a0), 0.0])
        return _EQ_TO_ECL @ np.column_stack([node, np.cross(pole, node), pole])

    def semi_major(self, jd):
        """Große Halbachse [AE]; nur beim Bahntausch veränderlich (3. Keplersches Gesetz: Δa/a = −2/3 Δn/n)."""
        if self.coorbital is None:
            return self.a
        return self.a * (1.0 - 2.0 / 3.0 * self.coorbital.shift_rate(jd) / self.n)

    def elements(self, jd: float) -> tuple[float, float, float]:
        """(Ω, ω, M) in rad zum Zeitpunkt jd."""
        dt = jd - self.epoch_jd
        M = self.M0 + self.n * dt
        if self.lib_amp:
            M += self.lib_amp * math.sin(self.lib_freq * dt + self.lib_phase)
        if self.coorbital is not None:
            M += float(self.coorbital.shift(jd))
        return self.node0 + self.node_rate * dt, self.omega0 + self.apsis_rate * dt, M

    def state(self, jd: float) -> np.ndarray:
        """(x, y, z, vx, vy, vz) relativ zum Planeten, AE und AE/Tag, Ekliptik J2000."""
        node, omega, M = self.elements(jd)
        e, a, rate = self.e, float(self.semi_major(jd)), self.n
        if self.coorbital is not None:                  # so nah am Planeten dreht sich die Ellipse merklich mit
            rate += self.apsis_rate + self.node_rate + float(self.coorbital.shift_rate(jd))
        E = M
        for _ in range(20):
            dE = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
            E -= dE
            if abs(dE) < 1e-13:
                break
        cE, sE, b = math.cos(E), math.sin(E), math.sqrt(1 - e * e)
        x, y = a * (cE - e), a * b * sE
        edot = rate / (1 - e * cE)
        vx, vy = -a * sE * edot, a * b * cE * edot
        cO, sO, ci, si, cw, sw = (math.cos(node), math.sin(node), math.cos(self.inc), math.sin(self.inc),
                                  math.cos(omega), math.sin(omega))
        P = np.array([cO * cw - sO * sw * ci, sO * cw + cO * sw * ci, sw * si])
        Q = np.array([-cO * sw - sO * cw * ci, -sO * sw + cO * cw * ci, cw * si])
        R = self.reference_frame(jd)
        return np.concatenate([R @ (x * P + y * Q), R @ (vx * P + vy * Q)])


    def orbit_points(self, jd: float, n: int = 120) -> np.ndarray:
        """(n, 3) Punkte der momentanen Bahnellipse relativ zum Planeten, AE, Ekliptik."""
        node, omega, _M = self.elements(jd)
        E = np.linspace(0.0, 2 * np.pi, n, endpoint=False)
        a = float(self.semi_major(jd))
        x = a * (np.cos(E) - self.e)
        y = a * math.sqrt(1 - self.e ** 2) * np.sin(E)
        cO, sO, ci, si, cw, sw = (math.cos(node), math.sin(node), math.cos(self.inc), math.sin(self.inc),
                                  math.cos(omega), math.sin(omega))
        P = np.array([cO * cw - sO * sw * ci, sO * cw + cO * sw * ci, sw * si])
        Q = np.array([-cO * sw - sO * cw * ci, -sO * sw + cO * cw * ci, cw * si])
        R = self.reference_frame(jd)
        return (x[:, None] * (R @ P) + y[:, None] * (R @ Q))


def load(path: Path = DATA) -> list[Satellite]:
    if not path.exists():
        return []
    d = json.loads(path.read_text(encoding="utf-8"))["satellites"]
    return [Satellite.from_json(n, v) for n, v in d.items()]


def place_system(planet_state: np.ndarray, system_gm: float, sats: list[Satellite],
                 jd: float) -> tuple[np.ndarray, np.ndarray]:
    """Zustände von Planet und Monden aus dem Zustand des Systemschwerpunkts.

    Rückgabe: (Planet (6,), Monde (k, 6)) baryzentrisch. Der Planet erhält
    −Σ m_i r_i / M gegenüber dem Schwerpunkt (M: Gesamtmasse des Systems)."""
    if not sats:
        return planet_state.copy(), np.empty((0, 6))
    rel = np.array([s.state(jd) for s in sats])
    gm = np.array([s.gm for s in sats])
    planet = planet_state - (gm[:, None] * rel).sum(axis=0) / system_gm
    return planet, planet + rel


def _german_names(path: Path = DATA) -> dict[str, str]:
    if not path.exists():
        return {}
    return {n: v.get("name_de", n) for n, v in json.loads(path.read_text(encoding="utf-8"))["satellites"].items()}


GERMAN_NAMES = _german_names()

__all__ = ["Satellite", "load", "place_system", "GERMAN_NAMES"]
