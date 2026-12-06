"""Lambert-Löser, Porkchop und Einschwenken (Meilenstein 5)."""
import numpy as np

from nbody_core import AU_KM
from nbody_core.ephemeris import Ephemeris
from nbody_core.kepler import propagate
from nbody_core.lambert import escape_dv, helio_state, lambert, porkchop

EPH = Ephemeris.load()


def test_curtis_example_5_2():
    """Curtis, Orbital Mechanics, Beispiel 5.2 (Erdbahn, km und s)."""
    v1, v2, ok = lambert([5000.0, 10000.0, 2100.0], [-14600.0, 2500.0, 7000.0], 3600.0, 398600.0)
    assert ok
    assert np.allclose(v1, [-5.9925, 1.9254, 3.2456], atol=2e-4)
    assert np.allclose(v2, [-3.3125, -4.1966, -0.38529], atol=2e-4)


def test_lambert_solution_reaches_the_target_vectorized():
    rng = np.random.default_rng(1)
    mu = EPH.bodies["Sun"].gm
    r1 = rng.normal(size=(50, 3)) * [1.0, 1.0, 0.1]
    r2 = rng.normal(size=(50, 3)) * [1.5, 1.5, 0.1]
    tof = rng.uniform(60, 500, size=50)
    v1, v2, ok = lambert(r1, r2, tof, mu)
    assert ok.mean() > 0.9
    checked = 0
    for k in np.nonzero(ok)[0]:
        if 2 / np.linalg.norm(r1[k]) - v1[k] @ v1[k] / mu <= 0:      # Hyperbel: propagate kann nur Ellipsen
            continue
        checked += 1
        s = propagate(np.r_[r1[k], v1[k]], mu, tof[k])
        assert np.linalg.norm(s[:3] - r2[k]) < 1e-8 * np.linalg.norm(r2[k])
        assert np.allclose(s[3:], v2[k], rtol=1e-6, atol=1e-10)
    assert checked > 30


def test_escape_dv_matches_textbook():
    """LEO 300 km, v∞ = 2,94 km/s (Mars-Hohmann): Δv ≈ 3,59 km/s."""
    r = (6378.137 + 300) / AU_KM
    assert abs(float(escape_dv(2.94, EPH.bodies["Earth"].gm, r)) - 3.59) < 0.02


def test_mars_porkchop_2028_minimum_is_plausible():
    """Startfenster Ende 2028: Minimum des Gesamt-Δv (Abflug aus 300 km, Kreisbahn in 300 km um Mars)
    bei etwa 3,6 + 2,1 km/s, Flugzeit 6–11 Monate."""
    r_park = (6378.137 + 300) / AU_KM
    r_cap = (3389.5 + 300) / AU_KM
    jd0 = 2461900.5                                                # 2028-05-11
    pc = porkchop(EPH, "Mars", jd0 + np.arange(0, 360, 4.0), np.arange(120, 400, 5.0), r_park, r_cap)
    i, j = pc.best()
    assert 3.4 < pc.dv_dep[i, j] < 4.0 and 1.9 < pc.dv_arr[i, j] < 3.0
    assert 150 < pc.tof[i] < 340


def test_helio_state_follows_ephemeris():
    """Kepler-Fortschreibung zwischen zwei Monats-Epochen trifft die nächste Epoche auf ≈ 1000 km."""
    i = len(EPH.epochs) // 2
    dt = EPH.epochs[i + 1] - EPH.epochs[i]
    s = helio_state(EPH, "Mars", EPH.epochs[i] + 0.49 * dt)        # noch von Epoche i aus
    from nbody_core.lambert import propagate as prop
    back = prop(EPH.state("Mars", i + 1) - EPH.state("Sun", i + 1), EPH.bodies["Sun"].gm + EPH.bodies["Mars"].gm, -0.51 * dt)
    assert np.linalg.norm(s[:3] - back[:3]) * AU_KM < 2000


def test_porkchop_aim_and_capture_put_a_ship_into_mars_orbit():
    """Meilenstein 5, Abnahme: bester Porkchop-Punkt (Mars 2028) → geneigte Parkbahn → Feinabstimmung im
    N-Körper-Modell → Einschwenk-Manöver im Perizentrum: Kreisbahn in ≈ 500 km Höhe, Δv wie geplant."""
    import dataclasses

    from nbody_core import CustomBody, Maneuver, Scenario, jd_to_iso
    from nbody_core.lambert import capture_burn
    from nbody_core.simulation import SolarSystemSimulation
    from nbody_core.transfer import aim, departure_geometry, lambert_plan

    r_mars = EPH.bodies["Mars"].radius
    r_park = EPH.bodies["Earth"].radius + 300 / AU_KM
    r_cap = r_mars + 500 / AU_KM
    pc = porkchop(EPH, "Mars", 2461900.5 + np.arange(0, 400, 2.0), np.arange(120, 400, 2.0), r_park, r_cap)
    i, j = pc.best()
    plan = lambert_plan("Mars", pc, i, j, EPH, r_park)
    _theta, inc, node = departure_geometry(plan, EPH.bodies["Earth"].gm, r_park)
    assert inc > 20                                                    # v∞ weit außerhalb der Ekliptik
    epoch_jd = round(pc.dep_jd[j] * 1440) / 1440
    ship = CustomBody(id="ship", name="S", kind="spacecraft", mass_kg=0, radius_km=0,
                      init={"type": "circularOrbit", "center": "Earth", "altitudeKm": 300.0, "inclinationDeg": inc,
                            "ascendingNodeDeg": node, "longitudeDeg": 0.0}, dry_mass_kg=5000, fuel_kg=30000, isp_s=450)
    draft = Scenario(epoch=jd_to_iso(epoch_jd), name="t", custom_bodies=[ship], integrator={"type": "IAS15"})
    res = aim(lambda dt: SolarSystemSimulation(dataclasses.replace(draft, epoch=jd_to_iso(epoch_jd + dt)), EPH),
              "ship", "Mars", plan, r_park, r_cap, 1.3 * plan.tof, date_span=6.0, max_evaluations=300, capture=True)
    assert res.success and abs(res.t_arrival - pc.tof[i]) < 5
    assert abs(np.hypot(res.prograde, res.normal) - pc.dv_dep[i, j]) < 0.05
    ep = jd_to_iso(epoch_jd + res.date_shift)
    sc = dataclasses.replace(draft, epoch=ep,
                             custom_bodies=[dataclasses.replace(ship, init={**ship.init, "longitudeDeg": res.longitude})],
                             maneuvers=[Maneuver(body="ship", time=ep, delta_v_kms=(res.prograde, 0.0, res.normal), center="Earth")])
    sim = SolarSystemSimulation(sc, EPH)
    cap = capture_burn(sim, "ship", "Mars", res.t_arrival)
    assert cap is not None and abs(cap.delta_v - pc.dv_arr[i, j]) < 0.05
    sc2 = dataclasses.replace(sc, maneuvers=sc.maneuvers + [
        Maneuver(body="ship", time=jd_to_iso(sim.epoch_jd + cap.t), delta_v_kms=(-cap.delta_v, 0.0, 0.0), center="Mars")])
    s2 = SolarSystemSimulation(sc2, EPH)
    s2.integrate_to(cap.t + 10)
    el = s2.orbital_elements("ship", "Mars")
    assert el.e < 0.005 and abs((el.a - r_mars) * AU_KM - 500) < 25
