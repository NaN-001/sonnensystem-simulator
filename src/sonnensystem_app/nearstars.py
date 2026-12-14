"""Nahe Sterne vor der Sternkarte: Parallaxe und Eigenbewegung (P6.23).

Die Sternkarte (vtkSkybox) liegt unendlich weit weg: sie dreht sich mit der Blickrichtung, verschiebt
sich aber nie. Für alles im Planetensystem ist das richtig – selbst der nächste Stern, Proxima Centauri
(268 000 AE), verschiebt sich zwischen Sonne und Neptun (30 AE) nur um 23″, ein Drittel eines Bildpunkts.
Weit draußen, etwa beim Blick auf die ganze Oortsche Wolke (bis 100 000 AE), stimmt das nicht mehr:
die nahen Sterne wandern dann deutlich gegen den Hintergrund.

Dieses Modul rechnet für die nahen Sterne aus ``data/nearby_stars.json`` (HYG 4.1: alle Sterne bis
20 Lj und die mit bloßem Auge sichtbaren bis 100 Lj) die Richtung und die scheinbare Helligkeit vom
Kameraort aus. Die Szene zeichnet sie als Lichtpunkte vor die Karte und deckt sie dort ab
(``skymap.retouch_stars``). Orte: heliozentrisch, Ekliptik J2000, AE; mit Eigenbewegung und
Radialgeschwindigkeit linear vom Katalogdatum (Epoche 2000.0) zum Datum der Simulation versetzt.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from nbody_core.resources import DATA_DIR

STARS_FILE = DATA_DIR / "nearby_stars.json"
DAYS_PER_YEAR = 365.25
RETOUCH_V = 7.0                 # hellere Sterne sind in der Sternkarte zu sehen und werden dort abgedeckt
EYE_MAX_AU = 1.0e5         # Blickpunkt höchstens am Außenrand der Oortschen Wolke (weiter hinaus: Sterne durcheinander)

# Eigennamen mit deutscher Form (Anzeige mit tr(); tools/i18n_update.py sammelt sie)
GERMAN = {"Barnard's Star": "Barnards Pfeilstern", "Luyten's Star": "Luytens Stern",
          "Kapteyn's Star": "Kapteyns Stern", "Van Maanen's Star": "Van Maanens Stern"}


@dataclass(frozen=True)
class NearbyStars:
    names: tuple[str, ...]
    label: np.ndarray           # (N,) bool: Name am Himmel zeigen
    pos: np.ndarray             # (N, 3) AE zur Epoche
    vel: np.ndarray             # (N, 3) AE/Jahr
    vmag: np.ndarray            # (N,) scheinbare Helligkeit V von der Sonne aus
    bv: np.ndarray              # (N,) Farbindex B−V (fehlend: 0,65 wie die Sonne)
    ly: np.ndarray              # (N,) Entfernung in Lichtjahren
    epoch_jd: float

    def __len__(self) -> int:
        return len(self.names)

    def positions(self, jd: float | None) -> np.ndarray:
        """Heliozentrische Orte (AE) zum Datum ``jd`` (None: Katalogepoche)."""
        if jd is None:
            return self.pos
        return self.pos + self.vel * ((jd - self.epoch_jd) / DAYS_PER_YEAR)

    def view(self, eye: np.ndarray, jd: float | None) -> tuple[np.ndarray, np.ndarray]:
        """Einheitsrichtungen (N, 3) und scheinbare Helligkeiten (N,) vom Ort ``eye`` aus
        (heliozentrisch, AE). Die Helligkeit folgt dem Abstandsgesetz: m = V + 5·log10(d / d☉)."""
        pos = self.positions(jd)
        rel = pos - np.asarray(eye, dtype=float)
        d = np.linalg.norm(rel, axis=1)
        d_sun = np.linalg.norm(pos, axis=1)
        mag = self.vmag + 5.0 * np.log10(np.maximum(d, 1.0) / d_sun)
        return rel / np.maximum(d, 1e-9)[:, None], mag


@lru_cache(maxsize=1)
def load() -> NearbyStars | None:
    """Katalog laden (None, wenn ``data/nearby_stars.json`` fehlt: tools/fetch_assets.py --only nearstars)."""
    if not STARS_FILE.exists():
        return None
    data = json.loads(STARS_FILE.read_text(encoding="utf-8"))
    s = data["stars"]
    return NearbyStars(
        names=tuple(x["name"] for x in s),
        label=np.array([x["label"] for x in s], dtype=bool),
        pos=np.array([x["pos"] for x in s], dtype=float),
        vel=np.array([x["vel"] for x in s], dtype=float),
        vmag=np.array([x["v"] for x in s], dtype=float),
        bv=np.array([0.65 if x["bv"] is None else x["bv"] for x in s], dtype=float),
        ly=np.array([x["ly"] for x in s], dtype=float),
        epoch_jd=float(data["epoch_jd"]))


def display_name(name: str) -> str:
    from .i18n import tr
    return tr(GERMAN[name]) if name in GERMAN else name


# Sternfarbe aus B−V (Stützstellen nach M. Charity, „What color are the stars?“, Schwarzkörper in sRGB)
_BV = np.array([-0.40, -0.20, 0.00, 0.20, 0.40, 0.60, 0.80, 1.00, 1.20, 1.40, 1.60, 2.00])
_RGB = np.array([[155, 176, 255], [170, 191, 255], [202, 215, 255], [228, 232, 255], [248, 247, 255],
                 [255, 244, 234], [255, 232, 206], [255, 218, 181], [255, 204, 153], [255, 190, 127],
                 [255, 178, 104], [255, 160, 70]], dtype=float) / 255.0


STAR_SATURATION = 2.0           # wie die Sternkarte (fetch_assets: Sternfarben verstärkt)


def star_rgb(bv: np.ndarray, saturation: float = STAR_SATURATION) -> np.ndarray:
    """Farbe (N, 3) im Bereich 0 … 1 zum Farbindex B−V, Farbanteil um ``saturation`` verstärkt."""
    bv = np.clip(np.asarray(bv, dtype=float), _BV[0], _BV[-1])
    rgb = np.stack([np.interp(bv, _BV, _RGB[:, c]) for c in range(3)], axis=-1)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    rgb = np.clip(lum[:, None] + saturation * (rgb - lum[:, None]), 0.0, None)
    return rgb / np.maximum(rgb.max(axis=1, keepdims=True), 1e-6)


# Aussehen der Lichtpunkte, an den Sternen der 16k-Karte gemessen (Bildpunkte dort: 360°/16384 = 79″):
# alle Sterne haben dort etwa dieselbe Spitzenhelligkeit, ihre Gauß-Breite wächst je Größenklasse heller
# um 10^0,12 (Lichtmenge ∝ 10^(−0,24·V), gemessen an 500 Sternen bis V = 6,5). Die Breite ist am Bildschirm
# abgeglichen: Sirius als Lichtpunkt so breit wie Sirius in der Karte.
MAP_PX_RAD = 2.0 * math.pi / 16384
SIGMA_MAP_PX = 1.0              # Gauß-Breite bei m = 5 (am Bildschirm mit der Karte verglichen)
SIGMA_SLOPE = 0.12
SIGMA_MAX_MAP_PX = 24.0         # sehr nahe Sterne (Flug zu Alpha Centauri): höchstens ≈ ½° Lichthof
PEAK = 0.88
# Hervorhebung: die räumlichen Sterne sollen sich etwas von der Karte abheben (Wunsch des Nutzers):
# 25 % breiter, Spitze bis zur vollen Helligkeit, Farben etwas kräftiger → rund 0,8 Größenklassen heller.
HIGHLIGHT_SIZE = 1.25
HIGHLIGHT_GAIN = 1.0 / PEAK
HIGHLIGHT_SATURATION = 1.25


def splat(mag: np.ndarray, min_sigma_rad: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """Gauß-Breite (Bogenmaß) und Spitzenhelligkeit (0 … 1) eines Lichtpunkts zur Helligkeit ``mag``.

    Schmaler als ``min_sigma_rad`` (etwa ein Bildschirmpunkt) wird ein Punkt nicht; dann bleibt seine
    Lichtmenge erhalten und die Spitze wird dunkler – lichtschwache Sterne verblassen, statt zu flimmern."""
    mag = np.asarray(mag, dtype=float)
    sigma = np.minimum(SIGMA_MAP_PX * 10.0 ** (-SIGMA_SLOPE * (mag - 5.0)), SIGMA_MAX_MAP_PX) * MAP_PX_RAD
    peak = np.full_like(sigma, PEAK)
    if min_sigma_rad > 0:
        wide = np.maximum(sigma, min_sigma_rad)
        peak = peak * (sigma / wide) ** 2
        sigma = wide
    return sigma, peak


def retouch_radius_px(vmag: np.ndarray, map_width: int) -> np.ndarray:
    """Radius (Bildpunkte der Karte), in dem ein Stern samt Lichthof in der Karte abgedeckt wird."""
    r16 = np.clip(3.0 + 2.2 * (5.5 - np.asarray(vmag, dtype=float)), 2.5, 20.0)
    return np.maximum(r16 * map_width / 16384.0, 1.5)


def angular_shift_rad(dist_au: float, baseline_au: float) -> float:
    """Parallaxe: scheinbare Verschiebung eines Sterns in ``dist_au``, wenn der Blickpunkt sich um
    ``baseline_au`` quer zur Sichtlinie verschiebt."""
    return math.atan2(baseline_au, dist_au)
