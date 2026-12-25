"""Koorbitale Monde: Janus und Epimetheus teilen sich eine Bahn und tauschen alle vier Jahre die Plätze.

Der innere Mond läuft etwas schneller und holt den äußeren langsam ein. Beim Annähern zieht der hintere den
vorderen zurück und wird selbst nach vorn gezogen: Der innere gewinnt Bahnenergie und steigt auf, der äußere
verliert sie und sinkt ab. Danach ist der andere schneller, und der Abstand wächst wieder – die Monde
überholen sich nie. Im mitdrehenden Bezugssystem beschreibt der relative Winkel φ = λ_Janus − λ_Epimetheus
eine Hufeisenbahn (Dermott und Murray 1981):

    φ̈ = 3 n² μ [cos(φ/2) / (4 sin²(φ/2)) − sin φ],   also   φ̇² ∝ h(φ_min) − h(φ),  h = 1/(2 sin(φ/2)) − cos φ

Die Form der Lösung stammt aus dieser Gleichung; Periode, kleinster Winkel und Zeitpunkt sind an die
JPL-Ephemeriden 1950–2050 angepasst (``tools/fetch_assets.py``, Feld ``coorbital`` in satellites.json).
Der gemeinsame Schwerpunktswinkel läuft gleichmäßig; jeder Mond trägt den Anteil der Masse des *anderen*.
Die Bahnhöhe folgt aus der Winkelgeschwindigkeit (3. Keplersches Gesetz): Δa/a = −(2/3) Δn/n.

``view.horseshoe`` im Szenario zeigt das im mitdrehenden System (``parse``, ``paths``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

DEFAULT_EXAGGERATION = 300.0
MAX_EXAGGERATION = 1000.0         # darüber reichte Epimetheus' Bahn bis zum Planeten


def _h(phi):
    return 1.0 / (2.0 * np.sin(phi / 2.0)) - np.cos(phi)


@lru_cache(maxsize=8)
def _table(phi_min: float, n: int = 4000) -> tuple[np.ndarray, np.ndarray]:
    """(Anteil 0 … 1 der halben Periode, Hilfswinkel θ) mit φ = π − (π − φ_min) cos θ. θ statt φ, weil φ̇ an den
    Umkehrpunkten verschwindet; der Integrand A sin θ / φ̇ bleibt dort endlich."""
    amp = math.pi - phi_min
    theta = np.linspace(0.0, math.pi, n + 1)
    mid = 0.5 * (theta[1:] + theta[:-1])
    dt = amp * np.sin(mid) / np.sqrt(_h(phi_min) - _h(math.pi - amp * np.cos(mid)))
    s = np.concatenate([[0.0], np.cumsum(dt)])
    return s / s[-1], theta


@dataclass(frozen=True)
class CoOrbital:
    partner: str
    share: float                  # Anteil an φ − π: Janus +m_E/(m_J + m_E), Epimetheus −m_J/(m_J + m_E)
    period: float                 # Tage für einen vollen Umlauf der Hufeisenbahn (zwei Tausche)
    phi_min: float                # [rad] kleinster Winkelabstand
    t_min: float                  # JD mit φ = φ_min

    def phi(self, jd):
        """Relativer Winkel φ [rad], φ_min … 2π − φ_min."""
        x = np.mod(np.asarray(jd, dtype=float) - self.t_min, self.period) / (0.5 * self.period)
        s, theta = _table(self.phi_min)
        return math.pi - (math.pi - self.phi_min) * np.cos(np.interp(np.where(x > 1.0, 2.0 - x, x), s, theta))

    def phi_rate(self, jd):
        """dφ/dt [rad/Tag], aus der Energiegleichung (glatt, an den Umkehrpunkten 0)."""
        s, _theta = _table(self.phi_min)
        x = np.mod(np.asarray(jd, dtype=float) - self.t_min, self.period) / (0.5 * self.period)
        speed = np.sqrt(np.maximum(_h(self.phi_min) - _h(self.phi(jd)), 0.0))
        return np.where(x > 1.0, -1.0, 1.0) * speed * _scale(self.phi_min) / (0.5 * self.period)

    def shift(self, jd):
        """Abweichung der Bahnlänge vom gleichmäßigen Umlauf [rad]."""
        return self.share * (self.phi(jd) - math.pi)

    def shift_rate(self, jd):
        return self.share * self.phi_rate(jd)

    def next_exchange(self, jd: float) -> float:
        """JD der nächsten größten Annäherung (Bahntausch) nach ``jd``."""
        half = 0.5 * self.period
        return self.t_min + half * (math.floor((jd - self.t_min) / half) + 1)


@lru_cache(maxsize=8)
def _scale(phi_min: float, n: int = 4000) -> float:
    """∫ dφ / √(h_min − h) von φ_min bis 2π − φ_min: normiert φ̇ auf die halbe Periode."""
    amp = math.pi - phi_min
    mid = (np.arange(n) + 0.5) * math.pi / n
    return float(np.sum(amp * np.sin(mid) / np.sqrt(_h(phi_min) - _h(math.pi - amp * np.cos(mid)))) * math.pi / n)


def parse(value) -> dict | None:
    """``view.horseshoe`` prüfen: {"moons": [zwei Monde], "exaggeration": Faktor}."""
    if not isinstance(value, dict):
        return None
    moons = value.get("moons")
    if not (isinstance(moons, list) and len(moons) == 2 and all(isinstance(m, str) for m in moons)
            and moons[0] != moons[1]):
        return None
    x = value.get("exaggeration", DEFAULT_EXAGGERATION)
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not 1.0 <= x <= MAX_EXAGGERATION:
        x = DEFAULT_EXAGGERATION
    return {"moons": list(moons), "exaggeration": float(x)}


def usable(cfg: dict | None, satellites: dict) -> bool:
    """Sind beide Monde bekannt und wirklich Partner auf derselben Bahn?"""
    if cfg is None:
        return False
    a, b = (satellites.get(m) for m in cfg["moons"])
    return bool(a and b and a.coorbital and b.coorbital and a.coorbital.partner == b.name
                and b.coorbital.partner == a.name)


def offset_km(sat, jd: float) -> float:
    """Momentane Abweichung der großen Halbachse von der mittleren Bahn in km (+ außen, − innen)."""
    from nbody_core.constants import AU_KM

    return float((sat.semi_major(jd) - sat.a) * AU_KM)


def rotating_positions(sat, jd, exaggeration: float) -> np.ndarray:
    """(…, 3) Ort relativ zum Planeten im mitdrehenden System, AE, Ekliptik J2000.

    Das System dreht sich mit dem gemeinsamen mittleren Umlauf um den Pol der Bahnebene: Janus pendelt um
    die Richtung 0°, Epimetheus um 180°. Gezeigt wird die geglättete Bahn (ohne Exzentrizität und Neigung, die
    mit ±1500 km den Bahntausch von ±11 bzw. ±39 km verdecken würden), die Abweichung von der mittleren
    Bahn ``exaggeration``-fach überhöht."""
    jd = np.asarray(jd, dtype=float)
    r = sat.a + exaggeration * (sat.semi_major(jd) - sat.a)
    ang = sat.coorbital.shift(jd) + (0.0 if sat.coorbital.share > 0 else math.pi)
    flat = np.stack([r * np.cos(ang), r * np.sin(ang), np.zeros_like(r)], axis=-1)
    return flat @ sat.reference_frame(sat.epoch_jd).T


def path(sat, exaggeration: float, n: int = 480) -> np.ndarray:
    """(n, 3) geschlossene Hufeisenbahn über eine volle Periode; Punkte an den Umkehrstellen dichter."""
    c = sat.coorbital
    s, theta = _table(c.phi_min)
    half = np.interp(np.linspace(0.0, math.pi, n // 2, endpoint=False), theta, s)
    jd = c.t_min + 0.5 * c.period * np.concatenate([half, 1.0 + half])
    return rotating_positions(sat, jd, exaggeration)


__all__ = ["CoOrbital", "parse", "usable", "offset_km", "rotating_positions", "path"]
