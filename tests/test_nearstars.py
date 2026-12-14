"""Nahe Sterne vor der Sternkarte: Katalog, Eigenbewegung, Parallaxe, Helligkeit, Abdecken (P6.23)."""
import math

import numpy as np
import pytest

from sonnensystem_app import nearstars as ns
from sonnensystem_app.skymap import retouch_stars, skybox_uv

AU_PER_LY = 63241.077
ARCSEC = math.pi / 180 / 3600


@pytest.fixture(scope="module")
def stars():
    s = ns.load()
    assert s is not None, "data/nearby_stars.json fehlt (tools/fetch_assets.py --only nearstars)"
    return s


def _angle(a, b):
    return math.acos(float(np.clip(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))


def test_catalog_contents(stars):
    assert len(stars) > 600
    assert (stars.ly <= 20).sum() >= 100
    i = stars.names.index("Proxima Centauri")
    assert int(np.argmin(stars.ly)) == i
    assert np.linalg.norm(stars.pos[i]) / AU_PER_LY == pytest.approx(4.24, abs=0.03)
    assert stars.vmag[stars.names.index("Sirius")] == pytest.approx(-1.44, abs=0.05)
    assert "Sirius B" in stars.names and "Alpha Centauri B" in stars.names
    labelled = {stars.names[k] for k in np.flatnonzero(stars.label)}
    assert {"Sirius", "Proxima Centauri", "Barnard's Star", "Vega", "τ Cet"} <= labelled
    assert "Alpha Centauri B" not in labelled                 # Begleiter: Name des Hauptsterns genügt
    # keine Sterne mit offensichtlich falscher Parallaxe (Überriese „in 18 Lj“)
    absmag = stars.vmag - 5 * np.log10(stars.ly / 3.2616 / 10)
    assert absmag.min() > -6


def test_barnards_star_moves_10_arcsec_per_year(stars):
    i = stars.names.index("Barnard's Star")
    p0, p1 = stars.positions(stars.epoch_jd)[i], stars.positions(stars.epoch_jd + 100 * 365.25)[i]
    assert _angle(p0, p1) / ARCSEC / 100 == pytest.approx(10.36, rel=0.03)
    speed_kms = np.linalg.norm(stars.vel[i]) * 1.495978707e8 / (365.25 * 86400)
    assert speed_kms == pytest.approx(141, rel=0.03)            # mit Radialgeschwindigkeit −111 km/s


def test_parallax_and_brightness(stars):
    i = stars.names.index("Proxima Centauri")
    d = stars.pos[i] / np.linalg.norm(stars.pos[i])
    side = np.cross(d, [0.0, 0.0, 1.0])
    side /= np.linalg.norm(side)
    dirs0, mag0 = stars.view(np.zeros(3), None)
    assert np.allclose(np.linalg.norm(dirs0, axis=1), 1.0)
    assert np.allclose(mag0, stars.vmag)
    # 30 AE quer zur Sichtlinie (Neptun): 23″ – weniger als ein Bildpunkt der 16k-Karte (79″)
    dirs, _ = stars.view(30.0 * side, None)
    shift = _angle(dirs0[i], dirs[i])
    assert shift / ARCSEC == pytest.approx(30.0 / np.linalg.norm(stars.pos[i]) / ARCSEC, rel=0.01)
    assert shift < ns.MAP_PX_RAD
    assert ns.angular_shift_rad(np.linalg.norm(stars.pos[i]), 30.0) == pytest.approx(shift, rel=0.01)
    # halber Weg zu Proxima: doppelt so nah → 1,5 Größenklassen heller; ferne Sterne bleiben stehen
    _, mag = stars.view(0.5 * stars.pos[i], None)
    assert mag0[i] - mag[i] == pytest.approx(5 * math.log10(2), abs=0.01)
    far = int(np.argmax(stars.ly))
    dirs_far, _ = stars.view(1e5 * side, None)
    assert _angle(dirs0[far], dirs_far[far]) < math.radians(2)


def test_splat_matches_the_star_map():
    sigma, peak = ns.splat(np.array([-1.0, 0.0, 3.0, 5.0, 6.0]))
    assert np.all(np.diff(sigma) < 0) and np.allclose(peak, ns.PEAK)
    assert sigma[3] == pytest.approx(ns.SIGMA_MAP_PX * ns.MAP_PX_RAD)
    flux = sigma ** 2 * peak                                    # Lichtmenge wie in der Karte ∝ 10^(−0,24·m)
    assert math.log10(flux[0] / flux[4]) / 7.0 == pytest.approx(0.24, abs=0.01)
    # nicht schmaler als ein Bildpunkt: Lichtmenge bleibt, die Spitze wird dunkler
    s, p = ns.splat(np.array([11.0]), min_sigma_rad=3 * ns.MAP_PX_RAD)
    s0, p0 = ns.splat(np.array([11.0]))
    assert s[0] == pytest.approx(3 * ns.MAP_PX_RAD) and p[0] < p0[0]
    assert s[0] ** 2 * p[0] == pytest.approx(s0[0] ** 2 * p0[0])
    assert ns.splat(np.array([-20.0]))[0][0] == pytest.approx(ns.SIGMA_MAX_MAP_PX * ns.MAP_PX_RAD)


def test_star_colours():
    blue, sun, red = ns.star_rgb(np.array([-0.3, 0.65, 1.8]))
    assert blue[2] == 1.0 and blue[0] < blue[2]
    assert red[0] == 1.0 and red[2] < 0.5 * red[0]
    assert sun[0] >= sun[2]


def test_retouch_removes_star_and_keeps_the_rest():
    rng = np.random.default_rng(1)
    img = rng.integers(10, 40, size=(512, 1024, 3)).astype(np.uint8)
    d = np.array([[0.6, 0.2, 0.7]])
    u, row = skybox_uv(d)
    x0, y0 = u[0] * 1024, row[0] * 512
    yy, xx = np.mgrid[:512, :1024]
    star = 220 * np.exp(-((xx + 0.5 - x0) ** 2 + (yy + 0.5 - y0) ** 2) / (2 * 2.0 ** 2))
    img = np.clip(img + star[..., None], 0, 255).astype(np.uint8)
    before = img.copy()
    assert retouch_stars(img, d, np.array([8.0])) == 1
    near = (np.hypot(xx + 0.5 - x0, yy + 0.5 - y0) < 4)
    assert img[near].max() < 60                               # Stern weg, nur Hintergrundrauschen
    far = np.hypot(xx + 0.5 - x0, yy + 0.5 - y0) > 40
    assert np.array_equal(img[far], before[far])
    assert ns.retouch_radius_px(-1.4, 16384) > ns.retouch_radius_px(5.0, 16384) > ns.retouch_radius_px(5.0, 4096)
