"""Installiertes Paket (``pip install``, z. B. JupyterHub): Daten und Beispiele müssen mitkommen."""
import tomllib
from pathlib import Path

import pytest

from nbody_core import load_scenario, resources

ROOT = Path(__file__).resolve().parents[1]


def test_examples_are_listed_and_loadable():
    names = resources.examples()
    assert {"jupiter_swingby", "hohmann_marsbahn", "mars_vorbeiflug_2029"} <= set(names)
    for name in names:
        assert load_scenario(resources.example(name)).name
    assert resources.example("jupiter_swingby.json") == resources.example("jupiter_swingby")


def test_unknown_example_names_the_known_ones():
    with pytest.raises(FileNotFoundError, match="jupiter_swingby"):
        resources.example("gibt_es_nicht")


def test_installed_package_is_its_own_root(monkeypatch, tmp_path):
    pkg = tmp_path / "site-packages" / "nbody_core"       # kein pyproject.toml darüber
    pkg.mkdir(parents=True)
    monkeypatch.setattr(resources, "_PACKAGE", pkg)
    assert resources.project_root() == pkg


def test_wheel_mapping_covers_all_data_files():
    """Jede Datei unter data/ und scenarios/, die der Kern oder die App liest, steht in package-data."""
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
    dirs, packages, pdata = cfg["package-dir"], set(cfg["packages"]), cfg["package-data"]
    assert dirs["nbody_core.data"] == "data" and dirs["nbody_core.scenarios"] == "scenarios"

    def package_of(path: Path) -> str:
        top, base = ("nbody_core.data", ROOT / "data") if path.is_relative_to(ROOT / "data") \
            else ("nbody_core.scenarios", ROOT / "scenarios")
        rel = path.parent.relative_to(base).parts
        return ".".join((top, *rel))

    tracked = [p for d in ("data", "scenarios") for p in (ROOT / d).rglob("*")
               if p.is_file() and not p.name.startswith(".") and p.suffix in {".json", ".jpg", ".png", ".npz"}
               and not p.is_relative_to(ROOT / "data" / "textures" / "hd")]   # optionales HD-Paket, eigene Datei
    assert tracked
    for p in tracked:
        pkg = package_of(p)
        assert pkg in packages, f"{pkg} fehlt in packages"
        assert any(p.match(pat) for pat in pdata.get(pkg, [])), f"{p.relative_to(ROOT)} fehlt in package-data"
