"""IAU-Rotationsmodelle: Achsneigungen und Tageszeit als physikalische Plausibilitätsprüfung."""
import math

import numpy as np
import pytest

from nbody_core import Scenario, SolarSystemSimulation, iso_to_jd
from sonnensystem_app.orientation import body_rotation, obliquity_to_orbit

JD = iso_to_jd("2000-01-01T12:00:00Z")


@pytest.fixture(scope="module")
def sim():
    return SolarSystemSimulation(Scenario(epoch="2000-01-01T12:00:00Z"))


def _orbit_normal(sim, body, center="Sun"):
    s = sim.state(body) - sim.state(center)
    return np.cross(s[:3], s[3:])


@pytest.mark.parametrize("body, expected, tol", [
    ("Earth", 23.44, 0.1), ("Mars", 25.2, 0.3), ("Jupiter", 3.1, 0.2), ("Saturn", 26.7, 0.3),
    ("Uranus", 97.8, 0.3), ("Neptune", 28.3, 0.5), ("Venus", 177.4, 0.5), ("Pluto", 119.6, 2.0),
])
def test_obliquities(sim, body, expected, tol):
    assert obliquity_to_orbit(body, JD, _orbit_normal(sim, body)) == pytest.approx(expected, abs=tol)


def test_rotation_is_orthonormal():
    for name in ("Sun", "Earth", "Moon", "Neptune"):
        r = body_rotation(name, JD + 1234.5)
        assert np.allclose(r.T @ r, np.eye(3), atol=1e-12) and np.linalg.det(r) == pytest.approx(1.0)
    assert body_rotation("ship1", JD) is None


def test_greenwich_faces_sun_at_noon(sim):
    """1.1.2000, 12:00 TT: Mittag in Greenwich → Nullmeridian zeigt (fast) zur Sonne.

    Verglichen werden die Richtungen in der Äquatorebene der Erde (Stundenwinkel);
    die Zeitgleichung (≈ −3 min) und TT−UT (≈ 1 min) erlauben ≈ 1–2° Abweichung."""
    r = body_rotation("Earth", JD)
    to_sun = (sim.state("Sun") - sim.state("Earth"))[:3]
    local = r.T @ to_sun                                 # im körperfesten System
    hour_angle = math.degrees(math.atan2(local[1], local[0]))
    assert abs(hour_angle) < 2.0
    # sechs Stunden später zeigt Greenwich um ≈ 90° weiter (Erde dreht nach Osten)
    r6 = body_rotation("Earth", JD + 0.25)
    local6 = r6.T @ to_sun
    assert math.degrees(math.atan2(local6[1], local6[0])) == pytest.approx(-90.0, abs=2.0)


def test_moon_shows_near_side(sim):
    """Gebundene Rotation: der Nullmeridian des Mondes zeigt (bis auf Libration) zur Erde."""
    for days in (0.0, 7.3, 15.0, 22.1):
        s = SolarSystemSimulation(Scenario(epoch="2000-01-01T12:00:00Z"))
        s.integrate_to(days)
        r = body_rotation("Moon", JD + days)
        local = r.T @ (s.state("Earth") - s.state("Moon"))[:3]
        assert abs(math.degrees(math.atan2(local[1], local[0]))) < 10.0
