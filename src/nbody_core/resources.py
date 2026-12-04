"""Ort der mitgelieferten Daten (Ephemeriden, Texturen, Beispielszenarien).

Unter ``ROOT`` liegen immer ``data/`` und ``scenarios/``. ``ROOT`` ist

- im App-Bundle (PyInstaller, ``sys.frozen``): das Entpackverzeichnis ``sys._MEIPASS``,
- im Quellbaum (Entwicklung, ``pip install -e``): das Projektverzeichnis,
- nach ``pip install`` (z. B. auf einem JupyterHub): das Paketverzeichnis ``nbody_core``;
  ``pyproject.toml`` bildet dafür ``data/`` und ``scenarios/`` als Unterpakete
  ``nbody_core.data`` und ``nbody_core.scenarios`` ab.
"""
from __future__ import annotations

import sys
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent


def project_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    source = _PACKAGE.parents[1]                       # …/src/nbody_core → Projekt
    if (source / "pyproject.toml").is_file() and (source / "data" / "ephemerides.json").is_file():
        return source
    return _PACKAGE                                    # installiertes Paket


ROOT = project_root()
DATA_DIR = ROOT / "data"
SCENARIO_DIR = ROOT / "scenarios"


def example(name: str) -> Path:
    """Pfad eines mitgelieferten Beispielszenarios, z. B. ``example("jupiter_swingby")``."""
    path = SCENARIO_DIR / (name if name.endswith(".json") else f"{name}.json")
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in SCENARIO_DIR.glob("*.json"))) or "keine"
        raise FileNotFoundError(f"Beispiel {name!r} nicht gefunden; vorhanden: {known}")
    return path


def examples() -> list[str]:
    """Namen der mitgelieferten Beispielszenarien."""
    return sorted(p.stem for p in SCENARIO_DIR.glob("*.json"))


__all__ = ["project_root", "ROOT", "DATA_DIR", "SCENARIO_DIR", "example", "examples"]
