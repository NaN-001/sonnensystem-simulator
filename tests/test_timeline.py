"""Manöver-Zeitleiste: Abbildung Zeit ↔ Bildpunkt, Treffer, Ziehen mit der Maus (ohne Fenster)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from nbody_core import Maneuver, jd_to_iso  # noqa: E402

EPOCH = 2462000.5


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _timeline(app):
    from sonnensystem_app.timeline import ManeuverTimeline

    tl = ManeuverTimeline()
    tl.resize(800, 60)
    ms = [Maneuver("s", jd_to_iso(EPOCH), (3.6, 0, 0)), Maneuver("s", jd_to_iso(EPOCH + 100), (0, 0, 0.05))]
    tl.set_maneuvers(EPOCH, ms, ["a", "b"])
    tl.end = 400.0
    return tl


def test_mapping_and_hit(app):
    tl = _timeline(app)
    for t in (0.0, 37.5, 400.0):
        assert tl._t(tl._x(t)) == pytest.approx(t)
    assert tl._hit(tl._x(100.0) + 3) == 1
    assert tl._hit(tl._x(50.0)) is None


def test_drag_emits_and_snaps(app):
    tl = _timeline(app)
    seen, moved = [], []
    tl.dragging.connect(lambda row, t: seen.append((row, t)))
    tl.moved.connect(lambda row, t: moved.append((row, t)))
    x0, y = int(tl._x(100.0)), 40
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x0, y))
    QTest.mouseMove(tl, QPoint(x0 + 40, y))
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(x0 + 40, y))
    assert seen and seen[-1][0] == 1 and seen[-1][1] > 100.0
    assert moved == [(1, seen[-1][1])]
    assert moved[0][1] * 1440 == pytest.approx(round(moved[0][1] * 1440))   # auf Minuten gerastet
    QTest.mousePress(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl._x(0.0)), y))
    QTest.mouseMove(tl, QPoint(int(tl._x(0.0)) - 30, y))
    QTest.mouseRelease(tl, Qt.LeftButton, Qt.NoModifier, QPoint(int(tl._x(0.0)) - 30, y))
    assert len(moved) == 1                                   # nie vor das Startdatum: keine Änderung
