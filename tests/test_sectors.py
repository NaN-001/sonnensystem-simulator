"""Flächensegmente zum zweiten Keplerschen Gesetz (sonnensystem_app.sectors, Szenario kepler_gesetze)."""
import math

import numpy as np
import pytest

from nbody_core import example, load_scenario
from nbody_core.kepler import propagate
from sonnensystem_app import sectors

MU = 0.01720209895 ** 2                      # GM der Sonne in AE³/Tag²


def _ellipse(a=4.0, e=0.7):
    rp = a * (1 - e)
    vp = math.sqrt(MU * (1 + e) / rp)
    return np.array([rp, 0, 0, 0, vp, 0]), 2 * math.pi * math.sqrt(a**3 / MU), math.pi * a * a * math.sqrt(1 - e * e)


@pytest.mark.parametrize("frames_per_orbit", [2000, 60])    # 60: sehr hoher Zeitraffer, wenige Bilder je Umlauf
def test_equal_areas_in_equal_times(frames_per_orbit):
    s0, period, area = _ellipse()
    hist = sectors.SectorHistory(period / 16, 16)
    for t in np.linspace(0, 1.47 * period, int(1.5 * frames_per_orbit)):
        s = propagate(s0, MU, t)
        hist.append(t, s[:3], s[3:])
    secs = hist.sectors()
    done = [sectors.fan_area(p) for _k, p, d in secs if d]
    assert len(secs) == 16 and len(done) >= 15
    assert np.allclose(done, area / 16, rtol=2e-4)        # Sonnennähe wie Sonnenferne
    assert not secs[-1][2]                                 # das jüngste wächst noch


def test_history_drops_old_points_and_restarts_backwards():
    s0, period, _ = _ellipse()
    hist = sectors.SectorHistory(period / 16, 4)
    for t in np.linspace(0, 2.97 * period, 6000):
        s = propagate(s0, MU, t)
        hist.append(t, s[:3], s[3:])
    assert len(hist.t) <= 5 * sectors.SAMPLES_PER_SECTOR + 2
    assert [k for k, _p, _d in hist.sectors()] == [44, 45, 46, 47]
    hist.append(10.0, s0[:3], s0[3:])                      # Zeit zurück: neu beginnen
    assert hist.t == [10.0] and hist.sectors() == []


def test_parse():
    assert sectors.parse({"body": "k4", "days": 100}) == {"body": "k4", "days": 100.0, "count": 12, "center": "Sun"}
    assert sectors.parse({"body": "k4", "days": 50, "count": 999, "center": "Jupiter"})["count"] == sectors.MAX_COUNT
    for bad in (None, [], {"body": "k4"}, {"body": "k4", "days": 0}, {"body": 3, "days": 10},
                {"body": "k4", "days": True}):
        assert sectors.parse(bad) is None


def test_kepler_scenario():
    sc = load_scenario(example("kepler_gesetze"))
    assert sc.standard_bodies == ["Sun"] and [b.id for b in sc.custom_bodies] == ["k1", "k2", "k3", "k4"]
    cfg = sectors.parse(sc.view["areaSectors"])
    assert cfg["body"] == "k4" and cfg["count"] == 16
    k = {b.id: b.init for b in sc.custom_bodies}
    assert k["k3"]["aAu"] == k["k4"]["aAu"] == 4.0 and k["k4"]["e"] == 0.7
    assert abs(k["k2"]["aAu"] ** 3 - 16) < 0.01            # 4 Jahre
    assert sc.view["distanceMode"] == "linear" and sc.view["camera"] == "top"
    assert {"en", "fr"} <= set(sc.translations)
