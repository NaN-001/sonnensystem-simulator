"""Bahnelemente aus Zustandsvektoren."""
import math

import numpy as np
import pytest
import rebound

from nbody_core import AU_KM, Ephemeris, Scenario, SolarSystemSimulation
from nbody_core.kepler import elements_from_state, propagate


def from_elements(a, e, inc, Omega, omega, f, mu=1.0):
    s = rebound.Simulation()
    s.G = 1.0
    s.add(m=mu)
    s.add(primary=s.particles[0], m=0.0, a=a, e=e, inc=inc, Omega=Omega, omega=omega, f=f)
    p = s.particles[1]
    return np.array([*p.xyz, *p.vxyz])


def ang_close(x_deg, y_rad, tol=1e-8):
    d = (x_deg - math.degrees(y_rad)) % 360.0
    return min(d, 360.0 - d) < tol


@pytest.mark.parametrize("a, e, inc, Omega, omega, f", [
    (1.0, 0.3, 0.4, 1.0, 2.0, 0.5),
    (5.2, 0.05, 0.02, 4.0, 0.3, 3.0),
    (3.0, 0.9, 2.5, 0.2, 5.5, 6.0),          # retrograd
    (-2.0, 1.5, 0.3, 1.2, 0.7, 0.4),         # Hyperbel
])
def test_roundtrip_with_rebound(a, e, inc, Omega, omega, f):
    el = elements_from_state(from_elements(a, e, inc, Omega, omega, f), 1.0)
    assert el.a == pytest.approx(a, rel=1e-10)
    assert el.e == pytest.approx(e, rel=1e-10)
    assert ang_close(el.inc, inc) and ang_close(el.Omega, Omega)
    assert ang_close(el.omega, omega) and ang_close(el.true_anomaly, f)
    assert el.periapsis == pytest.approx(a * (1 - e), rel=1e-10)
    assert el.bound == (e < 1)


def test_mean_anomaly_advances_linearly():
    start = from_elements(2.0, 0.6, 0.3, 0.5, 1.0, 0.2)
    el0 = elements_from_state(start, 1.0)
    dt = 1.7
    el1 = elements_from_state(propagate(start, 1.0, dt), 1.0)
    n = 360.0 / el0.period
    assert ((el1.mean_anomaly - el0.mean_anomaly) % 360.0) == pytest.approx(n * dt, rel=1e-9)


def test_special_cases_circular_and_planar():
    el = elements_from_state(np.array([0.0, 2.0, 0.0, -1 / math.sqrt(2.0), 0.0, 0.0]), 1.0)
    assert el.e < 1e-12 and el.inc == 0.0 and el.Omega == 0.0 and el.omega == 0.0
    assert el.true_anomaly == pytest.approx(90.0)
    assert el.period == pytest.approx(2 * math.pi * 2**1.5)
    with pytest.raises(ValueError):
        elements_from_state(np.array([1.0, 0, 0, 0.5, 0, 0]), 1.0)


def test_planets_in_simulation():
    sim = SolarSystemSimulation(Scenario(epoch="2000-01-01"), Ephemeris.load())
    earth = sim.orbital_elements("Earth", "Sun")
    assert earth.a == pytest.approx(1.0, abs=0.01) and earth.e == pytest.approx(0.0167, abs=0.003)
    assert earth.period == pytest.approx(365.25, abs=3)
    mars = sim.orbital_elements("Mars", "Sun")
    assert mars.a == pytest.approx(1.5237, abs=0.005) and mars.inc == pytest.approx(1.85, abs=0.02)
    moon = sim.orbital_elements("Moon", "Earth")
    assert moon.a * AU_KM == pytest.approx(384_400, rel=0.02)
    assert 4.9 < moon.inc < 5.4                    # gegen die Ekliptik ≈ 5,1°


def test_spacecraft_departure_is_hyperbolic():
    sc = Scenario.from_dict({
        "epoch": "2030-01-01",
        "customBodies": [{"id": "ship", "kind": "spacecraft",
                          "init": {"type": "circularOrbit", "center": "Earth", "altitudeKm": 300}}],
        "maneuvers": [{"body": "ship", "time": "2030-01-01", "deltaVKmS": [3.6, 0, 0]}],
    })
    sim = SolarSystemSimulation(sc, Ephemeris.load())
    before = sim.orbital_elements("ship", "Earth")
    assert before.e < 1e-6 and before.bound
    sim.integrate_to(0.01)
    after = sim.orbital_elements("ship", "Earth")
    assert not after.bound and after.e == pytest.approx(1.145, abs=0.01)
    assert after.periapsis * AU_KM == pytest.approx(6671, abs=5)
