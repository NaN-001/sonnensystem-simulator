"""Periodische Kometen: Bahnen aus den Horizons-Elementen, Schnappschuss, Schweif."""
import numpy as np
import pytest

from nbody_core.constants import AU_KM, iso_to_jd
from sonnensystem_app import comets as cm

CS = cm.load()
pytestmark = pytest.mark.skipif(CS is None, reason="data/comets.npz fehlt (tools/fetch_assets.py --only comets)")


def test_data_covers_app_range_and_15_comets():
    assert len(CS) == 15 and "1P/Halley" in CS.names
    assert CS.epoch_jd[0] <= iso_to_jd("1950-01-01T00:00:00Z") and CS.epoch_jd[-1] >= iso_to_jd("2100-01-01T00:00:00Z")
    assert np.all(CS.elements[:, :, 1] < 1.0)                      # alle gebunden


def test_halley_perihelion_1986_and_2061():
    """Halley: Perihel am 9. 2. 1986 (0,587 AE) und am 28. 7. 2061."""
    k = CS.names.index("1P/Halley")
    for date, q in (("1986-02-09T00:00:00Z", 0.587), ("2061-07-28T00:00:00Z", 0.593)):
        jd = iso_to_jd(date)
        r = [np.linalg.norm(CS.states(jd + d)[k, :3]) for d in (-3, 0, 3)]
        assert r[1] == pytest.approx(q, abs=0.003) and r[1] < r[0] and r[1] < r[2]


def test_switching_epochs_is_continuous():
    """Beim Wechsel auf die Elemente des nächsten Zeitpunkts springt der Ort kaum (< 3000 km)."""
    mid = 0.5 * (CS.epoch_jd[400] + CS.epoch_jd[401])
    jump = np.linalg.norm(CS.states(mid - 1e-6)[:, :3] - CS.states(mid + 1e-6)[:, :3], axis=1) * AU_KM
    assert jump.max() < 3000


def test_velocity_matches_positions():
    jd = iso_to_jd("2014-08-06T00:00:00Z")
    h = 1e-3
    fd = (CS.states(jd + h)[:, :3] - CS.states(jd - h)[:, :3]) / (2 * h)
    assert np.allclose(fd, CS.states(jd)[:, 3:], rtol=1e-6, atol=1e-10)


def test_tail_only_near_the_sun_and_pointing_away():
    far = np.array([4.0, 0, 0, 0, 0.008, 0])
    assert cm.tail_geometry(far, 5.0) == []
    near = np.array([0.6, 0, 0, 0, 0.03, 0])
    (dust, _w1, _c1), (ion, _w2, _c2) = cm.tail_geometry(near, 5.0)
    assert ion[-1, 0] > ion[0, 0] and abs(ion[-1, 1]) < 1e-12        # Ionenschweif: gerade weg von der Sonne
    assert dust[-1, 1] < 0                                           # Staub bleibt hinter der Bewegung (+y) zurück
    l_ion, l_dust = cm.tail_lengths(0.6, 5.0)
    assert l_ion > l_dust > 0 and cm.tail_lengths(1.2, 5.0)[0] < l_ion


def test_snapshot_gets_comets_as_massless_bodies():
    from nbody_core import Scenario, SolarSystemSimulation
    from nbody_core.ephemeris import Ephemeris
    from sonnensystem_app.controller import SimulationController, add_comets

    sim = SolarSystemSimulation(Scenario(epoch="1986-02-09T00:00:00Z"), Ephemeris.load())
    snap = SimulationController._make_snapshot(sim, sim.energy(), False, 1, 1.0, 0.0, 0, "")
    n = len(snap.names)
    add_comets(snap, CS)
    assert len(snap.names) == n + 15 and snap.kinds[-1] == "comet" and np.all(snap.gm[n:] == 0)
    i, sun = snap.names.index("1P/Halley"), snap.names.index("Sun")
    assert np.linalg.norm(snap.state[i, :3] - snap.state[sun, :3]) == pytest.approx(0.587, abs=0.003)


def test_arcs_are_short_and_start_at_the_comet():
    jd = iso_to_jd("1986-02-20T00:00:00Z")
    states = CS.states(jd)
    for k, arc in enumerate(CS.arcs(jd)):
        assert np.linalg.norm(arc[0] - states[k, :3]) * AU_KM < 1000
        length = np.sum(np.linalg.norm(np.diff(arc, axis=0), axis=1))
        assert length == pytest.approx(cm.ARC_AU, rel=0.02)
