"""Großer Roter Fleck: beobachtete Länge, Umrechnung System II → III, Ausrichtung der Textur."""
import math
from datetime import date

import numpy as np
import pytest

from sonnensystem_app import grs
from sonnensystem_app.orientation import body_rotation, display_rotation


def jd(y, m, d):
    return date(y, m, d).toordinal() + 1721424.5


def test_matches_baa_report_2025():
    """BAA Jupiter Section, Bericht 2025/26 Nr. 2: am 1.9.2025 L2 = 77°, L3 = 292°."""
    t = jd(2025, 9, 1)
    assert grs.longitude_system2(t) % 360 == pytest.approx(77, abs=3)
    assert grs.longitude_system3(t) == pytest.approx(292, abs=3)


def test_texture_was_taken_in_december_2000():
    """Die Cassini-Karte (Dez. 2000) zeigt den Fleck dort, wo ihn die Tabelle damals sieht."""
    off = grs.texture_offset_deg(jd(2000, 12, 15))
    assert abs((off + 180) % 360 - 180) < 5


def test_drifts_about_97_degrees_per_year_against_system3():
    """L3 = L2 + (W3 − W2): System III überholt System II um 97,2° im Jahr, dazu die Drift in L2."""
    t0, t1 = jd(2020, 1, 1), jd(2021, 1, 1)
    d2 = grs.longitude_system2(t1) - grs.longitude_system2(t0)
    d3 = (grs.longitude_system3(t1) - grs.longitude_system3(t0)) % 360
    assert d3 == pytest.approx((0.266 * (t1 - t0) + d2) % 360, abs=0.1)


def test_extrapolates_after_last_observation():
    t, lon = grs._table()
    assert grs.longitude_system2(t[-1] + 365.25) == pytest.approx(lon[-1] + grs.DRIFT_DEG_PER_YEAR)
    assert grs.longitude_system2(t[0] - 1000) == pytest.approx(lon[0])


def test_display_rotation_turns_only_jupiter_and_only_about_its_pole():
    t = jd(2026, 12, 5)
    assert np.allclose(display_rotation("Saturn", t), body_rotation("Saturn", t))
    r, d = body_rotation("Jupiter", t), display_rotation("Jupiter", t)
    assert np.allclose(r[:, 2], d[:, 2])
    angle = math.degrees(math.atan2(r[:, 1] @ d[:, 0], r[:, 0] @ d[:, 0]))
    assert (angle - grs.texture_offset_deg(t) + 180) % 360 - 180 == pytest.approx(0, abs=1e-9)
