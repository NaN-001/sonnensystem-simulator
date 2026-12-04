"""Lehrmodus: zwei Integratoren nebeneinander, Energiefehler und Abweichung live.

Beide Läufe starten mit denselben Anfangsdaten – dem Zustand der Hauptsimulation beim
Start des Vergleichs – und laufen mit ihr mit. Referenz ist je eine IAS15-Rechnung ab
demselben Zustand. Oben: relativer Energiefehler |ΔE/E₀|, unten: Abstand eines Körpers
zu seinem Ort in der Referenz (beides logarithmisch).
"""
from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from nbody_core.comparison import RunConfig
from nbody_core.simulation import FIXED_STEP

from .choices import INTEGRATOR_CHOICES, STEP_CHOICES
from .scene import RUN_COLORS, display_name
from .i18n import num, tr

RUN_NAMES = ("A", "B")
DEFAULTS = (("EULER", 1.0), ("LEAPFROG", 1.0))
ENERGY_FLOOR = 1e-17                  # log-Achse: Nullwerte (z. B. IAS15) hier abschneiden
DEVIATION_FLOOR_KM = 1e-6
SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def sci(x: float, digits: int = 1) -> str:
    """3.1e-05 → „3,1·10⁻⁵“ (deutsches Komma, hochgestellter Exponent)."""
    if not math.isfinite(x):
        return "∞"
    if x == 0:
        return "0"
    e = math.floor(math.log10(abs(x)))
    m = x / 10 ** e
    if round(m, digits) >= 10:
        m, e = m / 10, e + 1
    if -2 <= e <= 4:                                   # 0,031 … 12345: ohne Zehnerpotenz
        return num(f"{x:.{max(digits - e, 0)}f}")
    return num(f"{m:.{digits}f}") + "·10" + str(e).translate(SUPERSCRIPT)


class PowerAxis(pg.AxisItem):
    """Logarithmische Achse mit Beschriftung 10⁻⁶, 10⁻³, 1, 10³ … (keine SI-Vorsätze)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enableAutoSIPrefix(False)

    def tickStrings(self, values, scale, spacing):
        out = []
        for v in values:
            e = int(round(v))
            if abs(v - e) > 1e-6:
                out.append("")
            elif e == 0:
                out.append("1")
            elif e == 1:
                out.append("10")
            else:
                out.append("10" + str(e).translate(SUPERSCRIPT))
        return out


class DecimalAxis(pg.AxisItem):
    """Lineare Achse mit deutschem Dezimalkomma."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enableAutoSIPrefix(False)

    def tickStrings(self, values, scale, spacing):
        return [num(s) for s in super().tickStrings(values, scale, spacing)]


def _log_data(y: np.ndarray, floor: float) -> np.ndarray:
    """Für die log-Achse: Werte unter ``floor`` (z. B. exakt 0 beim Start) als Lücke (NaN)."""
    y = np.nan_to_num(np.asarray(y, float), nan=1e300, posinf=1e300)
    return np.where(y >= floor, np.minimum(y, 1e300), np.nan)


def short_name(key: str) -> str:
    for k, label, _tip in INTEGRATOR_CHOICES:
        if k == key:
            return tr(label).split(" (")[0]
    return key


def step_label(dt: float | None) -> str:
    if dt is None:
        return tr("adaptiv")
    for label, v in STEP_CHOICES:
        if abs(v - dt) < 1e-12:
            return tr(label)
    return tr('{0:g} Tage').format(dt)


class ComparisonPanel(QWidget):
    configChanged = Signal(object)        # list[RunConfig] (Vergleich läuft) oder None (beendet)
    showInSceneChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active = False
        self._version = -1
        self._started = -1
        self._names: list[str] = []
        self._view = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        left = QVBoxLayout()
        form = QFormLayout()
        self.integrators: list[QComboBox] = []
        self.steps: list[QComboBox] = []
        for k, (run, (key, dt)) in enumerate(zip(RUN_NAMES, DEFAULTS)):
            ic, sc = QComboBox(), QComboBox()
            for i, (kk, label, tip) in enumerate(INTEGRATOR_CHOICES):
                ic.addItem(tr(label).split(" (")[0], kk)
                ic.setItemData(i, tr(tip), Qt.ToolTipRole)
            for label, v in STEP_CHOICES:
                sc.addItem(tr(label), v)
            ic.setCurrentIndex(ic.findData(key))
            sc.setCurrentIndex(sc.findData(dt))
            ic.currentIndexChanged.connect(self._config_edited)
            sc.currentIndexChanged.connect(self._config_edited)
            row = QHBoxLayout()
            swatch = QLabel("■")
            swatch.setStyleSheet(f"color: {RUN_COLORS[k]}; font-size: 16px;")
            row.addWidget(swatch)
            row.addWidget(ic, 3)
            row.addWidget(sc, 2)
            form.addRow(tr('Lauf {0}:').format(run), row)
            self.integrators.append(ic)
            self.steps.append(sc)
        self.body = QComboBox()
        self.body.setToolTip(tr("Für diesen Körper zeigt das untere Diagramm den Abstand zur Referenzrechnung."))
        self.body.currentIndexChanged.connect(lambda _i: self._refresh(force=True))
        form.addRow(tr("Abweichung von:"), self.body)
        left.addLayout(form)

        self.show_scene = QCheckBox(tr("Läufe in der 3D-Ansicht zeigen"))
        self.show_scene.setChecked(True)
        self.show_scene.setToolTip(tr("Körper der Läufe A und B als farbige Punkte, verbunden mit ihrem Ort "
                                   "in der Hauptsimulation."))
        self.show_scene.toggled.connect(self.showInSceneChanged)
        left.addWidget(self.show_scene)

        buttons = QHBoxLayout()
        self.btn_start = QPushButton(tr("Vergleich starten"))
        self.btn_start.clicked.connect(self._toggle)
        self.btn_restart = QPushButton(tr("Neu ab jetzt"))
        self.btn_restart.setToolTip(tr("Beide Läufe wieder auf den jetzigen Zustand der Hauptsimulation setzen."))
        self.btn_restart.clicked.connect(lambda: self.configChanged.emit(self.configs()))
        self.btn_restart.setEnabled(False)
        buttons.addWidget(self.btn_start)
        buttons.addWidget(self.btn_restart)
        left.addLayout(buttons)

        self.status: list[QLabel] = []
        for k in range(len(RUN_NAMES)):
            lab = QLabel()
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lab.setWordWrap(True)
            self.status.append(lab)
            left.addWidget(lab)
        hint = QLabel(tr("Gleiche Anfangsdaten: der Zustand beim Start. Referenz: IAS15. Nach Sprung, "
                      "Richtungswechsel oder geänderten Manövern beginnt der Vergleich neu."))
        hint.setWordWrap(True)
        hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hint.setStyleSheet("color: #8a8f98;")
        left.addWidget(hint)
        left.addStretch(1)
        holder = QWidget()
        holder.setLayout(left)
        holder.setFixedWidth(400)
        lay.addWidget(holder)

        pg.setConfigOptions(antialias=True)
        self.plots = pg.GraphicsLayoutWidget()
        self.plots.setBackground("w")
        self.p_energy = self.plots.addPlot(row=0, col=0, axisItems={"left": PowerAxis("left"),
                                                                    "bottom": DecimalAxis("bottom")})
        self.p_dev = self.plots.addPlot(row=1, col=0, axisItems={"left": PowerAxis("left"),
                                                                 "bottom": DecimalAxis("bottom")})
        self.p_dev.setXLink(self.p_energy)
        for p in (self.p_energy, self.p_dev):
            p.setLogMode(x=False, y=True)
            p.showGrid(x=True, y=True, alpha=0.25)
            p.getAxis("left").setWidth(52)
            for ax in ("left", "bottom"):
                p.getAxis(ax).setTextPen("#55595f")
                p.getAxis(ax).setPen("#b0b4ba")
        self.p_energy.getAxis("bottom").setStyle(showValues=False)
        self.curves_e = [self.p_energy.plot([], [], pen=pg.mkPen(c, width=2), connect="finite")
                         for r, c in zip(RUN_NAMES, RUN_COLORS)]
        self.curves_d = [self.p_dev.plot([], [], pen=pg.mkPen(c, width=2), connect="finite")
                         for r, c in zip(RUN_NAMES, RUN_COLORS)]
        lay.addWidget(self.plots, 1)
        self._update_step_enabled()
        self._show_idle()

    # ------------------------------------------------------------ Einstellungen
    def configs(self) -> list[RunConfig]:
        out = []
        for ic, sc in zip(self.integrators, self.steps):
            key = ic.currentData()
            out.append(RunConfig(key, sc.currentData() if key in FIXED_STEP else None))
        return out

    def run_label(self, k: int) -> str:
        cfg = self.configs()[k]
        return f"{short_name(cfg.integrator)}, {step_label(cfg.dt_days)}"

    def _update_step_enabled(self) -> None:
        for ic, sc in zip(self.integrators, self.steps):
            sc.setEnabled(ic.currentData() in FIXED_STEP)

    def _config_edited(self, *_args) -> None:
        self._update_step_enabled()
        self._update_legend()
        if self._active:
            self.configChanged.emit(self.configs())        # mit neuer Einstellung neu starten

    def _toggle(self) -> None:
        self._active = not self._active
        self.btn_start.setText(tr("Vergleich beenden") if self._active else tr("Vergleich starten"))
        self.btn_restart.setEnabled(self._active)
        self.configChanged.emit(self.configs() if self._active else None)
        if not self._active:
            self._show_idle()

    def ui_state(self) -> dict:
        """Einstellungen für den Neuaufbau des Fensters (Sprachwechsel)."""
        return {"active": self._active, "integrators": [c.currentIndex() for c in self.integrators],
                "steps": [c.currentIndex() for c in self.steps], "body": self.body.currentData(),
                "scene": self.show_scene.isChecked()}

    def restore_ui_state(self, st: dict) -> None:
        """Gegenstück zu ``ui_state``; ein laufender Vergleich läuft im Controller einfach weiter."""
        for combos, key in ((self.integrators, "integrators"), (self.steps, "steps")):
            for c, i in zip(combos, st.get(key, [])):
                c.blockSignals(True)
                c.setCurrentIndex(i)
                c.blockSignals(False)
        self._update_step_enabled()
        self._update_legend()
        self._pending_body = st.get("body")
        self.show_scene.setChecked(st.get("scene", self.show_scene.isChecked()))
        if st.get("active") and not self._active:
            self._active = True
            self.btn_start.setText(tr("Vergleich beenden"))
            self.btn_restart.setEnabled(True)

    def is_active(self) -> bool:
        return self._active

    def _update_legend(self) -> None:
        """Legende als Titelzeile über dem oberen Diagramm (verdeckt keine Kurven)."""
        runs = "&nbsp;&nbsp;&nbsp;".join(
            "<span style='color:{0}'>━━</span>&nbsp;{1}: {2}".format(RUN_COLORS[k], RUN_NAMES[k], self.run_label(k))
            for k in range(len(RUN_NAMES)))
        self.p_energy.setTitle(tr("<span style='color:#3a3f47'>Relativer Energiefehler |ΔE/E₀|&nbsp;&nbsp;&nbsp;&nbsp;{0}</span>").format(runs), size="10pt")

    def _show_idle(self) -> None:
        for c in self.curves_e + self.curves_d:
            c.setData([], [])
        for k, lab in enumerate(self.status):
            lab.setText(tr("<span style='color:{0}'>■</span> Lauf {1}: {2}").format(RUN_COLORS[k], RUN_NAMES[k], self.run_label(k)))
        self._update_legend()
        self._dev_title("")
        self.p_dev.setLabel("bottom", tr("Zeit seit Vergleichsbeginn"))

    def _dev_title(self, name: str) -> None:
        what = f" – {name}" if name else ""
        self.p_dev.setTitle(tr("<span style='color:#3a3f47'>Abstand zum Ort in der Referenzrechnung (km){0}</span>").format(what),
                            size="10pt")

    # ------------------------------------------------------------ Anzeige
    def set_bodies(self, names: list[str], custom_names: dict[str, str]) -> None:
        if names == self._names:
            return
        self._names = list(names)
        want = getattr(self, "_pending_body", None) or self.body.currentData() or "Earth"
        self._pending_body = None
        self.body.blockSignals(True)
        self.body.clear()
        for n in names:
            self.body.addItem(display_name(n, custom_names), n)
        i = self.body.findData(want)
        self.body.setCurrentIndex(i if i >= 0 else 0)
        self.body.blockSignals(False)

    def update_view(self, cv) -> None:
        """Mit dem Vergleich aus dem Schnappschuss aktualisieren (ruft das Hauptfenster je Bild)."""
        self._view = cv
        if cv is None or not self._active:
            return
        if cv.started != self._started:
            self._started = cv.started
            self._update_legend()
        if cv.version != self._version:
            self._version = cv.version
            self._refresh()

    def _refresh(self, force: bool = False) -> None:
        cv = self._view
        if cv is None or not self._active:
            return
        body = self.body.currentData()
        j = cv.names.index(body) if body in cv.names else None
        span = max((float(h.t[-1]) for h in cv.histories if len(h.t)), default=0.0)
        years = span > 730
        scale, unit = (1 / 365.25, tr("Jahre")) if years else (1.0, tr("Tage"))
        for k, h in enumerate(cv.histories):
            x = h.t * scale
            self.curves_e[k].setData(x, _log_data(h.energy_error, ENERGY_FLOOR))
            if j is not None and h.deviation_km.ndim == 2 and len(h.deviation_km):
                self.curves_d[k].setData(x, _log_data(h.deviation_km[:, j], DEVIATION_FLOOR_KM))
            else:
                self.curves_d[k].setData([], [])
        name = display_name(body) if body else ""
        self._dev_title(name)
        self.p_dev.setLabel("bottom", tr('Zeit seit Vergleichsbeginn ({0})').format(unit))
        for k, lab in enumerate(self.status):
            if k >= len(cv.labels):
                lab.setText("")
                continue
            head = "<span style='color:{0}'>■</span> <b>{1}</b>: {2}".format(RUN_COLORS[k], RUN_NAMES[k], self.run_label(k))
            if cv.errors[k]:
                lab.setText(tr("{0}<br><span style='color:#eb6263'>abgebrochen – {1}</span>").format(head, cv.errors[k]))
                continue
            dev = f" · {name} {sci(float(cv.deviation_km[k][j]))} km" if j is not None else ""
            lab.setText('{0}<br>|ΔE/E₀| = {1}{2}'.format(head, sci(cv.energy_error[k]), dev))


__all__ = ["ComparisonPanel", "sci", "RUN_NAMES"]
