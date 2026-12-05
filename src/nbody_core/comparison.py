"""Integratorvergleich für den Lehrmodus: zwei Läufe mit gleichen Anfangsdaten.

Jeder Lauf startet als Kopie des aktuellen Zustands einer ``SolarSystemSimulation``
(``clone``) mit eigenem Integrator und eigener Schrittweite. Zu jedem Lauf rechnet
eine IAS15-Kopie als Referenz mit; gemessen werden

- der relative Energiefehler |E(t)/E₀ − 1| des Laufs,
- der relative Drehimpulsfehler |L(t) − L₀| / |L₀| (Vektor),
- die Positionsabweichung jedes Körpers zur Referenz zur selben Zeit (km) und
- der Aufwand: die Zahl der Kraftauswertungen (je eine für alle Körper) seit Beginn.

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
        cfg: dict[str, object] = {"type": self.integrator.upper()}
        if cfg["type"] in FIXED_STEP:
            cfg["dtDays"] = float(self.dt_days or 1.0)
        return cfg


@dataclass
class RunHistory:
    """Unveränderliche Kopie des Verlaufs (für die Oberfläche)."""
    t: np.ndarray                         # Tage seit Vergleichsbeginn (Betrag; auch rückwärts)
    energy_error: np.ndarray              # |ΔE/E₀|
    deviation_km: np.ndarray              # (k, N) Abstand zur Referenz je Körper
    angmom_error: np.ndarray | None = None    # |ΔL|/|L₀|
    evaluations: np.ndarray | None = None     # Kraftauswertungen seit Beginn


class ComparisonRun:
    def __init__(self, base: SolarSystemSimulation, config: RunConfig, capacity: int = 4000):
        self.config = config
        self.sim = base.clone(config.as_dict())
        self.sim.count_force_evaluations()
        self.ref = base.clone(REFERENCE)
        self.t_start = base.t
        self.e0 = self.sim.energy()
        self.l0 = self.sim.angular_momentum()
        self.error = ""                    # Abbruchgrund (Kollision, Zahlenüberlauf …)
        self.capacity = capacity
        self._t: list[float] = []
        self._e: list[float] = []
        self._l: list[float] = []
        self._n: list[int] = []
        self._d: list[np.ndarray] = []
        self._fixed = config.as_dict()["type"] in FIXED_STEP
        self._record()

    # -------------------------------------------------------------- Rechnen
    def advance(self, t: float) -> None:
        if self.error:
            return
        if self._fixed:
            # Volle Schritte laufen der Sollzeit bis zu einem Schritt voraus. Liegt t noch nicht hinter dem
            # erreichten Stand (in Laufrichtung), nichts tun – sonst ginge es einen Schritt zurück und im
            # nächsten Bild wieder vor (bei Euler kein Nullsummenspiel).
            ahead = self.sim.t - t
            moving = t - self.t_start
            if ahead == 0 or (moving >= 0 and ahead > 0) or (moving < 0 and ahead < 0):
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
        l0 = float(np.linalg.norm(self.l0))
        lerr = float(np.linalg.norm(self.sim.angular_momentum() - self.l0)) / l0 if l0 else 0.0
        dev = np.linalg.norm(self.sim.positions() - self.ref.positions(), axis=1) * AU_KM
        self._t.append(abs(self.sim.t - self.t_start))
        self._e.append(err if math.isfinite(err) else math.inf)
        self._l.append(lerr if math.isfinite(lerr) else math.inf)
        self._n.append(self.sim.force_evaluations)
        self._d.append(dev)
        if len(self._t) >= self.capacity:               # ausdünnen, Endpunkt behalten
            keep = list(range(0, len(self._t) - 1, 2)) + [len(self._t) - 1]
            for name in ("_t", "_e", "_l", "_n", "_d"):
                setattr(self, name, [getattr(self, name)[i] for i in keep])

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
    def angmom_error(self) -> float:
        return self._l[-1]

    @property
    def evaluations(self) -> int:
        """Kraftauswertungen seit Beginn des Laufs."""
        return self._n[-1]

    @property
    def deviation_km(self) -> np.ndarray:
        return self._d[-1]

    def history(self) -> RunHistory:
        return RunHistory(np.array(self._t), np.array(self._e), np.array(self._d), np.array(self._l),
                          np.array(self._n, dtype=float))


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


def measured_order(error_a: float, error_b: float, dt_a: float, dt_b: float) -> float | None:
    """Konvergenzordnung p aus den Fehlern zweier Läufe mit demselben Verfahren und verschiedenen
    Schrittweiten: Fehler ≈ C·hᵖ ⇒ p = log(Fehler_A/Fehler_B) / log(h_A/h_B). None, wenn das nicht geht
    (gleiche Schrittweite, Fehler null oder unendlich)."""
    if not (dt_a and dt_b) or abs(math.log(dt_a / dt_b)) < 1e-9:
        return None
    if not (error_a > 0 and error_b > 0 and math.isfinite(error_a) and math.isfinite(error_b)):
        return None
    return math.log(error_a / error_b) / math.log(dt_a / dt_b)


__all__ = ["RunConfig", "RunHistory", "ComparisonRun", "IntegratorComparison", "REFERENCE", "measured_order"]
