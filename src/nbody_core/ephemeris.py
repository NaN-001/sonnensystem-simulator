"""Mitgelieferte Ephemeriden: monatliche Zustandsvektoren 1950–2100 von JPL Horizons
(DE440 für Sonne, Planeten, Mond und Pluto; JPL-Satellitenephemeriden für die großen Monde;
JPL-Kleinkörperdatenbank für die zehn größten Kleinplaneten).

``data/ephemerides.npz`` (erzeugt von ``tools/fetch_ephemerides.py``) enthält drei Gruppen von
Zeitreihen, baryzentrisch in Ekliptik J2000, AE und AE/Tag, Zeitskala TDB:

* die Standardkörper – ab Mars die Schwerpunkte der Planetensysteme (Planet + Monde), passend zu den
  GM-Werten von DE440, die das ganze System umfassen;
* die Planetenzentren ``Jupiter:center`` usw. und
* die 13 großen Monde (``MOONS``), für Szenarien, in denen sie als eigene Körper mitrechnen.
"""
from __future__ import annotations

import json
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .constants import AU_KM, gm_km3_s2_to_internal
from .resources import DATA_DIR

DEFAULT_PATH = DATA_DIR / "ephemerides.npz"

# Die zehn größten Kleinplaneten: fünf im Hauptgürtel, fünf jenseits des Neptuns (Zwergplaneten
# und Kandidaten). Ihre Massen sind für die Planetenbahnen unerheblich.
BELT_DWARFS = ("Ceres", "Vesta", "Pallas", "Hygiea", "Interamnia")
TRANS_NEPTUNIAN = ("Eris", "Haumea", "Makemake", "Gonggong", "Quaoar")
MINOR_PLANETS = BELT_DWARFS + TRANS_NEPTUNIAN
# Reihenfolge, in der die Standardkörper in die Simulation eingefügt werden.
STANDARD_BODIES = (
    "Sun", "Mercury", "Venus", "Earth", "Moon", "Mars",
    "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto",
) + MINOR_PLANETS

# Große Monde (GM ≥ 80 km³/s²), die als eigene Körper mitgerechnet werden können – nach Planeten
# geordnet. Phobos, Deimos, Mimas, Enceladus, Tethys, Dione und Miranda sind zu leicht und zu schnell;
# sie bleiben in der Oberfläche kinematisch (Keplerbahnen).
MOONS = (
    "Io", "Europa", "Ganymede", "Callisto",
    "Rhea", "Titan", "Iapetus",
    "Ariel", "Umbriel", "Titania", "Oberon",
    "Triton",
    "Charon",
)
MOON_PLANET = {**{m: "Jupiter" for m in MOONS[:4]}, **{m: "Saturn" for m in MOONS[4:7]},
               **{m: "Uranus" for m in MOONS[7:11]}, "Triton": "Neptune", "Charon": "Pluto"}


@dataclass(frozen=True)
class BodyConstants:
    name: str
    gm: float          # AE^3/Tag^2
    radius: float      # AE
    planet: str = ""   # bei Monden: der Planet


class Ephemeris:
    def __init__(self, names: list[str], epochs: list[float], states: np.ndarray, meta: dict):
        self.meta = meta
        self.epochs = list(epochs)
        self._states = {n: np.asarray(states[i], dtype=float) for i, n in enumerate(names)}
        self.bodies = {
            name: BodyConstants(name=name, gm=gm_km3_s2_to_internal(b["gm_km3_s2"]), radius=b["radius_km"] / AU_KM)
            for name, b in meta["bodies"].items()
        }
        self.moons = {
            name: BodyConstants(name=name, gm=gm_km3_s2_to_internal(b["gm_km3_s2"]), radius=b["radius_km"] / AU_KM,
                                planet=b["planet"])
            for name, b in meta.get("moons", {}).items() if name in self._states
        }

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Ephemeris":
        p = Path(path) if path is not None else DEFAULT_PATH
        if p.suffix == ".json":                       # älteres Format (jährlich, ohne Monde)
            d = json.loads(p.read_text(encoding="utf-8"))
            meta = dict(d["meta"], bodies=d["bodies"])
            names = list(d["states"])
            return cls(names, d["epochs_jd_tdb"], np.array([d["states"][n] for n in names]), meta)
        with np.load(p, allow_pickle=False) as d:
            return cls([str(n) for n in d["names"]], d["epochs"].tolist(), d["states"], json.loads(str(d["meta"])))

    @property
    def names(self) -> list[str]:
        return [n for n in STANDARD_BODIES if n in self.bodies]

    def moons_of(self, planet: str) -> list[str]:
        """Die großen Monde eines Planeten (in der Reihenfolge von ``MOONS``)."""
        return [m for m in MOONS if m in self.moons and self.moons[m].planet == planet]

    def has_center(self, planet: str) -> bool:
        return f"{planet}:center" in self._states

    def nearest_index(self, jd: float) -> int:
        """Index der Epoche, die jd am nächsten liegt."""
        i = bisect_left(self.epochs, jd)
        if i == 0:
            return 0
        if i == len(self.epochs):
            return len(self.epochs) - 1
        return i if self.epochs[i] - jd < jd - self.epochs[i - 1] else i - 1

    def state(self, name: str, index: int) -> np.ndarray:
        """Zustandsvektor (x, y, z, vx, vy, vz) in AE und AE/Tag. ``name``: Standardkörper (ab Mars
        Systemschwerpunkt), Mond oder Planetenzentrum ``"Jupiter:center"``."""
        return self._states[name][index].copy()

    def interpolate(self, name: str, jd) -> np.ndarray | None:
        """Baryzentrischer Zustand (…, 6) zu beliebigen Zeitpunkten ``jd`` (Skalar oder Feld) zwischen den
        monatlichen Epochen. Die Sonne kubisch nach Hermite (ihre Bahn um den Schwerpunkt ist glatt);
        andere Körper heliozentrisch als Keplerbahn von beiden Nachbarepochen aus, linear überblendet –
        Planeten so auf wenige 100 km genau (Hermite allein: Erde 40 000 km, die Bahn krümmt sich in einem
        Monat zu stark). Den Mondumlauf (27 Tage) lösen Monatsschritte nicht auf: Für die Erde liefert die
        Methode den Erde-Mond-Schwerpunkt (höchstens 4700 km neben der Erde), für Monde None. None auch
        außerhalb der Tabelle."""
        jd_arr = np.atleast_1d(np.asarray(jd, dtype=float))
        ep = np.asarray(self.epochs)
        if (name not in self._states or name == "Moon" or name in self.moons or ":" in name
                or jd_arr.min() < ep[0] or jd_arr.max() > ep[-1]):
            return None
        i = np.clip(np.searchsorted(ep, jd_arr, side="right") - 1, 0, len(ep) - 2)
        sun = self._hermite(self._states["Sun"], ep, i, jd_arr) if "Sun" in self._states else np.zeros((len(i), 6))
        if name == "Sun":
            out = sun
        else:
            from .kepler import propagate

            st = self._states[name]
            gm = self.bodies[name].gm if name in self.bodies else 0.0
            if name == "Earth" and "Moon" in self._states:
                ge, gmm = self.bodies["Earth"].gm, self.bodies["Moon"].gm
                st, gm = (ge * st + gmm * self._states["Moon"]) / (ge + gmm), ge + gmm
            rel = st - self._states["Sun"] if "Sun" in self._states else st
            mu = (self.bodies["Sun"].gm if "Sun" in self.bodies else 0.0) + gm
            out = np.empty((len(i), 6))
            for k, (ik, t) in enumerate(zip(i, jd_arr)):
                w = (t - ep[ik]) / (ep[ik + 1] - ep[ik])
                a = propagate(rel[ik], mu, t - ep[ik])
                b = propagate(rel[ik + 1], mu, t - ep[ik + 1])
                out[k] = (1.0 - w) * a + w * b
            out += sun
        return out if np.ndim(jd) else out[0]

    @staticmethod
    def _hermite(st: np.ndarray, ep: np.ndarray, i: np.ndarray, jd: np.ndarray) -> np.ndarray:
        h = (ep[i + 1] - ep[i])[:, None]
        s = (jd[:, None] - ep[i][:, None]) / h
        p0, v0, p1, v1 = st[i, :3], st[i, 3:] * h, st[i + 1, :3], st[i + 1, 3:] * h
        pos = (2 * s**3 - 3 * s**2 + 1) * p0 + (s**3 - 2 * s**2 + s) * v0 + (-2 * s**3 + 3 * s**2) * p1 \
            + (s**3 - s**2) * v1
        vel = ((6 * s**2 - 6 * s) * p0 + (3 * s**2 - 4 * s + 1) * v0 + (-6 * s**2 + 6 * s) * p1
               + (3 * s**2 - 2 * s) * v1) / h
        return np.concatenate([pos, vel], axis=1)

    def covers(self, jd: float, margin_days: float = 366.0) -> bool:
        return self.epochs[0] - margin_days <= jd <= self.epochs[-1] + margin_days
