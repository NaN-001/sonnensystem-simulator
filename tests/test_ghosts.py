"""Ephemeriden zwischen den Monatsepochen und die Geistererde im Schwarzloch-Szenario."""
import numpy as np
import pytest

from nbody_core import Scenario, SolarSystemSimulation
from nbody_core.constants import AU_KM, jd_to_iso
from nbody_core.ephemeris import Ephemeris
from nbody_core.resources import example
from nbody_core.scenario import load_scenario
from sonnensystem_app.controller import ghost_states


@pytest.fixture(scope="module")
def eph():
    return Ephemeris.load()


def test_interpolation_between_epochs_matches_integration(eph):
    i = eph.nearest_index(2461000.0)
    jd0 = eph.epochs[i]
    assert np.allclose(eph.interpolate("Mars", jd0), eph.state("Mars", i))
    sim = SolarSystemSimulation(Scenario(epoch=jd_to_iso(jd0)), eph)
    sim.integrate_to(15.0)                                   # Monatsmitte: am schwierigsten
    pos = sim.positions()
    for name, tol_km in (("Sun", 10), ("Mercury", 300), ("Mars", 300), ("Jupiter", 100), ("Ceres", 300),
                         ("Earth", 5200)):                   # Erde: Erde-Mond-Schwerpunkt (≤ 4700 km)
        err = np.linalg.norm(pos[sim.names.index(name)] - eph.interpolate(name, jd0 + 15.0)[:3]) * AU_KM
        assert err < tol_km, (name, err)
    assert eph.interpolate("Moon", jd0 + 1) is None          # Mondumlauf nicht aufgelöst
    assert eph.interpolate("Earth", eph.epochs[-1] + 40) is None
    assert eph.interpolate("Earth", [jd0, jd0 + 3.5]).shape == (2, 6)


def test_ghost_earth_separates_only_after_the_black_hole_flyby(eph):
    sc = load_scenario(example("schwarzes_loch_durchflug"))
    assert sc.view.get("ghosts") == ["Earth"]
    sim = SolarSystemSimulation(sc, eph)
    gaps = []
    for t in (300.0, 1461.0):                                # vor und lange nach dem Vorbeiflug (Sept. 2030)
        sim.integrate_to(t)
        pos = sim.positions()
        ghosts = ghost_states(eph, ["Earth"], sim.jd, sim.t, pos[sim.names.index("Sun")])
        gpos, track = ghosts["Earth"]
        assert len(track) > 10 and np.allclose(track[-1], gpos)
        gaps.append(np.linalg.norm(pos[sim.names.index("Earth")] - gpos))
    assert gaps[0] < 1e-4                                    # bis zum Vorbeiflug deckungsgleich
    assert 0.2 < gaps[1] < 0.6                               # Anfang 2033 deutlich voraus
