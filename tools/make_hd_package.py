"""Baut das optionale HD-Paket für das GitHub-Release: dist/Sonnensystem-HD-Texturen.zip.

Inhalt: die Karten und Reliefkarten aus data/textures/hd/ (vorher ``tools/fetch_assets.py --only hd``
und ``--only relief``), deren
SOURCES.json und ein MANIFEST.json mit Größe und SHA-256 je Datei, das die App beim Installieren
prüft (src/sonnensystem_app/hd_textures.py). Der Dateiname enthält keine Versionsnummer, damit die
App das Paket immer unter …/releases/latest/download/Sonnensystem-HD-Texturen.zip findet – es
gehört deshalb in jedes Release.

Aufruf: .venv/bin/python tools/make_hd_package.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sonnensystem_app.hd_textures import (DEV_DIR, HD_FILES, HD_PACKAGE, MANIFEST, NIGHT_FILE,  # noqa: E402
                                          RELIEF_FILES, SUN_GRANULATION, SUN_PROMINENCES)


def main() -> int:
    wanted = [*HD_FILES.values(), NIGHT_FILE, *RELIEF_FILES.values(), SUN_GRANULATION, SUN_PROMINENCES,
              "SOURCES.json"]
    missing = [f for f in wanted if not (DEV_DIR / f).is_file()]
    if missing:
        print(f"Fehlt in {DEV_DIR}: {missing} – erst tools/fetch_assets.py --only hd bzw. --only relief", file=sys.stderr)
        return 1
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    files = []
    for name in wanted:
        data = (DEV_DIR / name).read_bytes()
        files.append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    manifest = {"package": "Sonnensystem HD-Texturen", "app_version": version,
                "created": time.strftime("%Y-%m-%d"), "files": files}
    out = ROOT / "dist" / HD_PACKAGE
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:   # JPG/PNG sind schon gepackt
        z.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        for name in wanted:
            z.write(DEV_DIR / name, name)
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {len(files)} Dateien)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
