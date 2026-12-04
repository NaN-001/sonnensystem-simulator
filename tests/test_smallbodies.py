"""Kleinkörper: Kepler-Propagation, Gruppen und Strukturen in den echten Daten."""
import numpy as np
import pytest

from nbody_core.kepler import propagate
from sonnensystem_app.smallbodies import GM_SUN, load_groups, oort_cloud, OrbitSet


@pytest.fixture(scope="module")
def groups():
    g = load_groups()
    if not g:
        pytest.skip("data/small_bodies.npz fehlt (tools/fetch_assets.py)")
    return g


def test_vectorized_kepler_matches_reference():
    """Vektorisierte Lösung = nbody_core.kepler.propagate (f/g-Verfahren)."""
    rng = np.random.default_rng(3)
    n = 50
    el = dict(a=rng.uniform(0.5, 60, n), e=rng.uniform(0, 0.97, n), inc=rng.uniform(0, 170, n),
              Omega=rng.uniform(0, 360, n), omega=rng.uniform(0, 360, n), M=rng.uniform(0, 360, n),
              epoch=np.full(n, 2461200.5))
    orb = OrbitSet.from_elements(**el)
    r0 = orb.positions(2461200.5)
    # exakte Anfangsgeschwindigkeit aus der exzentrischen Anomalie, dann Referenzverfahren
    M, e = orb.M0, orb.e
    E = M.copy()
    for _ in range(50):
        E -= (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
    fac = orb.n * orb.a / (1 - e * np.cos(E))
    v0 = fac[:, None] * (-np.sin(E)[:, None] * orb.P + (np.sqrt(1 - e * e) * np.cos(E))[:, None] * orb.Q)
    r1 = orb.positions(2461200.5 + 1000)
    for k in range(n):
        ref = propagate(np.concatenate([r0[k], v0[k]]), GM_SUN, 1000.0)[:3]
        assert np.linalg.norm(ref - r1[k]) < 1e-9 * el["a"][k]


def test_groups_and_counts(groups):
    assert len(groups["belt"]) > 20000
    assert 3000 < len(groups["trojans"]) < 6000
    assert len(groups["kuiper"]) > 7000


def test_kirkwood_gap_3_1(groups):
    """Kirkwood-Lücke der 3:1-Resonanz mit Jupiter bei a ≈ 2,50 AE."""
    a = groups["belt"].a
    gap = np.sum((a > 2.49) & (a < 2.51))
    sides = (np.sum((a > 2.45) & (a < 2.47)) + np.sum((a > 2.53) & (a < 2.55))) / 2
    assert gap < 0.25 * sides


def test_trojans_lead_and_trail_jupiter(groups):
    """Trojaner sammeln sich ≈ 60° vor (L4) und hinter (L5) Jupiter."""
    from nbody_core import Scenario, SolarSystemSimulation
    sim = SolarSystemSimulation(Scenario(epoch="2026-12-03T00:00:00Z"))
    jup = sim.state("Jupiter")[:3] - sim.state("Sun")[:3]
    pos = groups["trojans"].positions(sim.jd)
    dl = np.degrees(np.arctan2(pos[:, 1], pos[:, 0]) - np.arctan2(jup[1], jup[0]))
    dl = (dl + 180) % 360 - 180
    assert np.median(dl[dl > 0]) == pytest.approx(60, abs=12)
    assert np.median(dl[dl < 0]) == pytest.approx(-60, abs=12)


def test_oort_cloud_extent():
    r = np.linalg.norm(oort_cloud(), axis=1)
    assert r.min() >= 2e3 * 0.999 and r.max() <= 1e5 * 1.001
