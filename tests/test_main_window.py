"""Hauptfenster: passt auf niedrige Bildschirme, Vollbild lässt sich verlassen (Rückmeldungen unter Windows).

Läuft auch in der Windows-CI (.github/workflows/windows.yml). Die gespeicherte Sprache bleibt unberührt."""
import sys
import numpy as np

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


def test_oblique_view_and_fly_to_day_side(win):
    """Rückmeldung 2026-12-07: Schrägansicht als dritter Blickwinkel; Doppelklick fliegt zur Tagseite."""
    import numpy as np

    from sonnensystem_app import scene as scmod
    from sonnensystem_app.geometry import scale_distances

    sc = win.scene
    assert win.btn_oblique.text() and win.size_slider.value() == 28
    win.btn_oblique.click()
    assert sc._want_zoom and np.allclose(sc._want_dir, scmod.OBLIQUE_DIR)
    seen = {}
    orig = sc._start_camera_move

    def spy(snap, f, instant):
        seen["snap"], seen["f"] = snap, f
        orig(snap, f, instant)
    sc._start_camera_move = spy
    try:
        win._set_focus("Mars")
        QTest.qWait(600)
        assert sc._cam_anim is None or sc._cam_anim["dur"] == scmod.FLY_S
        snap = seen["snap"]
        f = sc._names.index("Mars")
        d = sc._day_side_dir(snap, f, 1.0)
        rel = scale_distances(snap.state[:, :3] - snap.state[f, :3], sc.distance_mode)
        sun = rel[sc._names.index("Sun")] / np.linalg.norm(rel[sc._names.index("Sun")])
        assert d is not None and d @ sun > 0.35 and d[2] > 0          # Tagseite, von schräg oben
    finally:
        sc._start_camera_move = orig
        win._set_focus("Sun")
        QTest.qWait(300)


def test_factsheet_tab_and_glossary(win):
    """Rückmeldung 2026-12-07: Reiter „Steckbrief“ vor den Daten; Hilfe → Glossar durchsuchbar."""
    win._select_body("Mars")
    QTest.qWait(500)
    text = win.factsheet.toPlainText()
    assert "Mars" in text and "687" in text                         # Eckdaten und Beschreibung
    assert not win.factsheet_dock.visibleRegion().isEmpty() or win.factsheet_dock.isVisible()
    win._small_toggled("kuiper", True)                              # Gruppe eingeschaltet: deren Steckbrief
    QTest.qWait(300)
    assert "Kuiper" in win.factsheet.toPlainText()
    win._small_toggled("kuiper", False)
    win._glossary()
    dlg = win._glossary_dlg
    dlg.search.setText("Hohmann")
    assert dlg.list.count() >= 1 and "Hohmann" in dlg.view.toPlainText()
    dlg.close()


def test_beginner_view_hides_advanced_tools(win):
    """Einsteigeransicht: weniger Fenster; die Umgebungsvariable der Tests verhindert das Speichern."""
    try:
        win.set_beginner(True)
        QTest.qWait(200)
        assert not win.maneuver_dock.isVisible() and not win.compare_dock.isVisible()
        assert not win.inspector_dock.isVisible() and win.factsheet_dock.isVisible()
        assert not win.integrator_combo.isVisible() and not win.btn_launch.isVisible()
        assert win.btn_expert.isVisible() and win.beginner_action.isChecked()
        assert not win.integrator_menu.menuAction().isVisible()
        win.btn_expert.click()
        QTest.qWait(200)
        assert win.maneuver_dock.isVisible() and win.integrator_combo.isVisible() and not win.beginner_action.isChecked()
    finally:
        win.set_beginner(False)


def test_minor_planets_are_bodies_with_factsheets(win):
    """Die zehn größten Kleinplaneten: Körper in der Liste, Ceres/Vesta mit Karte, Steckbrief."""
    sc = win.scene
    for name in ("Ceres", "Vesta", "Eris", "Quaoar"):
        assert name in sc._names
    assert sc._actors["Ceres"]["texture"] is not None and sc._actors["Eris"]["texture"] is None
    assert "Ceres" in sc.hidden and "Quaoar" in sc.hidden            # wie Kometen: erst auf Wunsch
    win._minor_group.setCheckState(0, Qt.Checked)
    QTest.qWait(200)
    assert "Ceres" not in sc.hidden and "Quaoar" not in sc.hidden and win._show_minor
    win._select_body("Haumea")
    QTest.qWait(400)
    assert "Haumea" in win.factsheet.toPlainText() and "Zwergplanet" in win.factsheet.toPlainText()
    win._minor_group.setCheckState(0, Qt.Unchecked)
    QTest.qWait(200)
    assert "Ceres" in sc.hidden and not win._show_minor


def test_ghost_earth_in_black_hole_scenario(win):
    """Schwarzloch-Szenario: die ungestörte Erde läuft nach dem Vorbeiflug sichtbar neben der echten."""
    from nbody_core.resources import example
    from nbody_core.scenario import load_scenario

    try:
        win.load(load_scenario(example("schwarzes_loch_durchflug")))
        QTest.qWait(600)
        win.controller.jump_to(1461.0)                       # Start 2029-01-01 → Anfang 2033
        for _ in range(150):                                 # langsame CI-Rechner: bis zu 30 s
            QTest.qWait(200)
            if win.timeline.now > 1400.0:
                break
        assert win.timeline.now > 1400.0
        QTest.qWait(500)
        ghosts = win.scene._ghosts or {}
        assert "Earth" in ghosts and ghosts["Earth"]["sphere"].GetVisibility()
        assert ghosts["Earth"]["track_actor"].GetVisibility()
    finally:
        win._dirty = False
        win.load(Scenario(epoch="2026-12-05T00:00:00Z", name="Test"))
        QTest.qWait(400)


def test_scenario_view_switches_on_starry_sky(win, monkeypatch):
    """„sky“: true in der Szenario-Ansicht schaltet beim Öffnen den Sternhimmel ein; beim Speichern bleibt es
    erhalten (Beispiel sonnenlauf_tierkreis)."""
    from nbody_core.resources import example

    calls = []
    monkeypatch.setattr(win.scene, "set_sky", lambda on, brightness=None: calls.append(on) or True)
    try:
        assert win._open_path(example("sonnenlauf_tierkreis"))
        QTest.qWait(300)
        assert win.chk_sky.isChecked() and calls == [True]
        assert win._current_view().get("sky") is True
        win.chk_sky.setChecked(False)
        assert "sky" not in win._current_view()
    finally:
        win.chk_sky.setChecked(False)
        win._dirty = False
        win.load(Scenario(epoch="2026-12-05T00:00:00Z", name="Test"))
        QTest.qWait(300)


def test_near_stars_switch_view_key_and_viewpoint(win, monkeypatch):
    """Nahe Sterne (P6.23): nur mit Sternhimmel schaltbar, Szenarioschlüssel „nearStars“, Blickpunkt im linearen
    Maßstab = Kamera, sonst Fokuskörper; je Bild Richtung und Größe der Lichtpunkte."""
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy

    sc = win.scene
    monkeypatch.setattr(sc, "set_sky", lambda on, brightness=None: True)   # ohne 16k-Karte
    try:
        assert not win.chk_near.isEnabled()
        win.chk_sky.setChecked(True)
        assert win.chk_near.isEnabled() and not win.chk_near_names.isEnabled()
        win.chk_near.setChecked(True)
        assert sc.show_near_stars and sc._near is not None and win.chk_near_names.isEnabled()
        assert win._current_view().get("nearStars") is True
        win.chk_near_names.setChecked(True)
        assert sc.show_near_names and win._current_view().get("nearStars") == "names"
        QTest.qWait(300)
        assert sc._near_ctx is not None
        origin, sun, _jd = sc._near_ctx
        cam = np.array(sc.renderer.GetActiveCamera().GetPosition())
        sc.distance_mode = "logarithmisch"
        assert np.allclose(sc.near_star_eye(), origin - sun)
        sc.distance_mode = "komprimiert"              # Kameraabstand s ↦ s^2,5 AE
        s = np.linalg.norm(cam)
        assert np.allclose(sc.near_star_eye(), origin + cam / s * s ** 2.5 - sun)
        sc.distance_mode = "linear"
        assert np.allclose(sc.near_star_eye(), origin + cam - sun)
        c = sc.renderer.GetActiveCamera()                # weit hinaus: am Rand der Oortschen Wolke begrenzt
        old = c.GetPosition()
        c.SetPosition(*(np.array(old) * 1e7))
        assert np.linalg.norm(sc.near_star_eye()) == pytest.approx(1e5)
        c.SetPosition(*old)
        sc._near["actor"].SetVisibility(True)          # ohne Sternkarte sonst ausgeblendet
        sc._sync_sky_camera()
        poly = sc._near["poly"]
        n = len(sc._near["stars"])
        assert poly.GetNumberOfPoints() == n
        pts = vtk_to_numpy(poly.GetPoints().GetData())
        assert np.allclose(np.linalg.norm(pts, axis=1), 1.0, atol=1e-5)
        assert vtk_to_numpy(poly.GetPointData().GetArray("scale")).min() > 0
        # Szenario-Ansicht schaltet beides wieder ein
        win.chk_near.setChecked(False)
        win.chk_near_names.setChecked(False)
        win._apply_view({"sky": True, "nearStars": "names"})
        assert win.chk_near.isChecked() and win.chk_near_names.isChecked()
    finally:
        sc.distance_mode = "komprimiert"
        win.chk_near.setChecked(False)
        win.chk_near_names.setChecked(False)
        win.chk_sky.setChecked(False)
        QTest.qWait(100)


def test_guided_tour_steps_and_restores_the_window(win):
    """Rundgang: lädt die Beispiele der Stationen, führt die Befehle aus (auch Sprung und Integratorvergleich)
    und stellt beim Beenden Docks und Sternhimmel wieder her."""
    from sonnensystem_app.tour import load_tour

    def settle(timeout_s=30):
        for _ in range(int(timeout_s * 10)):
            QTest.qWait(100)
            if win.tour._pending is None and win.tour._wait_t is None:
                return
        raise AssertionError("Schritt wurde nicht ausgeführt")

    docks_before = {d.objectName(): d.isVisible() for d in _docks(win)}
    win._kepler_warned = False
    win._dirty = False
    win._start_tour()
    try:
        tour = win.tour
        tour.set_auto(False)
        assert tour.dock is not None and tour.dock.isVisible()
        assert win._kepler_warned                            # kein Hinweisfenster mitten im Rundgang
        settle()
        stations = load_tour()
        mars = next(i for i, s in enumerate(stations) if s.scenario == "hohmann_marsbahn.json")
        tour.goto(mars)
        settle()
        assert win.scenario.localized("name", "de").startswith("Erde–Mars")
        for _ in range(len(stations[mars].steps) - 1):
            tour.next()
            settle()
        assert abs(win.timeline.now - 259.0) < 1.0           # Sprung auf die Ankunft an der Marsbahn
        assert not win._running
        compare = next(i for i, s in enumerate(stations)
                       if any(v == "compare" and a for st in s.steps for v, a in st.actions))
        tour.goto(compare)
        settle()
        assert win.compare_panel.is_active() and win.compare_dock.isVisible()
        tour.goto(len(stations) - 1)
        settle()
        assert tour.is_last() and not tour.btn_next.isEnabled()
        assert not win.compare_panel.is_active()
    finally:
        if win.tour is not None:
            win.tour.stop()
        QTest.qWait(300)
    assert win.tour is None
    assert not QApplication.activeModalWidget()
    assert {d.objectName(): d.isVisible() for d in _docks(win)} == docks_before
    assert not win.chk_sky.isChecked()
    win._dirty = False
    win.load(Scenario(epoch="2026-12-05T00:00:00Z", name="Test"))
    QTest.qWait(300)


def test_heliosphere_veil(win):
    """Heliosphäre: zwei durchscheinende Flächen um die Sonne, am Rand dichter, Steckbrief beim Einschalten."""
    win.chk_helio.setChecked(True)
    win.scene._place_heliosphere(np.zeros(3))
    win.scene.camera.position = (0.0, 0.0, 5000.0)       # weit draußen: Ränder im Bild
    win.scene._update_heliosphere_alpha()                # sonst vor jedem Bild (ohne Grafik im Test evtl. nie)
    parts = win.scene._helio
    assert set(parts) == {"heliopause", "termination_shock"}
    for part in parts.values():
        assert part["actor"].GetVisibility() and part["normals"] is not None
        alpha = part["poly"].point_data["rgba"][:, 3]
        assert alpha.max() > 3 * max(int(np.median(alpha)), 1)     # Rand deutlich dichter als die Mitte
    assert "Voyager" in win.factsheet.toPlainText()
    win.chk_helio.setChecked(False)
    assert not any(p["actor"].GetVisibility() for p in parts.values())


def test_scenario_body_scale_and_view_radius(win):
    """Szenario-Ansicht: ``bodyScale`` setzt die Vergrößerung (Apophis 2029 in wahrer Größe, sonst scheint er
    durch die Erde zu fliegen) und gilt nur für dieses Szenario; ``viewRadiusAu`` gilt für den Fokuskörper."""
    from sonnensystem_app.main_window import DEFAULT_SIZE

    win._apply_view({"focus": "Earth", "bodyScale": 1, "viewRadiusAu": 0.0004})
    assert win.size_slider.value() == 0 and win.scene.size_factor == 1.0
    assert win.scene.view_radius_body == "Earth" and win.scene.view_radius_au == 0.0004
    assert win._current_view()["bodyScale"] == 1.0
    win._apply_view({"focus": "Sun"})                   # nächstes Szenario ohne Vorgabe: Standard zurück
    assert win.size_slider.value() == DEFAULT_SIZE and "bodyScale" not in win._current_view()
    assert win.scene.view_radius_au is None
    win._apply_view({"bodyScale": 2})
    assert win.size_slider.value() == 3                 # 10^0,3 ≈ ×2
    win._apply_view({})
    assert win.size_slider.value() == DEFAULT_SIZE


def test_spacecraft_model_on_close_zoom(win):
    """Voyager 1: im Überblick ein Punkt; aus der Nähe ersetzt das Modell den Punkt, vergrößert wie die
    Planeten (Größenregler), Antenne zur Erde; der zweite Doppelklick fliegt ans Modell heran."""
    from nbody_core import example, load_scenario
    from sonnensystem_app.geometry import display_radius
    from sonnensystem_app.spacecraft_models import FRAME_M

    sc = win.scene
    win.load(load_scenario(example("mission_voyager1")))
    QTest.qWait(1500)
    assert sc.craft_models == {"probe": "voyager"} and "probe" in sc._craft
    snap = win.controller.latest()
    i = snap.names.index("probe")
    parts = sc._craft["probe"]
    r = float(display_radius(parts["extent_m"] / 149_597_870_700.0, sc.size_factor, sc.distance_mode, 0.0))
    disp = np.zeros((len(snap.names), 3))
    disp[snap.names.index("Earth")] = (1.0, 0.0, 0.0)
    for cam_dist, shown in ((5 * r, True), (1e5 * r, False)):
        sc._actors["probe"]["actor"].SetVisibility(True)
        radii = np.full(len(snap.names), 1e-9)
        sc._update_craft(snap, disp, radii, np.array([0.0, 0.0, cam_dist]), 900)
        assert bool(parts["actor"].GetVisibility()) == shown
        assert bool(sc._actors["probe"]["actor"].GetVisibility()) != shown      # Punkt oder Modell
        if shown:
            assert parts["radius"] == pytest.approx(r) and radii[i] == pytest.approx(r)
            m = parts["actor"].GetUserMatrix()
            dish = np.array([m.GetElement(k, 2) for k in range(3)])
            assert dish / np.linalg.norm(dish) == pytest.approx([1.0, 0.0, 0.0], abs=1e-9)   # zur Erde
    # zweiter Doppelklick: Kamerafahrt bis CRAFT_FILL der halben Bildhöhe um den Sondenkörper
    import math
    from sonnensystem_app.scene import CRAFT_FILL
    win._set_focus("probe")
    QTest.qWait(300)
    sc._model_zoom = True
    sc._start_camera_move(snap, i, instant=True)
    frame = float(display_radius(FRAME_M["voyager"] / 149_597_870_700.0, sc.size_factor, sc.distance_mode, 0.0))
    assert sc._cam_anim["dist1"] == pytest.approx(frame / (CRAFT_FILL * math.tan(math.radians(sc.camera.view_angle) / 2)))
    assert not sc._model_zoom


def test_scenario_area_sectors_and_camera(win):
    """``areaSectors`` (Kepler II) und ``camera`` aus dem Szenario: gesetzt, beim Speichern erhalten, beim
    nächsten Szenario wieder aus."""
    win._apply_view({"focus": "Sun", "camera": "top", "areaSectors": {"body": "Earth", "days": 30, "count": 6}})
    assert win.scene.area_sectors == {"body": "Earth", "days": 30.0, "count": 6, "center": "Sun"}
    assert win.scene.start_view == "top"
    view = win._current_view()
    assert view["camera"] == "top" and view["areaSectors"]["body"] == "Earth"
    win._apply_view({"focus": "Sun", "camera": "schief"})
    assert win.scene.area_sectors is None and win.scene.start_view is None
    assert "areaSectors" not in win._current_view() and "camera" not in win._current_view()


def test_horseshoe_view(win):
    """Bahntausch: mitdrehende Ansicht, übrige Saturnmonde solange aus, danach alles wie vorher."""
    from nbody_core import example, load_scenario

    sc = win.scene
    before = set(sc.hidden)
    scenario = load_scenario(example("janus_epimetheus"))
    win.load(scenario)
    win._apply_view(scenario.view)
    for _ in range(100):
        if sc.focus == "Saturn" and win.controller.latest().date.startswith("2013"):
            break
        QTest.qWait(100)
    assert sc._horseshoe_on() and sc.focus == "Saturn"
    assert {"Titan", "Mimas"} <= sc.hidden and not {"Janus", "Epimetheus"} & sc.hidden
    assert win._current_view()["horseshoe"] == {"moons": ["Janus", "Epimetheus"], "exaggeration": 300.0}
    assert win._current_view()["camera"] == "pole"
    snap = win.controller.latest()
    pos = sc._horseshoe_positions(snap, snap.state[:, :3])
    i, k = snap.names.index("Epimetheus"), snap.names.index("Titan")
    assert not np.allclose(pos[i], snap.state[i, :3], rtol=0, atol=1e-6) and np.array_equal(pos[k], snap.state[k, :3])
    lines = sc.horseshoe_lines(snap.jd)
    assert "Epimetheus" in lines[1] and "2014-01" in lines[4]
    win._load_today()
    assert sc.horseshoe is None and sc.hidden == before
    assert sc.distance_mode == "komprimiert" and win._current_view().get("bodyScale") is None
    for _ in range(100):
        if not win.controller.latest().date.startswith("2013"):
            break
        QTest.qWait(100)
    assert "horseshoe" not in win._current_view()
    win._set_focus("Sun")


def test_area_sectors_follow_simulation(win):
    """Kepler-Szenario: die Segmente von K4 haben gleiche Flächen (π·a·b/16) und werden gezeichnet."""
    import math
    from types import SimpleNamespace

    from nbody_core import example, load_scenario
    from nbody_core.kepler import propagate

    sc = win.scene
    scenario = load_scenario(example("kepler_gesetze"))
    win.load(scenario)
    win._apply_view(scenario.view)                     # wie beim Öffnen einer Datei
    for _ in range(100):                               # langsame CI (ARM-Linux): Szene kennt K4 erst später
        if "k4" in sc._names:
            break
        QTest.qWait(100)
    assert sc.area_sectors["body"] == "k4"
    b, n = sc._names.index("k4"), len(sc._names)
    mu = 0.01720209895 ** 2
    s0 = np.array([1.2, 0, 0, 0, math.sqrt(mu * 1.7 / 1.2), 0])        # Perihel von K4
    sc._sector_hist = None
    for t in np.linspace(0, 1100, 300):                    # wie update_snapshot, ohne Bild
        state = np.zeros((n, 6))
        state[b] = propagate(s0, mu, t)
        sc._update_sectors(state[:, :3], np.zeros(3), t, SimpleNamespace(state=state))
    done = [a for _k, a, d in sc.sector_areas() if d]
    assert len(done) == 6 and np.allclose(done, math.pi * 16 * math.sqrt(0.51) / 16, rtol=1e-3)
    assert sc._sector_actor.GetVisibility() and sc._sector_mesh.n_cells > 100
    sc.hidden.add("k4")
    sc._update_sectors(state[:, :3], np.zeros(3), 1101.0, SimpleNamespace(state=state))
    assert not sc._sector_actor.GetVisibility()
    sc.hidden.discard("k4")
