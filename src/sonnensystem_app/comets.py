"""Periodische Kometen als kinematische Körper (nicht Teil der N-Körper-Rechnung), mit Schweif.

Bahnen: oskulierende heliozentrische Elemente von JPL Horizons alle 60 Tage von 1949 bis 2100
(data/comets.npz, erzeugt von ``tools/fetch_assets.py --only comets``). Horizons rechnet sie mit
Planetenstörungen und den nicht-gravitativen Kräften des Kometen (Ausgasen). Die App nimmt die Elemente
des nächstgelegenen Zeitpunkts und rechnet von dort mit einer ungestörten Keplerbahn weiter (höchstens
30 Tage) – auf wenige Tausend Kilometer genau, auch nach engen Begegnungen mit Jupiter.
Außerhalb von 1949–2100 laufen die Kometen auf der ersten bzw. letzten Keplerbahn weiter.

Schweif (``tail_geometry``): Nahe der Sonne verdampft Eis, Gas und Staub bilden Koma und Schweife –
schematisch, aber mit den richtigen Richtungen:

* **Ionenschweif** (blau): Das ionisierte Gas wird vom Sonnenwind (≈ 400 km/s) mitgerissen und zeigt fast
  genau von der Sonne weg, gerade und schmal.
* **Staubschweif** (gelblich weiß): Staubkörner werden nur vom Strahlungsdruck langsam weggeschoben und
  laufen auf eigenen Keplerbahnen; der Schweif ist breiter, gekrümmt und bleibt hinter dem Kometen zurück.

Die Länge wächst etwa mit 1/r² (Sonnenlicht) und mit der Größe des Kerns; der Schweif erscheint
innerhalb von ≈ 3 AE und wird zur Sonne hin länger (echte Schweife: 0,1 bis über 1 AE).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from nbody_core.constants import AU_KM
from nbody_core.resources import DATA_DIR

DATA = DATA_DIR / "comets.npz"
GM_SUN = 2.9591220828559115e-4           # AE³/Tag² (wie in den Ephemeriden)
TAIL_START_AU = 3.0                      # ab hier (sonnennäher) ein Schweif
TAIL_FULL_AU = 2.0                       # ab hier volle Helligkeit
ARC_AU = 0.4                             # gezeigtes Bahnstück hinter dem Kometen (statt der ganzen Ellipse)
ION_COLOR = (0.55, 0.75, 1.0)
#: deutsche Schreibweise, wo sie abweicht (Kennung in der App: IAU-Name aus comets.npz)
GERMAN_NAMES = {"67P/Churyumov-Gerasimenko": "67P/Tschurjumow-Gerassimenko"}
DUST_COLOR = (1.0, 0.93, 0.78)


def _frame(inc, node, omega) -> tuple[np.ndarray, np.ndarray]:
    """Einheitsvektoren P (zum Perihel) und Q (90° weiter in Bewegungsrichtung), Ekliptik."""
    i, O, w = (np.radians(x) for x in (inc, node, omega))
    cO, sO, ci, si, cw, sw = np.cos(O), np.sin(O), np.cos(i), np.sin(i), np.cos(w), np.sin(w)
    P = np.stack([cO * cw - sO * sw * ci, sO * cw + cO * sw * ci, sw * si], axis=-1)
    Q = np.stack([-cO * sw - sO * cw * ci, -sO * sw + cO * cw * ci, cw * si], axis=-1)
    return P, Q


def _eccentric_anomaly(M: np.ndarray, e: np.ndarray) -> np.ndarray:
    E = np.where(e < 0.8, M, np.pi * np.ones_like(M))
    for _ in range(50):
        dE = (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
        E = E - dE
        if np.max(np.abs(dE)) < 1e-13:
            break
    return E


@dataclass
class CometSet:
    keys: list[str]                      # "1P", …
    names: list[str]                     # "1P/Halley", …
    radius_km: np.ndarray                # (n,)
    epoch_jd: np.ndarray                 # (m,) gemeinsame Zeitpunkte
    elements: np.ndarray                 # (n, m, 6): a [AE], e, i, Ω, ω, M [Grad]

    def __len__(self) -> int:
        return len(self.keys)

    def _elements_at(self, jd: float) -> np.ndarray:
        """(n, 6) Elemente des nächstgelegenen Zeitpunkts, M auf jd fortgeschrieben (M in rad)."""
        k = int(np.clip(np.searchsorted(self.epoch_jd, jd), 1, len(self.epoch_jd) - 1))
        if jd - self.epoch_jd[k - 1] < self.epoch_jd[k] - jd:
            k -= 1
        el = self.elements[:, k, :].copy()
        a = el[:, 0]
        n = np.sqrt(GM_SUN / a ** 3)
        el[:, 5] = np.mod(np.radians(el[:, 5]) + n * (jd - self.epoch_jd[k]), 2 * np.pi)
        return el

    def states(self, jd: float) -> np.ndarray:
        """(n, 6) heliozentrische Zustände (AE, AE/Tag), Ekliptik J2000."""
        el = self._elements_at(jd)
        a, e, M = el[:, 0], el[:, 1], el[:, 5]
        P, Q = _frame(el[:, 2], el[:, 3], el[:, 4])
        E = _eccentric_anomaly(M, e)
        b = np.sqrt(1 - e * e)
        x, y = a * (np.cos(E) - e), a * b * np.sin(E)
        edot = np.sqrt(GM_SUN / a ** 3) / (1 - e * np.cos(E))
        vx, vy = -a * np.sin(E) * edot, a * b * np.cos(E) * edot
        pos = x[:, None] * P + y[:, None] * Q
        vel = vx[:, None] * P + vy[:, None] * Q
        return np.hstack([pos, vel])

    def orbit_points(self, jd: float, n: int = 400) -> np.ndarray:
        """(k, n, 3) Punkte der momentanen Bahnellipsen (heliozentrisch, AE); dichter am Perihel."""
        el = self._elements_at(jd)
        a, e = el[:, 0:1], el[:, 1:2]
        P, Q = _frame(el[:, 2], el[:, 3], el[:, 4])
        # gleichmäßig in der wahren Anomalie verteilt → am Perihel feiner als in der exzentrischen
        f = np.linspace(-np.pi, np.pi, n, endpoint=False)[None, :]
        r = a * (1 - e * e) / (1 + e * np.cos(f))
        x, y = r * np.cos(f), r * np.sin(f)
        return x[..., None] * P[:, None, :] + y[..., None] * Q[:, None, :]

    def arcs(self, jd: float, length_au: float = ARC_AU, n: int = 400) -> list[np.ndarray]:
        """Je Komet ein kurzes Bahnstück (k, 3) heliozentrisch, AE: das zuletzt durchlaufene Stück der
        momentanen Ellipse, ``length_au`` lang, vom Kometen rückwärts (der erste Punkt ist der Komet)."""
        el = self._elements_at(jd)
        a, e = el[:, 0], el[:, 1]
        P, Q = _frame(el[:, 2], el[:, 3], el[:, 4])
        E = _eccentric_anomaly(el[:, 5], e)
        f0 = 2 * np.arctan2(np.sqrt(1 + e) * np.sin(E / 2), np.sqrt(1 - e) * np.cos(E / 2))
        out = []
        for k in range(len(a)):
            span = np.pi                                       # höchstens eine halbe Bahn zurück
            for _ in range(2):                                 # 2. Durchgang: nur das nötige Stück, fein
                f = f0[k] - np.linspace(0.0, span, n)
                r = a[k] * (1 - e[k] ** 2) / (1 + e[k] * np.cos(f))
                pts = (r * np.cos(f))[:, None] * P[k] + (r * np.sin(f))[:, None] * Q[k]
                seg = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
                m = min(int(np.searchsorted(seg, length_au)), n - 1)
                span = f0[k] - f[m]
            out.append(pts[:max(m + 1, 2)])
        return out


def load(path: Path = DATA) -> CometSet | None:
    if not path.exists():
        return None
    d = np.load(path)
    return CometSet(keys=[str(k) for k in d["keys"]], names=[str(n) for n in d["names"]],
                    radius_km=np.asarray(d["radius_km"], float), epoch_jd=np.asarray(d["epoch_jd"], float),
                    elements=np.asarray(d["elements"], float))


def activity(r_au: float) -> float:
    """0 (kein Schweif) … 1 (voll), weich zwischen TAIL_START_AU und TAIL_FULL_AU."""
    x = (TAIL_START_AU - r_au) / (TAIL_START_AU - TAIL_FULL_AU)
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def tail_lengths(r_au: float, radius_km: float) -> tuple[float, float]:
    """(Ionenschweif, Staubschweif) in AE beim Sonnenabstand r. Schematisch: ∝ 1/r², größere Kerne
    gasen stärker aus (∝ √Radius), höchstens 1,5 bzw. 0,8 AE."""
    s = activity(r_au) * math.sqrt(max(radius_km, 0.3) / 5.0) / max(r_au, 0.1) ** 2
    return min(0.25 * s, 1.5), min(0.14 * s, 0.8)


def tail_geometry(helio: np.ndarray, radius_km: float, n: int = 24) -> list[tuple[np.ndarray, np.ndarray, tuple]]:
    """Mittellinien der Schweife eines Kometen: Liste von (Punkte (n, 3) heliozentrisch AE,
    Halbbreiten (n,) AE, Farbe). Leer, wenn der Komet zu weit von der Sonne ist.

    ``helio``: Zustand (6,) relativ zur Sonne."""
    pos, vel = helio[:3], helio[3:]
    r = float(np.linalg.norm(pos))
    l_ion, l_dust = tail_lengths(r, radius_km)
    if l_ion <= 0:
        return []
    away = pos / r                                         # von der Sonne weg
    vt = vel - np.dot(vel, away) * away                    # Bahnbewegung quer zur Sonnenrichtung
    behind = -vt / (np.linalg.norm(vt) or 1.0)
    s = np.linspace(0.0, 1.0, n)
    ion = pos + np.outer(s * l_ion, away)
    ion_w = l_ion * (0.004 + 0.016 * s)
    # Staub: biegt nach hinten ab (Körner bleiben zurück), Krümmung wächst mit dem Abstand vom Kern
    dust = pos + np.outer(s * l_dust, away) + np.outer(0.45 * l_dust * s ** 2, behind)
    dust_w = l_dust * (0.01 + 0.11 * s)
    return [(dust, dust_w, DUST_COLOR), (ion, ion_w, ION_COLOR)]


def focus_radius(helio: np.ndarray, radius_km: float) -> float:
    """Umgebung (AE), die beim Fokussieren auf einen Kometen ins Bild passen soll: der Schweif, sonst 0,05 AE."""
    l_ion, _ = tail_lengths(float(np.linalg.norm(helio[:3])), radius_km)
    return max(1.2 * l_ion, 0.05)


def radius_au(radius_km: np.ndarray) -> np.ndarray:
    return np.asarray(radius_km, float) / AU_KM


__all__ = ["GERMAN_NAMES", "CometSet", "load", "activity", "tail_lengths", "tail_geometry", "focus_radius",
           "radius_au"]
