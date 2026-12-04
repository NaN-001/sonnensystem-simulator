"""Integratorvergleich für den Lehrmodus: zwei Läufe mit gleichen Anfangsdaten.

Jeder Lauf startet als Kopie des aktuellen Zustands einer ``SolarSystemSimulation``
(``clone``) mit eigenem Integrator und eigener Schrittweite. Zu jedem Lauf rechnet
eine IAS15-Kopie als Referenz mit; gemessen werden

- der relative Energiefehler |E(t)/E₀ − 1| des Laufs und
- die Positionsabweichung jedes Körpers zur Referenz zur selben Zeit (km).

Verfahren mit fester Schrittweite rechnen immer volle Schritte (wie die Animation);
die Referenz wird genau auf die erreichte Zeit des Laufs integriert. Der Verlauf wird
ausgedünnt (jeder zweite Punkt), sobald er ``capacity`` Punkte erreicht.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .constants import AU_KM
from .simulation import FIXED_STEP, CollisionError, SolarSystemSimulation

REFERENCE = {"type": "IAS15"}


@dataclass
class RunConfig:
    integrator: str                       # Kern-Name, z. B. "EULER", "LEAPFROG", "IAS15"
    dt_days: float | None = None          # nur bei fester Schrittweite

    def as_dict(self) -> dict:
        cfg = {"type": self.integrator.upper()}
        if cfg["type"] in FIXED_STEP:
            cfg["dtDays"] = float(self.dt_days or 1.0)
        return cfg


@dataclass
class RunHistory:
    """Unveränderliche Kopie des Verlaufs (für die Oberfläche)."""
    t: np.ndarray                         # Tage seit Vergleichsbeginn (Betrag; auch rückwärts)
    energy_error: np.ndarray              # |ΔE/E₀|
    deviation_km: np.ndarray              # (k, N) Abstand zur Referenz je Körper


class ComparisonRun:
    def __init__(self, base: SolarSystemSimulation, config: RunConfig, capacity: int = 4000):
        self.config = config
        self.sim = base.clone(config.as_dict())
        self.ref = base.clone(REFERENCE)
        self.t_start = base.t
        self.e0 = self.sim.energy()
        self.error = ""                    # Abbruchgrund (Kollision, Zahlenüberlauf …)
        self.capacity = capacity
        self._t: list[float] = []
        self._e: list[float] = []
        self._d: list[np.ndarray] = []
        self._fixed = config.as_dict()["type"] in FIXED_STEP
        self._record()

    # -------------------------------------------------------------- Rechnen
    def advance(self, t: float) -> None:
        if self.error:
            return
        try:
            self.sim.integrate_to(t, exact=not self._fixed)
            self.ref.integrate_to(self.sim.t, exact=True)
        except CollisionError as e:
            self.error = f"Kollision ({', '.join(f'{a}–{b}' for a, b in e.pairs)})"
            return
        except NotImplementedError:
            self.error = "Rückwärtslauf über ein ausgeführtes Manöver"
            return
        except Exception as e:                          # z. B. REBOUND bricht bei NaN ab
            self.error = f"Rechnung abgebrochen: {e}"
            return
        if not np.all(np.isfinite(self.sim.positions())):
            self.error = "Zahlenüberlauf (Körper ins Unendliche geschleudert)"
            return
        self._record()

    def _record(self) -> None:
        e = self.sim.energy()
        err = abs(e / self.e0 - 1.0) if self.e0 else 0.0
        dev = np.linalg.norm(self.sim.positions() - self.ref.positions(), axis=1) * AU_KM
        self._t.append(abs(self.sim.t - self.t_start))
        self._e.append(err if math.isfinite(err) else math.inf)
        self._d.append(dev)
        if len(self._t) >= self.capacity:               # ausdünnen, Endpunkt behalten
            keep = list(range(0, len(self._t) - 1, 2)) + [len(self._t) - 1]
            self._t = [self._t[i] for i in keep]
            self._e = [self._e[i] for i in keep]
            self._d = [self._d[i] for i in keep]

    # -------------------------------------------------------------- Abfragen
    @property
    def label(self) -> str:
        cfg = self.config.as_dict()
        dt = cfg.get("dtDays")
        return cfg["type"] + (f", Schritt {dt:g} d" if dt else "")

    @property
    def energy_error(self) -> float:
        return self._e[-1]

    @property
    def deviation_km(self) -> np.ndarray:
        return self._d[-1]

    def history(self) -> RunHistory:
        return RunHistory(np.array(self._t), np.array(self._e), np.array(self._d))


@dataclass
class IntegratorComparison:
    """Zwei (oder mehr) Läufe ab dem jetzigen Zustand von ``base``."""
    base_t: float
    names: list[str]
    runs: list[ComparisonRun] = field(default_factory=list)

    @classmethod
    def start(cls, base: SolarSystemSimulation, configs: list[RunConfig], capacity: int = 4000):
        return cls(base.t, base.names, [ComparisonRun(base, c, capacity) for c in configs])

    def advance(self, t: float) -> None:
        for r in self.runs:
            r.advance(t)


__all__ = ["RunConfig", "RunHistory", "ComparisonRun", "IntegratorComparison", "REFERENCE"]
