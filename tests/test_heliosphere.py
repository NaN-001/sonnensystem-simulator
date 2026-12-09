"""Heliosphäre: Form und Ausrichtung der schematischen Flächen, Deckkraft des Schleiers."""
import numpy as np

from sonnensystem_app import heliosphere as helio


def test_nose_points_against_the_interstellar_wind():
    nose = helio.nose_direction()
    assert np.isclose(np.linalg.norm(nose), 1.0)
    lon = np.degrees(np.arctan2(nose[1], nose[0])) % 360
    assert abs(lon - 255.7) < 0.1 and abs(np.degrees(np.arcsin(nose[2])) - 5.1) < 0.1


def test_heliopause_is_a_rankine_half_body():
    pts, quads, behind = helio.surface("heliopause")
    nose = helio.nose_direction()
    along = pts @ nose
    side = np.linalg.norm(pts - np.outer(along, nose), axis=1)
    assert np.isclose(along.max(), helio.HELIOPAUSE_NOSE_AU)               # Nase bei 120 AE
    flank = side[np.argmin(np.abs(along))]
    assert abs(flank - np.pi / 2 * helio.HELIOPAUSE_NOSE_AU) < 3.0           # seitlich π/2 · R
    assert np.isclose(behind.max(), helio.TAIL_AU, atol=1.0)                # Schweif bis TAIL_AU
    fade = helio.tail_fade(behind)
    assert fade[np.argmax(behind)] < 1e-3 and fade[np.argmin(behind)] == 1.0
    assert len(quads) == 5 * (helio.PROFILE_POINTS - 1) * helio.AZIMUTH_POINTS


def test_termination_shock_is_closed_and_inside():
    pts, _quads, _behind = helio.surface("termination_shock")
    r = np.linalg.norm(pts, axis=1)
    assert np.isclose(r.min(), helio.TERMINATION_SHOCK_NOSE_AU, atol=0.5)
    assert r.max() < helio.TAIL_AU and r.max() > 1.5 * helio.TERMINATION_SHOCK_NOSE_AU


def test_veil_is_denser_at_the_rim():
    pts, _q, _b = helio.surface("termination_shock")
    normals = helio.grid_normals(pts)
    assert np.allclose(np.linalg.norm(normals, axis=1), 1.0)
    eye = np.array([0.0, 0.0, 5000.0])
    alpha = helio.veil_alpha(pts, normals, eye, peak=0.5, face=0.02)
    facing = np.abs(np.einsum("ij,ij->i", normals, (pts - eye) / np.linalg.norm(pts - eye, axis=1)[:, None]))
    assert alpha[np.argmin(facing)] > 0.45 and alpha[np.argmax(facing)] < 0.03
