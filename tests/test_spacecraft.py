"""Raumschiff: Start aus der Erdumlaufbahn und impulsive Manöver."""
import numpy as np
import pytest

from nbody_core import AU_KM, Ephemeris, Scenario, SolarSystemSimulation

KMS = AU_KM / 86400.0  # AE/Tag -> km/s


@pytest.fixture(scope="module")
def eph():
    return Ephemeris.load()


def ship_scenario(longitude_deg=0.0, dv=None, time="2028-11-01T00:00:00Z"):
    d = {
        "epoch": "2028-11-01",
        "customBodies": [{
            "id": "ship", "kind": "spacecraft",
            "init": {"type": "circularOrbit", "center": "Earth", "altitudeKm": 300,
                     "inclinationDeg": 0.0, "longitudeDeg": longitude_deg},
        }],
        "maneuvers": [] if dv is None else [{"body": "ship", "time": time, "deltaVKmS": dv}],
    }
    return Scenario.from_dict(d)


def rel_speed_kms(sim):
    return np.linalg.norm(sim.state("ship")[3:] - sim.state("Earth")[3:]) * KMS


def test_leo_initial_conditions(eph):
    sim = SolarSystemSimulation(ship_scenario(), eph)
    alt = sim.distance("ship", "Earth") * AU_KM - 6371.0
    assert abs(alt - 300) < 1e-6
    assert abs(rel_speed_kms(sim) - 7.726) < 0.01      # sqrt(GM/r)


def test_ship_stays_in_orbit_for_a_day(eph):
    sim = SolarSystemSimulation(ship_scenario(), eph)
    sim.integrate_to(1.0)
    alt = sim.distance("ship", "Earth") * AU_KM - 6371.0
    assert 280 < alt < 320


def test_spacecraft_does_not_pull_on_planets(eph):
    with_ship = SolarSystemSimulation(ship_scenario(), eph)
    without = SolarSystemSimulation(Scenario(epoch="2028-11-01"), eph)
    with_ship.integrate_to(30.0)
    without.integrate_to(30.0)
    assert np.allclose(with_ship.state("Earth"), without.state("Earth"), rtol=0, atol=1e-14)


def test_prograde_impulse_adds_exact_delta_v(eph):
    sim = SolarSystemSimulation(ship_scenario(), eph)
    v_before = rel_speed_kms(sim)
    sim.apply_impulse("ship", "Earth", (1.5, 0.0, 0.0))
    assert abs(rel_speed_kms(sim) - v_before - 1.5) < 1e-9
    assert sim.delta_v_used_kms["ship"] == pytest.approx(1.5)


def test_maneuver_executes_at_scheduled_time(eph):
    sc = ship_scenario(dv=[1.0, 0, 0], time="2028-11-01T12:00:00Z")
    sim = SolarSystemSimulation(sc, eph)
    sim.integrate_to(0.4999)
    assert sim.delta_v_used_kms["ship"] == 0.0
    sim.integrate_to(0.6)
    assert sim.delta_v_used_kms["ship"] == pytest.approx(1.0)
    with pytest.raises(NotImplementedError):
        sim.integrate_to(0.1)


def test_hohmann_transfer_reaches_mars_orbit(eph):
    """3,6 km/s prograd aus 300 km LEO: Aphel ≈ 1,52 AE nach ≈ 259 Tagen
    (bei günstiger Startphase; gemessen 1,536 AE nach 260 Tagen)."""
    best = (0.0, 0.0)
    for lon in range(0, 360, 30):
        sim = SolarSystemSimulation(ship_scenario(lon, dv=[3.6, 0, 0]), eph)
        for t in np.linspace(0, 320, 161):
            sim.integrate_to(t)
            r = sim.distance("ship", "Sun")
            if r > best[0]:
                best = (r, t)
    r_max, t_max = best
    assert 1.45 < r_max < 1.65
    assert 230 < t_max < 290


def test_saved_mars_flyby_scenario_reproduces(eph):
    """Das in Notebook 03 gefundene Szenario trifft den Mars beim erneuten Laden wieder (≈ 520 km Höhe)."""
    from pathlib import Path

    from nbody_core import load_scenario

    path = Path(__file__).resolve().parents[1] / "scenarios" / "mars_vorbeiflug_2029.json"
    sim = SolarSystemSimulation(load_scenario(path), eph)
    t, d = sim.closest_approach("ship", "Mars", 450, dt=2.0)
    altitude_km = d * AU_KM - 3389.5
    assert 400 < altitude_km < 650
    assert 180 < t < 215
