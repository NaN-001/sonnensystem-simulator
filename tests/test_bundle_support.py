"""Unterstützung für das App-Bundle: Datenpfade, Startargumente, Spezifikation."""
import sys
from pathlib import Path

import pytest

from nbody_core import resources

ROOT = Path(__file__).resolve().parents[1]


def test_resources_point_to_project_in_source_tree():
    assert resources.ROOT == ROOT
    assert (resources.DATA_DIR / "ephemerides.json").is_file()
    assert (resources.SCENARIO_DIR / "jupiter_swingby.json").is_file()


def test_resources_use_meipass_when_frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert resources.project_root() == tmp_path


def test_parse_arguments():
    pytest.importorskip("PySide6")
    from sonnensystem_app.__main__ import _parse

    assert _parse([]) == (None, None)
    assert _parse(["a.json"]) == ("a.json", None)
    assert _parse(["-psn_0_12345", "a.json", "--selftest", "x.png"]) == ("a.json", "x.png")
    assert _parse(["--selftest", "x.png"]) == (None, "x.png")


def test_spec_keeps_every_vtk_module_pyvista_can_load():
    """Die Ausschlussliste der Spezifikation darf kein Modul aus pyvistas Tabelle treffen."""
    pv_vtk = pytest.importorskip("pyvista._vtk")
    text = (ROOT / "packaging" / "sonnensystem.spec").read_text()
    assert "_CORE_MODULES" in text and "_PLOTTING_MODULES" in text and "_OPENGL_MODULES" in text
    for table in ("_CORE_MODULES", "_PLOTTING_MODULES", "_OPENGL_MODULES"):
        assert isinstance(getattr(pv_vtk, table), dict)       # bricht, falls pyvista die Tabellen umbenennt


def test_versions_agree():
    import tomllib

    import nbody_core
    import sonnensystem_app

    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert nbody_core.__version__ == version
    assert sonnensystem_app.__version__ == version
