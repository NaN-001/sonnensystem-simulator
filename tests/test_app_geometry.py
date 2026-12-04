"""Tests der Qt-freien Darstellungslogik und des Simulations-Threads."""
import time

import numpy as np
import pytest

from nbody_core import Scenario, load_scenario
from sonnensystem_app.geometry import display_radius, natural_center, scale_distances


@pytest.mark.parametrize("mode", ["komprimiert", "logarithmisch", "linear"])
def test_scaling_keeps_direction_and_order(mode):
    rel = np.array([[0.0, 0, 0], [0.00257, 0, 0], [1.0, 0, 0], [0, 30.0, 0]])
    d = scale_distances(rel, mode)
    assert np.allclose(d[0], 0)
    r = np.linalg.norm(d, axis=1)
    assert r[1] < r[2] < r[3]                       # monoton
    assert d[3, 1] > 0 and abs(d[3, 0]) < 1e-12     # Richtung erhalten


def test_compressed_makes_moon_visible():
    d = scale_distances(np.array([[0.00257, 0, 0], [30.0, 0, 0]]), "komprimiert")
    assert d[1, 0] / d[0, 0] < 200                  # linear wären es > 11 000


def test_display_radius_minimum():
    assert display_radius(np.array([0.0]), 300, "linear", 0.01)[0] == 0.01


def test_natural_center():
    from nbody_core import SolarSystemSimulation
    sim = SolarSystemSimulation(load_scenario("scenarios/hohmann_marsbahn.json"))
    names = sim.names
    state = np.array([[*p.xyz, *p.vxyz] for p in sim.sim.particles])
    gm = np.array([p.m for p in sim.sim.particles])
    c = lambda n: names[natural_center(names, state, gm, names.index(n))]
    assert c("Moon") == "Earth"
    assert c("ship1") == "Earth"                    # im LEO
    assert c("Mars") == "Sun"
    assert natural_center(names, state, gm, names.index("Sun")) == -1


def test_natural_center_moon_hill_sphere_relative_to_planet():
    """Ein Mond hält nur in seiner Hill-Sphäre bezüglich des Planeten (Europa ≈ 13 600 km),
    nicht bezüglich der Sonne (≈ 1,5 Mio. km) – Sonde 1,3 Mio. km von Europa: um Jupiter."""
    from sonnensystem_app.geometry import hill_radii
    au = 1.495978707e8
    names = ["Sun", "Jupiter", "Europa", "probe"]
    pos = np.array([[0, 0, 0], [5.2, 0, 0], [5.2 + 671_000 / au, 0, 0], [5.2 + 1_960_000 / au, 0, 0]])
    state = np.hstack([pos, np.zeros((4, 3))])
    gm = np.array([2.959e-4, 2.825e-7, 7.1e-12, 0.0])
    rh = hill_radii(state, gm)
    assert rh[2] * au == pytest.approx(671_000 * (7.1e-12 / (3 * 2.825e-7)) ** (1 / 3) * 1.0, rel=1e-3)
    assert names[natural_center(names, state, gm, 3)] == "Jupiter"
    assert names[natural_center(names, state, gm, 2)] == "Jupiter"


def test_controller_runs_and_jumps():
    from sonnensystem_app.controller import SimulationController
    ctl = SimulationController()
    ctl.start(Scenario(epoch="2030-01-01T00:00:00Z"))
    try:
        ctl.jump_to(100.0)
        for _ in range(200):
            s = ctl.latest()
            if s and abs(s.t - 100.0) < 1e-9:
                break
            time.sleep(0.02)
        assert s.t == pytest.approx(100.0)
        ctl.set_rate(365.25)
        ctl.set_running(True)
        time.sleep(0.5)
        assert ctl.latest().t > 100.0
        assert ctl.latest().energy_error < 1e-12
    finally:
        ctl.shutdown()


def test_controller_jump_across_maneuver():
    from sonnensystem_app.controller import SimulationController

    def wait_for(ctl, t):
        for _ in range(300):
            s = ctl.latest()
            if s and abs(s.t - t) < 1e-9:
                return s
            time.sleep(0.02)
        raise AssertionError(f"t={ctl.latest().t}, erwartet {t}")

    ctl = SimulationController()
    ctl.start(load_scenario("scenarios/hohmann_marsbahn.json"))   # Manöver bei t = 0
    try:
        ctl.jump_to(100.0)
        s = wait_for(ctl, 100.0)
        assert s.maneuvers_done == [True]
        x_ship = s.state[s.names.index("ship1")].copy()
        ctl.jump_to(-30.0)                         # vor das Manöver (und vor die Epoche)
        s = wait_for(ctl, -30.0)
        assert s.maneuvers_done == [False] and s.alert_id == 0
        ctl.jump_to(100.0)                         # erneut vorwärts: gleiches Ergebnis
        s = wait_for(ctl, 100.0)
        assert np.allclose(s.state[s.names.index("ship1")], x_ship, rtol=0, atol=1e-7)   # ≈ 15 km; IAS15 wählt je Weg andere Schritte
    finally:
        ctl.shutdown()


def test_neighbourhood_radius():
    from nbody_core import SolarSystemSimulation
    from sonnensystem_app.geometry import neighbourhood_radius
    sim = SolarSystemSimulation(load_scenario("scenarios/hohmann_marsbahn.json"))
    names = sim.names
    state = np.array([[*p.xyz, *p.vxyz] for p in sim.sim.particles])
    gm = np.array([p.m for p in sim.sim.particles])
    r = lambda n, hidden=frozenset(): neighbourhood_radius(names, state, gm, names.index(n), hidden)
    assert r("Sun") is None
    assert 0.0030 < r("Earth") < 0.0037                     # Mond (≈ 0,00257 AE) × 1,3
    assert 0.0025 < r("Earth", {"Moon"}) < 0.0040 or r("Earth", {"Moon"}) < 1e-4   # dann Raumschiff
    assert 0.0034 < r("Moon") < 0.0042                      # 1,5 × Abstand Erde–Mond
    assert r("ship1") < 1e-4                                # im LEO: nah an der Erde
    assert 0.001 < r("Mars") < 0.002                        # Hill/5 (Abstand zur Sonne variiert)


def test_dash_polyline_equal_dashes_for_uneven_sampling():
    from sonnensystem_app.geometry import dash_polyline

    # Stützpunkte sehr ungleich verteilt (dicht am Anfang, dann große Sprünge) und mit Knick
    x = np.concatenate([np.linspace(0, 1, 200), [3.0, 7.5, 10.0]])
    pts = np.column_stack([x, np.zeros_like(x), np.zeros_like(x)])
    pts = np.vstack([pts, [[10.0, 4.0, 0.0], [10.0, 10.0, 0.0]]])
    out, lines = dash_polyline(pts, period=1.0)
    cells = lines.reshape(-1, 3)
    assert (cells[:, 0] == 2).all()
    seg = np.linalg.norm(out[cells[:, 2]] - out[cells[:, 1]], axis=1)
    # zusammenhängende Segmente zu Strichen zusammenfassen
    dashes, cur = [], seg[0]
    for k in range(1, len(cells)):
        if cells[k, 1] == cells[k - 1, 2]:
            cur += seg[k]
        else:
            dashes.append(cur)
            cur = seg[k]
    dashes.append(cur)
    assert len(dashes) == 20                                  # Gesamtlänge 20, Strich + Lücke = 1
    assert np.allclose(dashes, 0.5, atol=1e-9)                # auch über den Knick hinweg gleich lang
    assert np.allclose(out[0], pts[0]) and np.allclose(out[-1], pts[-1])


def test_dash_polyline_caps_dash_count():
    from sonnensystem_app.geometry import dash_polyline

    pts = np.array([[0.0, 0, 0], [1e6, 0, 0]])
    out, lines = dash_polyline(pts, period=1.0, max_dashes=100)
    assert len(lines) // 3 == 100
