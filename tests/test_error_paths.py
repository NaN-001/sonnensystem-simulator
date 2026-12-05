"""Fehlerpfade: Abbrüche im Integratorvergleich, kaputte Szenario-Dateien, Befehle an die Rechenschleife.

Bisher ungetestet (Abdeckungsmessung): Diese Wege laufen nur, wenn etwas schiefgeht oder man die App
bedient – genau dort sollen verständliche Meldungen statt Abstürzen kommen."""
import json
import time
from pathlib import Path

import numpy as np
import pytest

from nbody_core import Scenario, load_scenario
from nbody_core.comparison import IntegratorComparison, RunConfig
from nbody_core.ephemeris import Ephemeris
from nbody_core.scenario import ScenarioError
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
ROOT = Path(__file__).resolve().parents[1]
TODAY = Scenario(epoch="2030-01-01T00:00:00Z")


# ------------------------------------------------------------------ Integratorvergleich
def _comparison(scenario=TODAY, configs=None):
    return IntegratorComparison.start(SolarSystemSimulation(scenario, EPH), list(configs or [RunConfig("IAS15")]))


def test_collision_stops_the_run_with_a_message():
    rock = Scenario.from_dict({
        "epoch": "2030-01-01",
        "customBodies": [{"id": "rock", "kind": "asteroid", "radiusKm": 1.0,
                          "init": {"type": "stateVector", "center": "Earth",
                                   "positionAu": [0.0002, 0, 0], "velocityAuPerDay": [-0.002, 0, 0]}}]})
    c = _comparison(rock)
    c.advance(5.0)
    run = c.runs[0]
    assert run.error.startswith("Kollision") and "Earth–rock" in run.error
    t = run.sim.t
    c.advance(10.0)                                   # abgebrochen bleibt abgebrochen
    assert run.sim.t == t


def test_running_backwards_over_an_executed_maneuver_is_reported():
    sc = load_scenario(ROOT / "scenarios" / "hohmann_marsbahn.json")
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(1.0)                             # Manöver bei t = 0 ist ausgeführt
    c = IntegratorComparison.start(sim, [RunConfig("IAS15")])
    c.advance(-1.0)
    assert c.runs[0].error == "Rückwärtslauf über ein ausgeführtes Manöver"


def test_numeric_overflow_is_reported(monkeypatch):
    c = _comparison()
    run = c.runs[0]
    monkeypatch.setattr(run.sim, "positions", lambda: np.full((len(run.sim.names), 3), np.nan))
    c.advance(1.0)
    assert run.error.startswith("Zahlenüberlauf")


def test_other_failures_end_the_run_instead_of_the_app(monkeypatch):
    c = _comparison()
    run = c.runs[0]

    def broken(*_a, **_k):
        raise RuntimeError("REBOUND: NaN")
    monkeypatch.setattr(run.sim, "integrate_to", broken)
    c.advance(1.0)
    assert run.error == "Rechnung abgebrochen: REBOUND: NaN"


def test_fixed_step_run_does_not_step_back_and_forth():
    """Ein Lauf mit festem Schritt darf der Sollzeit voraus sein; er geht dann nicht zurück."""
    c = _comparison(configs=(RunConfig("EULER", 1.0),))
    run = c.runs[0]
    c.advance(0.4)                                    # ein voller Schritt: t = 1
    assert run.sim.t == pytest.approx(1.0)
    c.advance(0.7)                                    # noch hinter dem erreichten Stand: nichts tun
    assert run.sim.t == pytest.approx(1.0) and not run.error


# ------------------------------------------------------------------ kaputte Szenario-Dateien
BASE = TODAY.to_dict()


@pytest.mark.parametrize("field,value", [
    ("view", [1, 2]), ("physics", [1]), ("integrator", "IAS15"), ("standardBodies", "Earth"),
    ("customBodies", {"id": "a"}), ("maneuvers", "keine"), ("translations", ["en"]), ("epoch", 2030),
])
def test_wrongly_shaped_fields_give_a_scenario_error(field, value):
    with pytest.raises(ScenarioError, match=field):
        Scenario.from_dict({**BASE, field: value})


@pytest.mark.parametrize("data,msg", [
    ([1, 2, 3], "JSON-Objekt"),
    ({**BASE, "epoch": "gestern"}, "kein gültiges Datum"),
    ({**BASE, "customBodies": [{"id": "a", "massKg": "schwer",
                                "init": {"type": "stateVector", "center": "Sun",
                                         "positionAu": [1, 0, 0], "velocityAuPerDay": [0, 0.017, 0]}}]},
     "Ungültiger Wert"),
    ({**BASE, "maneuvers": [{"body": "x", "time": "2030-02-01", "deltaVKmS": 3}]}, "Ungültiger Wert"),
])
def test_invalid_values_give_a_scenario_error(data, msg):
    with pytest.raises(ScenarioError, match=msg):
        Scenario.from_dict(data)


def test_app_catches_every_error_of_a_broken_file(tmp_path):
    """Die App fängt beim Öffnen ScenarioError, OSError, ValueError, KeyError ab (main_window._open) –
    jede kaputte Datei muss in eine dieser Ausnahmen münden."""
    cases = [{**BASE, "view": [1]}, {**BASE, "physics": "an"}, {**BASE, "epoch": "gestern"}, [1], {}]
    for k, data in enumerate(cases):
        path = tmp_path / f"kaputt{k}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises((ScenarioError, OSError, ValueError, KeyError)):
            load_scenario(path)
    (tmp_path / "kein_json.json").write_text("{ nicht json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenario(tmp_path / "kein_json.json")


# ------------------------------------------------------------------ Befehle an die Rechenschleife
@pytest.fixture
def controller():
    from sonnensystem_app.controller import SimulationController
    ctl = SimulationController(EPH, satellites=[])
    ctl.start(TODAY)
    yield ctl
    ctl.shutdown()


def _wait(ctl, pred, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = ctl.latest()
        if s is not None and pred(s):
            return s
        time.sleep(0.01)
    raise AssertionError("Bedingung nicht erreicht")


def test_controller_changes_integrator(controller):
    controller.set_integrator("RK4", 0.5)
    _wait(controller, lambda s: s.integrator == "RK4" and s.dt == 0.5)
    controller.set_integrator("EULER", -1.0)          # ungültig: Meldung, kein Absturz, alter Stand bleibt
    s = _wait(controller, lambda s: s.message != "" and s.integrator == "RK4")
    assert s.dt == 0.5


def test_controller_direction_and_jump(controller):
    g0 = _wait(controller, lambda s: True).generation
    controller.set_direction(-1)
    s = _wait(controller, lambda s: s.direction == -1)
    assert s.generation > g0
    controller.jump_to(100.0)
    s = _wait(controller, lambda s: abs(s.t - 100.0) < 1e-6)
    assert s.generation > g0 + 1 and not s.alert


def test_controller_physics_rebuilds_up_to_now(controller):
    controller.jump_to(20.0)
    _wait(controller, lambda s: abs(s.t - 20.0) < 1e-6)
    controller.set_physics(Scenario(epoch=TODAY.epoch, physics={"moons": True}))
    s = _wait(controller, lambda s: len(s.real_moons) > 0)
    assert abs(s.t - 20.0) < 1e-6                     # bis zur jetzigen Zeit neu gerechnet


def test_controller_maneuvers_changing_the_past_rebuild(controller):
    sc = load_scenario(ROOT / "scenarios" / "hohmann_marsbahn.json")
    controller.load(sc)
    _wait(controller, lambda s: "ship1" in s.names)
    controller.jump_to(5.0)
    s = _wait(controller, lambda s: abs(s.t - 5.0) < 1e-6)
    g = s.generation
    changed = sc.to_dict()
    changed["maneuvers"][0]["deltaVKmS"] = [3.0, 0.0, 0.0]
    controller.set_maneuvers(Scenario.from_dict(changed))   # Manöver bei t = 0 liegt in der Vergangenheit
    s = _wait(controller, lambda s: s.generation > g)
    assert abs(s.t - 5.0) < 1e-6 and s.delta_v_used.get("ship1") == pytest.approx(3.0)


def test_controller_forecast_and_snapshot(controller):
    req = controller.request_forecast("Earth", 30.0)
    end = time.monotonic() + 20
    while time.monotonic() < end and (controller.latest_forecast() or (0,))[0] != req:
        time.sleep(0.02)
    res = controller.latest_forecast()
    assert res is not None and res[0] == req and not isinstance(res[1], str)
    snap = controller.snapshot_scenario("Test")
    assert isinstance(snap, Scenario) and snap.name == "Test"
