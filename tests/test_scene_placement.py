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
