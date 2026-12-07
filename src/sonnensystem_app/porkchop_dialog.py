"""Porkchop-Diagramm (Meilenstein 5): Gesamt-Δv über Abflugdatum × Flugzeit, Auswahl per Klick.

Farbe = Gesamt-Δv (Abflug aus der Parkbahn + ggf. Einschwenken), eine Farbe von dunkel (günstig) nach
hell; über „Minimum + Spanne“ weiß. Höhenlinien im Abstand von 0,5 km/s (bis 3 km/s über dem Minimum).
„Übernehmen“ gibt (Flugzeit-Index, Abflug-Index) zurück; der Startassistent legt damit Startdatum,
Parkbahn und Δv fest.
"""
from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QTimeZone
from PySide6.QtWidgets import (QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout)

from nbody_core import jd_to_iso
from nbody_core.constants import AU_PER_DAY_TO_KMS
from nbody_core.lambert import Porkchop, porkchop

from .i18n import tr
from .maneuver_dialog import de, jd_to_qdatetime, qdatetime_to_jd
from .scene import display_name

UNIX_JD = 2440587.5
SPAN_KMS = 8.0                    # Farbskala: Minimum … Minimum + 8 km/s
RAMP = [(0.0, (8, 48, 107)), (0.35, (33, 113, 181)), (0.7, (158, 202, 225)), (1.0, (247, 251, 255))]


def _unix(jd):
    return (np.asarray(jd, dtype=float) - UNIX_JD) * 86400.0


def default_ranges(hohmann_tof: float) -> tuple[float, float, float]:
    """Flugzeiten (min, max, Schritt) in Tagen um die Hohmann-Flugzeit; Abflugspanne in Tagen."""
    lo = max(30.0, 0.45 * hohmann_tof)
    hi = 1.6 * hohmann_tof
    return lo, hi, max(1.0, round((hi - lo) / 120.0))


class PorkchopDialog(QDialog):
    def __init__(self, parent, eph, target: str, moon: str | None, start_jd: float, hohmann_tof: float,
                 synodic_days: float, r_park: float, r_capture: float | None):
        super().__init__(parent)
        name = display_name(moon or target)
        self.setWindowTitle(tr("Porkchop-Diagramm: Erde → {0}").format(name))
        self.eph, self.target, self.moon = eph, target, moon
        self.r_park, self.r_capture = r_park, r_capture
        self.result: Porkchop | None = None
        self.choice: tuple[int, int] | None = None

        lay = QVBoxLayout(self)
        intro = QLabel(tr(
            "Jeder Punkt ist eine Transferbahn (Lambert-Problem): Abflug von der Erde an einem Datum, Ankunft "
            "nach der Flugzeit. Die Farbe zeigt das gesamte Δv – Abflug aus der Parkbahn{0}. Dunkel ist günstig; "
            "Linien im Abstand von 0,5 km/s. Klick wählt eine Bahn.").format(
            tr(" plus Einschwenken in die Kreisbahn am Ziel") if r_capture is not None else ""))
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QHBoxLayout()
        f1, f2 = QFormLayout(), QFormLayout()
        self.date0 = QDateEdit()
        self.date0.setCalendarPopup(True)
        self.date0.setDisplayFormat("yyyy-MM-dd")
        self.date0.setTimeZone(QTimeZone.utc())          # sonst verschiebt die Ortszeit den Tag
        self.date0.setDate(jd_to_qdatetime(start_jd).date())
        lo, hi = eph.epochs[0], eph.epochs[-1]
        self.date0.setDateRange(jd_to_qdatetime(lo).date(), jd_to_qdatetime(hi).date())
        self.span = self._spin(30, 6000, min(max(1.2 * synodic_days, 400.0), 3000.0), " " + tr("Tage"))
        t_lo, t_hi, _step = default_ranges(hohmann_tof)
        self.tof_lo = self._spin(5, 20000, round(t_lo), " " + tr("Tage"))
        self.tof_hi = self._spin(10, 30000, round(t_hi), " " + tr("Tage"))
        f1.addRow(tr("Abflug ab:"), self.date0)
        f1.addRow(tr("Zeitraum:"), self.span)
        f2.addRow(tr("Flugzeit von:"), self.tof_lo)
        f2.addRow(tr("bis:"), self.tof_hi)
        self.btn_calc = QPushButton(tr("Berechnen"))
        self.btn_calc.setToolTip(tr("Diagramm für Zeitraum und Flugzeiten neu rechnen"))
        self.date0.setToolTip(tr("Frühestes Abflugdatum im Diagramm"))
        form.addLayout(f1)
        form.addLayout(f2)
        form.addWidget(self.btn_calc, 0, Qt.AlignBottom)
        lay.addLayout(form)

        self.plot = pg.PlotWidget(axisItems={"bottom": pg.DateAxisItem(orientation="bottom")})
        self.plot.setBackground("w")
        self.plot.setLabel("bottom", tr("Abflugdatum"))
        self.plot.setLabel("left", tr("Flugzeit (Tage)"))
        self.plot.setMinimumSize(720, 420)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.image = pg.ImageItem()
        self.plot.addItem(self.image)
        cmap = pg.ColorMap([p for p, _c in RAMP], [c for _p, c in RAMP])
        self.image.setColorMap(cmap)
        self.bar = pg.ColorBarItem(colorMap=cmap, label=tr("Δv gesamt (km/s)"), interactive=False)
        self.bar.setImageItem(self.image, insert_in=self.plot.getPlotItem())
        self.curves: list = []
        self.best_mark = pg.ScatterPlotItem(symbol="star", size=16, brush=pg.mkBrush("#f59f00"), pen=pg.mkPen("#7a4a00"))
        self.pick_mark = pg.ScatterPlotItem(symbol="o", size=12, brush=pg.mkBrush(None), pen=pg.mkPen("#d6336c", width=2.5))
        self.plot.addItem(self.best_mark)
        self.plot.addItem(self.pick_mark)
        self.plot.scene().sigMouseClicked.connect(self._clicked)
        lay.addWidget(self.plot, 1)

        self.info = QLabel()
        self.info.setTextFormat(Qt.RichText)
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(tr("Übernehmen"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.btn_calc.clicked.connect(self.compute)
        self.compute()

    @staticmethod
    def _spin(lo, hi, value, suffix) -> QDoubleSpinBox:
        w = QDoubleSpinBox()
        w.setRange(lo, hi)
        w.setDecimals(0)
        w.setValue(value)
        w.setSuffix(suffix)
        return w

    # ------------------------------------------------------------ Rechnen
    def compute(self) -> None:
        jd0 = math.floor(qdatetime_to_jd(self.date0.dateTime()) - 0.5) + 0.5      # 0 Uhr
        span = self.span.value()
        t_lo, t_hi = sorted((self.tof_lo.value(), self.tof_hi.value()))
        dep = jd0 + np.linspace(0.0, span, 200)
        tof = np.linspace(t_lo, max(t_hi, t_lo + 1.0), 140)
        dep = dep[(dep >= self.eph.epochs[0]) & (dep + tof[-1] <= self.eph.epochs[-1])]
        if len(dep) < 2:
            self.info.setText(tr("Der Zeitraum liegt außerhalb der Ephemeride."))
            return
        self.result = pc = porkchop(self.eph, self.target, dep, tof, self.r_park, self.r_capture, moon=self.moon)
        total = pc.total
        if not np.isfinite(total).any():
            self.info.setText(tr("Keine Transferbahn in diesem Bereich."))
            return
        vmin = float(np.nanmin(total))
        shown = np.where(np.isfinite(total), np.minimum(total, vmin + SPAN_KMS), vmin + SPAN_KMS)
        x0, x1 = _unix(dep[0]), _unix(dep[-1])
        self.image.setImage(shown.T, levels=(vmin, vmin + SPAN_KMS))
        self.image.setRect(QRectF(x0, tof[0], x1 - x0, tof[-1] - tof[0]))
        self.bar.setLevels((vmin, vmin + SPAN_KMS))
        for c in self.curves:
            self.plot.removeItem(c)
        self.curves = []
        for k, level in enumerate(np.arange(vmin + 0.5, vmin + 3.01, 0.5)):
            iso = pg.IsocurveItem(data=shown.T, level=float(level), pen=pg.mkPen((255, 255, 255, 200) if k else
                                                                                   (255, 255, 255, 255), width=1))
            iso.setParentItem(self.image)
            self.curves.append(iso)
        i, j = pc.best()
        self.best_mark.setData([_unix(dep[j])], [tof[i]])
        self.plot.setXRange(x0, x1, padding=0)
        self.plot.setYRange(tof[0], tof[-1], padding=0)
        self._select(i, j)

    def _clicked(self, ev) -> None:
        if self.result is None or not self.plot.sceneBoundingRect().contains(ev.scenePos()):
            return
        p = self.plot.getPlotItem().vb.mapSceneToView(ev.scenePos())
        pc = self.result
        j = int(np.argmin(np.abs(_unix(pc.dep_jd) - p.x())))
        i = int(np.argmin(np.abs(pc.tof - p.y())))
        if pc.ok[i, j]:
            self._select(i, j)

    def _select(self, i: int, j: int) -> None:
        pc = self.result
        self.choice = (i, j)
        self.pick_mark.setData([_unix(pc.dep_jd[j])], [pc.tof[i]])
        v = pc.v_inf_dep[i, j]
        dec = math.degrees(math.asin(max(-1.0, min(1.0, v[2] / np.linalg.norm(v)))))
        arr = jd_to_iso(pc.dep_jd[j] + pc.tof[i])[:10]
        cap = (tr(" + Einschwenken <b>{0} km/s</b>").format(de(float(pc.dv_arr[i, j]), '.2f'))
               if self.r_capture is not None else "")
        approx = tr(" (Abschätzung für den Mond)") if self.moon and self.r_capture is not None else ""
        self.info.setText(tr(
            "Abflug <b>{0}</b> · Flugzeit <b>{1} Tage</b> · Ankunft {2}<br>"
            "Δv Abflug <b>{3} km/s</b>{4} = gesamt <b>{5} km/s</b>{6}<br>"
            "v∞ bei Abflug {7} km/s, {8}° gegen die Ekliptik · Ankunft mit v∞ = {9} km/s").format(
            jd_to_iso(pc.dep_jd[j])[:10], de(float(pc.tof[i]), '.0f'), arr, de(float(pc.dv_dep[i, j]), '.2f'), cap,
            de(float(pc.total[i, j]), '.2f'), approx, de(float(np.linalg.norm(v)) * AU_PER_DAY_TO_KMS, '.2f'),
            de(dec, '.1f'), de(float(pc.v_inf_arr[i, j]), '.2f')))


__all__ = ["PorkchopDialog", "default_ranges"]
