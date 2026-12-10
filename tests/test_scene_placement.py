"""Platzierung gedrehter Körper: Die Eigendrehung darf die Position nicht verändern.

Regressionstest: VTK wendet die UserMatrix nach Position/Skalierung an; eine reine
Drehmatrix ließ die Planeten im Takt ihrer Eigendrehung um den Ursprung kreisen."""
import numpy as np
import pytest

pytest.importorskip("vtk")
import vtk  # noqa: E402

from sonnensystem_app.orientation import body_rotation  # noqa: E402
from sonnensystem_app.scene import _place  # noqa: E402


def _world(actor, x_body):
    m = actor.GetMatrix()
    return np.array(m.MultiplyPoint((*x_body, 1.0))[:3])


@pytest.mark.parametrize("jd", [2461378.0, 2461378.2, 2461378.4])     # Jupiter dreht in 0,41 Tagen einmal
def test_center_stays_at_position_while_rotating(jd):
    actor = vtk.vtkActor()
    pos, scale = np.array([-1.409, 1.352, 0.026]), 0.05
    rot = body_rotation("Jupiter", jd)
    _place(actor, pos, scale, rot)
    assert np.allclose(_world(actor, (0, 0, 0)), pos, atol=1e-12)          # Mittelpunkt
    north = _world(actor, (0, 0, 1)) - pos                                  # Nordpol des Körpers
    assert np.allclose(north, scale * rot[:, 2], atol=1e-12)
    assert np.linalg.norm(_world(actor, (1, 0, 0)) - pos) == pytest.approx(scale)


def test_labels_hide_behind_and_avoid_nearer_spheres():
    """Namen verdeckter Körper erscheinen nicht über der Kugel davor (z. B. Kallisto hinter Europa)."""
    from sonnensystem_app.scene import _box_hits_disc, _ray_hits_sphere

    eye = np.zeros(3)
    assert _ray_hits_sphere(eye, np.array([10.0, 0, 0]), np.array([5.0, 0.5, 0]), 1.0)    # dahinter
    assert not _ray_hits_sphere(eye, np.array([4.0, 0, 0]), np.array([5.0, 0.5, 0]), 1.0)  # davor
    assert not _ray_hits_sphere(eye, np.array([10.0, 3, 0]), np.array([5.0, 0, 0]), 1.0)   # daneben
    assert _box_hits_disc((0, 0, 10, 4), (12, 2, 3)) and not _box_hits_disc((0, 0, 10, 4), (16, 2, 3))


def test_semi_major_axis_keeps_moon_fit_steady():
    """Mond-Einpassung nach der großen Halbachse: über einen exzentrischen Umlauf konstant (Saturn „atmete“)."""
    from nbody_core.kepler import propagate
    from sonnensystem_app.scene import _semi_major
    mu, a, e = 2.0e-4, 1.2e-3, 0.06
    rp = a * (1 - e)
    start = np.array([rp, 0.0, 0.0, 0.0, np.sqrt(mu * (1 + e) / rp), 0.0])     # Perizentrum
    period = 2 * np.pi * np.sqrt(a ** 3 / mu)
    axes, dists = [], []
    for t in np.linspace(0.0, period, 9):
        st = np.asarray(propagate(start, mu, t))
        r = np.linalg.norm(st[:3])
        dists.append(r)
        axes.append(_semi_major(st[None, :3], st[None, 3:], np.array([mu]), np.array([r]))[0])
    assert max(dists) / min(dists) > 1.1                       # der Abstand schwankt …
    assert np.allclose(axes, a, rtol=1e-9)                     # … die Halbachse nicht
    r = np.array([1.0, 2.0])
    assert np.array_equal(_semi_major(np.zeros((2, 3)), None, None, r), r)          # ohne Geschwindigkeit
