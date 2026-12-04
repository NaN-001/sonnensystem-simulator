"""Qt-freie Darstellungslogik: Skalierung der Abstände, Körpergrößen, Zentralkörper.

Alles hier arbeitet mit NumPy-Arrays in AE und ist ohne Fenster testbar.
"""
from __future__ import annotations

import numpy as np
from .i18n import num, tr

DISTANCE_MODES = ("komprimiert", "logarithmisch", "linear")
DISTANCE_LABELS = ("Komprimiert", "Logarithmisch", "Linear")    # Anzeige, mit tr() übersetzt

COMPRESS_EXPONENT = 0.4     # r ↦ r^0.4: Mond bei der Erde und Neptun gleichzeitig erkennbar
LOG_R0 = 0.01               # AE; r ↦ log10(1 + r / r0)


def scale_distances(rel: np.ndarray, mode: str) -> np.ndarray:
    """Skaliert Ortsvektoren (…, 3) relativ zum Fokus; Richtungen bleiben erhalten.

    linear: 1 Szeneneinheit = 1 AE. Die anderen Modi stauchen große Abstände.
    """
    rel = np.asarray(rel, dtype=float)
    if mode == "linear":
        return rel
    r = np.linalg.norm(rel, axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        if mode == "komprimiert":
            factor = np.where(r > 0, r ** (COMPRESS_EXPONENT - 1.0), 0.0)
        elif mode == "logarithmisch":
            factor = np.where(r > 0, np.log10(1.0 + r / LOG_R0) / r, 0.0)
        else:
            raise ValueError(tr('Unbekannter Abstandsmodus {0!r}').format(mode))
    return rel * factor


def display_radius(radius_au: np.ndarray, size_factor: float, mode: str, min_world: float) -> np.ndarray:
    """Angezeigter Radius in Szeneneinheiten.

    ``size_factor`` vergrößert die echten Radien (1 = maßstabsgetreu im linearen Modus).
    In den stauchenden Modi wird zusätzlich mit 0,4 skaliert (ungefähr die Steigung
    der Abbildung bei 1 AE). ``min_world`` sorgt dafür, dass jeder Körper sichtbar bleibt.
    """
    gain = 1.0 if mode == "linear" else 0.4
    return np.maximum(np.asarray(radius_au, dtype=float) * size_factor * gain, min_world)


def hill_radii(state: np.ndarray, gm: np.ndarray) -> np.ndarray:
    """Hill-Radius jedes Körpers bezüglich des schwereren Körpers, der ihn am stärksten
    einschränkt: r_H = min über schwerere k von d_k · (GM / 3 GM_k)^(1/3).
    Planeten: bezüglich der Sonne; Monde: bezüglich ihres Planeten (Europa ≈ 13 000 km,
    nicht 1,5 Mio. km wie bezüglich der Sonne). Masselose Körper und die Sonne: ∞."""
    pos = state[:, :3]
    d = np.linalg.norm(pos[:, None, :] - pos[None, :, :], axis=2)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(gm[None, :] > gm[:, None], gm[:, None] / (3.0 * gm[None, :]), np.nan)
        r = d * np.cbrt(ratio)
    r = np.where(np.isnan(r) | (gm[:, None] <= 0), np.inf, r)
    return r.min(axis=1)


def natural_center(names: list[str], state: np.ndarray, gm: np.ndarray, index: int,
                   r_hill: np.ndarray | None = None) -> int:
    """Index des Körpers, um den Körper ``index`` sinnvollerweise kreist.

    Gewählt wird der Körper mit der kleinsten Hill-Sphäre (siehe ``hill_radii``), in der
    er sich befindet; sonst die Sonne. Die Sonne selbst bekommt -1 (kein Zentralkörper).
    """
    sun = names.index("Sun") if "Sun" in names else 0
    if index == sun:
        return -1
    if r_hill is None:
        r_hill = hill_radii(state, gm)
    pos = state[:, :3]
    best, best_rh = sun, np.inf
    for j in range(len(names)):
        if j in (index, sun) or gm[j] <= 0:
            continue
        if gm[j] < gm[index]:          # nur um massereichere Körper kreisen
            continue
        if np.linalg.norm(pos[index] - pos[j]) < r_hill[j] < best_rh:
            best, best_rh = j, r_hill[j]
    return best


def neighbourhood_radius(names: list[str], state: np.ndarray, gm: np.ndarray, index: int,
                         hidden: set[str] = frozenset()) -> float | None:
    """Radius (AE) der „Umgebung“ eines Körpers, die beim Fokussieren ins Bild passen soll.

    - Sonne: None (ganzes Sonnensystem)
    - Körper mit Trabanten (z. B. Erde mit Mond, Raumschiff): 1,3 × Abstand des äußersten
    - Trabant eines Planeten (Mond, Raumschiff im Erdorbit): 1,5 × Abstand zum Zentralkörper
    - sonst (Planet ohne Mond, Raumschiff auf Sonnenbahn): 1/5 Hill-Radius, mindestens 0,001 AE
    """
    sun = names.index("Sun") if "Sun" in names else 0
    if index == sun:
        return None
    pos = state[:, :3]
    rh = hill_radii(state, gm)
    sats = [j for j in range(len(names))
            if j != index and names[j] not in hidden and natural_center(names, state, gm, j, rh) == index]
    if sats:
        return 1.3 * max(float(np.linalg.norm(pos[j] - pos[index])) for j in sats)
    c = natural_center(names, state, gm, index, rh)
    if c not in (-1, sun):
        return 1.5 * float(np.linalg.norm(pos[index] - pos[c]))
    d_sun = float(np.linalg.norm(pos[index] - pos[sun]))
    r_hill = d_sun * (max(gm[index], 0.0) / (3.0 * gm[sun])) ** (1.0 / 3.0)
    return max(r_hill / 5.0, 0.001)


def smoothstep(s: float) -> float:
    """Weicher Übergang 0 → 1 (Ableitung 0 an beiden Enden)."""
    s = min(max(s, 0.0), 1.0)
    return s * s * (3.0 - 2.0 * s)


def orbital_period(state: np.ndarray, gm: np.ndarray, index: int, center: int) -> float | None:
    """Umlaufzeit (Tage) des Körpers ``index`` um ``center`` aus dem momentanen Zustand
    (Zweikörper-Näherung); None bei ungebundener Bahn oder ohne Zentralkörper."""
    if center < 0:
        return None
    rel = state[index] - state[center]
    mu = gm[center] + max(gm[index], 0.0)
    r = float(np.linalg.norm(rel[:3]))
    if r <= 0 or mu <= 0:
        return None
    energy = 0.5 * float(rel[3:] @ rel[3:]) - mu / r
    if energy >= 0:
        return None
    a = -mu / (2.0 * energy)
    return 2.0 * np.pi * np.sqrt(a ** 3 / mu)


class TrailHistory:
    """Verlauf der absoluten Orte aller Körper für die Spuren.

    Neue Punkte werden dicht gespeichert, ältere ausgedünnt: Ein Punkt des Alters A bleibt
    nur, wenn er mindestens A/``density`` vom nächstjüngeren behaltenen Punkt entfernt ist.
    So reichen wenige tausend Punkte vom letzten Bildtakt bis zu Neptuns 165 Jahren, und
    jede Spur kann genau eine Umlaufzeit lang sein (``window``) – sie schließt sich dann,
    statt wie bei einem Ringpuffer fester Länge am Ende abzureißen."""

    def __init__(self, n_bodies: int, density: int = 200, capacity: int = 8000, thin_every: int = 32):
        self.density = density
        self.thin_every = thin_every
        self.t = np.empty(capacity)
        self.pos = np.empty((capacity, n_bodies, 3))
        self.count = 0
        self._since_thin = 0

    def __len__(self) -> int:
        return self.count

    def append(self, t: float, pos: np.ndarray) -> None:
        if self.count and t == self.t[self.count - 1]:
            return
        if self.count == len(self.t):
            self.thin()
            if self.count == len(self.t):             # sehr dicht (Zeit fast angehalten): ältesten verwerfen
                self.t[:-1], self.pos[:-1] = self.t[1:], self.pos[1:]
                self.count -= 1
        self.t[self.count] = t
        self.pos[self.count] = pos
        self.count += 1
        self._since_thin += 1
        if self._since_thin >= self.thin_every:
            self.thin()

    def thin(self) -> None:
        self._since_thin = 0
        k = self.count
        if k < 3:
            return
        t = self.t[:k]
        now = t[-1]
        keep = np.zeros(k, bool)
        keep[-1] = keep[0] = True                 # jüngster und ältester Punkt bleiben immer
        last = now
        for j in range(k - 2, -1, -1):            # vom jüngsten zum ältesten
            if abs(last - t[j]) >= abs(now - t[j]) / self.density:
                keep[j] = True
                last = t[j]
        n = int(keep.sum())
        self.t[:n] = t[keep]
        self.pos[:n] = self.pos[:k][keep]
        self.count = n

    def window(self, span: float | None) -> int:
        """Index des ältesten Punkts, der für eine Spur der Länge ``span`` (Tage) nötig ist –
        einschließlich eines Punkts knapp jenseits davon, damit sich die Bahn schließt."""
        if span is None or self.count == 0:
            return 0
        age = np.abs(self.t[self.count - 1] - self.t[:self.count])     # fällt zum Ende hin ab
        inside = int(np.searchsorted(-age, -span, side="left"))       # erster Index mit age <= span
        return max(inside - 1, 0)


def smooth_polyline(pts: np.ndarray, min_points: int = 240) -> np.ndarray:
    """Catmull-Rom-Unterteilung einer Spur mit wenigen Punkten (bei hohem Zeitraffer liegen
    für Merkur nur ~30 Punkte auf einem Umlauf). Die Kurve läuft durch alle Originalpunkte."""
    n = len(pts)
    if n < 3 or n >= min_points:
        return pts
    f = int(np.ceil(min_points / (n - 1)))
    p = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])      # Randpunkte gespiegelt
    s = np.arange(f) / f
    s2, s3 = s * s, s * s * s
    w0 = -0.5 * s3 + s2 - 0.5 * s
    w1 = 1.5 * s3 - 2.5 * s2 + 1.0
    w2 = -1.5 * s3 + 2.0 * s2 + 0.5 * s
    w3 = 0.5 * s3 - 0.5 * s2
    seg = (w0[None, :, None] * p[:-3, None] + w1[None, :, None] * p[1:-2, None]
           + w2[None, :, None] * p[2:-1, None] + w3[None, :, None] * p[3:, None])
    return np.vstack([seg.reshape(-1, pts.shape[1]), pts[-1:]])


def dash_polyline(pts: np.ndarray, period: float, max_dashes: int = 20_000) -> tuple[np.ndarray, np.ndarray]:
    """Gestrichelte Linie mit gleich langen Strichen und Lücken (je ``period / 2``, gemessen
    entlang der Linie in Bildkoordinaten).

    Die Linie wird an jeder Strichgrenze exakt unterteilt (lineare Interpolation), damit die
    Striche unabhängig vom Abstand der Stützpunkte gleich lang sind. Rückgabe: (Punkte (m, 3),
    VTK-Linienzellen [2, i, j, 2, …]) – jedes Segment liegt vollständig in einem Strich.
    Bei sehr langen Linien wird die Periode vergrößert (höchstens ``max_dashes`` Striche)."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) < 2 or period <= 0:
        return pts, np.empty(0, dtype=int)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    length = s[-1]
    if length <= 0:
        return pts, np.empty(0, dtype=int)
    half = max(period / 2.0, length / (2.0 * max_dashes))
    bounds = np.arange(half, length, half)
    s_all = np.union1d(s, bounds)                      # sortiert, Grenzen exakt enthalten
    out = np.column_stack([np.interp(s_all, s, pts[:, k]) for k in range(pts.shape[1])])
    mid = (s_all[:-1] + s_all[1:]) / 2.0
    on = np.nonzero((np.floor(mid / half) % 2 == 0) & (np.diff(s_all) > 0))[0]
    lines = np.column_stack([np.full(len(on), 2), on, on + 1]).ravel()
    return out, lines
