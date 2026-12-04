"""Eigene Körper: Vorlagen, Anfangszustand wie in der Simulation, Vorschau-Bahn."""
import dataclasses
import math

import numpy as np
import pytest

from nbody_core import Scenario
from nbody_core.constants import AU_KM, KMS_TO_AU_PER_DAY
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import SolarSystemSimulation
from sonnensystem_app import custom_bodies as cb

EPH = Ephemeris.load()


@pytest.mark.parametrize("preset", cb.PRESETS, ids=lambda p: p.label)
def test_presets_run_and_match_simulation(preset):
    body = dataclasses.replace(preset.body_for(2462502.5), id="body1")
    sc = Scenario(epoch="2030-01-01", name="t", custom_bodies=[body]).validate()
    sim = SolarSystemSimulation(sc, EPH)
    c = body.center
    center = EPH.bodies[c]
    rel = cb.relative_state(body, center.gm, center.radius)
    got = sim.state("body1") - sim.state(c)
    assert np.allclose(got, rel, rtol=1e-9, atol=1e-14)


def test_conic_contains_start_point_ellipse_and_hyperbola():
    mu = EPH.bodies["Sun"].gm
    for a, e in ((1.6, 0.45), (-2.0, 1.4)):
        body = cb.CustomBody(id="x", name="x", kind="asteroid",
                             init={"type": "keplerElements", "center": "Sun", "aAu": a, "e": e,
                                   "incDeg": 12, "OmegaDeg": 30, "omegaDeg": 40, "MDeg": 0.3})
        rel = cb.relative_state(body, mu, 0.0)
        pts = cb.conic_points(rel, mu, n=4000)
        assert np.min(np.linalg.norm(pts - rel[:3], axis=1)) < 2e-3 * abs(a)
        el = cb.orbit_summary(rel, mu)
        assert el.e == pytest.approx(e, rel=1e-9)
        if e < 1:
            assert np.allclose(pts[0], pts[-1])               # geschlossen


def test_true_to_mean_anomaly():
    assert cb.true_to_mean_anomaly(0.0, 0.5) == pytest.approx(0.0)
    assert cb.true_to_mean_anomaly(180.0, 0.5) == pytest.approx(180.0)
    assert cb.true_to_mean_anomaly(90.0, 0.0) == pytest.approx(90.0)
    assert cb.true_to_mean_anomaly(90.0, 0.5) < 90.0          # Perihelnähe: ν läuft M voraus
    with pytest.raises(ValueError):
        cb.true_to_mean_anomaly(10.0, 1.0)


def test_leo_preset_speed_and_period():
    body = cb.PRESETS[-1].body
    earth = EPH.bodies["Earth"]
    rel = cb.relative_state(body, earth.gm, earth.radius)
    v = np.linalg.norm(rel[3:]) / KMS_TO_AU_PER_DAY
    assert v == pytest.approx(7.73, abs=0.01)
    el = cb.orbit_summary(rel, earth.gm)
    assert el.period * 24 * 60 == pytest.approx(90.5, abs=0.5)
    text, warn = cb.describe(el, earth.radius, "Erde")
    assert "Umlaufzeit" in text and warn == ""


def test_collision_warning_and_ids():
    earth = EPH.bodies["Earth"]
    rel = np.array([earth.radius * 2, 0, 0, 0, 1e-4, 0])          # fällt fast senkrecht
    el = cb.orbit_summary(rel, earth.gm)
    assert cb.describe(el, earth.radius, "Erde")[1]
    assert cb.new_id(["body1", "body3"]) == "body2"
    assert cb.can_add(4) and not cb.can_add(5)


def test_describe_uses_decimal_comma():
    sun = EPH.bodies["Sun"]
    body = cb.CustomBody(id="x", name="x", kind="asteroid",
                         init={"type": "keplerElements", "center": "Sun", "aAu": -2.0, "e": 1.3})
    rel = cb.relative_state(body, sun.gm, sun.radius)
    text, _ = cb.describe(cb.orbit_summary(rel, sun.gm), sun.radius, "Sonne")
    assert "e = 1,3000" in text and "km/s" in text and "." not in text.replace("km/s", "")


@pytest.mark.parametrize("M", [0.0, 25.0, -40.0])
def test_hyperbola_start_anomaly(M):
    """REBOUND gibt für e > 1 und M = 0 NaN – orbit_kwargs rechnet M selbst in f um."""
    from nbody_core.kepler import elements_from_state

    sun = EPH.bodies["Sun"]
    body = cb.CustomBody(id="x", name="x", kind="asteroid",
                         init={"type": "keplerElements", "center": "Sun", "aAu": -2.0, "e": 1.3, "MDeg": M})
    rel = cb.relative_state(body, sun.gm, sun.radius)
    assert np.all(np.isfinite(rel))
    el = elements_from_state(rel, sun.gm)
    assert el.e == pytest.approx(1.3, rel=1e-10) and el.a == pytest.approx(-2.0, rel=1e-10)
    assert el.mean_anomaly == pytest.approx(M, abs=1e-8)


def test_oumuamua_preset_matches_horizons():
    """Reale Vorlage: Ort aus dem Periheldurchgang – JPL Horizons, heliozentrisch, 2017-10-14 0h TDB."""
    p = next(x for x in cb.PRESETS if x.tp_jd is not None)
    body = p.body_for(2458040.5)
    rel = cb.relative_state(body, cb.GM_SUN, 0.0)
    ref = np.array([9.688145475853115e-01, 4.940402415595796e-01, -7.148022589324914e-02])
    assert np.linalg.norm(rel[:3] - ref) < 1e-4
    el = cb.orbit_summary(rel, cb.GM_SUN)
    assert el.e == pytest.approx(1.2011, abs=1e-4)
    v_inf = math.sqrt(2 * el.specific_energy) / KMS_TO_AU_PER_DAY
    assert v_inf == pytest.approx(26.3, abs=0.2)
    assert p.body_for(2458000.5).init["MDeg"] < 0           # vor dem Perihel
