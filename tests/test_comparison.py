"""Integratorvergleich (Lehrmodus): gleiche Anfangsdaten, Referenz IAS15, Messwerte, Controller, Panel."""
import dataclasses
import os
import time
from pathlib import Path

import numpy as np
import pytest

from nbody_core import AU_KM, Scenario, load_scenario
from nbody_core.comparison import IntegratorComparison, RunConfig
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
ROOT = Path(__file__).resolve().parents[1]
TODAY = Scenario(epoch="2030-01-01T00:00:00Z")


def test_clone_is_independent_and_identical():
    sim = SolarSystemSimulation(TODAY, EPH)
    sim.integrate_to(10.0)
    twin = sim.clone()
    assert twin.t == sim.t and np.array_equal(twin.positions(), sim.positions())
    twin.integrate_to(20.0)
    assert sim.t == 10.0                                   # Original unberührt
    sim.integrate_to(20.0)
    # gleicher Integrator: praktisch gleich (REBOUND setzt beim Integratorwechsel den IAS15-Vorhersage-
    # zustand zurück, daher nicht bitgleich – Unterschied < 1 cm nach 10 Tagen; bei Eris in 85 AE
    # Abstand ist schon ein Rundungsschritt der Gleitkommazahl 2 mm)
    assert np.max(np.abs(twin.positions() - sim.positions())) * AU_KM < 1e-5
    euler = sim.clone({"type": "EULER", "dtDays": 1.0})
    assert euler.integrator == ("EULER", 1.0) and sim.integrator == ("IAS15", None)


def test_ias15_run_matches_reference_exactly():
    c = IntegratorComparison.start(SolarSystemSimulation(TODAY, EPH), [RunConfig("IAS15")])
    c.advance(400.0)
    r = c.runs[0]
    assert r.sim.t == pytest.approx(400.0) and np.max(r.deviation_km) < 1e-6
    assert r.energy_error < 1e-13


def test_euler_drifts_leapfrog_bounded_rk4_accurate():
    base = SolarSystemSimulation(TODAY, EPH)
    c = IntegratorComparison.start(base, [RunConfig("EULER", 1.0), RunConfig("LEAPFROG", 1.0),
                                          RunConfig("RK4", 1.0)])
    for t in np.arange(50.0, 3 * 365.25, 50.0):
        c.advance(t)
    euler, leap, rk4 = c.runs
    earth = c.names.index("Earth")
    assert euler.energy_error > 1e-3                       # Euler: Energie driftet stark
    assert leap.energy_error < 1e-5                         # Leapfrog: beschränkt
    assert np.max(leap.history().energy_error) < 1e-5
    assert rk4.energy_error < 1e-7
    assert euler.deviation_km[earth] > 1e7                  # Erde „verloren“
    assert rk4.deviation_km[earth] < 1e4
    # feste Schritte: volle Schritte, die Referenz steht auf derselben Zeit
    assert euler.sim.t == pytest.approx(round(euler.sim.t))
    assert euler.ref.t == euler.sim.t
    assert base.t == 0.0                                    # Hauptsimulation unberührt


def test_history_is_thinned_and_monotonic():
    c = IntegratorComparison.start(SolarSystemSimulation(TODAY, EPH), [RunConfig("LEAPFROG", 1.0)], capacity=64)
    for t in range(1, 400):
        c.advance(float(t))
    h = c.runs[0].history()
    assert len(h.t) < 64 and h.t[0] == 0.0 and h.t[-1] == pytest.approx(399.0)
    assert np.all(np.diff(h.t) > 0) and h.deviation_km.shape == (len(h.t), len(c.names))


def test_runs_execute_pending_maneuvers():
    mars = load_scenario(ROOT / "scenarios" / "mars_vorbeiflug_2029.json")
    later = dataclasses.replace(mars.maneuvers[0], time="2028-12-13T00:00:00Z")
    sim = SolarSystemSimulation(dataclasses.replace(mars, maneuvers=[later]), EPH)
    c = IntegratorComparison.start(sim, [RunConfig("IAS15")])
    c.advance(2.0)
    run = c.runs[0]
    assert run.sim.delta_v_used_kms["ship"] > 3.6 and run.ref.delta_v_used_kms["ship"] > 3.6
    assert sim.delta_v_used_kms["ship"] == 0.0


def test_euler_blowup_is_reported_not_raised():
    # Mond mit 30-Tage-Schritten: Euler schleudert ihn weg; der Lauf darf abbrechen, aber nicht werfen
    c = IntegratorComparison.start(SolarSystemSimulation(TODAY, EPH), [RunConfig("EULER", 30.0)])
    for t in np.arange(30.0, 3000.0, 30.0):
        c.advance(t)
    r = c.runs[0]
    assert r.error or np.all(np.isfinite(r.sim.positions()))


def test_controller_runs_comparison_and_restarts_after_jump():
    from sonnensystem_app.controller import SimulationController

    ctl = SimulationController(EPH, satellites=[])
    ctl.start(TODAY)
    try:
        ctl.set_comparison([RunConfig("EULER", 1.0), RunConfig("LEAPFROG", 1.0)])
        ctl.set_rate(365.25)
        ctl.set_running(True)
        cv = None
        for _ in range(300):
            time.sleep(0.01)
            s = ctl.latest()
            cv = s.comparison if s else None
            if cv is not None and len(cv.histories[0].t) > 5 and s.t > 30:
                break
        assert cv is not None and cv.labels == ["EULER, Schritt 1 d", "LEAPFROG, Schritt 1 d"]
        assert cv.energy_error[0] > cv.energy_error[1] and not any(cv.errors)
        started = cv.started
        ctl.set_running(False)
        ctl.jump_to(1000.0)
        for _ in range(300):
            time.sleep(0.01)
            s = ctl.latest()
            if s.comparison is not None and s.comparison.started > started:
                break
        assert s.comparison.started > started and s.comparison.histories[0].t[-1] == 0.0
        ctl.set_comparison(None)
        for _ in range(100):
            time.sleep(0.01)
            if ctl.latest().comparison is None:
                break
        assert ctl.latest().comparison is None
    finally:
        ctl.shutdown()


def test_panel_shows_values(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from nbody_core.comparison import RunHistory
    from sonnensystem_app.comparison_panel import ComparisonPanel, sci
    from sonnensystem_app.controller import ComparisonView

    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    panel = ComparisonPanel()
    sent = []
    panel.configChanged.connect(sent.append)
    panel.set_bodies(["Sun", "Earth"], {})
    assert panel.body.currentData() == "Earth"
    panel._toggle()
    assert [c.integrator for c in sent[-1]] == ["EULER", "LEAPFROG"] and sent[-1][0].dt_days == 1.0
    h = RunHistory(np.array([0.0, 10.0]), np.array([0.0, 2e-3]), np.array([[0.0, 0.0], [1.0, 3.2e5]]))
    cv = ComparisonView(names=["Sun", "Earth"], labels=["a", "b"], positions=[np.zeros((2, 3))] * 2,
                        energy_error=[2e-3, 1e-7], deviation_km=[np.array([1.0, 3.2e5])] * 2, errors=["", "Kollision"],
                        histories=[h, h], version=1, started=1)
    panel.update_view(cv)
    assert "2,0·10⁻³" in panel.status[0].text() and "3,2·10⁵ km" in panel.status[0].text()
    assert "abgebrochen" in panel.status[1].text()
    x, y = panel.curves_e[0].getData()
    assert len(x) == 2
    panel.integrators[1].setCurrentIndex(panel.integrators[1].findData("RK4"))   # Wechsel startet neu
    assert sent[-1][1].integrator == "RK4"
    panel._toggle()
    assert sent[-1] is None
    assert sci(4.73e7) == "4,7·10⁷" and sci(0.031) == "0,031"
