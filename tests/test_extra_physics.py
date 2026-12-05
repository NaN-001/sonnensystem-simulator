"""Zusatzphysik: Relativität, Abplattung, große Monde als eigene Körper (physics.py)."""
import math

import numpy as np
import pytest

from nbody_core import AU_KM, CustomBody, Scenario
from nbody_core.ephemeris import MOONS, Ephemeris
from nbody_core.physics import ExtraForces, forces_of, gr_precession_arcsec_per_century
from nbody_core.scenario import ScenarioError
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()


def _sim(epoch="2010-01-01T00:00:00Z", **physics) -> SolarSystemSimulation:
    return SolarSystemSimulation(Scenario(epoch=epoch, physics=physics), EPH)


def _random_system(n=12, seed=1):
    rng = np.random.default_rng(seed)
    names = ["Sun", "Earth", "Jupiter", "Saturn"] + [f"k{i}" for i in range(n - 4)]
    pos = rng.normal(size=(n, 3)) * 0.01
    vel = rng.normal(size=(n, 3)) * 0.01
    gm = np.abs(rng.normal(size=n)) * 1e-6
    gm[0] = 3e-4
    gm[-2:] = 0.0                                          # Testteilchen
    return names, pos, vel, gm


def test_oblateness_is_minus_gradient_of_potential():
    names, pos, _vel, gm = _random_system()
    f = ExtraForces(names, relativity=False, oblateness=True)
    acc = f.accelerations(pos, gm)
    h = 1e-7
    for i in (1, 2, 5, 10):
        for c in range(3):
            p1, p2 = pos.copy(), pos.copy()
            p1[i, c] += h
            p2[i, c] -= h
            grad = (f.potential(p1, gm) - f.potential(p2, gm)) / (2 * h)
            if gm[i] > 0:
                assert -grad / gm[i] == pytest.approx(acc[i, c], rel=1e-5, abs=1e-12 * abs(acc).max())


def test_extra_forces_conserve_momentum():
    names, pos, vel, gm = _random_system()
    acc = ExtraForces(names, relativity=True, oblateness=True).accelerations(pos, gm, vel)
    assert np.abs((gm[:, None] * acc).sum(axis=0)).max() < 1e-12 * np.abs(gm[:, None] * acc).max()


def test_relativity_reproduces_jpl_orbits():
    """Mit 1PN-Relativität folgen Merkur und Erde der DE440 viel genauer als rein Newtonsch."""
    err = {}
    for gr in (False, True):
        sim = _sim("2000-01-01T00:00:00Z", relativity=gr)
        k = EPH.nearest_index(sim.epoch_jd) + 120                     # 10 Jahre
        sim.integrate_to(EPH.epochs[k] - sim.epoch_jd)
        err[gr] = {b: np.linalg.norm(sim.state(b)[:3] - EPH.state(b, k)[:3]) * AU_KM for b in ("Mercury", "Earth")}
    assert err[True]["Mercury"] < 50 and err[True]["Earth"] < 50
    assert err[False]["Mercury"] > 1000


def test_compiled_forces_match_numpy():
    sim = _sim(moons=True, relativity=True, oblateness=True)
    f = sim.forces
    if not f.compiled:
        pytest.skip("C-Fassung nicht übersetzt (tools/build_forces.py)")
    s = sim.sim
    gm = np.array([p.m for p in s.particles])
    # C-Fassung auf ein Nullfeld anwenden und mit NumPy vergleichen
    import ctypes
    from nbody_core import physics
    p = physics._particles(s)
    p["ax"] = 0.0
    p["ay"] = 0.0
    p["az"] = 0.0
    physics._library().nbx_forces(ctypes.byref(s))
    c_acc = np.stack([p["ax"], p["ay"], p["az"]], axis=1)
    pos = np.stack([p["x"], p["y"], p["z"]], axis=1)
    vel = np.stack([p["vx"], p["vy"], p["vz"]], axis=1)
    np.testing.assert_allclose(c_acc, f.accelerations(pos, gm, vel), rtol=1e-12, atol=1e-30)


def test_mercury_perihelion_advances_43_arcsec_per_century():
    out = {}
    for gr in (False, True):
        sim = _sim("2000-01-01T00:00:00Z", relativity=gr)
        sim.integrate_to(50 * 365.25)
        ps = sim.sim.particles
        out[gr] = ps["Mercury"].orbit(primary=ps["Sun"])
    advance = math.degrees(out[True].pomega - out[False].pomega) * 3600 * 2      # je Jahrhundert
    o = out[True]
    assert advance == pytest.approx(gr_precession_arcsec_per_century(o.a, o.e, EPH.bodies["Sun"].gm, o.P), rel=0.02)
    assert advance == pytest.approx(43.0, abs=1.0)


@pytest.mark.parametrize("phys", [{"relativity": True}, {"oblateness": True},
                                  {"moons": True, "relativity": True, "oblateness": True}])
def test_energy_including_extra_potentials_is_conserved(phys):
    sim = _sim(**phys)
    e0 = sim.energy()
    sim.integrate_to(365.25)
    # Die 1PN-Näherung (Testteilchen im Feld der Sonne) erhält die Energie nur bis auf Glieder der
    # Ordnung m/M☉ · v²/c² (≈ 1e-12); ohne Relativität bleibt es bei der Rechengenauigkeit.
    assert abs(sim.energy() / e0 - 1) < (1e-11 if phys.get("relativity") else 1e-13)


def test_big_moons_follow_jpl_only_with_oblateness():
    """Ohne J₂ präzedieren die Bahnen der galileischen Monde nicht richtig: Io liegt nach einem halben
    Jahr Hunderttausende km daneben; mit Abplattung stimmen die Monde auf wenige 100 km."""
    errors = {}
    for obl in (False, True):
        sim = _sim(moons=True, oblateness=obl)
        i0 = EPH.nearest_index(sim.epoch_jd)
        sim.integrate_to(EPH.epochs[i0 + 6] - sim.epoch_jd)
        errors[obl] = {}
        for m in MOONS:
            planet = EPH.moons[m].planet
            rel = sim.state(m) - sim.state(planet)
            ref = EPH.state(m, i0 + 6) - EPH.state(f"{planet}:center", i0 + 6)
            errors[obl][m] = np.linalg.norm(rel[:3] - ref[:3]) * AU_KM
    assert errors[False]["Io"] > 100_000
    for m in ("Io", "Europa", "Ganymede", "Callisto", "Titania", "Triton"):
        assert errors[True][m] < 500, (m, errors[True][m])
    assert max(errors[True].values()) < 3_000


def test_moons_are_bodies_and_planets_are_planets():
    sim = _sim(moons=True)
    assert set(MOONS) <= set(sim.names)
    jup = EPH.bodies["Jupiter"].gm - sum(EPH.moons[m].gm for m in ("Io", "Europa", "Ganymede", "Callisto"))
    assert sim.sim.particles["Jupiter"].m == pytest.approx(jup)
    # Schwerpunkt Jupiter + Monde = Systemschwerpunkt aus DE440
    ps = sim.sim.particles
    names = ["Jupiter", "Io", "Europa", "Ganymede", "Callisto"]
    com = sum(ps[n].m * np.array(ps[n].xyz) for n in names) / sum(ps[n].m for n in names)
    ref = _sim().sim.particles["Jupiter"].xyz
    assert np.linalg.norm(com - ref) * AU_KM < 50
    assert _sim().names == list(EPH.names)                    # ohne Monde wie bisher


def test_sun_synchronous_orbit_precesses_one_degree_per_day():
    """J₂ der Erde dreht die Bahnebene: dΩ/dt = −3/2 n J₂ (R/a)² cos i. Bei 700 km Höhe und
    i ≈ 98,2° gegen den Äquator folgt die Bahnebene der Sonne (+0,9856°/Tag) – sonnensynchron."""
    from nbody_core.physics import OBLATENESS

    ob = OBLATENESS["Earth"]
    k = ob.pole
    a_km = 6378.137 + 700.0
    gm_earth = 398600.435507
    n = math.sqrt(gm_earth / a_km ** 3) * 86400                                 # rad/Tag
    cos_i = -0.9856 * math.pi / 180 / (1.5 * n * ob.j2 * (ob.radius_km / a_km) ** 2)
    inc = math.acos(cos_i)
    # Bahnebene: Normale um den Erdpol gekippt; Startzustand als Zustandsvektor relativ zur Erde
    e1 = np.cross(k, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(k, e1)
    node = e1
    h = math.cos(inc) * k - math.sin(inc) * np.cross(k, node)
    h /= np.linalg.norm(h)
    v_dir = np.cross(h, node)
    r_au = a_km / AU_KM
    v = math.sqrt(gm_earth / a_km) * 86400 / AU_KM
    ship = CustomBody(id="sat", name="Satellit", kind="spacecraft",
                      init={"type": "stateVector", "center": "Earth", "positionAu": list(node * r_au),
                            "velocityAuPerDay": list(v_dir * v)})
    rates = {}
    for obl in (False, True):
        sim = SolarSystemSimulation(Scenario(epoch="2030-03-01T00:00:00Z", custom_bodies=[ship],
                                             physics={"oblateness": obl}), EPH)

        def node_angle(sim=sim):
            rel = sim.state("sat") - sim.state("Earth")
            hh = np.cross(rel[:3], rel[3:])
            nvec = np.cross(k, hh)
            return math.atan2(nvec @ e2, nvec @ e1)

        a0 = node_angle()
        sim.integrate_to(2.0)
        rates[obl] = math.degrees((node_angle() - a0 + math.pi) % (2 * math.pi) - math.pi) / 2.0
    assert abs(rates[False]) < 0.01
    assert rates[True] == pytest.approx(0.9856, abs=0.03)


def test_copies_keep_the_extra_forces():
    sim = _sim(relativity=True, oblateness=True)
    assert forces_of(sim.sim) is sim.forces
    from nbody_core.forecast import copy_simulation
    c = copy_simulation(sim.sim)
    assert forces_of(c) is sim.forces
    clone = sim.clone()
    for s in (sim, clone):
        s.integrate_to(100.0)
    assert np.allclose(sim.state("Mercury"), clone.state("Mercury"), rtol=0, atol=1e-14)


def test_teaching_integrators_include_extra_forces():
    a = SolarSystemSimulation(Scenario(epoch="2010-01-01T00:00:00Z", integrator={"type": "RK4", "dtDays": 0.5},
                                       physics={"relativity": True}), EPH)
    b = SolarSystemSimulation(Scenario(epoch="2010-01-01T00:00:00Z", integrator={"type": "RK4", "dtDays": 0.5}), EPH)
    for s in (a, b):
        s.integrate_to(400.0)
    pa = a.sim.particles["Mercury"].orbit(primary=a.sim.particles["Sun"]).pomega
    pb = b.sim.particles["Mercury"].orbit(primary=b.sim.particles["Sun"]).pomega
    assert math.degrees(pa - pb) * 3600 == pytest.approx(43.0 * 400 / 36525, rel=0.3)


def test_physics_round_trip_and_validation():
    sc = Scenario(epoch="2030-01-01T00:00:00Z", physics={"moons": True, "oblateness": True})
    assert Scenario.from_dict(sc.to_dict()) == sc
    assert "physics" not in Scenario(epoch="2030-01-01T00:00:00Z").to_dict()
    with pytest.raises(ScenarioError):
        Scenario(epoch="2030-01-01T00:00:00Z", physics={"tides": True}).validate()
    probe = CustomBody(id="p", name="P", kind="spacecraft",
                       init={"type": "circularOrbit", "center": "Titan", "altitudeKm": 1000})
    with pytest.raises(ScenarioError):                         # Titan nur mit echten Monden
        Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[probe]).validate()
    sim = SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[probe],
                                         physics={"moons": True}), EPH)
    el = sim.orbital_elements("p", "Titan")
    assert el.a * AU_KM == pytest.approx(2574.76 + 1000, rel=1e-6)


def test_inclination_relative_to_the_equator():
    """Cape Canaveral: 28,5° gegen den Erdäquator (nicht gegen die Ekliptik); Knoten = RAAN."""
    from nbody_core.physics import equator_frame

    ship = CustomBody(id="s", name="S", kind="spacecraft",
                      init={"type": "circularOrbit", "center": "Earth", "altitudeKm": 400.0, "reference": "equator",
                            "inclinationDeg": 28.5, "ascendingNodeDeg": 90.0, "longitudeDeg": 0.0})
    sim = SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[ship]), EPH)
    rel = sim.state("s") - sim.state("Earth")
    h = np.cross(rel[:3], rel[3:])
    h /= np.linalg.norm(h)
    eq = equator_frame("Earth")
    assert math.degrees(math.acos(h @ eq[:, 2])) == pytest.approx(28.5, abs=1e-9)
    node = np.cross(eq[:, 2], h)
    assert math.degrees(math.atan2(node @ eq[:, 1], node @ eq[:, 0])) == pytest.approx(90.0, abs=1e-9)
    assert np.linalg.norm(rel[:3]) * AU_KM == pytest.approx(6371.0 + 400.0, rel=1e-9)
    # Erdäquator im Ekliptiksystem: um die Schiefe der Ekliptik gekippt
    assert math.degrees(math.acos(eq[2, 2])) == pytest.approx(23.4392911, abs=1e-6)
    with pytest.raises(ScenarioError):
        Scenario(epoch="2030-01-01T00:00:00Z", custom_bodies=[CustomBody(
            id="s", name="S", kind="spacecraft",
            init={"type": "circularOrbit", "center": "Earth", "altitudeKm": 400.0, "reference": "galactic"})]).validate()
