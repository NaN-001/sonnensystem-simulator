"""Zeitleiste der Manöver: Marken ziehen verschiebt den Zeitpunkt, die Vorhersage folgt live.

Achse: Tage ab dem Startdatum des Szenarios. Gezeigt werden die aktuelle Zeit (Linie), die
Manöver (Rauten; orange geplant, grau ausgeführt) und nahe Vorbeiflüge aus der Vorhersage.
Mausrad zoomt um den Mauszeiger, Doppelklick auf eine leere Stelle zeigt wieder alles.
Beim Ziehen rastet die Marke mit gedrückter Alt-Taste auf ganze Tage ein.
"""
from __future__ import annotations

import math
from datetime import timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from nbody_core import iso_to_jd, jd_to_iso
from nbody_core.constants import _J2000, JD_J2000

from .scene import display_name
from .i18n import tr

PLANNED = QColor("#fb923c")
DONE = QColor("#9c9c9c")
NOW = QColor("#257de0")
TEXT = QColor("#55595f")
GRID = QColor("#d6d8dc")
NEAR = QColor("#3a3f47")
MARGIN = 14
HIT_PX = 9


def _date(jd: float):
    return _J2000 + timedelta(days=jd - JD_J2000)


class ManeuverTimeline(QWidget):
    selected = Signal(int)                 # Zeile (Index in der sortierten Manöverliste)
    dragging = Signal(int, float)          # Zeile, neuer Zeitpunkt (Tage ab Epoche) – während des Ziehens
    moved = Signal(int, float)             # Zeile, neuer Zeitpunkt – beim Loslassen
    activated = Signal(int)                # Doppelklick auf eine Marke

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(58)
        self.setMouseTracking(True)
        self.setToolTip("")
        self.epoch_jd = JD_J2000
        self.times: list[float] = []       # Tage ab Epoche, sortiert wie die Manöverliste
        self.labels: list[str] = []
        self.done: list[bool] = []
        self.near: list[tuple[float, str]] = []
        self.now = 0.0
        self.end = 30.0
        self.current = -1
        self._view: tuple[float, float] | None = None   # gezoomter Ausschnitt (Tage) oder None
        self._drag: int | None = None
        self._drag_t = 0.0
        self._press_x = 0.0

    # ------------------------------------------------------------ Daten
    def set_maneuvers(self, epoch_jd: float, maneuvers, labels: list[str]) -> None:
        if abs(epoch_jd - self.epoch_jd) > 1e-9:
            self._view = None
        self.epoch_jd = epoch_jd
        self.times = [iso_to_jd(m.time) - epoch_jd for m in maneuvers]
        self.labels = labels
        self.done = [False] * len(self.times)
        self.update()

    def set_done(self, done: list[bool]) -> None:
        if done != self.done:
            self.done = list(done)
            self.update()

    def set_now(self, t: float) -> None:
        if abs(t - self.now) * self.width() > 0.5 * self._span():
            self.now = t
            self.update()

    def set_forecast(self, fc, near_au: float = 0.05) -> None:
        self.near = [] if fc is None else sorted(
            (a.t, a.body) for a in fc.approaches.values() if a is not None and 0 < a.distance < near_au)
        self.end = float(fc.t[-1]) if fc is not None and len(fc.t) else self.end
        self.update()

    def set_current(self, row: int) -> None:
        if row != self.current:
            self.current = row
            self.update()

    # ------------------------------------------------------------ Abbildung
    def _range(self) -> tuple[float, float]:
        if self._view is not None:
            return self._view
        hi = max([self.end, self.now, 30.0] + [t * 1.05 + 1 for t in self.times])
        return 0.0, hi

    def _span(self) -> float:
        lo, hi = self._range()
        return max(hi - lo, 1e-6)

    def _x(self, t: float) -> float:
        lo, hi = self._range()
        return MARGIN + (t - lo) / (hi - lo) * (self.width() - 2 * MARGIN)

    def _t(self, x: float) -> float:
        lo, hi = self._range()
        return lo + (x - MARGIN) / max(self.width() - 2 * MARGIN, 1) * (hi - lo)

    def _hit(self, x: float) -> int | None:
        best, row = HIT_PX + 1.0, None
        for i, t in enumerate(self.times):
            d = abs(self._x(t) - x)
            if d < best:
                best, row = d, i
        return row

    # ------------------------------------------------------------ Zeichnen
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        axis_y = h - 20
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 1.5, 8))
        p.setFont(f)
        p.setPen(QPen(GRID, 1))
        p.drawLine(QPointF(MARGIN, axis_y), QPointF(w - MARGIN, axis_y))
        self._draw_ticks(p, axis_y, h)

        # nahe Vorbeiflüge
        p.setPen(QPen(NEAR, 1))
        for t, body in self.near:
            x = self._x(t)
            if MARGIN <= x <= w - MARGIN:
                p.drawLine(QPointF(x, axis_y - 4), QPointF(x, axis_y + 4))
                p.drawText(QRectF(x - 60, 2, 120, 14), Qt.AlignCenter, display_name(body))

        # aktuelle Zeit
        x = self._x(self.now)
        if MARGIN - 1 <= x <= w - MARGIN + 1:
            p.setPen(QPen(NOW, 2))
            p.drawLine(QPointF(x, 16), QPointF(x, axis_y + 6))

        # Manöver
        for i, t in enumerate(self.times):
            if i == self._drag:
                t = self._drag_t
            x = self._x(t)
            if not (MARGIN - 8 <= x <= w - MARGIN + 8):
                continue
            col = DONE if (i < len(self.done) and self.done[i] and i != self._drag) else PLANNED
            r = 7.5 if i == self.current or i == self._drag else 6.0
            path = QPainterPath()
            path.moveTo(x, axis_y - r)
            path.lineTo(x + r, axis_y)
            path.lineTo(x, axis_y + r)
            path.lineTo(x - r, axis_y)
            path.closeSubpath()
            p.fillPath(path, col)
            if i == self.current or i == self._drag:
                p.setPen(QPen(QColor("#1f2328"), 1.5))
                p.drawPath(path)
            if i == self._drag:
                p.setPen(QPen(TEXT))
                p.drawText(QRectF(x - 90, 16, 180, 14), Qt.AlignCenter,
                           jd_to_iso(self.epoch_jd + t).replace("T", " ")[:16])
        p.end()

    def _draw_ticks(self, p: QPainter, axis_y: float, h: float) -> None:
        lo, hi = self._range()
        span = hi - lo
        px_per_day = (self.width() - 2 * MARGIN) / max(span, 1e-9)
        # Schrittweite so, dass Beschriftungen ≥ 80 px auseinanderliegen
        for step, kind in ((1 / 24, "h"), (0.25, "h"), (1, "d"), (7, "d"), (30.44, "m"), (91.31, "m"),  # noqa: B007 – kind gilt nach dem break
                           (365.25, "y"), (5 * 365.25, "y")):
            if step * px_per_day >= 80:
                break
        p.setPen(QPen(TEXT))
        k0 = math.ceil((self.epoch_jd + lo) / step)
        k1 = math.floor((self.epoch_jd + hi) / step)
        if kind in ("m", "y"):
            self._calendar_ticks(p, axis_y, h, step)
            return
        for k in range(k0, k1 + 1):
            jd = k * step
            x = self._x(jd - self.epoch_jd)
            d = _date(jd)
            text = d.strftime("%H:%M") if kind == "h" and step < 1 else d.strftime("%d.%m.%y")
            p.setPen(QPen(GRID))
            p.drawLine(QPointF(x, axis_y - 3), QPointF(x, axis_y + 3))
            p.setPen(QPen(TEXT))
            p.drawText(QRectF(x - 40, h - 16, 80, 14), Qt.AlignCenter, text)

    def _calendar_ticks(self, p: QPainter, axis_y: float, h: float, step: float) -> None:
        lo, hi = self._range()
        d0, d1 = _date(self.epoch_jd + lo), _date(self.epoch_jd + hi)
        months = max(1, round(step / 30.44))
        y, m = d0.year, d0.month
        while True:
            m += 1
            if m > 12:
                y, m = y + 1, 1
            if (y, m) > (d1.year, d1.month):
                break
            if (m - 1) % months:
                continue
            dt = d0.replace(year=y, month=m, day=1, hour=0, minute=0, second=0, microsecond=0)
            jd = JD_J2000 + (dt - _J2000).total_seconds() / 86400.0
            x = self._x(jd - self.epoch_jd)
            p.setPen(QPen(GRID))
            p.drawLine(QPointF(x, axis_y - 3), QPointF(x, axis_y + 3))
            p.setPen(QPen(TEXT))
            text = str(y) if months >= 12 else dt.strftime("%m/%Y")
            p.drawText(QRectF(x - 40, h - 16, 80, 14), Qt.AlignCenter, text)

    # ------------------------------------------------------------ Maus
    def mousePressEvent(self, ev) -> None:
        if ev.button() != Qt.LeftButton:
            return
        x = ev.position().x()
        row = self._hit(x)
        if row is not None:
            self.set_current(row)
            self.selected.emit(row)
            self._drag, self._drag_t, self._press_x = row, self.times[row], x

    def mouseMoveEvent(self, ev) -> None:
        x = ev.position().x()
        if self._drag is None:
            row = self._hit(x)
            self.setCursor(Qt.SizeHorCursor if row is not None else Qt.ArrowCursor)
            if row is not None:
                QToolTip.showText(ev.globalPosition().toPoint(),
                                  tr('{0}\nZiehen verschiebt den Zeitpunkt (Alt: ganze Tage)').format(self.labels[row]), self)
            return
        if abs(x - self._press_x) < 3:
            return
        t = max(0.0, self._t(x))
        if ev.modifiers() & Qt.AltModifier:
            t = round(t)
        else:
            t = round(t * 1440) / 1440                    # Minuten
        if t != self._drag_t:
            self._drag_t = t
            self.dragging.emit(self._drag, t)
            self.update()

    def mouseReleaseEvent(self, ev) -> None:
        if self._drag is None:
            return
        row, t = self._drag, self._drag_t
        self._drag = None
        self.update()
        if abs(t - self.times[row]) > 1e-9:
            self.moved.emit(row, t)

    def mouseDoubleClickEvent(self, ev) -> None:
        row = self._hit(ev.position().x())
        if row is not None:
            self.activated.emit(row)
        else:
            self._view = None
            self.update()

    def wheelEvent(self, ev) -> None:
        lo, hi = self._range()
        t = self._t(ev.position().x())
        factor = 0.8 ** (ev.angleDelta().y() / 120)
        lo, hi = t - (t - lo) * factor, t + (hi - t) * factor
        if hi - lo < 1 / 24:
            return
        self._view = (max(lo, -0.02 * (hi - lo)), hi)
        self.update()


__all__ = ["ManeuverTimeline"]
