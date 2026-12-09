"""Diagnose der Saturn-Darstellung (CI und Rechner ohne Mac): rendert Saturn von Süden und Norden mit Texturen
und speichert die Bilder nach $RING_CHECK_DIR (Standard: dist/). Gibt OpenGL-Treiber und den Stand der
Shader-Sicherung (scene.SAFE_SHADERS) aus. Aufruf: ``python tools/ring_check.py`` (unter Linux mit xvfb-run)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("SONNENSYSTEM_UI", "expert")
from PySide6.QtCore import QTimer  # noqa: E402

from nbody_core import Scenario  # noqa: E402
from sonnensystem_app import scene as sc  # noqa: E402
from sonnensystem_app.__main__ import SonnensystemApp  # noqa: E402
from sonnensystem_app.main_window import MainWindow  # noqa: E402

OUT = Path(os.environ.get("RING_CHECK_DIR", "dist"))
OUT.mkdir(parents=True, exist_ok=True)
app = SonnensystemApp(sys.argv[:1])
win = MainWindow(Scenario(epoch="2026-12-08T00:00:00Z", name="Ringprüfung"))
app.window = win
win.resize(1400, 900)
win.show()


def shot(name: str) -> None:
    path = OUT / f"ringcheck-{name}.png"
    win.scene.grab().save(str(path))
    print("Bild:", path, flush=True)


def finish() -> None:
    rw = win.scene.ren_win
    print("OpenGL:", rw.ReportCapabilities().splitlines()[:4] if hasattr(rw, "ReportCapabilities") else "?")
    print("SAFE_SHADERS:", sc.SAFE_SHADERS, flush=True)
    win._dirty = False
    win.close()
    app.exit(0)


def start() -> None:
    win._set_focus("Saturn")
    QTimer.singleShot(4000, lambda: win.scene.view_tilt(-25, 10))
    QTimer.singleShot(8000, lambda: shot("sued"))
    QTimer.singleShot(8500, lambda: win.scene.view_tilt(35, 10))
    QTimer.singleShot(12500, lambda: shot("nord"))
    QTimer.singleShot(13000, lambda: win.scene.view_tilt(-8, 4))
    QTimer.singleShot(17000, lambda: shot("nah"))
    QTimer.singleShot(17500, finish)


QTimer.singleShot(2500, start)
app.exec()
