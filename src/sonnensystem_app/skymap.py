"""Sternkarte für den Himmelshintergrund (vtkSkybox, Kugelprojektion).

vtkSkybox bildet eine Weltrichtung d (normiert) so auf die Textur ab (gemessen mit einer
UV-kodierten Testtextur, VTK 9.7; die Floor-Parameter wirken bei dieser Projektion nicht):

    u   = 0.5 + atan2(d_z, d_x) / 2π          (Spalte, 0 … 1 von links)
    row = 0.5 − asin(d_y) / π                 (Zeile des NumPy-Bildes, 0 = oben)

Die Szene benutzt Ekliptikkoordinaten J2000. Die NASA-Sternkarte ist eine Plattkarte in
ICRF/J2000 mit 0h Rektaszension in der Mitte und nach links wachsender Rektaszension.
``to_skybox`` rechnet sie einmalig in die VTK-Abbildung um, sodass jeder Stern in seiner
wahren Richtung am Himmel der Simulation steht.
"""
from __future__ import annotations

import math

import numpy as np

from .orientation import _EQ_TO_ECL

_ECL_TO_EQ = _EQ_TO_ECL.T


def skybox_direction(u: np.ndarray, row: np.ndarray) -> np.ndarray:
    """Weltrichtung (Ekliptik) zu VTK-Texturkoordinaten (u, row ∈ [0, 1])."""
    lon = (u - 0.5) * 2.0 * np.pi
    el = (0.5 - row) * np.pi
    return np.stack([np.cos(el) * np.cos(lon), np.sin(el), np.cos(el) * np.sin(lon)], axis=-1)


def skybox_uv(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Umkehrung: Weltrichtung → (u, row) der vtkSkybox-Textur."""
    d = np.asarray(d, dtype=float)
    d = d / np.linalg.norm(d, axis=-1, keepdims=True)
    u = (0.5 + np.arctan2(d[..., 2], d[..., 0]) / (2 * np.pi)) % 1.0
    row = 0.5 - np.arcsin(np.clip(d[..., 1], -1, 1)) / np.pi
    return u, row


def radec_to_map(ra_deg, dec_deg) -> tuple[np.ndarray, np.ndarray]:
    """RA/Dec → (u, row) in der NASA-Karte (Mitte 0h, RA nach links, oben +90°)."""
    return (0.5 - np.asarray(ra_deg) / 360.0) % 1.0, (90.0 - np.asarray(dec_deg)) / 180.0


def to_skybox(img: np.ndarray, out_shape: tuple[int, int] | None = None, chunk: int = 256) -> np.ndarray:
    """Plattkarte in RA/Dec (NumPy-Bild, Zeile 0 oben) → Textur für vtkSkybox in Ekliptik.

    Bilineare Interpolation, zeilenblockweise (wenig Speicher)."""
    from scipy.ndimage import map_coordinates

    h_in, w_in = img.shape[:2]
    h, w = out_shape or (h_in, w_in)
    out = np.empty((h, w, img.shape[2]), dtype=img.dtype)
    u = (np.arange(w) + 0.5) / w
    for r0 in range(0, h, chunk):
        rows = (np.arange(r0, min(r0 + chunk, h)) + 0.5) / h
        uu, rr = np.meshgrid(u, rows)
        d = skybox_direction(uu, rr) @ _ECL_TO_EQ.T            # Ekliptik → Äquator
        ra = np.degrees(np.arctan2(d[..., 1], d[..., 0]))
        dec = np.degrees(np.arcsin(np.clip(d[..., 2], -1, 1)))
        mu, mr = radec_to_map(ra, dec)
        x = mu * w_in - 0.5
        y = mr * h_in - 0.5
        for c in range(img.shape[2]):
            out[r0:r0 + len(rows), :, c] = map_coordinates(img[..., c], [y, x], order=1, mode="grid-wrap")
    return out


def enhance_colors(img: np.ndarray, saturation: float = 2.5, core_sigma: float = 2.5,
                   core_level: float = 0.75) -> np.ndarray:
    """Sternfarben deutlicher machen (sRGB-Bild 0 … 255 oder 0 … 1, Zeile 0 oben).

    In der Sternkarte sind helle Sterne im Kern übersteuert, also weiß; ihre Farbe steckt nur im
    Lichthof. Daher: Farbanteil (Bild − Helligkeit) helligkeitsgewichtet weichzeichnen und in den
    übersteuerten Kernen einsetzen, dann den Farbanteil um ``saturation`` verstärken. Wo ein Kanal
    über 1 hinausginge, wird der Bildpunkt als Ganzes skaliert, sodass der Farbton erhalten bleibt
    (Beteigeuze rot-orange, Rigel blau-weiß)."""
    from scipy.ndimage import gaussian_filter

    scale = 255.0 if img.dtype == np.uint8 or img.max() > 1.0 else 1.0
    rgb = img.astype(np.float32) / scale
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    chroma = rgb - lum[..., None]
    w = np.where(rgb.max(axis=-1) < 0.98, lum, 0.0).astype(np.float32)     # nur ungesättigte Punkte zählen
    den = gaussian_filter(w, core_sigma) + 1e-6
    halo = np.stack([gaussian_filter(chroma[..., c] * w, core_sigma) for c in range(3)], axis=-1) / den[..., None]
    core = np.clip((lum - core_level) / (1.0 - core_level), 0.0, 1.0)[..., None]
    chroma = (1.0 - core) * chroma + core * halo
    gain = 1.0 + (saturation - 1.0) * np.clip((lum - 0.06) / 0.2, 0.0, 1.0)   # Hintergrund: kein JPEG-Farbrauschen
    out = lum[..., None] + gain[..., None] * chroma
    out = np.clip(out, 0.0, None)
    peak = out.max(axis=-1, keepdims=True)
    out = np.where(peak > 1.0, out / np.maximum(peak, 1e-6), out)
    if scale == 255.0:
        return (out * 255.0 + 0.5).astype(np.uint8)
    return out


def retouch_stars(img: np.ndarray, dirs: np.ndarray, radius_px: np.ndarray) -> int:
    """Sterne in der Skybox-Textur ``img`` (uint8, Zeile 0 oben) abdecken – an Ort und Stelle.

    ``dirs``: Richtungen der Sterne (Ekliptik, wie ``skybox_uv``), ``radius_px``: Radius des Lichthofs in
    Bildpunkten der Karte. Zur Abdeckung dient ein Stück Himmel aus der Nachbarschaft (von acht
    Kandidaten das mit der Helligkeit der Umgebung und ohne hellen Stern), weich eingeblendet – so
    bleibt das Rauschen der Karte erhalten und es entsteht kein glatter Fleck. In Polnähe ist die Karte waagrecht gedehnt, der Fleck dort entsprechend breiter.
    Gibt die Zahl der abgedeckten Sterne zurück."""
    h, w = img.shape[:2]
    u, row = skybox_uv(dirs)
    el = np.arcsin(np.clip(np.asarray(dirs, dtype=float)[:, 1] / np.linalg.norm(dirs, axis=1), -1, 1))
    lum = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    count = 0
    for x0, y0, r, e in zip(u * w, row * h, np.asarray(radius_px, dtype=float), el):
        ry = r
        rx = min(r / max(math.cos(e), 1e-3), 8.0 * r, w / 8.0)
        ny, nx = int(math.ceil(ry)) + 1, int(math.ceil(rx)) + 1
        ys = np.arange(int(y0) - ny, int(y0) + ny + 1)
        xs = np.arange(int(x0) - nx, int(x0) + nx + 1)
        ys = ys[(ys >= 0) & (ys < h)]
        if len(ys) == 0:
            continue
        yy, xx = np.meshgrid(ys, xs, indexing="ij")
        q = np.hypot((xx + 0.5 - x0) / rx, (yy + 0.5 - y0) / ry)
        weight = np.clip((1.0 - q) / 0.3, 0.0, 1.0)[..., None]          # innen ganz, am Rand weich
        if not weight.any():
            continue
        target = img[ys[:, None], xs[None, :] % w].astype(np.float32)
        inner, ring = weight[..., 0] > 0, (q > 1.15) & (q < 1.6)
        ring_lum = target[ring] @ lum if ring.any() else target[~inner] @ lum
        level = float(np.median(ring_lum)) if ring_lum.size else 0.0
        top = float(np.percentile(ring_lum, 95)) if ring_lum.size else 255.0
        best, best_score = None, np.inf
        for k in range(8):                              # Ersatzstück aus acht Richtungen
            ang = k * math.pi / 4.0
            dx, dy = math.cos(ang) * (2.2 * rx + 3), math.sin(ang) * (2.2 * ry + 3)
            dys = ys + int(round(dy))
            if dys.min() < 0 or dys.max() >= h:
                continue
            donor = img[dys[:, None], (xs[None, :] + int(round(dx))) % w].astype(np.float32)
            dl = donor[inner] @ lum
            # passend zur Umgebung: gleiche mittlere Helligkeit, kein heller Stern darin
            score = abs(float(np.median(dl)) - level) + 0.5 * max(0.0, float(dl.max()) - top)
            if score < best_score:
                best, best_score = donor, score
        if best is None:
            continue
        out = target * (1.0 - weight) + best * weight
        img[ys[:, None], xs[None, :] % w] = np.clip(out + 0.5, 0, 255).astype(np.uint8)
        count += 1
    return count
