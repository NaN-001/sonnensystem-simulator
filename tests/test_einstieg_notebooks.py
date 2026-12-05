"""Notebook-Serie „Einstieg“ (notebooks/einstieg, notebooks/en/getting_started): aktuell, lauffähig,
Fassung ohne Lösungen wirklich ohne Lösungen."""
import importlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
make = importlib.import_module("make_einstieg")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _source(cell) -> str:
    return "".join(cell["source"])


CASES = [(name, lang) for name in make.MODULES for lang in ("de", "en")]


@pytest.mark.parametrize("name,lang", CASES)
def test_notebooks_match_generator(name, lang):
    """Wer tools/einstieg/*.py ändert, muss tools/make_einstieg.py laufen lassen."""
    mod = importlib.import_module(f"einstieg.{name}")
    built = make.build(mod, lang)
    nb = _load(make.OUT[lang] / mod.FILES[lang])
    assert [_source(c) for c in nb["cells"]] == [_source(c) for c in built["cells"]]
    plain = _load(make.OUT_PLAIN[lang] / mod.FILES[lang])
    assert [_source(c) for c in plain["cells"]] == [_source(c) for c in built["cells"]
                                                     if "solution" not in c["metadata"].get("tags", [])]


@pytest.mark.parametrize("name,lang", CASES)
def test_full_version_executed_without_errors(name, lang):
    mod = importlib.import_module(f"einstieg.{name}")
    nb = _load(make.OUT[lang] / mod.FILES[lang])
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert all(c["execution_count"] for c in code), "Notebook nicht ausgeführt"
    for c in code:
        assert not any(o.get("output_type") == "error" for o in c["outputs"])
    assert any("✓" in "".join(o.get("text", "")) for c in code for o in c["outputs"])


@pytest.mark.parametrize("name,lang", CASES)
def test_plain_version_has_no_solutions_and_no_outputs(name, lang):
    mod = importlib.import_module(f"einstieg.{name}")
    nb = _load(make.OUT_PLAIN[lang] / mod.FILES[lang])
    for c in nb["cells"]:
        assert "solution" not in c["metadata"].get("tags", [])
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and c["execution_count"] is None
    full = _load(make.OUT[lang] / mod.FILES[lang])
    n_solutions = sum("solution" in c["metadata"].get("tags", []) for c in full["cells"])
    assert n_solutions > 0 and len(full["cells"]) - len(nb["cells"]) == n_solutions


@pytest.mark.parametrize("name", make.MODULES)
def test_code_runs(name, tmp_path, monkeypatch):
    """Alle Codezellen der deutschen Fassung (mit Lösungen) laufen; die Prüfzellen enthalten asserts."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from nbody_core import integrators as reg
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(plt, "show", lambda *a, **k: None)
    monkeypatch.setattr(reg, "_REGISTRY", dict(reg._REGISTRY))     # Notebook 5 meldet Integratoren an
    mod = importlib.import_module(f"einstieg.{name}")
    nb = make.build(mod, "de")
    ns: dict = {"__name__": "__main__"}
    for c in nb["cells"]:
        if c["cell_type"] != "code":
            continue
        src = _source(c)
        if src.startswith("%%writefile"):
            first, _, body = src.partition("\n")
            Path(first.split()[1]).write_text(body, encoding="utf-8")
            continue
        exec(compile(src, f"<{name}>", "exec"), ns)
        plt.close("all")
