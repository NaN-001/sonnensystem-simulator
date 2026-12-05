"""Szenario-Felder „description“/„view“ und Schnappschuss des aktuellen Zustands als Szenario."""
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest

from nbody_core.scenario import ScenarioError

from nbody_core import AU_KM, Maneuver, Scenario, iso_to_jd, load_scenario
from nbody_core.ephemeris import Ephemeris
from nbody_core.rocket import propellant_used
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
MARS = load_scenario(Path(__file__).resolve().parents[1] / "scenarios" / "mars_vorbeiflug_2029.json")


def test_description_and_view_round_trip(tmp_path):
    sc = dataclasses.replace(MARS, description="Lehrtext\nzweite Zeile",
                             view={"focus": "Mars", "distanceMode": "linear", "daysPerSecond": 7.0})
    d = sc.to_dict()
    assert list(d)[:3] == ["version", "name", "description"] and list(d)[-1] == "view"
    back = Scenario.from_dict(d)
    assert back.description == sc.description and back.view == sc.view
    bare = dataclasses.replace(MARS, description="", view={}).to_dict()
    assert "description" not in bare and "view" not in bare             # leere Felder entfallen
    with pytest.raises(ScenarioError, match="view"):
        Scenario.from_dict({**d, "view": [1, 2]})


def test_snapshot_in_parking_orbit_stays_at_earth():
    sc = dataclasses.replace(MARS, maneuvers=[])
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(0.3)
    snap = sim.snapshot("Stand")
    assert snap.name == "Stand" and iso_to_jd(snap.epoch) == pytest.approx(sim.jd, abs=1 / 86400)
    ship = snap.custom_bodies[0]
    assert ship.init["type"] == "stateVector" and ship.init["center"] == "Earth"
    r = np.linalg.norm(ship.init["positionAu"]) * AU_KM
    assert r == pytest.approx(6371 + 300, abs=1.0)
    # neu geladen: dasselbe Schiff relativ zur Erde
    again = SolarSystemSimulation(snap, EPH)
    rel = again.state("ship") - again.state("Earth")
    assert np.linalg.norm(rel[:3]) * AU_KM == pytest.approx(r, abs=1e-6)


def test_snapshot_keeps_pending_burns_fuel_and_flyby():
    later = Maneuver(body="ship", time="2029-03-01T00:00:00Z", delta_v_kms=(0.0, 0.0, 0.0), center="Sun")
    sc = dataclasses.replace(MARS, maneuvers=[*MARS.maneuvers, later])
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(10.3)
    snap = sim.snapshot()
    assert [m.time for m in snap.maneuvers] == [later.time]
    ship = snap.custom_bodies[0]
    dv = math.hypot(*MARS.maneuvers[0].delta_v_kms)
    assert ship.fuel_kg == pytest.approx(15000 - propellant_used(dv, 5000, 15000, 450), abs=1e-6)
    assert ship.init["center"] == "Sun"
    # Marsvorbeiflug bleibt (vorher und nachher gleicher Abstand)
    a0 = SolarSystemSimulation(sc, EPH).forecast("ship", 400).approaches["Mars"]
    a1 = SolarSystemSimulation(snap, EPH).forecast("ship", 400).approaches["Mars"]
    assert a1.distance * AU_KM == pytest.approx(a0.distance * AU_KM, abs=2.0)
    assert a1.t + (iso_to_jd(snap.epoch) - sc.epoch_jd) == pytest.approx(a0.t, abs=1e-4)
