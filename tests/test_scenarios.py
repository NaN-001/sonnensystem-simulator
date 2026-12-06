"""Beispielszenarien: laden, speichern/laden ohne Verlust, laufen; „zweiter Jupiter“ ist
reproduzierbar (Abnahme P3.3); Jupiter-Swing-by gewinnt heliozentrische Energie."""
import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from nbody_core import AU_KM, Scenario, ScenarioError, load_scenario, save_scenario
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import SolarSystemSimulation

EPH = Ephemeris.load()
DIR = Path(__file__).resolve().parents[1] / "scenarios"
FILES = sorted(DIR.glob("*.json"))


def test_examples_present():
    names = {f.stem for f in FILES}
    assert {"hohmann_marsbahn", "mars_vorbeiflug_2029", "jupiter_swingby", "zweiter_jupiter", "mondflug"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_example_loads_round_trips_and_runs(path, tmp_path):
    sc = load_scenario(path)
    sc.validate()
    assert sc.name and sc.description and sc.view.get("focus")
    # Speichern und Laden ändert nichts
    again = Scenario.from_dict(json.loads(json.dumps(sc.to_dict())))
    assert again == sc
    save_scenario(sc, tmp_path / "x.json")
    assert load_scenario(tmp_path / "x.json") == sc
    # 30 Tage rechnen, alles endlich, eigene Körper vorhanden
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(30.0)
    for b in sc.custom_bodies:
        assert np.all(np.isfinite(sim.state(b.id)))


def _final_states(sc: Scenario, years: float) -> np.ndarray:
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(years * 365.25)
    return np.array([sim.state(n) for n in sim.names])


def test_second_jupiter_is_reproducible(tmp_path):
    """Meilenstein-Abnahme: Beispielszenario „zweiter Jupiter“ reproduzierbar."""
    sc = load_scenario(DIR / "zweiter_jupiter.json")
    a = _final_states(sc, 100)
    b = _final_states(sc, 100)
    assert np.array_equal(a, b)                       # zwei Läufe: bitgleich
    save_scenario(sc, tmp_path / "kopie.json")
    c = _final_states(load_scenario(tmp_path / "kopie.json"), 100)
    assert np.array_equal(a, c)                       # gespeichert und neu geladen: bitgleich
    # und der zweite Jupiter wirkt: Jupiter steht nach 100 Jahren woanders als ohne ihn
    ref = SolarSystemSimulation(dataclasses.replace(sc, custom_bodies=[]), EPH)
    ref.integrate_to(100 * 365.25)
    sim = SolarSystemSimulation(sc, EPH)
    sim.integrate_to(100 * 365.25)
    assert np.linalg.norm(sim.state("Jupiter")[:3] - ref.state("Jupiter")[:3]) > 0.1


def _helio_energy(sc: Scenario, t: float) -> float:
    s = SolarSystemSimulation(sc, EPH)
    s.integrate_to(t)
    r = s.state("probe") - s.state("Sun")
    return 0.5 * float(r[3:] @ r[3:]) - EPH.bodies["Sun"].gm / float(np.linalg.norm(r[:3]))


def test_jupiter_swingby_gains_energy():
    sc = load_scenario(DIR / "jupiter_swingby.json")
    a = SolarSystemSimulation(sc, EPH).forecast("probe", 1500).approaches["Jupiter"]
    alt_km = (a.distance - EPH.bodies["Jupiter"].radius) * AU_KM
    assert alt_km == pytest.approx(200_000, rel=0.01)
    k2 = (AU_KM / 86400) ** 2
    e0, e1 = _helio_energy(sc, a.t - 60) * k2, _helio_energy(sc, a.t + 60) * k2
    assert e0 < -100 and -20 < e1 < 0                 # stark gebunden → kaum noch gebunden


def test_mondflug_reaches_lunar_orbit():
    """Mondflug: Perilun in 100 km Höhe, nach der Bremszündung Kreisbahn um den Mond."""
    sc = load_scenario(DIR / "mondflug.json")
    tli, loi = sc.maneuvers
    assert tli.center == "Earth" and loi.center == "Moon" and loi.delta_v_kms[0] < -0.8
    s = SolarSystemSimulation(sc, EPH)
    r_moon = EPH.bodies["Moon"].radius * AU_KM
    alts = []
    for t in np.arange(3.2, 7.0, 0.01):
        s.integrate_to(t)
        alts.append(s.distance("ship", "Moon") * AU_KM - r_moon)
    alts = np.array(alts)
    assert alts.min() == pytest.approx(100.0, abs=2.0)
    late = alts[-150:]                                # die letzten 1,5 Tage: in der Mondumlaufbahn
    assert late.max() < 105 and late.min() > 95


def test_translations_round_trip_and_fallback(tmp_path):
    sc = Scenario(epoch="2030-01-01T00:00:00Z", name="Versuch", description="Text",
                  translations={"en": {"name": "Trial", "description": "Text (en)"}, "fr": {"name": "Essai"}})
    path = tmp_path / "s.json"
    save_scenario(sc, path)
    back = load_scenario(path)
    assert back.translations == sc.translations
    assert back.localized("name", "en") == "Trial"
    assert back.localized("description", "fr") == "Text"          # fehlt → Grundfassung
    assert back.localized("name", "de") == "Versuch"
    with pytest.raises(ScenarioError):
        Scenario(epoch="2030-01-01T00:00:00Z", translations={"en": {"title": "x"}}).validate()


def test_black_hole_flyby_shortens_earths_year():
    """Szenario „Schwarzes Loch“: Die Zahlen im Lehrtext stimmen (Erde 0,118 AE am 29. 9. 2030, a 0,999 → 0,980)."""
    sc = load_scenario(DIR / "schwarzes_loch_durchflug.json")
    sim = SolarSystemSimulation(sc, EPH)
    gm = 1.32712440041e11 + 4.035e5                     # km³/s², Sonne + Erde-Mond

    def a_earth():
        rel = sim.state("Earth") - sim.state("Sun")
        r, v = rel[:3] * AU_KM, rel[3:] * AU_KM / 86400
        return -gm / (2 * (v @ v / 2 - gm / np.linalg.norm(r))) / AU_KM

    a0, dmin, t_min = a_earth(), np.inf, 0.0
    for t in np.arange(600.0, 680.0, 0.5):
        sim.integrate_to(t)
        d = np.linalg.norm(sim.state("Earth")[:3] - sim.state("pbh")[:3])
        if d < dmin:
            dmin, t_min = d, t
    sim.integrate_to(365.25 * 4.5)                      # Schwarzes Loch weit weg
    assert abs(dmin - 0.118) < 0.002 and abs(t_min - 636.7) < 1    # 2029-01-01 + 636,7 d = 2030-09-29 16 Uhr
    assert abs(a0 - 0.999) < 0.002 and abs(a_earth() - 0.980) < 0.002


def test_planet_nine_scenario_shows_the_cluster():
    """Szenario „Planet Neun“: Die sieben gebündelten Objekte haben Perihellängen 17°…118°, Planet Neun
    liegt gegenüber (254°); alle eigenen Körper haben eine eingeblendete Bahn."""
    sc = load_scenario(DIR / "planet_neun.json")
    varpi = {b.id: (b.init["OmegaDeg"] + b.init["omegaDeg"]) % 360 for b in sc.custom_bodies}
    cluster = ["sedna", "vp113", "leleakuhonua", "alicanto", "sy99", "sr349", "gb174"]
    assert all(15 <= varpi[k] <= 120 for k in cluster)
    assert abs(varpi["planet9"] - 254) < 1 and not 15 <= varpi["ft28"] <= 120 and not 15 <= varpi["kq14"] <= 120
    assert set(varpi) <= set(sc.view["orbits"])
    assert len(sc.custom_bodies) == 11
