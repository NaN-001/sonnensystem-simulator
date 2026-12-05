"""Lage des Großen Roten Flecks auf Jupiter (für die Ausrichtung der Jupiter-Textur).

Die IAU dreht Jupiter in System III (Magnetfeld, W = 284,95° + 870,536°/d). Der Fleck treibt
dagegen ungefähr mit System II (W = 43,3° + 870,270°/d) und wandert darin zusätzlich langsam;
gegenüber System III verschiebt er sich so um rund 97° im Jahr. Die Jupiter-Textur (Cassini,
Dezember 2000) zeigt ihn bei ``TEXTURE_L3`` Grad West in System III. Damit er zur gezeigten Zeit an
der beobachteten Stelle steht, wird die Textur um ``texture_offset_deg(jd)`` um die Polachse gedreht.

Beobachtete System-II-Längen: ``data/grs_longitude.csv`` (1938–2025, Quellen dort), dazwischen
linear. Nach der letzten Messung wird mit ``DRIFT_DEG_PER_YEAR`` fortgesetzt (Schätzung: die
Drift schwankte zuletzt zwischen 11° und 22° im Jahr), vor der ersten bleibt die erste Länge.
Die übrige Wolkenkarte bleibt die Momentaufnahme von 2000.
"""
from __future__ import annotations

import csv
from datetime import date
from functools import lru_cache

import numpy as np

from nbody_core.resources import DATA_DIR

DATA = DATA_DIR / "grs_longitude.csv"
JD_J2000 = 2451545.0
W2_0, W2_RATE = 43.3, 870.270          # System II (Explanatory Supplement)
W3_0, W3_RATE = 284.95, 870.5360000    # System III (IAU 2015, wie orientation.py)
TEXTURE_L3 = 47.0                      # Fleck in jupiter.jpg: 46,96° W (Schwerpunkt der Rotfärbung), 20,5° S
DRIFT_DEG_PER_YEAR = 16.0              # Fortsetzung nach der letzten Messung (Project Pluto, Dez. 2025)


def _jd(d: date) -> float:
    return d.toordinal() + 1721424.5


@lru_cache(maxsize=1)
def _table() -> tuple[np.ndarray, np.ndarray]:
    jd, lon = [], []
    with open(DATA, encoding="utf-8") as f:
        for row in csv.DictReader(line for line in f if not line.startswith("#")):
            jd.append(_jd(date.fromisoformat(row["datum"])))
            lon.append(float(row["laenge_system2"]))
    return np.array(jd), np.array(lon)


def longitude_system2(jd: float) -> float:
    """System-II-Länge (Grad West, nicht reduziert) des Flecks zur Zeit ``jd``."""
    t, lon = _table()
    if jd > t[-1]:
        return float(lon[-1] + DRIFT_DEG_PER_YEAR * (jd - t[-1]) / 365.25)
    return float(np.interp(jd, t, lon))


def longitude_system3(jd: float) -> float:
    """System-III-Länge (Grad West, 0–360): L3 = L2 + W3 − W2."""
    d = jd - JD_J2000
    w3_minus_w2 = (W3_0 - W2_0) + (W3_RATE - W2_RATE) * d
    return (longitude_system2(jd) + w3_minus_w2) % 360.0


def texture_offset_deg(jd: float) -> float:
    """Drehung der Jupiter-Textur um die Polachse (Grad, in Drehrichtung), damit der Fleck an seiner
    System-III-Länge zur Zeit ``jd`` steht."""
    return TEXTURE_L3 - longitude_system3(jd)
