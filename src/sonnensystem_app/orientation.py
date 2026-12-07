"""Ausrichtung der Körper (Achsneigung, Eigendrehung) nach den IAU-Rotationsmodellen.

Quelle: Archinal et al., „Report of the IAU Working Group on Cartographic Coordinates and
Rotational Elements: 2015“, Celest. Mech. Dyn. Astr. 130:22 (2018); für Mars das einfachere
Modell von 2009. Periodische Zusatzterme (Mond-Libration, Merkur, Mars) sind weggelassen –
sie verschieben die Ansicht nur um wenige Grad.

Rückgabe ist eine 3×3-Rotationsmatrix vom körperfesten System (x: Nullmeridian, z: Nordpol)
ins Ekliptiksystem J2000 der Simulation.
"""
from __future__ import annotations

import math

import numpy as np

JD_J2000 = 2451545.0
OBLIQUITY_DEG = 23.4392911                         # Schiefe der Ekliptik J2000 (IAU 1976/IERS)

# Name -> Funktion (d [Tage seit J2000 TDB], T [Jh.]) -> (α0, δ0, W) in Grad, Pol in ICRF
_MODELS = {
    "Sun": lambda d, T: (286.13, 63.87, 84.176 + 14.1844000 * d),
    "Mercury": lambda d, T: (281.0103 - 0.0328 * T, 61.4155 - 0.0049 * T, 329.5988 + 6.1385108 * d),
    "Venus": lambda d, T: (272.76, 67.16, 160.20 - 1.4813688 * d),
    "Earth": lambda d, T: (0.00 - 0.641 * T, 90.00 - 0.557 * T, 190.147 + 360.9856235 * d),
    "Moon": lambda d, T: (269.9949 + 0.0031 * T, 66.5392 + 0.0130 * T, 38.3213 + 13.17635815 * d),
    "Mars": lambda d, T: (317.68143 - 0.1061 * T, 52.88650 - 0.0609 * T, 176.630 + 350.89198226 * d),
    "Jupiter": lambda d, T: (268.056595 - 0.006499 * T, 64.495303 + 0.002413 * T, 284.95 + 870.5360000 * d),
    "Saturn": lambda d, T: (40.589 - 0.036 * T, 83.537 - 0.004 * T, 38.90 + 810.7939024 * d),
    "Uranus": lambda d, T: (257.311, -15.175, 203.81 - 501.1600928 * d),
    "Neptune": None,                                  # siehe _neptune (Präzessionsterm N)
    "Pluto": lambda d, T: (132.993, -6.163, 302.695 + 56.3625225 * d),
    # Zwergplanet und Asteroid mit Dawn-Karten (IAU-Bericht 2015)
    "Ceres": lambda d, T: (291.418, 66.764, 170.650 + 952.1532 * d),
    "Vesta": lambda d, T: (309.031, 42.235, 285.39 + 1617.3329428 * d),
}


def _neptune(d: float, T: float) -> tuple[float, float, float]:
    n = math.radians(357.85 + 52.316 * T)
    return (299.36 + 0.70 * math.sin(n), 43.46 - 0.51 * math.cos(n),
            249.978 + 541.1397757 * d - 0.48 * math.sin(n))


_EQ_TO_ECL = (lambda e: np.array([[1.0, 0.0, 0.0],
                                  [0.0, math.cos(e), math.sin(e)],
                                  [0.0, -math.sin(e), math.cos(e)]]))(math.radians(OBLIQUITY_DEG))


def pole_and_meridian(name: str, jd: float) -> tuple[float, float, float] | None:
    """(α0, δ0, W) in Grad oder None, wenn kein Modell bekannt ist (eigene Körper)."""
    if name not in _MODELS:
        return None
    d = jd - JD_J2000
    T = d / 36525.0
    model = _MODELS[name] or _neptune
    return model(d, T)


def body_rotation(name: str, jd: float) -> np.ndarray | None:
    """Rotationsmatrix körperfest → Ekliptik J2000 (Spalten: Nullmeridian, 90° Ost, Nordpol)."""
    pw = pole_and_meridian(name, jd)
    if pw is None:
        return None
    a0, d0, w = (math.radians(x) for x in pw)
    pole = np.array([math.cos(d0) * math.cos(a0), math.cos(d0) * math.sin(a0), math.sin(d0)])
    node = np.array([-math.sin(a0), math.cos(a0), 0.0])       # aufsteigender Knoten des Körperäquators
    x = math.cos(w) * node + math.sin(w) * np.cross(pole, node)
    y = np.cross(pole, x)
    return _EQ_TO_ECL @ np.column_stack([x, y, pole])


def display_rotation(name: str, jd: float) -> np.ndarray | None:
    """Wie ``body_rotation``, aber für die Oberfläche: bei Jupiter um die Polachse so gedreht, dass
    der Große Rote Fleck der Textur an seiner beobachteten Länge steht (``grs.py``)."""
    r = body_rotation(name, jd)
    if r is None or name != "Jupiter":
        return r
    from .grs import texture_offset_deg
    a = math.radians(texture_offset_deg(jd))
    c, s = math.cos(a), math.sin(a)
    return r @ np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def spin_axis(name: str, jd: float) -> np.ndarray | None:
    """Drehimpulsrichtung (Rechte-Hand-Regel) im Ekliptiksystem.

    Die IAU wählt als „Nordpol“ den Pol auf der Nordseite der invarianten Ebene; bei
    rückläufig rotierenden Körpern (Venus, Uranus) nimmt W dann ab und die Drehachse zeigt
    zum IAU-Südpol."""
    r = body_rotation(name, jd)
    if r is None:
        return None
    w0, w1 = pole_and_meridian(name, jd)[2], pole_and_meridian(name, jd + 0.01)[2]
    return r[:, 2] if w1 > w0 else -r[:, 2]


def obliquity_to_orbit(name: str, jd: float, orbit_normal: np.ndarray) -> float | None:
    """Achsneigung (Drehachse gegen Bahnnormale) in Grad; > 90° bedeutet rückläufige Rotation."""
    axis = spin_axis(name, jd)
    if axis is None:
        return None
    n = np.asarray(orbit_normal, dtype=float)
    n = n / np.linalg.norm(n)
    return math.degrees(math.acos(max(-1.0, min(1.0, float(axis @ n)))))


def synchronous_rotation(rel_state: np.ndarray, planet: str) -> np.ndarray:
    """Körperfestes System eines gebunden rotierenden Mondes (Spalten wie ``body_rotation``).

    Der Nullmeridian zeigt zum Planeten (IAU-Konvention für Monde mit gebundener Rotation),
    der Pol steht senkrecht auf der Bahnebene. ``rel_state``: Mond relativ zum Planeten
    (Ort, Geschwindigkeit), Ekliptik. Nordpol nach IAU: auf der Nordseite der Ekliptik
    (bei Uranus- und Neptunmonden also entgegen dem Bahndrehimpuls); Ausnahme Pluto–Charon,
    dort gilt wie für Zwergplaneten die Rechte-Hand-Regel."""
    r = np.asarray(rel_state[:3], dtype=float)
    h = np.cross(r, np.asarray(rel_state[3:6], dtype=float))
    z = h / np.linalg.norm(h)
    if z[2] < 0 and planet != "Pluto":
        z = -z
    x = -r / np.linalg.norm(r)
    x = x - (x @ z) * z                      # exakt senkrecht zum Pol
    x /= np.linalg.norm(x)
    return np.column_stack([x, np.cross(z, x), z])
