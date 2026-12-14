"""Startbildschirm: zeigt gleich nach dem Start, dass die App lädt.

Beim allerersten Start (neuer Rechner, frisch installiert) dauert das Laden der Programmteile und das Aufbauen des
Fensters spürbar länger als sonst – ohne Rückmeldung wirkt die App dann hängend. Der Startbildschirm erscheint, sobald
Qt läuft, und verschwindet, wenn das Hauptfenster da ist. Abschalten: ``SONNENSYSTEM_NO_SPLASH=1``.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QSplashScreen

from .i18n import tr

WIDTH, HEIGHT = 460, 280


def _pixmap(ratio: float) -> QPixmap:
    from nbody_core.resources import ROOT

    from . import __version__

    pix = QPixmap(round(WIDTH * ratio), round(HEIGHT * ratio))
    pix.setDevicePixelRatio(ratio)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    bg = QLinearGradient(0, 0, 0, HEIGHT)
    bg.setColorAt(0.0, QColor("#0b1430"))
    bg.setColorAt(1.0, QColor("#02040c"))
    p.fillRect(QRectF(0, 0, WIDTH, HEIGHT), bg)
    glow = QRadialGradient(QPointF(110, 120), 120)                # Sonnenschein hinter dem Symbol
    glow.setColorAt(0.0, QColor(255, 200, 90, 70))
    glow.setColorAt(1.0, QColor(255, 200, 90, 0))
    p.fillRect(QRectF(0, 0, WIDTH, HEIGHT), glow)
    for x, y, a in ((300, 40, 180), (420, 70, 120), (250, 110, 90), (390, 150, 150), (330, 200, 100),
                    (440, 230, 140), (40, 30, 110), (60, 240, 90), (200, 30, 130), (180, 250, 80)):
        p.setPen(QColor(255, 255, 255, a))
        p.drawPoint(QPointF(x, y))
    icon = QPixmap(str(ROOT / "packaging" / "Sonnensystem.png"))       # liegt auch im App-Bundle
    if not icon.isNull():
        p.drawPixmap(QRectF(46, 56, 128, 128), icon, QRectF(icon.rect()))
    p.setPen(QColor("#f4f1e8"))
    title = QFont(p.font())
    title.setPointSizeF(26)
    title.setBold(True)
    p.setFont(title)
    p.drawText(QRectF(196, 82, WIDTH - 210, 44), Qt.AlignLeft | Qt.AlignVCenter, "Sonnensystem")
    small = QFont(p.font())
    small.setPointSizeF(12)
    small.setBold(False)
    p.setFont(small)
    p.setPen(QColor("#aab4cc"))
    p.drawText(QRectF(198, 126, WIDTH - 210, 24), Qt.AlignLeft | Qt.AlignVCenter,
               tr("Version {0}").format(__version__))
    p.end()
    return pix


class Splash(QSplashScreen):
    def __init__(self, app: QApplication):
        screen = app.primaryScreen()
        super().__init__(_pixmap(screen.devicePixelRatio() if screen else 1.0))
        self._app = app
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

    def step(self, text: str) -> None:
        """Hinweis unten im Startbildschirm setzen und sofort zeichnen."""
        self.showMessage(text + "\n", Qt.AlignHCenter | Qt.AlignBottom, QColor("#d9dfeb"))
        self._app.processEvents()


def show(app: QApplication) -> Splash | None:
    """Startbildschirm zeigen; None, wenn abgeschaltet oder ohne Bildschirm (Tests, offscreen)."""
    if os.environ.get("SONNENSYSTEM_NO_SPLASH") or QApplication.platformName() in ("offscreen", "minimal"):
        return None
    try:
        splash = Splash(app)
        splash.show()
        splash.step(tr("Wird geladen …"))
        return splash
    except Exception:                       # der Startbildschirm darf den Start nie verhindern
        return None
