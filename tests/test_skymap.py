"""Umrechnung der Sternkarte (RA/Dec) in die vtkSkybox-Abbildung im Ekliptiksystem."""
import math

import numpy as np

from sonnensystem_app.orientation import _EQ_TO_ECL
from sonnensystem_app.skymap import enhance_colors, radec_to_map, skybox_direction, skybox_uv, to_skybox


def test_uv_roundtrip():
    rng = np.random.default_rng(1)
    d = rng.normal(size=(500, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    u, r = skybox_uv(d)
    assert np.allclose(skybox_direction(u, r), d, atol=1e-12)


def test_star_lands_in_its_true_direction():
    """Ein „Stern“ bei Sirius (RA 101,29°, Dec −16,72°) liegt nach der Umrechnung dort,
    wo vtkSkybox die Ekliptikrichtung von Sirius abbildet."""
    w_in, h_in = 720, 360
    img = np.zeros((h_in, w_in, 1), np.uint8)
    u, r = radec_to_map(101.29, -16.72)
    img[int(r * h_in) - 2:int(r * h_in) + 3, int(u * w_in) - 2:int(u * w_in) + 3] = 255
    sky = to_skybox(img)
    a, dd = math.radians(101.29), math.radians(-16.72)
    w = _EQ_TO_ECL @ np.array([math.cos(dd) * math.cos(a), math.cos(dd) * math.sin(a), math.sin(dd)])
    su, sr = skybox_uv(w)
    y, x = np.unravel_index(np.argmax(sky[..., 0]), sky.shape[:2])
    assert abs((x + 0.5) / w_in - su) < 4 / w_in and abs((y + 0.5) / h_in - sr) < 4 / h_in


def test_ecliptic_pole_and_equinox():
    """Ekliptiknordpol = RA 18h, Dec +66,56°; Frühlingspunkt = RA 0, Dec 0."""
    pole = _EQ_TO_ECL.T @ np.array([0.0, 0.0, 1.0])
    assert math.degrees(math.atan2(pole[1], pole[0])) % 360 == pytest_approx(270.0)
    assert math.degrees(math.asin(pole[2])) == pytest_approx(66.5607, 1e-3)


def pytest_approx(x, abs_=1e-6):
    import pytest
    return pytest.approx(x, abs=abs_)


def test_saturated_star_core_takes_the_colour_of_its_halo():
    """Übersteuerter weißer Kern mit orangem Lichthof (wie Beteigeuze) wird orange, Hintergrund bleibt."""
    img = np.full((41, 41, 3), 4, dtype=np.uint8)
    yy, xx = np.mgrid[:41, :41]
    r = np.hypot(yy - 20, xx - 20)
    halo = (r < 6) & (r >= 2)
    img[halo] = (220, 150, 90)
    img[r < 2] = 255
    out = enhance_colors(img, saturation=3.0)
    core = out[20, 20].astype(int)
    assert core[0] == 255 and core[0] - core[2] > 80          # rot deutlich über blau
    assert np.array_equal(out[0, 0], img[0, 0])               # dunkler Hintergrund unverändert
