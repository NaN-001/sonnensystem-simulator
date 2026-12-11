"""Flächensegmente zum zweiten Keplerschen Gesetz (Szenario-Schlüssel ``view.areaSectors``).

Der Fahrstrahl vom Zentralkörper (meist der Sonne) zum Körper überstreicht in gleichen Zeiten gleiche
Flächen. Gezeichnet werden Segmente zu festen Zeitabschnitten ab der Epoche (``days``), die letzten
``count`` davon, abwechselnd gefärbt; das jüngste wächst mit. Die Flächen werden aus den gerechneten Orten
bestimmt (Fächer aus Dreiecken), nicht aus einer Formel – stimmen sie überein, zeigt das die Simulation.
Zwischen zwei Bildern (bei hohem Zeitraffer weit auseinander) verbindet eine kubische Hermite-Kurve die
Orte mit ihren Geschwindigkeiten; eine gerade Sehne schnitte am sonnennahen Punkt Fläche ab.
"""
from __future__ import annotations

import math

import numpy as np

SAMPLES_PER_SECTOR = 240          # gespeicherte Bahnpunkte je Segment (höchstens)
STEP_RAD = math.radians(0.5)      # Hermite-Zwischenpunkte: höchstens so viel Winkel je Dreieck
DEFAULT_COUNT = 12
MAX_COUNT = 64


def parse(value) -> dict | None:
    """``view.areaSectors`` prüfen: {"body": id, "days": Zeitabschnitt, "count": Anzahl, "center": Körper}."""
    if not isinstance(value, dict):
        return None
    body, days = value.get("body"), value.get("days")
    if not isinstance(body, str) or not isinstance(days, (int, float)) or isinstance(days, bool) or days <= 0:
        return None
    count = value.get("count", DEFAULT_COUNT)
    count = int(count) if isinstance(count, (int, float)) and not isinstance(count, bool) else DEFAULT_COUNT
    center = value.get("center", "Sun")
    return {"body": body, "days": float(days), "count": min(max(count, 1), MAX_COUNT),
            "center": center if isinstance(center, str) else "Sun"}


def fan_area(rel: np.ndarray) -> float:
    """Fläche des Fächers vom Ursprung über die Punkte ``rel`` (n×3), Summe der Dreiecke."""
    if len(rel) < 2:
        return 0.0
    return float(0.5 * np.linalg.norm(np.cross(rel[:-1], rel[1:]), axis=1).sum())


class SectorHistory:
    """Orte des Körpers relativ zum Zentralkörper über die Zeit (Tage ab Epoche)."""

    def __init__(self, days: float, count: int):
        self.days, self.count = float(days), int(count)
        self.t: list[float] = []
        self.r: list[np.ndarray] = []
        self.v: list[np.ndarray] = []

    def append(self, t: float, rel: np.ndarray, vel: np.ndarray) -> None:
        """Ort ``rel`` (AE) und Geschwindigkeit ``vel`` (AE/Tag) relativ zum Zentralkörper zur Zeit ``t``."""
        if self.t and t < self.t[-1] - 1e-9:        # Zeit läuft rückwärts: neu beginnen
            self.t, self.r, self.v = [], [], []
        if self.t and t <= self.t[-1]:
            return
        rel = np.asarray(rel, dtype=float).copy()
        vel = np.asarray(vel, dtype=float).copy()
        # dicht aufeinanderfolgende Punkte zusammenfassen (der jüngste bleibt immer genau)
        if len(self.t) >= 2 and t - self.t[-2] < self.days / SAMPLES_PER_SECTOR:
            self.t[-1], self.r[-1], self.v[-1] = t, rel, vel
        else:
            self.t.append(t)
            self.r.append(rel)
            self.v.append(vel)
        # Ältere Punkte, die kein gezeigtes Segment mehr brauchen, verwerfen
        keep_from = (math.floor(t / self.days) - self.count) * self.days
        drop = 0
        while drop + 1 < len(self.t) and self.t[drop + 1] <= keep_from:
            drop += 1
        if drop:
            del self.t[:drop], self.r[:drop], self.v[:drop]

    def _dense(self) -> tuple[np.ndarray, np.ndarray]:
        """Aufgezeichnete Orte, dazwischen Hermite-Zwischenpunkte, wo der Fahrstrahl mehr als STEP_RAD dreht."""
        ts, rs, vs = np.array(self.t), np.array(self.r), np.array(self.v)
        r0, r1 = rs[:-1], rs[1:]
        cos = np.einsum("ij,ij->i", r0, r1) / np.maximum(np.linalg.norm(r0, axis=1) * np.linalg.norm(r1, axis=1), 1e-300)
        sub = np.clip(np.ceil(np.arccos(np.clip(cos, -1.0, 1.0)) / STEP_RAD), 1, 64).astype(int)
        if (sub == 1).all():
            return ts, rs
        j = np.repeat(np.arange(len(sub)), sub)                     # Intervall je Zwischenpunkt
        s = ((np.arange(len(j)) - np.repeat(np.cumsum(sub) - sub, sub) + 1) / sub[j])[:, None]
        h = (ts[1:] - ts[:-1])[j][:, None]
        p = ((2 * s**3 - 3 * s**2 + 1) * rs[j] + (s**3 - 2 * s**2 + s) * h * vs[j]
             + (-2 * s**3 + 3 * s**2) * rs[j + 1] + (s**3 - s**2) * h * vs[j + 1])
        end = s[:, 0] == 1.0
        p[end] = rs[j[end] + 1]                                      # Messpunkte exakt
        return np.concatenate([ts[:1], ts[j] + s[:, 0] * h[:, 0]]), np.vstack([rs[:1], p])

    def _at(self, ts: np.ndarray, rs: np.ndarray, t: float) -> np.ndarray:
        j = int(np.searchsorted(ts, t))
        if j <= 0:
            return rs[0]
        if j >= len(ts):
            return rs[-1]
        w = (t - ts[j - 1]) / (ts[j] - ts[j - 1])
        return rs[j - 1] * (1.0 - w) + rs[j] * w

    def sectors(self) -> list[tuple[int, np.ndarray, bool]]:
        """(Nummer k, Fächerpunkte relativ zum Zentralkörper, abgeschlossen?) der letzten ``count`` Segmente.
        Segment k reicht von k·days bis (k+1)·days; nur Segmente, deren Anfang aufgezeichnet ist."""
        if len(self.t) < 2:
            return []
        ts, rs = self._dense()
        t_first, t_now = ts[0], ts[-1]
        k_now = math.floor(t_now / self.days)
        out = []
        for k in range(k_now - self.count + 1, k_now + 1):
            t0, t1 = k * self.days, (k + 1) * self.days
            if t0 < t_first - 1e-9:
                continue
            done = t1 <= t_now
            t1 = min(t1, t_now)
            if t1 <= t0:
                continue
            inner = (ts > t0) & (ts < t1)
            pts = np.vstack([self._at(ts, rs, t0)[None], rs[inner], self._at(ts, rs, t1)[None]])
            out.append((k, pts, done))
        return out
