"""Hauptfenster: passt auf niedrige Bildschirme, Vollbild lässt sich verlassen (Rückmeldungen unter Windows).

Läuft auch in der Windows-CI (.github/workflows/windows.yml). Die gespeicherte Sprache bleibt unberührt."""
import sys

import pytest

pytest.importorskip("pyvistaqt")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDockWidget  # noqa: E402

from nbody_core import Scenario  # noqa: E402

WAIT_FULLSCREEN = 1500 if sys.platform == "darwin" else 600     # macOS: Übergangsanimation


@pytest.fixture(scope="module")
def win():
    from sonnensystem_app.__main__ import SonnensystemApp
    from sonnensystem_app.main_window import MainWindow

    app = QApplication.instance() or SonnensystemApp(sys.argv[:1])
    w = MainWindow(Scenario(epoch="2026-12-05T00:00:00Z", name="Test"))
    app.window = w
    w.show()
    QTest.qWait(800)
    yield w
    if getattr(w, "_fullscreen", False):
        w._set_fullscreen(False)
        QTest.qWait(WAIT_FULLSCREEN)
    w._dirty = False
    w.close()
    QTest.qWait(200)


def _docks(w):
    return [d for d in w.findChildren(QDockWidget) if d is not w.time_dock]


def test_window_fits_low_screens(win):
    """Windows, 2560 × 1600 bei 150 %: rund 1000 Punkte Höhe. Früher verlangte das Fenster 1133 Punkte;
    maximiert quetschte Qt die Docks darunter, Reiter und Hinweise überlappten."""
    assert win.minimumSizeHint().height() <= 600
    assert win.height() <= win.screen().availableGeometry().height()
    for dock in _docks(win):
        assert dock.minimumSizeHint().height() <= 200, dock.windowTitle()


def _enter_fullscreen(w):
    w.fullscreen_action.setChecked(True)
    QTest.qWait(WAIT_FULLSCREEN)
    assert w._fullscreen and w.isFullScreen() and not w.body_dock.isVisible()


def _left(w):
    QTest.qWait(WAIT_FULLSCREEN)
    menu_ok = w.menuBar().isNativeMenuBar() or w.menuBar().isVisible()     # macOS: Menü oben am Bildschirm
    return not w._fullscreen and not w.isFullScreen() and menu_ok and w.body_dock.isVisible()


@pytest.mark.parametrize("key", [Qt.Key_Escape, Qt.Key_F11])
def test_fullscreen_ends_with_key_wherever_the_focus_is(win, key):
    _enter_fullscreen(win)
    target = QApplication.focusWidget() or win.scene
    QTest.keyClick(target, key)
    assert _left(win)


def test_fullscreen_ends_with_key_on_the_3d_view(win):
    _enter_fullscreen(win)
    QTest.keyClick(win.scene, Qt.Key_Escape)
    assert _left(win)


def test_fullscreen_ends_with_a_click_on_the_exit_label(win):
    """Ausweg ohne Tastatur: „✕ Vollbild beenden“ oben rechts."""
    _enter_fullscreen(win)
    win.scene.render()
    QTest.qWait(100)
    box = win.scene._exit_box                       # Display-Pixel, y von unten
    assert box is not None
    dpr = win.scene.devicePixelRatioF()
    x = (box[0] + box[2]) / 2 / dpr
    y = win.scene.height() - (box[1] + box[3]) / 2 / dpr
    QTest.mouseClick(win.scene, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
    assert _left(win)


def test_hd_dialog_names_the_texture_limit(win):
    """Rückmeldung Raspberry Pi 500+: kein HD/Relief zu sehen – der Dialog sagt, woran es liegen kann."""
    old = win.scene._max_texture
    try:
        notes = []
        for limit in (4096, 2048, None):                  # verkleinert / zu klein / noch unbekannt
            win.scene._max_texture = limit
            notes.append(win._hd_gpu_note())
        assert "4096" in notes[0] and "2048" in notes[1] and len(set(notes)) == 3
    finally:
        win.scene._max_texture = old
