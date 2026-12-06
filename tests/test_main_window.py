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


def test_right_click_on_comet_name_toggles_full_orbit(win):
    """Rechtsklick auf einen Kometennamen zeigt die ganze Bahnellipse, ein zweiter schaltet sie wieder ab."""
    win.chk_comets.setChecked(True)
    try:
        sc = win.scene
        dpr = sc.devicePixelRatioF()
        w, h = sc.width() * dpr, sc.height() * dpr
        for _ in range(40):                                  # warten, bis Kometen im Bild sind
            QTest.qWait(100)
            hits = []
            for n, (bx, by, box) in sc._screen.items():
                if sc._kinds.get(n) != "comet" or n in sc.hidden:
                    continue
                if box:                                          # lieber auf das Namensfeld
                    hits.insert(0, (n, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
                elif 20 < bx < w - 20 and 20 < by < h - 20:
                    hits.append((n, bx, by))
            hits = [t for t in hits if sc.pick(t[1], t[2]) == t[0]]
            if hits:
                break
        if len({v[:2] for v in sc._screen.values()}) <= 1:
            pytest.skip("3D-Ansicht projiziert nicht (QT_QPA_PLATFORM=offscreen aus einem anderen Test)")
        assert hits
        name, px, py = hits[0]
        x, y = px / dpr, sc.height() - py / dpr
        trail = sc._actors[name]["trail"]
        QTest.mouseClick(sc, Qt.RightButton, Qt.NoModifier, QPoint(int(x), int(y)))
        QTest.qWait(300)
        assert name in sc.full_orbits
        assert trail.n_points == 400 and trail.lines[0] == 401          # geschlossene Ellipse
        QTest.mouseClick(sc, Qt.RightButton, Qt.NoModifier, QPoint(int(x), int(y)))
        QTest.qWait(300)
        assert name not in sc.full_orbits
        assert trail.lines[0] == trail.n_points                          # wieder das kurze Bahnstück
    finally:
        win.chk_comets.setChecked(False)
        win.scene.full_orbits.clear()


def test_quit_in_file_menu_and_in_fullscreen(win):
    """Rückmeldung Raspberry Pi/Windows: im Vollbild fand sich kein Weg, das Programm zu beenden."""
    from PySide6.QtGui import QAction, QKeySequence
    act = win.quit_action
    assert act.menuRole() == QAction.QuitRole                 # macOS: App-Menü, sonst Datei-Menü
    assert act.shortcut() == QKeySequence("Ctrl+Q")
    assert act in win.actions()                                # wirkt auch bei ausgeblendeter Menüleiste
    assert act in win.file_menu.actions()               # Referenz am Fenster: sonst löscht PySide das Menü-Objekt
    assert act.shortcut().toString(QKeySequence.NativeText) in win._hud_text(win.controller.latest())


def test_normal_window_leaves_fullscreen_and_maximized(win):
    """Rückmeldung Raspberry Pi: aus dem Vollbild bzw. bildschirmfüllenden Fenster zurück zum kleinen Fenster."""
    _enter_fullscreen(win)
    win.normal_window_action.trigger()
    QTest.qWait(WAIT_FULLSCREEN + 1200)
    assert not win._fullscreen and not win.isFullScreen() and not win.isMaximized()
    assert win.menuBar().isNativeMenuBar() or win.menuBar().isVisible()
    avail = win.screen().availableGeometry()
    hint = win.minimumSizeHint()                        # Offscreen-Bildschirm (800 px) ist schmaler als das Fenster
    assert win.width() <= max(avail.width() * 0.75, hint.width()) + 1
    assert win.height() <= max(avail.height() * 0.75, hint.height()) + 1
    assert win.normal_window_action in win.view_menu.actions()


def test_right_click_orbit_for_any_body_and_from_scenario_view(win):
    """Ganze Kepler-Bahn auch für Planeten und eigene Körper; ``view.orbits`` schaltet sie beim Öffnen ein."""
    sc = win.scene
    try:
        assert sc.toggle_full_orbit("Mars")
        QTest.qWait(400)
        trail = sc._actors["Mars"]["trail"]
        assert trail.n_points == 721 and trail.lines[0] == 721          # geschlossene Ellipse, fein
        assert win._current_view()["orbits"] == ["Mars"]                 # wird mit dem Szenario gespeichert
        win._apply_view({"orbits": ["Venus", "Earth"]})
        assert sc.full_orbits == {"Venus", "Earth"}
        win._apply_view({})
        assert sc.full_orbits == set()
    finally:
        sc.full_orbits = set()
