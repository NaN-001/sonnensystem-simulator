"""Optionales HD-Paket: Oberflächenkarten in 8192 px und Reliefkarten für Körper, denen man nahe kommt.

Das Paket ist nicht in den App-Paketen (Plattenplatz), sondern eine eigene Datei im GitHub-Release
(``HD_PACKAGE``, gebaut von ``tools/make_hd_package.py``). Die App lädt es auf Wunsch herunter
(Menü *Darstellung → HD-Texturen herunterladen …*) und entpackt es ins Benutzerverzeichnis. Im
Entwicklungsstand genügt ``data/textures/hd/`` (``tools/fetch_assets.py --only hd``).

Die Szene nimmt eine HD-Karte erst, wenn der Körper so groß im Bild ist, dass die normale Karte
gestreckt würde (``wants_hd``), und gibt sie wieder frei, wenn er klein wird. Reliefkarten (Normal-Maps
aus Höhendaten, ``tools/fetch_assets.py --only relief``) kommen dazu, sobald der Körper etwa ein Fünftel
des 3D-Fensters bedeckt (``wants_relief``): Krater und Gebirge werfen dann Licht und Schatten.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from nbody_core.resources import DATA_DIR

# Körper → Datei im Paket (tools/fetch_assets.py: HD_TEXTURES, HD_SURVEY, fetch_saturn_hd). Es fehlen Jupiter,
# Uranus, Neptun (keine freien Karten über 4k) und Venus (nur Radarkarte unter den Wolken). Saturn: normale Karte
# vergrößert, nur der Nordpol (Sechseck) aus einer Cassini-Aufnahme wirklich schärfer.
HD_FILES = {"Sun": "sun.jpg", "Earth": "earth.jpg", "Moon": "moon.jpg", "Mercury": "mercury.jpg",
            "Mars": "mars.jpg", "Saturn": "saturn.jpg",
            "Io": "io.jpg", "Europa": "europa.jpg", "Ganymede": "ganymede.jpg",
            "Callisto": "callisto.jpg", "Titan": "titan.jpg"}
NIGHT_FILE = "earth_night.png"                            # Stadtlichter der Erde
RELIEF_FILES = {"Earth": "earth_relief.jpg", "Moon": "moon_relief.jpg", "Mars": "mars_relief.jpg"}
# Zur HD-Sonne (sun.jpg aus SDO-Aufnahmen): Granulation als Modell (nahtlose Kachel) und Protuberanzen-Saum
SUN_GRANULATION = "sun_granulation.png"
SUN_PROMINENCES = "sun_prominences.png"
HD_PACKAGE = "Sonnensystem-HD-Texturen.zip"
HD_URL = "https://github.com/NaN-001/sonnensystem-simulator/releases/latest/download/" + HD_PACKAGE
MANIFEST = "MANIFEST.json"
DEV_DIR = DATA_DIR / "textures" / "hd"
# Umschalten mit Hysterese: Die normale Karte (Breite w) wird gestreckt, sobald der Körperdurchmesser
# im Bild w/π Bildpunkte übersteigt (in der Scheibenmitte deckt dann ein Kartenpunkt mehr als einen
# Bildpunkt). Etwas früher laden, deutlich später wieder freigeben.
UP, DOWN = 0.8, 0.5
# Relief: Anteil der Körperscheibe an der Fensterfläche (an, aus)
RELIEF_UP, RELIEF_DOWN = 0.20, 0.12


def user_dir() -> Path:
    """Ort des heruntergeladenen Pakets (schreibbar, bleibt bei App-Updates erhalten)."""
    from PySide6.QtCore import QStandardPaths
    base = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    return (Path(base) if base else Path.home() / ".sonnensystem") / "HD-Texturen"


def folders() -> list[Path]:
    return [p for p in (user_dir(), DEV_DIR) if p.is_dir()]


def find(filename: str) -> Path | None:
    for folder in folders():
        path = folder / filename
        if path.is_file():
            return path
    return None


def installed() -> bool:
    return any(find(f) is not None for f in (*HD_FILES.values(), *RELIEF_FILES.values()))


def outdated() -> bool:
    """Heruntergeladenes Paket aus einer älteren Version: Es fehlen Dateien, die diese Version kennt
    (z. B. saturn.jpg seit 0.14). Dann bietet die App „Aktualisieren …“ an."""
    target = user_dir()
    if not target.is_dir():
        return False
    wanted = (*HD_FILES.values(), *RELIEF_FILES.values(), NIGHT_FILE, SUN_GRANULATION, SUN_PROMINENCES)
    return any(not (target / name).is_file() for name in wanted)


def sources() -> dict:
    """Quellenangaben der HD-Karten (für das Fenster „Bildquellen“)."""
    for folder in folders():
        p = folder / "SOURCES.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    return {}


def wants_hd(diameter_px: float, base_width: int, current: bool) -> bool:
    """Soll ein Körper mit ``diameter_px`` Bildpunkten Durchmesser die HD-Karte tragen?"""
    limit = base_width / math.pi
    return diameter_px > (DOWN if current else UP) * limit


def wants_relief(diameter_px: float, window_px: tuple[int, int], current: bool) -> bool:
    """Reliefkarte zeigen? Ab RELIEF_UP der Fensterfläche (Scheibe π d²/4), aus unter RELIEF_DOWN."""
    w, h = window_px
    fraction = math.pi * diameter_px ** 2 / 4.0 / max(w * h, 1)
    return fraction > (RELIEF_DOWN if current else RELIEF_UP)


# ------------------------------------------------------------------ Paket installieren/entfernen
def install_zip(zip_path: Path, target: Path | None = None) -> Path:
    """Paket prüfen (Manifest mit SHA-256 je Datei) und entpacken; ersetzt eine ältere Fassung."""
    target = target or user_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        manifest = json.loads(z.read(MANIFEST))
        names = set(z.namelist())
        tmp = Path(tempfile.mkdtemp(prefix=".hd-", dir=target.parent))
        try:
            for entry in manifest["files"]:
                name = entry["name"]
                if name not in names or "/" in name or "\\" in name or name.startswith("."):
                    raise ValueError(f"Paket unvollständig oder fehlerhaft: {name}")
                data = z.read(name)
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    raise ValueError(f"Prüfsumme stimmt nicht: {name}")
                (tmp / name).write_bytes(data)
            (tmp / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            if target.exists():
                shutil.rmtree(target)
            tmp.rename(target)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return target


def download(progress: Callable[[int, int], bool] | None = None, url: str | None = None) -> Path:
    """Paket herunterladen und installieren. ``progress(geladen, gesamt)`` darf False liefern = abbrechen."""
    req = urllib.request.Request(url or HD_URL, headers={"User-Agent": "Sonnensystem (HD-Texturen)"})
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / HD_PACKAGE
        with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(1 << 16):
                f.write(chunk)
                done += len(chunk)
                if progress is not None and progress(done, total) is False:
                    raise InterruptedError("abgebrochen")
        return install_zip(path)


def remove() -> bool:
    target = user_dir()
    if target.exists():
        shutil.rmtree(target)
        return True
    return False
