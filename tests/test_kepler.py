"""Analytische Zweikörper-Referenz."""
import math

import numpy as np
import pytest
import rebound

from nbody_core.kepler import propagate


def rebound_state(a, e, inc, M, mu=1.0):
    s = rebound.Simulation()
    s.G = 1.0
    s.add(m=mu)
    s.add(primary=s.particles[0], m=0.0, a=a, e=e, inc=inc, Omega=0.3, omega=1.1, M=M)
    p = s.particles[1]
    return np.array([*p.xyz, *p.vxyz])


@pytest.mark.parametrize("a, e, inc", [(1.0, 0.0167, 0.0), (3.0, 0.9, 0.2), (0.39, 0.2056, 0.12)])
def test_matches_orbital_elements(a, e, inc):
    """Gegen REBOUNDs Umrechnung aus Bahnelementen (gut konditionierte Fälle)."""
    mu, M0, dt = 1.0, 0.4, 7.3
    start = rebound_state(a, e, inc, M0, mu)
    n = math.sqrt(mu / a**3)
    expected = rebound_state(a, e, inc, M0 + n * dt, mu)
    assert np.allclose(propagate(start, mu, dt), expected, rtol=0, atol=1e-12)


def test_full_period_returns_to_start():
    start = rebound_state(3.0, 0.9, 0.2, 2.0)
    period = 2 * math.pi * 3.0**1.5
    for k in (1, 10, 100):
        assert np.allclose(propagate(start, 1.0, k * period), start, rtol=0, atol=1e-11)


def test_energy_and_angular_momentum_conserved():
    start = rebound_state(1.5, 0.6, 0.4, 0.1)
    end = propagate(start, 1.0, 123.4)
    energy = lambda s: 0.5 * s[3:] @ s[3:] - 1.0 / np.linalg.norm(s[:3])
    assert energy(end) == pytest.approx(energy(start), rel=1e-13)
    assert np.allclose(np.cross(end[:3], end[3:]), np.cross(start[:3], start[3:]), rtol=0, atol=1e-13)


def test_rejects_unbound_orbit():
    with pytest.raises(ValueError):
        propagate(np.array([1.0, 0, 0, 0, 2.0, 0]), 1.0, 1.0)
