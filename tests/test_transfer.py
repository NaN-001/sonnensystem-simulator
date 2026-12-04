"""Hohmann-Hilfe des Startassistenten: Lehrbuchwerte, Startfenster, Schießverfahren."""
import math

import pytest

from nbody_core import AU_KM, CustomBody, Scenario, iso_to_jd, jd_to_iso
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import SolarSystemSimulation
from nbody_core.transfer import aim, departure_longitude, hohmann, next_window, phase_angle

EPH = Ephemeris.load()
SHIP = CustomBody(id="s", name="s", kind="spacecraft",
                  init={"type": "circularOrbit", "center": "Earth", "altitudeKm": 300.0,
                        "inclinationDeg": 0.0, "longitudeDeg": 0.0},
                  dry_mass_kg=5000, fuel_kg=15000, isp_s=450)
R_PARK = (EPH.bodies["Earth"].radius * AU_KM + 300) / AU_KM


def _plan(epoch, target):
    sim = SolarSystemSimulation(Scenario(epoch=epoch, custom_bodies=[SHIP]), EPH)
    earth = sim.state("Earth") - sim.state("Sun")
    tgt = sim.state(target) - sim.state("Sun")
    return sim, earth, tgt, hohmann(target, earth, tgt, EPH.bodies["Sun"].gm, EPH.bodies["Earth"].gm, R_PARK)


def test_textbook_values():
    _sim, _e, _t, mars = _plan("2026-12-03", "Mars")
    assert mars.delta_v == pytest.approx(3.59, abs=0.02)      # Notebook 03 / Lehrbuch
    assert mars.tof == pytest.approx(259, abs=2)
    assert mars.phase == pytest.approx(44.3, abs=0.5)
    _sim, _e, _t, venus = _plan("2026-12-03", "Venus")
    assert venus.inner and venus.phase == pytest.approx(-54, abs=1)
    _sim, _e, _t, jup = _plan("2026-12-03", "Jupiter")
    assert jup.phase == pytest.approx(97, abs=1.5) and jup.delta_v == pytest.approx(6.3, abs=0.05)


def test_next_window_and_departure_point():
    sim, earth, mars, plan = _plan("2026-10-01", "Mars")
    w = next_window(earth, mars, EPH.bodies["Sun"].gm, plan.phase)
    assert jd_to_iso(sim.epoch_jd + w)[:7] == "2026-12"          # Mars-Startfenster Ende 2026
    sim2, e2, m2, _ = _plan(jd_to_iso(sim.epoch_jd + w), "Mars")
    assert phase_angle(e2, m2) == pytest.approx(plan.phase, abs=0.5)
    # Asymptote der Fluchthyperbel: um ν∞ vor der Richtung der Erdbewegung
    theta = departure_longitude(e2[3:], plan, EPH.bodies["Earth"].gm, R_PARK)
    v_dir = math.degrees(math.atan2(e2[4], e2[3]))
    assert (v_dir - theta) % 360 == pytest.approx(math.degrees(math.acos(-1 / (1 + R_PARK * (plan.v_inf / AU_KM * 86400) ** 2
                                                                                  / EPH.bodies["Earth"].gm))), abs=1e-6)


def test_aim_hits_mars_at_500_km():
    epoch = "2028-12-12T19:49:58Z"
    _sim, _e, _t, plan = _plan(epoch, "Mars")
    goal = (EPH.bodies["Mars"].radius * AU_KM + 500) / AU_KM

    def make(dt):
        return SolarSystemSimulation(Scenario(epoch=jd_to_iso(iso_to_jd(epoch) + dt), custom_bodies=[SHIP]), EPH)

    r = aim(make, "s", "Mars", plan, R_PARK, goal, 1.6 * plan.tof, max_evaluations=200)
    assert r.success
    assert abs(r.distance - goal) * AU_KM < 25
    assert 3.6 < math.hypot(r.prograde, r.normal) < 3.75          # kaum mehr als Lehrbuch (Notebook: 3,677)
