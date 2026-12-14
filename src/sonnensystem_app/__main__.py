"""Start: ``python -m sonnensystem_app [szenario.json]`` oder ``sonnensystem``.

``--selftest BILD.png``: Fenster öffnen, mindestens 4 s rechnen (höchstens 60 s warten), Bildschirmfoto speichern, Kennwerte
ausgeben und beenden (Rückgabewert 0 = in Ordnung) – zum Prüfen des App-Bundles.
Unter macOS kommen Dateien aus dem Finder (Doppelklick, „Öffnen mit“, aufs Dock-Symbol
ziehen) nicht als Argument, sondern als ``QFileOpenEvent``.
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path
from datetime import datetime, timezone

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from .i18n import tr


def _on_command_line(path: str) -> bool:
    """Steht die Datei schon auf der Befehlszeile des Prozesses?"""
    try:
        target = Path(path).resolve()
        return any(Path(a).resolve() == target for a in sys.argv[1:] if not a.startswith("-"))
    except (OSError, ValueError):
        return False


class SonnensystemApp(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self.window = None
        self.pending: list[str] = []          # Dateien, die vor dem Fenster ankamen

    def event(self, ev) -> bool:
        if ev.type() == QEvent.FileOpen and ev.file():
            if _on_command_line(ev.file()):     # macOS meldet auch Dateien der Befehlszeile so (die öffnet
                return True                     # schon _parse; unter pytest wären es die Testdateien)
            if self.window is None:
                self.pending.append(ev.file())
            else:
                self.window.open_file(ev.file())
            return True
        return super().event(ev)


def _parse(argv: list[str]) -> tuple[str | None, str | None]:
    path, selftest = None, None
    args = [a for a in argv if not a.startswith("-psn_")]      # alte Finder-Kennung
    i = 0
    while i < len(args):
        if args[i] in ("--selftest", "--ringcheck") and i + 1 < len(args):
            if args[i] == "--ringcheck":
                os.environ["SONNENSYSTEM_RINGCHECK"] = args[i + 1]
            else:
                selftest = args[i + 1]
            i += 2
            continue
        path, i = args[i], i + 1
    return path, selftest


def _ringcheck(app, win, folder: str) -> None:
    """Diagnose der Saturnringe auf fremden Grafiktreibern: fliegt zu Saturn, speichert Bilder von Süden mit jedem
    Zwischenwert des Ring-Shaders (scene.RING_DEBUG_OUT), ohne anisotrope Filterung und in der einfachen
    Darstellung nach ``folder`` und beendet die App. Aufruf: ``Sonnensystem --ringcheck ~/ringcheck``."""
    from pathlib import Path

    from PySide6.QtCore import QTimer

    from . import scene as sc
    out = Path(folder).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    view = win.scene
    steps = [("normal", lambda: None)]                        # OIT, wie die App es gewählt hat
    for flag in (True, False):
        word = "mit" if flag else "ohne"
        steps += [(f"{word}-oit", lambda f=flag: (view.renderer.SetUseOIT(f), sc.RING_DEBUG.__setitem__(0, 0))),
                  (f"{word}-oit-orange80", lambda: sc.RING_DEBUG.__setitem__(0, 10)),
                  (f"{word}-oit-deckend", lambda: sc.RING_DEBUG.__setitem__(0, 8))]
    steps += [("ohne-oit-albedo", lambda: sc.RING_DEBUG.__setitem__(0, 7)),
              ("ohne-oit-einfach", lambda: (sc.RING_DEBUG.__setitem__(0, 0), sc.SAFE_SHADERS.__setitem__("ring", True)))]
    log = open(out / "ringcheck.txt", "w", encoding="utf-8")
    rw = view.ren_win
    log.write("\n".join(rw.ReportCapabilities().splitlines()[:4]) + "\n")
    from vtkmodules.vtkCommonCore import vtkCommand, vtkOutputWindow

    def vtk_message(_obj, event, text=None):
        log.write(f"[{event}] {text}\n")
        log.flush()
    vtk_message.CallDataType = "string0"
    for ev in (vtkCommand.ErrorEvent, vtkCommand.WarningEvent):
        vtkOutputWindow.GetInstance().AddObserver(ev, vtk_message)
    vtkOutputWindow.GetInstance().DisplayErrorText("ringcheck: Testmeldung (VTK-Meldungen werden mitgeschrieben)")

    def apply(k: int) -> None:
        if k == len(steps):
            log.close()
            print(f"ringcheck: Bilder in {out}", flush=True)
            win._dirty = False
            win.close()
            app.exit(0)
            return
        if k == 0:
            tex = view._actors["Saturn"]["ring_actor"].texture
            log.write(f"Ringtextur: {tex is not None}"
                      + (f" {tex.GetInput().GetDimensions()} Komponenten "
                         f"{tex.GetInput().GetPointData().GetScalars().GetNumberOfComponents()}" if tex is not None else "")
                      + "\n")
        name, setup = steps[k]
        setup()
        log.write(f"Schritt {k:02d}-{name}: RING_DEBUG {sc.RING_DEBUG[0]} · SAFE {sc.SAFE_SHADERS} · "
                  f"OIT {view.renderer.GetUseOIT()}\n")
        ring = view._actors["Saturn"]["ring_actor"]
        sc._set_ring_shader(ring, ring.texture is not None)
        view.render()
        QTimer.singleShot(1500, lambda: shoot(k, name))

    def shoot(k: int, name: str) -> None:
        view.render()
        view.grab().save(str(out / f"{k:02d}-{name}.png"))
        ring = view._actors["Saturn"]["ring_actor"]
        log.write(f"  gespeichert; Ersetzungen {ring.GetShaderProperty().GetNumberOfShaderReplacements()}, "
                  f"sichtbar {ring.GetVisibility()}, Textur {ring.texture is not None}\n")
        log.flush()
        apply(k + 1)

    def start():
        win._set_focus("Saturn")
        QTimer.singleShot(4000, lambda: view.view_tilt(-25, 6))
        QTimer.singleShot(8000, lambda: apply(0))
    QTimer.singleShot(2500, start)


def _selftest(app: SonnensystemApp, win, png: str) -> None:
    from PySide6.QtCore import QTimer

    if sys.stdout is None:                   # Windows-Programm ohne Konsole: Ausgabe in BILD.png.log
        sys.stdout = sys.stderr = open(png + ".log", "w", encoding="utf-8")
    for stream in (sys.stdout, sys.stderr):  # Windows-Konsole (cp1252) kennt kein „Δ“
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    def go():
        # möglichst viel Darstellung einschalten, damit im Bundle fehlende Module auffallen
        from .smallbodies import GROUPS

        win.scene.set_sky(True)
        win.scene.set_near_stars(True, names=True)   # nahe Sterne (vtkPointGaussianMapper)
        for key in GROUPS:
            win.scene.set_small_bodies(key, True)
        win.compare_panel._toggle()                  # Integratorvergleich (pyqtgraph, Geister)
        win._toggle_run()

    started = [0.0]

    def check():
        snap = win.controller.latest()
        cv = snap.comparison if snap is not None else None
        ok = (snap is not None and snap.t > 0 and snap.energy_error < 1e-9
              and cv is not None and len(cv.histories[0].t) > 1)
        waited = time.monotonic() - started[0]
        # mindestens 4 s rechnen; auf langsamen Rechnern (Software-OpenGL in CI) bis zu 60 s warten
        if (ok and waited >= 4.0) or waited >= 60.0:
            done(snap, cv, ok, waited)
        else:
            QTimer.singleShot(500, check)

    def done(snap, cv, ok, waited):
        try:
            report(snap, cv, ok, waited)
        except Exception:                            # nie hängen bleiben, wenn die Ausgabe scheitert
            traceback.print_exc()
            ok = False
        win._dirty = False
        win.close()
        app.exit(0 if ok else 1)

    def report(snap, cv, ok, waited):
        from nbody_core.physics import _library
        textures = sum(1 for parts in win.scene._actors.values()
                       if parts["actor"].GetTexture() is not None) if hasattr(win.scene, "_actors") else 0
        try:
            renderer = win.scene.ren_win.ReportCapabilities().split("OpenGL renderer string:")[1].split("\n")[0].strip()
        except Exception:
            renderer = "?"
        win.grab().save(png)
        sky_map = getattr(win.scene, "_sky_map", None)
        sky = f"{sky_map[1]} px (Grenze {win.scene._max_texture})" if sky_map else "aus"
        near = getattr(win.scene, "_near", None)
        sky += f", {len(near['stars'])} nahe Sterne" if near else ", nahe Sterne fehlen"
        print(f"selftest: {'ok' if ok else 'FEHLER'} · {snap.date if snap else '–'} · "
              f"{len(snap.names) if snap else 0} Körper · {textures} Texturen · "
              f"ΔE/E {snap.energy_error if snap else float('nan'):.1e} · Vergleich {'ja' if cv else 'nein'} · "
              f"Vorhersage {'ja' if getattr(win, '_forecast', None) is not None else 'nein'} · "
              f"Zusatzkräfte {'C' if _library() is not None else 'NumPy'} · "
              f"Sternkarte {sky} · {waited:.0f} s · OpenGL {renderer} · Bild {png}", flush=True)

    def start():
        try:
            go()
        except Exception:                            # Fehler zeigen, aber trotzdem Bild und Kennwerte liefern
            traceback.print_exc()
        started[0] = time.monotonic()
        QTimer.singleShot(500, check)

    QTimer.singleShot(1500, start)


def _linux_setup() -> None:
    """Vor dem Anlegen der QApplication: unter Wayland über XWayland (xcb) zeichnen.

    VTKs OpenGL-Fenster in Qt funktioniert unter nativem Wayland nicht zuverlässig (schwarze
    oder fehlende 3D-Ansicht). Wer es trotzdem will: ``QT_QPA_PLATFORM=wayland`` setzen.
    """
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    if _is_raspberry_pi():
        # Der Mesa-Treiber des Pi (V3D) meldet nur OpenGL 3.1, VTK verlangt 3.2 – die benutzten
        # Funktionen kann er aber. Ohne diese Angabe fiele VTK auf langsames Software-OpenGL zurück.
        os.environ.setdefault("MESA_GL_VERSION_OVERRIDE", "3.3")
        os.environ.setdefault("MESA_GLSL_VERSION_OVERRIDE", "330")


def _windows_setup() -> None:
    """Eigene App-Kennung, damit die Taskleiste das Sonnensystem-Symbol zeigt statt das von Python."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Sonnensystem.Simulator")
    except (AttributeError, OSError):
        pass


def _is_raspberry_pi() -> bool:
    try:
        with open("/proc/device-tree/model", "rb") as f:
            return b"Raspberry Pi" in f.read()
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    _linux_setup()
    _windows_setup()
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QMessageBox

    from nbody_core.resources import ROOT

    app = QApplication.instance() or SonnensystemApp(sys.argv[:1])
    app.setApplicationName("Sonnensystem")
    from . import i18n
    i18n.set_language(i18n.saved_language())
    i18n.install_qt_translations(app)
    if not sys.platform.startswith("darwin"):           # macOS: Symbol kommt aus dem Bundle
        app.setDesktopFileName("sonnensystem")            # passt zu sonnensystem.desktop (Taskleiste)
        icon = ROOT / "packaging" / "Sonnensystem.png"
        if icon.is_file():
            app.setWindowIcon(QIcon(str(icon)))
    from . import splash as splashmod
    splash = splashmod.show(app)             # Rückmeldung, solange die schweren Programmteile laden
    app.processEvents()                      # FileOpen-Ereignisse beim Start abholen
    if splash:
        splash.step(tr("Programmteile werden geladen …"))
    from nbody_core import Scenario, ScenarioError, load_scenario

    from .main_window import MainWindow
    path, selftest = _parse(argv)
    pending = getattr(app, "pending", [])
    if path is None and pending:
        path = pending.pop(0)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    scenario = Scenario(epoch=today, name=tr("Sonnensystem heute"))
    if path:
        try:
            scenario = load_scenario(path)
        except (ScenarioError, OSError, ValueError, KeyError) as e:
            if splash:
                splash.hide()                # die Meldung nicht hinter dem Startbildschirm verstecken
            QMessageBox.warning(None, tr("Szenario fehlerhaft"), tr('{0}: {1}\n\nEs startet das Sonnensystem heute.').format(path, e))
            path = None
    if splash:
        splash.step(tr("Fenster wird aufgebaut …"))
    win = MainWindow(scenario, path=path)
    if isinstance(app, SonnensystemApp):
        app.window = win
    win.show()
    if splash:
        splash.finish(win)
    for p in pending:
        win.open_file(p)
    if selftest:
        _selftest(app, win, selftest)
    elif os.environ.get("SONNENSYSTEM_RINGCHECK"):
        _ringcheck(app, win, os.environ["SONNENSYSTEM_RINGCHECK"])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
