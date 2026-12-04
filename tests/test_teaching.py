"""Lehr-Integratoren: Konvergenzordnung und Energieverhalten."""
import math

import numpy as np
import pytest

from nbody_core.teaching import energy, integrate_dop853, integrate_fixed


def circular_two_body():
    """Sonne (GM = 1) und leichter Planet auf Kreisbahn r = 1: Periode 2π."""
    gm = np.array([1.0, 1e-9])
    pos = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    vel = np.array([[0.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    return pos, vel, gm


def final_error(method, n):
    pos, vel, gm = circular_two_body()
    t_end = 2 * math.pi
    _, ps, _ = integrate_fixed(method, pos, vel, gm, t_end / n, n, record_every=n)
    return np.linalg.norm(ps[-1, 1] - ps[-1, 0] - np.array([1.0, 0.0, 0.0]))


@pytest.mark.parametrize("method, order", [("euler", 1), ("leapfrog", 2), ("rk4", 4)])
def test_convergence_order(method, order):
    n = {"euler": 20000, "leapfrog": 200, "rk4": 100}[method]
    e1, e2 = final_error(method, n), final_error(method, 2 * n)
    measured = math.log2(e1 / e2)
    assert abs(measured - order) < 0.3, f"{method}: gemessene Ordnung {measured:.2f}"


def test_leapfrog_energy_bounded_euler_drifts():
    pos, vel, gm = circular_two_body()
    h, n = 2 * math.pi / 100, 100 * 50          # 50 Umläufe, 100 Schritte je Umlauf
    e0 = energy(pos, vel, gm)
    _, ps, vs = integrate_fixed("leapfrog", pos, vel, gm, h, n, record_every=100)
    lf = [abs(energy(p, v, gm) / e0 - 1) for p, v in zip(ps, vs)]
    _, ps, vs = integrate_fixed("euler", pos, vel, gm, h, n, record_every=100)
    eu = [abs(energy(p, v, gm) / e0 - 1) for p, v in zip(ps, vs)]
    assert max(lf) < 1e-3                       # beschränkt
    assert all(b > a for a, b in zip(eu[1:], eu[2:])) and eu[-1] > 0.5   # wächst stetig


def test_dop853_accurate():
    pos, vel, gm = circular_two_body()
    _, ps, _ = integrate_dop853(pos, vel, gm, 2 * math.pi * 10)
    assert np.linalg.norm(ps[-1, 1] - ps[-1, 0] - np.array([1.0, 0.0, 0.0])) < 1e-6
