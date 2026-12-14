"""Sprachdateien ``src/sonnensystem_app/locale/<sprache>.json`` auf den Stand des Quelltexts bringen.

Gesammelt werden alle ``tr("…")``-Aufrufe mit festem Text sowie die Konstanten, die erst bei der
Anzeige übersetzt werden (Integrator- und Schrittlisten, Zeitraffer, Körpernamen, Vorlagen …).
Fehlende Schlüssel kommen mit leerem Wert hinzu (dann erscheint der deutsche Text), nicht mehr
benutzte werden entfernt. Aufruf: ``.venv/bin/python tools/i18n_update.py`` – danach die leeren
Einträge übersetzen; ``tests/test_i18n.py`` meldet, was fehlt.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "sonnensystem_app"
sys.path.insert(0, str(ROOT / "src"))


def static_texts() -> list[str]:
    out: list[str] = []
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                out.append(node.args[0].value)
    return out


def constant_texts() -> list[str]:
    """Konstanten auf Modulebene, die bei der Anzeige mit tr() übersetzt werden."""
    from sonnensystem_app import custom_bodies as cb
    from sonnensystem_app.choices import INTEGRATOR_CHOICES, PHYSICS_CHOICES, STEP_CHOICES
    from sonnensystem_app.controller import RATE_PRESETS
    from sonnensystem_app.geometry import DISTANCE_LABELS
    from sonnensystem_app.main_window import KIND_LABELS
    from sonnensystem_app.nearstars import GERMAN as STAR_NAMES
    from sonnensystem_app.scene import GERMAN
    from sonnensystem_app.smallbodies import GROUPS

    out = [t for _k, label, tip in INTEGRATOR_CHOICES for t in (label, tip)]
    out += [label for label, _v in STEP_CHOICES]
    out += [t for _k, label, tip in PHYSICS_CHOICES for t in (label, tip)]
    out += [label for label, _v in RATE_PRESETS]
    out += list(KIND_LABELS.values()) + list(cb.KINDS.values()) + list(cb.MASS_UNITS)
    out += [t for p in cb.PRESETS for t in (p.label, p.tip)]
    out += [label for label, _c, _col in GROUPS.values()]
    out += list(GERMAN.values())
    out += list(DISTANCE_LABELS)
    out += list(STAR_NAMES.values())
    return out


def catalog() -> list[str]:
    """Alle zu übersetzenden Texte, ohne Doppelte, in der Reihenfolge des Auftretens."""
    seen: dict[str, None] = {}
    for t in static_texts() + constant_texts():
        if t.strip():
            seen.setdefault(t, None)
    return list(seen)


def main() -> None:
    from sonnensystem_app.i18n import LANGUAGES, LOCALE_DIR

    keys = catalog()
    LOCALE_DIR.mkdir(exist_ok=True)
    for lang in LANGUAGES:
        if lang == "de":
            continue
        path = LOCALE_DIR / f"{lang}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        new = {k: old.get(k, "") for k in keys}
        gone = [k for k in old if k not in new]
        path.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        missing = sum(1 for v in new.values() if not v)
        print(f"{path.relative_to(ROOT)}: {len(new)} Texte, {missing} ohne Übersetzung, {len(gone)} entfernt")


if __name__ == "__main__":
    main()
