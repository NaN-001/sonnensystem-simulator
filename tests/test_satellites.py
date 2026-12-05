"""Große Planetenmonde: Bahnmodell gegen JPL Horizons, Schwerpunkt, Schnappschuss."""
import math

import numpy as np
import pytest

from nbody_core import Scenario
from nbody_core.constants import AU_KM
from nbody_core.simulation import SolarSystemSimulation
from sonnensystem_app import satellites
from sonnensystem_app.controller import SimulationController, add_satellites

SATS = {s.name: s for s in satellites.load()}

# JPL Horizons, planetenzentrisch, Ekliptik J2000, km – 2030-01-01 0h TDB (außerhalb der Epoche 2000)
HORIZONS_2030 = {
    "Phobos": (2461544.5, (7.907184686519715E+03, -3.140634862074591E+03, -4.096092681961876E+03)),
    "Io": (2461544.5, (3.199207501535755E+04, 4.213159131830396E+05, 1.575933493551560E+04)),
    "Mimas": (2461544.5, (1.394374650490188E+05, 1.076117145156280E+05, -6.859731584938368E+04)),
    "Titan": (2461544.5, (-1.249224852379889E+06, 1.218182470977106E+05, 6.142874845062494E+04)),
    "Iapetus": (2461544.5, (-2.114579759612962E+06, -2.763370089643569E+06, 1.058827063713095E+06)),
    "Miranda": (2461544.5, (3.257782760864193E+04, 6.405705995105862E+03, 1.253472261127809E+05)),
    "Titania": (2461544.5, (2.825470385599725E+05, -1.555470492169651E+04, 3.320941646965232E+05)),
    "Triton": (2461544.5, (1.859135545771929E+05, -1.299022822834742E+05, -2.728435191159195E+05)),
    "Charon": (2461544.5, (1.026241487698867E+04, 1.530661772593665E+04, 6.653171820466849E+03)),
}


def test_data_complete():
    assert len(SATS) == 20
    assert satellites.GERMAN_NAMES["Ganymede"] == "Ganymed"
    assert satellites.GERMAN_NAMES["Callisto"] == "Kallisto"
    assert {s.planet for s in SATS.values()} == {"Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"}


@pytest.mark.parametrize("name", sorted(HORIZONS_2030))
def test_position_matches_horizons(name):
    jd, ref = HORIZONS_2030[name]
    ref = np.array(ref)
    model = SATS[name].state(jd)[:3] * AU_KM
    ang = math.degrees(math.acos(np.clip(ref @ model / np.linalg.norm(ref) / np.linalg.norm(model), -1, 1)))
    assert ang < 8.0, f"{name}: {ang:.1f}°"
    assert abs(np.linalg.norm(model) / np.linalg.norm(ref) - 1) < 0.05


def test_retrograde_triton_and_uranus_frame():
    """Triton läuft rückläufig; die Uranusmonde umlaufen Uranus im Sinn seiner Drehung."""
    from sonnensystem_app.orientation import spin_axis

    jd = 2461000.5
    for name, sign in (("Triton", -1), ("Ariel", 1), ("Io", 1)):
        st = SATS[name].state(jd)
        h = np.cross(st[:3], st[3:])
        planet = SATS[name].planet
        assert np.sign(h @ spin_axis(planet, jd)) == sign, name


def test_velocity_consistent_with_position():
    s = SATS["Titan"]
    jd, dt = 2461000.5, 1e-3
    v_num = (s.state(jd + dt)[:3] - s.state(jd - dt)[:3]) / (2 * dt)
    assert np.allclose(v_num, s.state(jd)[3:], rtol=1e-3)


def test_orbit_points_contain_current_position():
    s = SATS["Iapetus"]
    jd = 2460000.5
    pts = s.orbit_points(jd, n=2000)
    d = np.min(np.linalg.norm(pts - s.state(jd)[:3], axis=1))
    assert d < 2e-3 * s.a


def test_place_system_keeps_barycenter():
    group = [SATS["Charon"]]
    bary = np.array([30.0, -5.0, 1.0, 1e-3, 2e-3, 0.0])
    gm_sys = 975.5 * 86400.0 ** 2 / AU_KM ** 3
    planet, moons = satellites.place_system(bary, gm_sys, group, 2461000.5)
    gm_p = gm_sys - group[0].gm
    com = (gm_p * planet + group[0].gm * moons[0]) / gm_sys
    assert np.allclose(com, bary, atol=1e-15)
    # Schwerpunkt Pluto–Charon liegt außerhalb von Pluto (≈ 2100 km vom Zentrum)
    assert np.linalg.norm(planet[:3] - bary[:3]) * AU_KM > 1500


def test_snapshot_gets_moons():
    c = SimulationController(satellites=list(SATS.values()))
    sim = SolarSystemSimulation(Scenario(epoch="2026-12-03", name="t"), c.ephemeris)
    snap = c._make_snapshot(sim, sim.energy(), False, 1, 1.0, 0.0, 0, "")
    n0, gm0 = len(snap.names), snap.gm.sum()
    add_satellites(snap, list(SATS.values()))
    assert len(snap.names) == n0 + 20 == len(snap.kinds) == len(snap.state) == len(snap.gm) == len(snap.radius)
    assert snap.parents["Titan"] == "Saturn" and snap.kinds[snap.names.index("Titan")] == "moon"
    assert snap.gm.sum() == pytest.approx(gm0, rel=1e-14)      # Gesamtmasse unverändert
    from sonnensystem_app.geometry import natural_center
    i = snap.names.index("Ganymede")
    assert snap.names[natural_center(snap.names, snap.state, snap.gm, i)] == "Jupiter"


def test_synchronous_rotation_faces_planet():
    from sonnensystem_app.orientation import synchronous_rotation

    jd = 2461000.5
    for name in ("Io", "Iapetus", "Triton", "Ariel", "Charon"):
        st = SATS[name].state(jd)
        R = synchronous_rotation(st, SATS[name].planet)
        assert np.allclose(R.T @ R, np.eye(3), atol=1e-12) and np.linalg.det(R) > 0
        # Nullmeridian (x) zeigt zum Planeten (bis auf die Bahnneigung gegen den Pol)
        assert R[:, 0] @ (-st[:3] / np.linalg.norm(st[:3])) > 0.99, name
    # Iapetus: vorauslaufende (dunkle) Halbkugel liegt bei 90° West = −y
    st = SATS["Iapetus"].state(jd)
    R = synchronous_rotation(st, "Saturn")
    assert -R[:, 1] @ (st[3:] / np.linalg.norm(st[3:])) > 0.99


def test_snapshot_with_real_moons():
    """Physik „moons“: 13 Monde sind echte Körper; die übrigen 7 bleiben kinematisch, nichts doppelt."""
    c = SimulationController(satellites=list(SATS.values()))
    sim = SolarSystemSimulation(Scenario(epoch="2026-12-03", name="t", physics={"moons": True}), c.ephemeris)
    snap = c._make_snapshot(sim, sim.energy(), False, 1, 1.0, 0.0, 0, "")
    assert len(snap.real_moons) == 13 and snap.parents["Io"] == "Jupiter"
    assert snap.kinds[snap.names.index("Titan")] == "moon"
    titan = snap.state[snap.names.index("Titan")].copy()
    add_satellites(snap, list(SATS.values()))
    assert len(snap.names) == len(set(snap.names)) == len(snap.state)
    assert set(snap.parents) == set(SATS) and "Mimas" not in snap.real_moons
    assert np.allclose(snap.state[snap.names.index("Titan")], titan)   # echter Mond unverändert
    from sonnensystem_app.geometry import natural_center
    i = snap.names.index("Callisto")
    assert snap.names[natural_center(snap.names, snap.state, snap.gm, i)] == "Jupiter"
