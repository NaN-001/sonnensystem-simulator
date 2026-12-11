"""3D-Modelle echter Raumsonden: Maße, Zuordnung im Szenario, Darstellung in der Szene."""
import json

import numpy as np
import pytest

from nbody_core import Scenario, example, load_scenario

pv = pytest.importorskip("pyvista")
from sonnensystem_app import spacecraft_models as sm  # noqa: E402


@pytest.mark.parametrize("key, span_m, axis", [("voyager", 3.66, (0, 1)), ("galileo", 4.8, (0, 1)),
                                               ("cassini", 6.95, (2,)), ("new_horizons", 2.86, ())])
def test_model_dimensions(key, span_m, axis):
    """Hauptantenne bzw. Höhe in wahrer Größe (Meter); Farben je Zelle."""
    m = sm.model(key)
    assert m.n_cells > 500 and m.cell_data["rgb"].shape == (m.n_cells, 3)
    if key == "new_horizons":
        assert sm.extent_m(key) == pytest.approx(span_m, abs=0.1)
        return
    if axis == (2,):
        assert m.bounds[5] - m.bounds[4] == pytest.approx(span_m, abs=0.1)
    else:                                       # Antennenschüssel: Rand bei z > 0, Durchmesser in x
        rim = m.points[(m.points[:, 2] > 0.3) & (np.abs(m.points[:, 1]) < 0.05)]
        assert rim[:, 0].max() - rim[:, 0].min() == pytest.approx(span_m, abs=0.05)


def test_unknown_model_is_ignored():
    assert sm.model("enterprise") is None and sm.extent_m("enterprise") == 0.0


def test_missions_carry_model_and_roundtrip():
    want = {"mission_voyager1": "voyager", "mission_voyager2": "voyager", "mission_galileo": "galileo",
            "mission_cassini": "cassini", "mission_new_horizons": "new_horizons"}
    for name, key in want.items():
        sc = load_scenario(example(name))
        probe = next(b for b in sc.custom_bodies if b.kind == "spacecraft")
        assert probe.model == key
        again = Scenario.from_dict(json.loads(json.dumps(sc.to_dict())))
        assert next(b for b in again.custom_bodies if b.kind == "spacecraft").model == key
    sc = load_scenario(example("mondflug"))
    assert all(b.model is None for b in sc.custom_bodies) and "model" not in json.dumps(sc.to_dict())
