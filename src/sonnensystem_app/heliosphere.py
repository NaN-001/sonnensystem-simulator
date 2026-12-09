"""Heliosphäre: schematische Form der Blase, die der Sonnenwind in das interstellare Medium bläst.

Zwei Flächen, heliozentrisch in Ekliptik J2000 (AE), die Nase zeigt gegen den interstellaren Wind:

* **Termination Shock** – hier bremst der Sonnenwind abrupt von Überschall auf Unterschall ab
  (Voyager 1: 94 AE im Jahr 2004, Voyager 2: 84 AE im Jahr 2007). Eine leicht gestreckte, geschlossene Blase.
* **Heliopause** – Grenze zwischen Sonnenwind und interstellarem Gas (Voyager 1: 121,6 AE im Jahr 2012,
  Voyager 2: 119,0 AE im Jahr 2018). Form einer Rankine-Halbkörper-Umströmung (Quelle in gleichförmiger
  Strömung): r(ψ) = R · ψ / sin ψ, ψ = Winkel zur Nase. Seitlich ≈ π/2 · R, nach hinten offen (Schweif);
  die Darstellung blendet den Schweif nach TAIL_AU aus. Wie lang der Schweif wirklich ist (oder ob die
  Heliosphäre eher rundlich ist), ist offen – deshalb „schematisch“.

Die Deckkraft hängt vom Blickwinkel ab (``veil_alpha``): Am Rand, wo der Blick die Fläche streift, ist der
Schleier dichter – wie bei einer Seifenblase.
"""
from __future__ import annotations

import numpy as np

# Herkunft des interstellaren Winds (neutrales Helium, IBEX/Ulysses; McComas et al. 2015), Ekliptik J2000
NOSE_LON_DEG, NOSE_LAT_DEG = 255.7, 5.1
HELIOPAUSE_NOSE_AU = 120.0
TERMINATION_SHOCK_NOSE_AU = 90.0
TERMINATION_SHOCK_STRETCH = 0.45        # Abstand nach hinten = Nase · (1 + 2 · STRETCH) ≈ 170 AE
TAIL_AU = 650.0                         # Heliopause bis zu diesem Abstand hinter der Sonne zeichnen …
TAIL_FADE_FROM_AU = 250.0               # … und ab hier zum Ende hin ausblenden
PROFILE_POINTS = 90
AZIMUTH_POINTS = 96

SURFACES = {                            # Farbe, größte Deckkraft (am Rand), Deckkraft frontal
    "heliopause": ((0.55, 0.72, 1.0), 0.45, 0.03),
    "termination_shock": ((1.0, 0.72, 0.45), 0.24, 0.012),
}
RIM_EXPONENT = 3.0


def nose_direction() -> np.ndarray:
    lon, lat = np.radians(NOSE_LON_DEG), np.radians(NOSE_LAT_DEG)
    return np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def _resample(x: np.ndarray, rho: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Profilkurve (x entlang der Achse, rho Abstand von ihr) gleichmäßig nach Bogenlänge abtasten."""
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(rho)))])
    t = np.linspace(0.0, s[-1], n)
    return np.interp(t, s, x), np.interp(t, s, rho)


def heliopause_profile(n: int = PROFILE_POINTS) -> tuple[np.ndarray, np.ndarray]:
    """Rankine-Halbkörper: rho = R·ψ, x = R·ψ·cot ψ (ψ von der Nase aus), bis x = −TAIL_AU."""
    r0 = HELIOPAUSE_NOSE_AU
    psi = np.linspace(1e-6, np.pi - 1e-3, 20000)
    x, rho = r0 * psi / np.tan(psi), r0 * psi
    keep = x >= -TAIL_AU
    return _resample(np.concatenate([[r0], x[keep]]), np.concatenate([[0.0], rho[keep]]), n)


def termination_shock_profile(n: int = PROFILE_POINTS) -> tuple[np.ndarray, np.ndarray]:
    """Geschlossene, nach hinten gestreckte Blase: r(ψ) = R · (1 + STRETCH · (1 − cos ψ))."""
    psi = np.linspace(0.0, np.pi, 4000)
    r = TERMINATION_SHOCK_NOSE_AU * (1.0 + TERMINATION_SHOCK_STRETCH * (1.0 - np.cos(psi)))
    return _resample(r * np.cos(psi), r * np.sin(psi), n)


def surface(key: str, m: int = AZIMUTH_POINTS) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fläche als Gitter: Punkte (n·m, 3) heliozentrisch in AE, Vierecke im VTK-Format, Abstand hinter der
    Sonne entlang der Achse (n·m) für das Ausblenden des Schweifs."""
    x, rho = heliopause_profile() if key == "heliopause" else termination_shock_profile()
    axis = nose_direction()
    e1 = np.cross(axis, [0.0, 0.0, 1.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    phi = np.linspace(0.0, 2 * np.pi, m, endpoint=False)
    ring = np.cos(phi)[:, None] * e1 + np.sin(phi)[:, None] * e2               # (m, 3)
    pts = x[:, None, None] * axis + rho[:, None, None] * ring[None, :, :]       # (n, m, 3)
    n = len(x)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
    a = i * m + j
    b = i * m + (j + 1) % m
    quads = np.stack([np.full(a.shape, 4), a, b, b + m, a + m], axis=-1).reshape(-1)
    behind = np.repeat(-x, m)
    return pts.reshape(-1, 3), quads, behind


def grid_normals(pts: np.ndarray, m: int = AZIMUTH_POINTS) -> np.ndarray:
    """Einheitsnormalen eines (n·m)-Gitters aus ``surface`` – auch nach der Abstandsverzerrung der Anzeige.
    Richtung egal: ``veil_alpha`` nutzt nur den Betrag des Skalarprodukts."""
    g = pts.reshape(-1, m, 3)
    du = np.gradient(g, axis=0)
    dv = np.roll(g, -1, axis=1) - np.roll(g, 1, axis=1)
    nrm = np.cross(du, dv)
    length = np.linalg.norm(nrm, axis=-1, keepdims=True)
    bad = length[..., 0] < 1e-12 * max(float(np.abs(g).max()), 1.0)
    nrm = np.where(length > 0, nrm / np.where(length > 0, length, 1.0), 0.0)
    if bad.any():                               # Spitze (alle Punkte gleich): Achsrichtung aus der Nachbarreihe
        nrm[bad] = (g[1].mean(axis=0) - g[0].mean(axis=0)) if g.shape[0] > 1 else np.array([0.0, 0.0, 1.0])
        nrm[bad] /= np.linalg.norm(nrm[bad], axis=-1, keepdims=True) + 1e-30
    return nrm.reshape(-1, 3)


def veil_alpha(pts: np.ndarray, normals: np.ndarray, eye: np.ndarray, peak: float, face: float,
               fade: np.ndarray | None = None) -> np.ndarray:
    """Deckkraft je Punkt: ``face`` beim Blick senkrecht auf die Fläche, ``peak`` am Rand (streifend)."""
    view = pts - eye
    view /= np.linalg.norm(view, axis=-1, keepdims=True) + 1e-30
    rim = (1.0 - np.abs(np.einsum("ij,ij->i", view, normals))) ** RIM_EXPONENT
    alpha = face + (peak - face) * rim
    return alpha if fade is None else alpha * fade


def tail_fade(behind: np.ndarray) -> np.ndarray:
    """1 bis TAIL_FADE_FROM_AU hinter der Sonne, dann weich auf 0 am Ende des Schweifs."""
    t = np.clip((behind - TAIL_FADE_FROM_AU) / (TAIL_AU - TAIL_FADE_FROM_AU), 0.0, 1.0)
    return 1.0 - t * t * (3.0 - 2.0 * t)


__all__ = ["SURFACES", "nose_direction", "surface", "grid_normals", "veil_alpha", "tail_fade",
           "HELIOPAUSE_NOSE_AU", "TERMINATION_SHOCK_NOSE_AU"]
