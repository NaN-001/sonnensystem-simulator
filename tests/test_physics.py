"""Physik-Tests des Kerns (Kriterien aus dem Konzept, Abschnitt Validierung)."""
import math

import numpy as np
import pytest
import rebound

from nbody_core import AU_KM, Ephemeris, Scenario, SolarSystemSimulation, iso_to_jd


@pytest.fixture(scope="module")
def eph():
    return Ephemeris.load()


def test_ephemeris_plausible(eph):
    assert eph.names[0] == "Sun" and len(eph.names) == 21
    i = eph.nearest_index(iso_to_jd("2000-01-01"))
    r_earth = np.linalg.norm(eph.state("Earth", i)[:3] - eph.state("Sun", i)[:3])
    assert 0.98 < r_earth < 1.02
    # Erde–Mond-Abstand 356 000 – 407 000 km
    d_moon = np.linalg.norm(eph.state("Moon", i)[:3] - eph.state("Earth", i)[:3]) * AU_KM
    assert 350_000 < d_moon < 410_000
    # Kleinplaneten: große Halbachsen grob (Ceres 2,77 AE, Eris 68 AE), über 150 Jahre gemittelt
    sun = eph._states["Sun"][:, :3]
    for name, lo, hi in (("Ceres", 2.5, 3.0), ("Vesta", 2.1, 2.6), ("Quaoar", 41, 46), ("Eris", 37, 98)):
        r = np.linalg.norm(eph._states[name][:, :3] - sun, axis=1)
        assert lo < r.min() and r.max() < hi, name


def kepler_position(a, e, M):
    """Analytische Lösung des Zweikörperproblems in der Bahnebene."""
    E = M
    for _ in range(50):
        E -= (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    return np.array([a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)])


def test_two_body_against_kepler():
    """100 Umläufe auf einer Ellipse mit e = 0,3: relativer Fehler < 1e-8."""
    a, e = 1.0, 0.3
    sim = rebound.Simulation()
    sim.G = 1.0
    sim.add(m=1.0)
    sim.add(primary=sim.particles[0], m=0.0, a=a, e=e, M=0.0)
    sim.move_to_com()
    period = 2 * math.pi * a**1.5
    for orbits in (1.37, 100.0):
        sim.integrate(orbits * period, exact_finish_time=1)
        rel = np.array(sim.particles[1].xyz[:2]) - np.array(sim.particles[0].xyz[:2])
        M = 2 * math.pi * (orbits % 1.0)
        assert np.linalg.norm(rel - kepler_position(a, e, M)) / a < 1e-8


def test_energy_conservation_100_years(eph):
    sim = SolarSystemSimulation(Scenario(epoch="2000-01-01"), eph)
    e0 = sim.energy()
    sim.integrate_to(100 * 365.25)
    assert abs((sim.energy() - e0) / e0) < 1e-12


def test_reversibility_50_years(eph):
    sim = SolarSystemSimulation(Scenario(epoch="2000-01-01"), eph)
    start = sim.positions()
    sim.integrate_to(50 * 365.25)
    sim.integrate_to(0.0)
    assert np.max(np.abs(sim.positions() - start)) < 1e-9   # AE, ≈ 150 m


def test_against_horizons_after_10_years(eph):
    """Newton-Modell ohne Asteroiden und Relativität: nach 10 Jahren < 5000 km.

    Gemessen (Start 2000-01-01): Merkur ≈ 1800 km (fehlende Periheldrehung
    der ART), Venus ≈ 900 km, Erde ≈ 600 km, äußere Planeten < 100 km.
    """
    i0 = eph.nearest_index(iso_to_jd("2000-01-01"))
    sim = SolarSystemSimulation(Scenario(epoch="2000-01-01"), eph)
    sim.integrate_to(eph.epochs[i0 + 10] - sim.epoch_jd)
    for name in eph.names:
        err_km = np.linalg.norm(sim.state(name)[:3] - eph.state(name, i0 + 10)[:3]) * AU_KM
        assert err_km < 5000, f"{name}: {err_km:.0f} km"


def test_start_between_epochs_matches_grid(eph):
    """Ein Startdatum zwischen zwei Ephemeriden-Epochen wird korrekt erreicht."""
    a = SolarSystemSimulation(Scenario(epoch="2010-07-01"), eph)
    a.integrate_to(iso_to_jd("2011-01-01") - a.epoch_jd)
    i = eph.nearest_index(iso_to_jd("2011-01-01"))
    err_km = np.linalg.norm(a.state("Earth")[:3] - eph.state("Earth", i)[:3]) * AU_KM
    assert err_km < 200


def test_integrator_switch_keeps_state_and_steps():
    from nbody_core import Scenario, SolarSystemSimulation
    sim = SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z"))
    sim.integrate_to(10.0)
    before = sim.state("Earth").copy()
    sim.set_integrator("WHFAST", 2.0)
    assert sim.integrator == ("WHFAST", 2.0)
    assert sim.scenario.integrator == {"type": "WHFAST", "dtDays": 2.0}
    assert np.allclose(sim.state("Earth"), before)
    sim.integrate_to(10.5, exact=False)               # ein voller Schritt
    assert sim.t == pytest.approx(12.0)
    e0 = sim.energy()
    sim.integrate_to(12.0 + 3650, exact=False)
    assert abs(sim.energy() / e0 - 1) < 1e-6          # symplektisch: beschränkter Fehler
    sim.set_integrator("IAS15")
    assert sim.integrator == ("IAS15", None)
    with pytest.raises(ValueError):
        sim.set_integrator("GIBTSNICHT")


def test_teaching_integrators_in_simulation():
    """Euler und RK4 laufen über NumPy; Euler driftet stark, RK4 kaum, beide treffen t exakt."""
    from nbody_core import Scenario, SolarSystemSimulation
    errs = {}
    for typ in ("EULER", "RK4"):
        sim = SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z",
                                             integrator={"type": typ, "dtDays": 1.0}))
        e0 = sim.energy()
        sim.integrate_to(365.25 * 2)
        assert sim.t == pytest.approx(730.5)
        errs[typ] = abs(sim.energy() / e0 - 1)
        sim.integrate_to(730.7, exact=False)               # ein voller Schritt
        assert sim.t == pytest.approx(731.5)
    assert errs["EULER"] > 1e-4                            # sichtbar schlecht
    assert errs["RK4"] < 1e-6
    assert errs["EULER"] > 1000 * errs["RK4"]
    # Wechsel im laufenden Betrieb: IAS15 -> Euler -> IAS15
    sim = SolarSystemSimulation(Scenario(epoch="2030-01-01T00:00:00Z"))
    sim.integrate_to(10)
    sim.set_integrator("EULER", 0.5)
    sim.integrate_to(20)
    sim.set_integrator("IAS15")
    sim.integrate_to(30)
    assert sim.t == pytest.approx(30)
