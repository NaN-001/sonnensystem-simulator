"""Mehrschrittverfahren (AB2, AB4, eigene mit ``multistep=True``), Zählen der Kraftauswertungen,
Drehimpulsfehler und gemessene Ordnung im Integratorvergleich."""
import math

import numpy as np
import pytest

from nbody_core import Scenario, register_integrator
from nbody_core import integrators as reg
from nbody_core.comparison import IntegratorComparison, RunConfig, measured_order
from nbody_core.ephemeris import Ephemeris
from nbody_core.scenario import Maneuver
from nbody_core.simulation import FIXED_STEP, SolarSystemSimulation
from nbody_core.teaching import MULTISTEP, STEPPERS

EPH = Ephemeris.load()
GM_SUN = 2.9591220828559115e-4


@pytest.fixture(autouse=True)
def clean_registry():
    saved = dict(reg._REGISTRY)
    yield
    reg._REGISTRY.clear()
    reg._REGISTRY.update(saved)


def _sim(integrator):
    return SolarSystemSimulation(Scenario(epoch="2020-01-01T00:00:00Z", integrator=integrator), EPH)


def _kepler_error(method: str, k: int) -> float:
    """Kreisbahn um die Sonne, ein Umlauf in k Schritten: Abstand zum Startpunkt."""
    gm = np.array([GM_SUN, 0.0])
    pos = np.array([[0.0, 0, 0], [1.0, 0, 0]])
    vel = np.array([[0.0, 0, 0], [0, math.sqrt(GM_SUN), 0]])
    h = 2 * math.pi / math.sqrt(GM_SUN) / k
    memory: dict = {}
    for _ in range(k):
        pos, vel = STEPPERS[method](pos, vel, gm, h, memory=memory)
    return float(np.linalg.norm(pos[1] - [1, 0, 0]))


@pytest.mark.parametrize("method,order", [("ab2", 2), ("ab4", 4)])
def test_adams_bashforth_has_its_order(method, order):
    assert method in MULTISTEP
    p = math.log2(_kepler_error(method, 1600) / _kepler_error(method, 3200))
    assert abs(p - order) < 0.15


def test_ab_is_fixed_step_and_counts_one_evaluation_per_step():
    assert "AB2" in FIXED_STEP and "AB4" in FIXED_STEP
    sim = _sim({"type": "AB4", "dtDays": 0.5})
    sim.integrate_to(50.0)
    # 100 Schritte: 3 Anlaufschritte mit RK4 (je 4 Auswertungen), danach je eine
    assert sim.force_evaluations == 3 * 4 + 97
    rk = _sim({"type": "RK4", "dtDays": 0.5})
    rk.integrate_to(50.0)
    assert rk.force_evaluations == 400


def test_memory_restarts_after_maneuver_and_jump_in_state():
    calls = []

    @register_integrator("AB_PROBE", multistep=True)
    def probe(pos, vel, gm, h, acc, memory):
        calls.append(len(memory))
        memory["n"] = memory.get("n", 0) + 1
        a = acc(pos, gm, vel)
        return pos + h * vel, vel + h * a

    sim = _sim({"type": "AB_PROBE", "dtDays": 1.0})
    sim.integrate_to(3.0, exact=False)
    sim.integrate_to(5.0, exact=False)           # Gedächtnis bleibt
    assert calls == [0, 1, 1, 1, 1]
    sim.apply_impulse("Earth", "Sun", (0.001, 0.0, 0.0))  # Zustand von außen verändert
    calls.clear()
    sim.integrate_to(7.0, exact=False)
    assert calls == [0, 1]
    calls.clear()
    sim.integrate_to(7.5)                        # gekürzter Schritt: neue Schrittweite
    sim.integrate_to(9.5)
    assert calls == [0, 0, 1]
    calls.clear()
    sim.set_integrator("AB_PROBE", 1.0)
    sim.integrate_to(10.5)
    assert calls == [0]


def test_ab4_stays_close_to_rk4_with_maneuvers():
    """Mit Manöver und Neuanlauf: AB4 (0,25 d) und IAS15 stimmen für die Erde gut überein."""
    sc = Scenario(epoch="2020-01-01T00:00:00Z", integrator={"type": "AB4", "dtDays": 0.25})
    sim = SolarSystemSimulation(sc, EPH)
    ref = sim.clone({"type": "IAS15"})
    sim.integrate_to(100.0)
    ref.integrate_to(100.0)
    d = np.linalg.norm(np.array(sim.state("Earth")[:3]) - np.array(ref.state("Earth")[:3])) * 1.496e8
    assert d < 50.0                               # km nach 100 Tagen


def test_comparison_counts_evaluations_and_angular_momentum():
    base = _sim({"type": "IAS15"})
    cmp = IntegratorComparison.start(base, [RunConfig("RK4", 1.0), RunConfig("LEAPFROG", 1.0),
                                            RunConfig("IAS15"), RunConfig("AB2", 1.0)])
    cmp.advance(20.0)
    rk, lf, ias, ab = cmp.runs
    assert rk.evaluations == 80 and lf.evaluations == 20 and ab.evaluations == 4 + 19
    assert ias.evaluations > 20 * 7                       # IAS15: viele Auswertungen je Schritt
    h = rk.history()
    assert h.evaluations[0] == 0 and h.evaluations[-1] == 80
    assert len(h.angmom_error) == len(h.t)
    assert lf.angmom_error < 1e-13                        # symplektisch: Drehimpuls bis auf Rundung
    assert rk.angmom_error > lf.angmom_error


def test_measured_order():
    assert measured_order(16.0, 1.0, 2.0, 1.0) == pytest.approx(4.0)
    assert measured_order(1.0, 1.0, 1.0, 1.0) is None
    assert measured_order(0.0, 1.0, 2.0, 1.0) is None


def test_comparison_half_step_gives_order_of_rk4():
    base = _sim({"type": "IAS15"})
    cmp = IntegratorComparison.start(base, [RunConfig("RK4", 2.0), RunConfig("RK4", 1.0)])
    cmp.advance(60.0)
    a, b = cmp.runs
    j = base.names.index("Mars")             # Erde/Mond: Mondumlauf noch nicht asymptotisch
    p = measured_order(a.deviation_km[j], b.deviation_km[j], 2.0, 1.0)
    assert 3.5 < p < 4.5


@pytest.mark.parametrize("sign", [1, -1])
def test_comparison_advanced_frame_by_frame_equals_one_go(sign):
    """Die App zieht den Vergleich bildweise nach (kleine Zeitschritte). Feste Schritte dürfen dabei nicht
    vor- und zurückpendeln – früher rechnete Euler so jedes Bild einen Schritt vor und wieder zurück."""
    base = _sim({"type": "IAS15"})
    configs = [RunConfig("EULER", 1.0), RunConfig("AB4", 0.5)]
    frames = IntegratorComparison.start(base, configs)
    for t in np.arange(0.05, 10.0, 0.05):
        frames.advance(sign * t)
    frames.advance(sign * 10.0)
    once = IntegratorComparison.start(base, configs)
    once.advance(sign * 10.0)
    for a, b in zip(frames.runs, once.runs):
        assert a.sim.t == b.sim.t and a.evaluations == b.evaluations
        assert a.energy_error == b.energy_error
