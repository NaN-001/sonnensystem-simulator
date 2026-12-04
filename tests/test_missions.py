"""Missionsszenarien (Voyager 1/2, Galileo, Cassini, New Horizons) und die Kurshaltung der Manöver."""
import dataclasses
from pathlib import Path

import numpy as np
import pytest

from nbody_core import AU_KM, CustomBody, Maneuver, Scenario, load_scenario
from nbody_core.constants import AU_PER_DAY_TO_KMS, iso_to_jd, jd_to_iso
from nbody_core.ephemeris import Ephemeris
from nbody_core.forecast import guided_dv
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
DIR = Path(__file__).resolve().parents[1] / "scenarios"
MISSIONS = ["voyager1", "voyager2", "galileo", "cassini", "new_horizons"]


def _load(key: str) -> Scenario:
    return load_scenario(DIR / f"mission_{key}.json")


def _run(sc: Scenario, date: str, step: float | None = None) -> SolarSystemSimulation:
    sim = SolarSystemSimulation(sc, EPH)
    t = iso_to_jd(date) - sc.epoch_jd
    if step:                                   # wie die Oberfläche: viele exakte Halte
        while sim.t + step < t:
            sim.integrate_to(sim.t + step)
    sim.integrate_to(t)
    return sim


def _closest(sc: Scenario, body: str, day: str) -> tuple[float, float]:
    """(Abstand km, Höhe km) der engsten Annäherung an ``body`` im Zwei-Tage-Fenster um ``day``."""
    sim = _run(sc, day)
    sim.integrate_to(sim.t - 1.0)
    _t, d = sim.closest_approach("probe", body, sim.t + 2.0, dt=0.01)
    r = EPH.bodies[body].radius if body in EPH.bodies else 0.0
    return d * AU_KM, (d - r) * AU_KM


def _helio_energy(sc: Scenario, date: str) -> float:
    sim = _run(sc, date)
    r = sim.state("probe") - sim.state("Sun")
    e = 0.5 * float(r[3:] @ r[3:]) - EPH.bodies["Sun"].gm / float(np.linalg.norm(r[:3]))
    return e * AU_PER_DAY_TO_KMS ** 2


@pytest.mark.parametrize("key", MISSIONS)
def test_mission_does_not_depend_on_step_pattern(key):
    """Mehrere nahe Vorbeiflüge verstärken Rundungsunterschiede enorm; die Kurshaltung der Manöver
    hält die Bahn trotzdem unabhängig davon, in welchen Takten die Oberfläche rechnet."""
    sc = _load(key)
    end = jd_to_iso(iso_to_jd(sc.maneuvers[-1].time) + 60.0)
    a, b, c = _run(sc, end), _run(sc, end, 0.37), _run(sc, end, 1.3)
    for other in (b, c):
        assert np.linalg.norm(a.state("probe")[:3] - other.state("probe")[:3]) * AU_KM < 5.0


def test_guidance_is_what_keeps_galileo_on_course():
    sc = _load("galileo")
    raw = dataclasses.replace(sc, maneuvers=[dataclasses.replace(m, guidance=None) for m in sc.maneuvers])
    a, b = _run(raw, "1996-06-27T06:29:00Z"), _run(raw, "1996-06-27T06:29:00Z", 0.37)
    assert np.linalg.norm(a.state("probe")[:3] - b.state("probe")[:3]) * AU_KM > 10_000


def test_voyager2_flybys_match_the_real_ones():
    sc = _load("voyager2")
    assert _closest(sc, "Saturn", "1981-08-26")[1] == pytest.approx(101_000, rel=0.03)
    assert _closest(sc, "Uranus", "1986-01-24")[1] == pytest.approx(81_500, rel=0.03)
    assert 4_000 < _closest(sc, "Neptune", "1989-08-25")[1] < 5_500         # real 4 950 km über den Wolken
    assert _helio_energy(sc, "1979-06-20") < 0 < _helio_energy(sc, "1979-07-30")   # Jupiter: ungebunden
    sim = _run(sc, "2018-11-05")
    assert np.linalg.norm((sim.state("probe") - sim.state("Sun"))[:3]) == pytest.approx(119, abs=1)


def test_voyager1_leaves_the_solar_system_at_jupiter():
    sc = _load("voyager1")
    assert _closest(sc, "Jupiter", "1979-03-05")[0] == pytest.approx(349_000, rel=0.01)
    assert _helio_energy(sc, "1979-02-15") < 0 < _helio_energy(sc, "1979-03-25")


def test_cassini_inner_flybys_and_saturn_orbit():
    sc = _load("cassini")
    assert _closest(sc, "Venus", "1998-04-26")[1] == pytest.approx(284, abs=30)
    assert _closest(sc, "Venus", "1999-06-24")[1] == pytest.approx(623, abs=60)
    assert _closest(sc, "Earth", "1999-08-18")[1] == pytest.approx(1171, abs=80)
    sim = _run(sc, "2004-09-15")                     # nach Einschuss und Anheben: gebunden an Saturn
    assert sim.orbital_elements("probe", "Saturn").e < 1.0


def test_galileo_asteroids_and_jupiter_orbit():
    sc = _load("galileo")
    assert _closest(sc, "gaspra", "1991-10-29")[0] < 2_500
    assert _closest(sc, "ida", "1993-08-28")[0] < 3_000
    sim = _run(sc, "1996-05-01")
    assert sim.orbital_elements("probe", "Jupiter").e < 1.0


def test_new_horizons_is_unbound_from_the_start_and_reaches_arrokoth():
    sc = _load("new_horizons")
    assert _helio_energy(sc, "2006-02-01") > 0
    assert _closest(sc, "arrokoth", "2019-01-01")[0] < 8_000
    assert _closest(sc, "Pluto", "2015-07-14")[0] < 20_000


def test_forecast_shows_the_same_flybys_as_the_simulation():
    sc = _load("cassini")
    sim = SolarSystemSimulation(sc, EPH)
    fc = sim.forecast("probe", iso_to_jd("1999-09-01") - sc.epoch_jd)
    assert (fc.approaches["Earth"].distance * AU_KM) == pytest.approx(_closest(sc, "Earth", "1999-08-18")[0], abs=20)


# ------------------------------------------------------------------ Kurshaltung
def _ship_sim() -> SolarSystemSimulation:
    ship = CustomBody(id="ship", name="Schiff", kind="spacecraft",
                      init={"type": "circularOrbit", "center": "Sun", "altitudeKm": 1.5e8})
    return SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[ship]), EPH)


def test_guided_dv_corrects_small_deviations_only():
    sim = _ship_sim()
    rel = sim.state("ship") - sim.state("Sun")
    gain = np.zeros((3, 6))
    gain[0, 0] = 2.0                                       # km/s je AE in x
    dv = (0.1, 0.0, 0.0)
    assert guided_dv(sim.sim, "ship", "Sun", dv, None) == dv
    small = {"stateAu": list(rel - np.array([1e-5, 0, 0, 0, 0, 0])), "gain": gain.tolist()}    # 1 500 km
    assert guided_dv(sim.sim, "ship", "Sun", dv, small)[0] == pytest.approx(0.1 + 2e-5)
    far = {"stateAu": list(rel - np.array([1e-2, 0, 0, 0, 0, 0])), "gain": gain.tolist()}      # 1,5 Mio. km
    assert guided_dv(sim.sim, "ship", "Sun", dv, far) == dv


def test_guidance_round_trips_and_is_validated():
    g = {"stateAu": [0.0] * 6, "gain": [[0.0] * 6] * 3}
    sc = Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[CustomBody(
        id="ship", name="Schiff", kind="spacecraft", init={"type": "circularOrbit", "center": "Sun", "altitudeKm": 1e8})],
        maneuvers=[Maneuver("ship", "2030-01-02T00:00:00Z", (0.0, 0.0, 0.0), "Sun", guidance=g)])
    assert Scenario.from_dict(sc.to_dict()) == sc
    bad = sc.to_dict()
    bad["maneuvers"][0]["guidance"] = {"stateAu": [0.0] * 5, "gain": []}
    with pytest.raises(ValueError):
        Scenario.from_dict(bad)


def test_full_steps_do_not_skip_maneuvers():
    """Feste Schrittweite ohne exakte Halte (wie die Oberfläche bei Leapfrog): Ein Manöver zwischen
    zwei Takten darf nicht übersprungen werden, wenn ein voller Schritt darüber hinausschießt."""
    sc = load_scenario(DIR / "jupiter_swingby.json")
    m = dataclasses.replace(sc.maneuvers[0], time=jd_to_iso(sc.epoch_jd + 1.05))
    sc = dataclasses.replace(sc, integrator={"type": "LEAPFROG", "dtDays": 0.3}, maneuvers=[m])
    sim = SolarSystemSimulation(sc, EPH)
    for k in range(1, 7):
        sim.integrate_to(0.5 * k, exact=False)
    assert sim.delta_v_used_kms["probe"] > 6.0
