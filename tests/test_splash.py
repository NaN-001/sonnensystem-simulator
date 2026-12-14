"""Startbildschirm: zeichnet sich, bleibt in Tests aus und verhindert nie den Start."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from sonnensystem_app import __version__, splash  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_pixmap_has_retina_size(app):
    pix = splash._pixmap(2.0)
    assert (pix.width(), pix.height()) == (2 * splash.WIDTH, 2 * splash.HEIGHT)
    assert pix.devicePixelRatio() == 2.0
    img = pix.toImage()
    assert img.pixelColor(10, 10).lightness() < 60                 # dunkler Himmel
    icon = img.pixelColor(2 * 110, 2 * 120)                        # Mitte des Symbols: Sonne
    assert icon.red() > 150


def test_off_in_tests_and_by_switch(app, monkeypatch):
    assert splash.show(app) is None                               # offscreen
    monkeypatch.setattr(QApplication, "platformName", staticmethod(lambda: "cocoa"))
    monkeypatch.setenv("SONNENSYSTEM_NO_SPLASH", "1")
    assert splash.show(app) is None


def test_shows_messages_and_never_breaks_start(app, monkeypatch):
    monkeypatch.setattr(QApplication, "platformName", staticmethod(lambda: "cocoa"))
    monkeypatch.delenv("SONNENSYSTEM_NO_SPLASH", raising=False)
    sp = splash.show(app)
    assert sp is not None and sp.message().startswith("Wird geladen")
    sp.step("Fenster wird aufgebaut …")
    assert sp.message().startswith("Fenster")
    sp.close()
    monkeypatch.setattr(splash, "_pixmap", lambda ratio: 1 / 0)
    assert splash.show(app) is None
    assert __version__
