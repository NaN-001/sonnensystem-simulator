"""Hilfsfunktionen: nächste Annäherung, Raketengleichung."""
import math

import numpy as np
import pytest

from nbody_core import AU_KM, Ephemeris, Scenario, SolarSystemSimulation
from nbody_core.rocket import delta_v, propellant_mass


@pytest.fixture(scope="module")
def eph():
    return Ephemeris.load()


def test_closest_approach_earth_moon_matches_fine_scan(eph):
    """Perigäum des Mondes: Brent-Suche gegen ein feines Raster (0,01 Tage)."""
    sim = SolarSystemSimulation(Scenario(epoch="2030-01-01"), eph)
    t, d = sim.closest_approach("Moon", "Earth", 30.0, dt=1.0)
    ref = SolarSystemSimulation(Scenario(epoch="2030-01-01"), eph)
    scan = []
    for tt in np.arange(0, 30.0, 0.01):
        ref.integrate_to(tt)
        scan.append((ref.distance("Moon", "Earth"), tt))
    d_ref, t_ref = min(scan)
    assert d <= d_ref + 1e-12
    assert abs(t - t_ref) < 0.02
    assert 356_000 < d * AU_KM < 371_000          # Perigäum-Bereich des Mondes
    assert sim.t == pytest.approx(t)


def test_closest_approach_after_maneuver(eph):
    sc = Scenario.from_dict({
        "epoch": "2030-01-01",
        "customBodies": [{"id": "ship", "kind": "spacecraft",
                          "init": {"type": "circularOrbit", "center": "Earth", "altitudeKm": 300}}],
        "maneuvers": [{"body": "ship", "time": "2030-01-01T06:00:00Z", "deltaVKmS": [3.1, 0, 0]}],
    })
    sim = SolarSystemSimulation(sc, eph)
    t, d = sim.closest_approach("ship", "Earth", 3.0, dt=0.05)
    # Vor dem Manöver kreist das Schiff in 300 km Höhe; das Minimum liegt nicht vor dem Manöver
    assert d * AU_KM == pytest.approx(6671.0, abs=5.0)
    assert sim.delta_v_used_kms["ship"] == pytest.approx(3.1)


def test_rocket_equation_roundtrip():
    m = propellant_mass(3.6, 5000.0, 450.0)
    assert m == pytest.approx(5000.0 * (math.exp(3600 / (450 * 9.80665)) - 1))
    assert delta_v(5000.0, m, 450.0) == pytest.approx(3.6)
    assert propellant_mass(0.0, 5000.0, 450.0) == 0.0
    with pytest.raises(ValueError):
        propellant_mass(1.0, 0.0, 450.0)


def test_jd_iso_round_trip_keeps_seconds():
    from nbody_core import iso_to_jd, jd_to_iso

    for s in range(0, 100000, 7):
        iso = jd_to_iso(2461345.123456 + s / 86400.0)
        jd = iso_to_jd(iso)
        ms = round((jd - 2440587.5) * 86400_000)            # wie QDateTime in der Oberfläche
        assert jd_to_iso(ms / 86400_000 + 2440587.5) == iso
