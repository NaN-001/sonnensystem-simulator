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
