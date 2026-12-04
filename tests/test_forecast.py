"""Vorhersage mit geplanten Manövern: stimmt mit dem echten Lauf überein, verändert ihn nicht."""
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest

from nbody_core import AU_KM, Maneuver, jd_to_iso, load_scenario
from nbody_core.ephemeris import Ephemeris
from nbody_core.rocket import delta_v, propellant_used
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
MARS = load_scenario(Path(__file__).resolve().parents[1] / "scenarios" / "mars_vorbeiflug_2029.json")


def test_forecast_matches_run_and_leaves_sim_untouched():
    sim = SolarSystemSimulation(MARS, EPH)
    before = sim.state("ship").copy()
    fc = sim.forecast("ship", 400)
    assert sim.t == 0.0 and np.array_equal(sim.state("ship"), before)
    assert fc.end_reason == "Zeitende" and fc.burns and fc.burns[0][0] == pytest.approx(0.0)
    # Ort nach 150 Tagen (vor dem Marsvorbeiflug) wie im echten Lauf
    k = int(np.searchsorted(fc.t, 150.0))
    ref = SolarSystemSimulation(MARS, EPH)
    ref.integrate_to(float(fc.t[k]))
    assert np.linalg.norm(fc.path()[k] - ref.state("ship")[:3]) * AU_KM < 50.0
    # Marsvorbeiflug wie closest_approach (Schießverfahren im Notebook 03)
    t_ref, d_ref = SolarSystemSimulation(MARS, EPH).closest_approach("ship", "Mars", 450, dt=2.0)
    a = fc.approaches["Mars"]
    assert a.t == pytest.approx(t_ref, abs=1e-3)
    assert a.distance * AU_KM == pytest.approx(d_ref * AU_KM, abs=5.0)
    # Abstände ohne echtes Minimum (Erde: Schiff entfernt sich) werden nicht gemeldet
    assert fc.approaches["Earth"] is None and fc.approaches["Saturn"] is None


def test_relative_path_and_burn_marks():
    sim = SolarSystemSimulation(MARS, EPH)
    fc = sim.forecast("ship", 100)
    rel = fc.path("Earth")
    assert np.linalg.norm(rel[0]) * AU_KM == pytest.approx(EPH.bodies["Earth"].radius * AU_KM + 300, rel=1e-6)   # 300 km Höhe
    assert np.linalg.norm(rel[-1]) > 0.1                                             # Erde verlassen


def test_parking_orbit_forecast_stops_after_one_orbit():
    sim = SolarSystemSimulation(dataclasses.replace(MARS, maneuvers=[]), EPH)
    fc = sim.forecast("ship", 400)
    assert fc.end_reason == "Umlaufbahn"
    assert fc.t[-1] < 0.5                                     # nicht 400 Tage LEO durchgerechnet
    assert fc.approaches["Earth"] is None


def test_draft_maneuvers_and_delayed_burn():
    sim = SolarSystemSimulation(dataclasses.replace(MARS, maneuvers=[]), EPH)
    m = dataclasses.replace(MARS.maneuvers[0], time=jd_to_iso(sim.epoch_jd + 2.0))
    fc = sim.forecast("ship", 60, maneuvers=[m])
    assert len(fc.burns) == 1 and fc.burns[0][0] == pytest.approx(2.0, abs=1e-9)
    t, i = fc.burns[0]
    assert fc.t[i] == pytest.approx(t)
    assert np.linalg.norm(fc.path("Earth")[-1]) > 0.05       # Fluchtbahn
    assert fc.end_reason == "Zeitende"


def test_collision_is_reported():
    sim = SolarSystemSimulation(dataclasses.replace(MARS, maneuvers=[]), EPH)
    burn = Maneuver(body="ship", time=MARS.epoch, delta_v_kms=(-7.0, 0.0, 0.0), center="Earth")
    fc = sim.forecast("ship", 10, maneuvers=[burn])
    assert fc.end_reason == "Kollision" and fc.collision == "Earth"
    assert fc.t[-1] < 0.1


def test_propellant_used_inverts_rocket_equation():
    dv = delta_v(5000, 15000, 450)
    assert propellant_used(dv, 5000, 15000, 450) == pytest.approx(15000)
    assert propellant_used(3.6, 5000, 15000, 450) < 15000
    assert propellant_used(0.0, 5000, 15000, 450) == 0.0
    assert math.isclose(propellant_used(2 * dv, 5000, 15000, 450), 20000 * (1 - math.exp(-2 * dv * 1000 / 450 / 9.80665)))


def test_replace_maneuvers_keeps_history():
    sim = SolarSystemSimulation(MARS, EPH)
    sim.integrate_to(5.0)                                   # Abflug bei t = 0 ausgeführt
    v = sim.state("ship").copy()
    extra = Maneuver(body="ship", time=jd_to_iso(sim.epoch_jd + 10.0), delta_v_kms=(0.01, 0.0, 0.0), center="Sun")
    assert sim.replace_maneuvers(MARS.maneuvers + [extra])
    assert np.array_equal(sim.state("ship"), v) and sim.t == 5.0
    assert [s.done for s in sim._maneuvers] == [True, False]
    sim.integrate_to(11.0)
    assert sim.delta_v_used_kms["ship"] == pytest.approx(np.linalg.norm(MARS.maneuvers[0].delta_v_kms) + 0.01)
    # In der Vergangenheit ändern geht nicht ohne Neuaufbau
    past = Maneuver(body="ship", time=jd_to_iso(sim.epoch_jd + 3.0), delta_v_kms=(0.01, 0.0, 0.0), center="Sun")
    assert not sim.replace_maneuvers(MARS.maneuvers + [extra, past])
    assert not sim.replace_maneuvers([extra])               # ausgeführter Abflug entfernt
    assert len(sim.scenario.maneuvers) == 2                 # unverändert nach Ablehnung


def test_forecast_job_runs_independently():
    sim = SolarSystemSimulation(MARS, EPH)
    job = sim.forecast_job("ship", 50)
    sim.integrate_to(20.0)                                  # Original läuft weiter
    fc = job()
    assert fc.t[0] == 0.0 and fc.t[-1] == pytest.approx(50.0)


def test_fuel_text_reports_shortage():
    pytest.importorskip("PySide6")
    from sonnensystem_app.maneuver_dialog import fuel_text

    ship = MARS.custom_bodies[0]
    text, ok = fuel_text(ship, 3.6753)
    assert ok and "Rest" in text and "15.000 kg" in text
    text, ok = fuel_text(ship, 8.0)
    assert not ok and "höchstens 6," in text
    assert fuel_text(dataclasses.replace(ship, kind="asteroid"), 8.0) == ("", True)
