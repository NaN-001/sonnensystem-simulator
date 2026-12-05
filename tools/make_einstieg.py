"""Erzeugt die Notebook-Serie „Einstieg: vom Anfangswertproblem zum Mondflug“ (deutsch und englisch).

Aufruf (aus dem Projektordner):
    .venv/bin/python tools/make_einstieg.py            # schreiben und ausführen (mit Ausgaben)
    .venv/bin/python tools/make_einstieg.py --no-run   # nur schreiben
    .venv/bin/python tools/make_einstieg.py n2         # nur Notebook 2

Inhalte: ``tools/einstieg/n1.py`` … ``n5.py``. Jede Datei definiert ``FILES`` (Dateinamen je Sprache),
``WORDS`` (kurze Texte, die im Code als ``{{schlüssel}}`` stehen, z. B. Achsenbeschriftungen) und
``CELLS``, eine Liste aus

* ``md(de, en)``                – Text,
* ``code(src)``                 – Code (gleich für beide Sprachen, ``{{…}}`` wird ersetzt),
* ``solution_md(de, en)``       – Lösung als Text (aufklappbar über <details>),
* ``solution_code(src)``        – Lösung als Code (eingeklappte Zelle, läuft trotzdem mit).

Lösungszellen tragen das Tag ``solution``. Ergebnis:

* ``notebooks/einstieg/`` und ``notebooks/en/getting_started/`` – mit eingeklappten Lösungen,
* ``notebooks/ohne_loesungen/einstieg/`` und ``notebooks/en/no_solutions/getting_started/`` – dieselben
  Notebooks ohne Lösungszellen und ohne Ausgaben (Fassung für Lehrende zum Austeilen); erzeugt mit
  ``tools/strip_solutions.py``, das auch einzelne Notebooks bearbeiten kann.
"""
from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from strip_solutions import strip_notebook  # noqa: E402

OUT = {"de": ROOT / "notebooks" / "einstieg", "en": ROOT / "notebooks" / "en" / "getting_started"}
OUT_PLAIN = {"de": ROOT / "notebooks" / "ohne_loesungen" / "einstieg",
             "en": ROOT / "notebooks" / "en" / "no_solutions" / "getting_started"}
MODULES = ["n1", "n2", "n3", "n4", "n5"]

SOLUTION_HINT = {
    "de": "**Lösung** (eingeklappt – zum Aufklappen auf die Zelle bzw. den Balken links daneben klicken). "
          "Achtung: Ausführen überschreibt Ihre eigene Fassung.",
    "en": "**Solution** (collapsed – click the cell or the bar to its left to expand it). "
          "Note: running it overwrites your own version.",
}
SOLUTION_SUMMARY = {"de": "Lösung", "en": "Solution"}


# ------------------------------------------------------------------ Bausteine für die Inhalte
def md(de: str, en: str) -> tuple:
    return ("md", {"de": de, "en": en}, False)


def code(src: str) -> tuple:
    return ("code", src, False)


def solution_md(de: str, en: str) -> tuple:
    return ("md", {"de": de, "en": en}, True)


def solution_code(src: str) -> tuple:
    return ("code", src, True)


# ------------------------------------------------------------------ Notebook bauen
def _lines(text: str) -> list[str]:
    text = text.strip("\n")
    parts = text.split("\n")
    return [p + "\n" for p in parts[:-1]] + [parts[-1]]


def _fill(src: str, words: dict, lang: str) -> str:
    def rep(m):
        key = m.group(1)
        if key not in words[lang]:
            raise KeyError(f"{{{{{key}}}}} fehlt in WORDS[{lang!r}]")
        return words[lang][key]
    return re.sub(r"\{\{(\w+)\}\}", rep, src)


def build(mod, lang: str) -> dict:
    cells = []
    for kind, content, is_solution in mod.CELLS:
        meta: dict = {}
        if is_solution:
            meta["tags"] = ["solution"]
        if kind == "md":
            text = content[lang].strip("\n")
            if is_solution:
                text = (f"<details><summary><b>{SOLUTION_SUMMARY[lang]}</b></summary>\n\n{text}\n\n</details>")
            cells.append({"cell_type": "markdown", "metadata": meta, "source": _lines(text)})
        else:
            src = _fill(content, mod.WORDS, lang)
            if is_solution:
                cells.append({"cell_type": "markdown", "metadata": {"tags": ["solution"]},
                              "source": _lines(SOLUTION_HINT[lang])})
                meta["jupyter"] = {"source_hidden": True}
            cells.append({"cell_type": "code", "metadata": meta, "execution_count": None,
                          "outputs": [], "source": _lines(src)})
    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


def _with_ids(nb: dict, stem: str) -> dict:
    for k, c in enumerate(nb["cells"]):
        c["id"] = f"{stem[:20]}-{k:03d}".replace("_", "-")
    return nb


def main(argv: list[str]) -> int:
    run = "--no-run" not in argv
    only = [a for a in argv if not a.startswith("--")]
    written = []
    for name in (only or MODULES):
        mod = importlib.import_module(f"einstieg.{name}")
        for lang in ("de", "en"):
            nb = _with_ids(build(mod, lang), Path(mod.FILES[lang]).stem)
            path = OUT[lang] / mod.FILES[lang]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            plain = OUT_PLAIN[lang] / mod.FILES[lang]
            plain.parent.mkdir(parents=True, exist_ok=True)
            plain.write_text(json.dumps(strip_notebook(nb), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            written.append(path)
            print(f"→ {path.relative_to(ROOT)}")
    if run:
        for path in written:
            print(f"  führe aus: {path.name}", flush=True)
            before = set(path.parent.iterdir())
            r = subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute",
                                "--inplace", "--ExecutePreprocessor.timeout=600", str(path)],
                               cwd=path.parent, capture_output=True, text=True)
            for p in set(path.parent.iterdir()) - before:   # z. B. mein_heun.py aus Notebook 5
                if p.is_file():
                    p.unlink()
            if r.returncode:
                print(r.stderr[-3000:])
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
