"""Entfernt Lösungen aus Übungsnotebooks (Fassung zum Austeilen).

Aufruf:
    python tools/strip_solutions.py EINGABE.ipynb [AUSGABE.ipynb]
    python tools/strip_solutions.py ORDNER [ZIELORDNER]

Entfernt werden alle Zellen mit dem Tag ``solution`` (Lösungstexte und eingeklappte Lösungszellen);
alle Ausgaben werden gelöscht. Ohne Ziel wird neben der Eingabe ``…_ohne_loesungen.ipynb`` geschrieben.
Braucht nur die Python-Standardbibliothek.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path


def strip_notebook(nb: dict) -> dict:
    out = copy.deepcopy(nb)
    cells = []
    for c in out["cells"]:
        if "solution" in c.get("metadata", {}).get("tags", []):
            continue
        if c["cell_type"] == "code":
            c["outputs"] = []
            c["execution_count"] = None
            c.get("metadata", {}).pop("execution", None)
        cells.append(c)
    out["cells"] = cells
    return out


def strip_file(src: Path, dst: Path) -> None:
    nb = json.loads(src.read_text(encoding="utf-8"))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(strip_notebook(nb), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{src} -> {dst}")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    src = Path(argv[0])
    if src.is_dir():
        dst = Path(argv[1]) if len(argv) > 1 else src.with_name(src.name + "_ohne_loesungen")
        for p in sorted(src.glob("*.ipynb")):
            strip_file(p, dst / p.name)
    else:
        dst = Path(argv[1]) if len(argv) > 1 else src.with_name(src.stem + "_ohne_loesungen.ipynb")
        strip_file(src, dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
