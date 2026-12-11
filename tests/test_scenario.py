"""Szenario-Format: Laden, Speichern, Grenzfälle."""
import json
from pathlib import Path

import pytest

from nbody_core import (CollisionError, Ephemeris, Scenario, ScenarioError, SolarSystemSimulation,
                        load_scenario, save_scenario)
from nbody_core.ephemeris import STANDARD_BODIES

ROOT = Path(__file__).resolve().parents[1]


def body(i, **kw):
    b = {"id": f"b{i}", "kind": "asteroid",
         "init": {"type": "keplerElements", "center": "Sun", "aAu": 2.5 + 0.1 * i, "e": 0.1}}
    b.update(kw)
    return b


def test_example_scenarios_load():
    files = sorted((ROOT / "scenarios").glob("*.json"))
    assert files
    for f in files:
        sc = load_scenario(f)
        # mitgelieferte Szenarien haben alle Standardkörper (sonst fehlen z. B. neu hinzugekommene
        # Kleinplaneten in der Körperliste); Ausnahme: die Keplerschen Gesetze gelten nur für Sonne + Körper,
        # Jupiter störte K3 und K4 bei 4 AE sichtbar
        expected = ["Sun"] if f.stem == "kepler_gesetze" else list(STANDARD_BODIES)
        assert sc.standard_bodies == expected, f.name


def test_roundtrip(tmp_path):
    sc = Scenario.from_dict({"epoch": "2030-01-01", "customBodies": [body(1, massKg=1e20)],
                             "maneuvers": []})
    p = tmp_path / "s.json"
    save_scenario(sc, p)
    again = load_scenario(p)
    assert again.to_dict() == sc.to_dict()
    assert json.loads(p.read_text(encoding="utf-8"))["customBodies"][0]["massKg"] == 1e20


def test_at_most_twelve_custom_bodies():
    Scenario.from_dict({"epoch": "2030-01-01", "customBodies": [body(i) for i in range(12)]})
    with pytest.raises(ScenarioError, match="Höchstens 12"):
        Scenario.from_dict({"epoch": "2030-01-01", "customBodies": [body(i) for i in range(13)]})


@pytest.mark.parametrize("bad, msg", [
    ({"standardBodies": ["Sun", "Vulkan"]}, "Unbekannte"),
    ({"standardBodies": ["Earth"]}, "Sonne"),
    ({"customBodies": [body(1), body(1)]}, "eindeutig"),
    ({"customBodies": [body(1, id="Earth")]}, "Standardkörper"),
    ({"customBodies": [body(1, init={"type": "keplerElements", "center": "Sun", "aAu": 1})]}, "fehlen"),
    ({"customBodies": [body(1)], "maneuvers": [{"body": "b1", "time": "2031-01-01", "deltaVKmS": [1, 0, 0]}]},
     None),
    ({"customBodies": [body(1)], "maneuvers": [{"body": "b1", "time": "2020-01-01", "deltaVKmS": [1, 0, 0]}]},
     "vor der Epoche"),
    ({"customBodies": [body(1)], "maneuvers": [{"body": "x", "time": "2031-01-01", "deltaVKmS": [1, 0, 0]}]},
     "unbekannten"),
])
def test_validation(bad, msg):
    d = {"epoch": "2030-01-01", **bad}
    if msg is None:
        Scenario.from_dict(d)
    else:
        with pytest.raises(ScenarioError, match=msg):
            Scenario.from_dict(d)


def test_collision_is_reported():
    """Ein Körper, der direkt auf die Erde zufällt, löst ein Kollisionsereignis aus."""
    sc = Scenario.from_dict({
        "epoch": "2030-01-01",
        "customBodies": [{"id": "rock", "kind": "asteroid", "radiusKm": 1.0,
                          "init": {"type": "stateVector", "center": "Earth",
                                   "positionAu": [0.0002, 0, 0], "velocityAuPerDay": [-0.002, 0, 0]}}],
    })
    sim = SolarSystemSimulation(sc, Ephemeris.load())
    with pytest.raises(CollisionError) as info:
        sim.integrate_to(5.0)
    assert ("Earth", "rock") in info.value.pairs
