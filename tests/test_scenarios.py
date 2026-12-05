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
