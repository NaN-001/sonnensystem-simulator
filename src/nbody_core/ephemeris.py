"""Mitgelieferte Ephemeriden (DE440-Zustandsvektoren von JPL Horizons)."""
from __future__ import annotations

import json
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .constants import AU_KM, gm_km3_s2_to_internal
from .resources import DATA_DIR

DEFAULT_PATH = DATA_DIR / "ephemerides.json"

# Reihenfolge, in der die Standardkörper in die Simulation eingefügt werden.
STANDARD_BODIES = (
    "Sun", "Mercury", "Venus", "Earth", "Moon", "Mars",
    "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto",
)


@dataclass(frozen=True)
class BodyConstants:
    name: str
    gm: float          # AE^3/Tag^2
    radius: float      # AE


class Ephemeris:
    def __init__(self, data: dict):
        self.meta = data["meta"]
        self.epochs = list(data["epochs_jd_tdb"])
        self._states = {k: np.asarray(v, dtype=float) for k, v in data["states"].items()}
        self.bodies = {
            name: BodyConstants(
                name=name,
                gm=gm_km3_s2_to_internal(b["gm_km3_s2"]),
                radius=b["radius_km"] / AU_KM,
            )
            for name, b in data["bodies"].items()
        }

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Ephemeris":
        p = Path(path) if path is not None else DEFAULT_PATH
        return cls(json.loads(p.read_text()))

    @property
    def names(self) -> list[str]:
        return [n for n in STANDARD_BODIES if n in self.bodies]

    def nearest_index(self, jd: float) -> int:
        """Index der Epoche, die jd am nächsten liegt."""
        i = bisect_left(self.epochs, jd)
        if i == 0:
            return 0
        if i == len(self.epochs):
            return len(self.epochs) - 1
        return i if self.epochs[i] - jd < jd - self.epochs[i - 1] else i - 1

    def state(self, name: str, index: int) -> np.ndarray:
        """Zustandsvektor (x, y, z, vx, vy, vz) in AE und AE/Tag."""
        return self._states[name][index].copy()

    def covers(self, jd: float, margin_days: float = 366.0) -> bool:
        return self.epochs[0] - margin_days <= jd <= self.epochs[-1] + margin_days
