"""Bahntausch von Janus und Epimetheus: Modell gegen JPL Horizons, Dynamik, Szenario-Ansicht."""
import math

import numpy as np
import pytest

from nbody_core import example, iso_to_jd, load_scenario
from nbody_core.constants import AU_KM, jd_to_iso
from sonnensystem_app import coorbital, satellites

SATS = {s.name: s for s in satellites.load()}
J, E = SATS["Janus"], SATS["Epimetheus"]
HORIZONS = {   # Saturnzentrisch, Ekliptik J2000, km
    ("Janus", 2435000.5): (110950.8, 87418.0, -56109.0),
    ("Janus", 2453753.5): (-104178.2, -92343.4, 58805.6),
    ("Janus", 2455300.5): (145442.6, 29026.1, -29560.0),
    ("Janus", 2461544.5): (-148656.0, 33084.4, -2900.7),
    ("Janus", 2469000.5): (68940.2, -122798.2, 58141.6),
    ("Epimetheus", 2435000.5): (-39083.5, 132737.9, -65044.2),
    ("Epimetheus", 2453753.5): (-116142.8, -79074.2, 53728.4),
    ("Epimetheus", 2455300.5): (125155.4, 72024.7, -50088.0),
    ("Epimetheus", 2461544.5): (45788.6, -131007.9, 63166.6),
    ("Epimetheus", 2469000.5): (-109497.6, 97387.1, -41330.1),
}


@pytest.mark.parametrize("name, jd", sorted(HORIZONS))
def test_position_matches_horizons(name, jd):
    ref, model = np.array(HORIZONS[name, jd]), SATS[name].state(jd)[:3] * AU_KM
    ang = math.degrees(math.acos(ref @ model / np.linalg.norm(ref) / np.linalg.norm(model)))
    assert ang < 3.5 and abs(np.linalg.norm(model) / np.linalg.norm(ref) - 1) < 0.005


def test_exchanges_every_four_years():
    jd, dates = iso_to_jd("2005-01-01"), []
    for _ in range(7):
        jd = J.coorbital.next_exchange(jd + 1)
        dates.append(jd_to_iso(jd)[:7])
    assert dates == ["2006-01", "2010-01", "2014-01", "2018-01", "2022-01", "2026-01", "2030-01"]


def test_inner_moon_changes_but_centre_of_mass_stays():
    for year, inner in ((2008, J), (2012, E), (2016, J), (2020, E), (2024, J), (2028, E)):
        jd = iso_to_jd(f"{year}-01-15")
        a, b = coorbital.offset_km(J, jd), coorbital.offset_km(E, jd)
        assert (a < 0) == (inner is J) and a * b < 0
        assert abs(a * J.gm + b * E.gm) < 1e-3 * abs(a * J.gm)      # massengewichtetes Mittel fest
        assert 9 < abs(a) < 12 and 33 < abs(b) < 40


def test_angle_obeys_horseshoe_equation():
    """φ̈ = K [cos(φ/2)/(4 sin²(φ/2)) − sin φ] mit einer Konstanten K, die zu den JPL-Massen passt."""
    c, h = J.coorbital, 0.5
    jd = c.t_min + np.array([3.0, 10.0, 25.0, 60.0])
    acc = (c.phi_rate(jd + h) - c.phi_rate(jd - h)) / (2 * h)
    phi = c.phi(jd)
    k = acc / (np.cos(phi / 2) / (4 * np.sin(phi / 2) ** 2) - np.sin(phi))
    assert np.allclose(k, k[0], rtol=0.02)
    mu = (J.gm + E.gm) * AU_KM ** 3 / 86400.0 ** 2 / 37931206.0
    n = 2 * math.pi / 0.69459
    # angepasst rund 12 % stärker als für Kreisbahnen: Die Exzentrizitäten verstärken im Mittel den Zug bei 5,7° Abstand
    assert k[0] == pytest.approx(3 * n ** 2 * mu, rel=0.15)
    assert np.allclose((c.phi(jd + h) - c.phi(jd - h)) / (2 * h), c.phi_rate(jd), rtol=0.01)


def test_velocity_consistent_with_position():
    for s in (J, E):
        for jd in (2461000.5, s.coorbital.t_min + 4.0):
            v = (s.state(jd + 1e-4)[:3] - s.state(jd - 1e-4)[:3]) / 2e-4
            assert np.allclose(v, s.state(jd)[3:], atol=2e-3 * np.linalg.norm(v))


def test_moons_never_meet_in_the_rotating_view():
    jd = np.linspace(2456474.5, 2456474.5 + J.coorbital.period, 3000)
    a, b = (coorbital.rotating_positions(s, jd, 300.0) for s in (J, E))
    assert np.linalg.norm(a - b, axis=1).min() * AU_KM > 14000
    assert np.linalg.norm(b, axis=1).min() * AU_KM > 136775 and np.linalg.norm(b, axis=1).max() < SATS["Mimas"].a
    path = coorbital.path(E, 300.0)
    assert max(np.min(np.linalg.norm(path - p, axis=1)) for p in b[::50]) < 0.02 * E.a


def test_parse_and_usable():
    good = coorbital.parse({"moons": ["Janus", "Epimetheus"]})
    assert good == {"moons": ["Janus", "Epimetheus"], "exaggeration": 300.0} and coorbital.usable(good, SATS)
    assert coorbital.parse({"moons": ["Janus", "Epimetheus"], "exaggeration": True})["exaggeration"] == 300.0
    for bad in (None, 3, {}, {"moons": ["Janus"]}, {"moons": ["Janus", "Janus"]}, {"moons": [1, 2]}):
        assert coorbital.parse(bad) is None
    assert not coorbital.usable(coorbital.parse({"moons": ["Janus", "Mimas"]}), SATS)
    assert not coorbital.usable(coorbital.parse({"moons": ["Janus", "Vulkan"]}), SATS)
    assert coorbital.usable(coorbital.parse(load_scenario(example("janus_epimetheus")).view["horseshoe"]), SATS)
