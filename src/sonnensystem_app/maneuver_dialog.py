"""Dialog „Manöver planen“: Zeitpunkt, Bezugskörper und Δv (prograd, radial, normal).

Während der Eingabe meldet der Dialog den Entwurf (``draftChanged``); das Hauptfenster
rechnet damit die Vorhersage und zeigt sie gestrichelt in der Szene.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QDateTime, Qt, QTimeZone, Signal
from PySide6.QtWidgets import (QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QVBoxLayout)

from nbody_core import Maneuver, Scenario, iso_to_jd, jd_to_iso
from nbody_core.rocket import delta_v, propellant_used

from .scene import display_name
from .i18n import num, thousands, tr

JD_UNIX = 2440587.5
AUTO = "__auto__"


def jd_to_qdatetime(jd: float) -> QDateTime:
    return QDateTime.fromMSecsSinceEpoch(int(round((jd - JD_UNIX) * 86400_000)), QTimeZone.utc())


def qdatetime_to_jd(dt: QDateTime) -> float:
    return dt.toMSecsSinceEpoch() / 86400_000 + JD_UNIX


def de(x: float, spec: str) -> str:
    return num(format(x, spec))


def fmt_kg(x: float) -> str:
    return thousands(x) + " kg"


def fuel_text(body, total_dv: float) -> tuple[str, bool]:
    """(Text zur Treibstoffbilanz, reicht?) für ein Raumschiff und ein gesamtes Δv."""
    if body is None or body.kind != "spacecraft" or not body.dry_mass_kg or not body.isp_s:
        return "", True
    fuel = body.fuel_kg or 0.0
    need = propellant_used(total_dv, body.dry_mass_kg, fuel, body.isp_s)
    if need <= fuel + 1e-9:
        return (tr('Treibstoff: {0} von {1} (Rest {2})').format(fmt_kg(need), fmt_kg(fuel), fmt_kg(fuel - need)), True)
    dv_max = delta_v(body.dry_mass_kg, fuel, body.isp_s)
    return (tr('Treibstoff reicht nicht: {0} nötig, an Bord {1} (höchstens {2} km/s möglich)').format(fmt_kg(need), fmt_kg(fuel), de(dv_max, '.3f')), False)


def _dv_box() -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(-30.0, 30.0)
    w.setDecimals(4)
    w.setSingleStep(0.01)
    w.setSuffix(tr(" km/s"))
    w.setKeyboardTracking(False)
    w.setAlignment(Qt.AlignRight)
    return w


class ManeuverDialog(QDialog):
    draftChanged = Signal(object)          # Maneuver (Entwurf) oder None

    def __init__(self, parent, scenario: Scenario, maneuver: Maneuver | None = None,
                 body: str | None = None, t_now_jd: float | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Manöver bearbeiten") if maneuver else tr("Manöver planen"))
        self.scenario = scenario
        self._orig = maneuver
        self._bodies = {b.id: b for b in scenario.custom_bodies}
        lay = QVBoxLayout(self)

        box = QGroupBox(tr("Manöver"))
        form = QFormLayout(box)
        self.body = QComboBox()
        order = sorted(scenario.custom_bodies, key=lambda b: b.kind != "spacecraft")
        for b in order:
            self.body.addItem(b.name, b.id)
        want = maneuver.body if maneuver else body
        if want is not None and self.body.findData(want) >= 0:
            self.body.setCurrentIndex(self.body.findData(want))
        form.addRow(tr("Körper:"), self.body)

        epoch_jd = scenario.epoch_jd
        self.time = QDateTimeEdit()
        self.time.setTimeZone(QTimeZone.utc())
        self.time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.time.setCalendarPopup(True)
        self.time.setMinimumDateTime(jd_to_qdatetime(epoch_jd))
        jd0 = iso_to_jd(maneuver.time) if maneuver else max(epoch_jd, t_now_jd or epoch_jd)
        self.time.setDateTime(jd_to_qdatetime(jd0))
        self.time.setToolTip(tr("Zeitpunkt der Zündung (TDB). Frühestens am Startdatum des Szenarios."))
        form.addRow(tr("Zeitpunkt (TDB):"), self.time)

        self.center = QComboBox()
        self.center.addItem("", AUTO)
        for name in scenario.standard_bodies:
            self.center.addItem(display_name(name), name)
        if maneuver and maneuver.center:
            self.center.setCurrentIndex(max(self.center.findData(maneuver.center), 0))
        self.center.setToolTip(tr("Prograd/radial/normal beziehen sich auf die Bewegung relativ zu diesem Körper.\n"
                               "Beim Start aus der Erdumlaufbahn: Erde; im Flug zwischen den Planeten: Sonne."))
        form.addRow(tr("Bezugskörper:"), self.center)
        lay.addWidget(box)

        dbox = QGroupBox(tr("Schub Δv (impulsiv)"))
        dform = QFormLayout(dbox)
        self.dv = [_dv_box() for _ in range(3)]
        tips = (tr("in Flugrichtung (negativ: bremsen)"), tr("vom Bezugskörper weg (senkrecht zur Flugrichtung)"),
                tr("senkrecht zur Bahnebene (Richtung Bahndrehimpuls)"))
        for w, label, tip in zip(self.dv, (tr("prograd:"), tr("radial:"), tr("normal:")), tips):
            w.setToolTip(tip)
            dform.addRow(label, w)
        if maneuver:
            for w, v in zip(self.dv, maneuver.delta_v_kms):
                w.setValue(float(v))
        self.total = QLabel()
        self.fuel = QLabel()
        self.fuel.setWordWrap(True)
        dform.addRow("|Δv|:", self.total)
        dform.addRow(self.fuel)
        lay.addWidget(dbox)

        hint = QLabel(tr("Die gestrichelte Vorhersage in der 3D-Ansicht zeigt die Bahn mit diesem Manöver."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8a8f98;")
        lay.addWidget(hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

        self.body.currentIndexChanged.connect(self._update)
        self.time.dateTimeChanged.connect(self._update)
        self.center.currentIndexChanged.connect(self._update)
        for w in self.dv:
            w.valueChanged.connect(self._update)
        self._update()

    # ------------------------------------------------------------------
    def _auto_center(self) -> str:
        b = self._bodies.get(self.body.currentData())
        c = b.center if b else "Sun"
        return c if c != "Barycenter" else "Sun"

    def maneuver(self) -> Maneuver:
        jd = qdatetime_to_jd(self.time.dateTime())
        time = jd_to_iso(jd)
        if self._orig is not None and abs(iso_to_jd(self._orig.time) - jd) < 0.5 / 86400:
            time = self._orig.time                       # unverändert: Originaltext behalten
        center = self.center.currentData()
        m = Maneuver(body=self.body.currentData(), time=time,
                     delta_v_kms=tuple(round(w.value(), 6) for w in self.dv),
                     center=None if center == AUTO else center)
        o = self._orig
        if (o is not None and (m.body, m.time, m.center) == (o.body, o.time, o.center)
                and m.delta_v_kms == tuple(round(x, 6) for x in o.delta_v_kms)):
            return o                                     # unverändert: volle Genauigkeit, Kurshaltung bleibt
        return m

    def _update(self, *_args) -> None:
        self.center.setItemText(0, tr('automatisch ({0})').format(display_name(self._auto_center())))
        m = self.maneuver()
        dv = math.sqrt(sum(x * x for x in m.delta_v_kms))
        self.total.setText(tr('{0} km/s').format(de(dv, '.4f')))
        body = self._bodies.get(m.body)
        others = [x for x in self.scenario.maneuvers if x is not self._orig and x.body == m.body]
        total = dv + sum(math.sqrt(sum(c * c for c in x.delta_v_kms)) for x in others)
        text, ok = fuel_text(body, total)
        if text and others:
            text = tr('Alle Manöver zusammen {0} km/s. ').format(de(total, '.3f')) + text
        self.fuel.setText(text)
        self.fuel.setStyleSheet("" if ok else "color: #eb6263;")
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(m.body is not None)
        self.draftChanged.emit(m)

    def all_maneuvers(self, draft: Maneuver | None = None) -> list[Maneuver]:
        """Manöverliste des Szenarios mit dem Entwurf statt des bearbeiteten Manövers."""
        draft = draft or self.maneuver()
        return [x for x in self.scenario.maneuvers if x is not self._orig] + [draft]


def replace_maneuver(maneuvers: list[Maneuver], old: Maneuver, new: Maneuver) -> list[Maneuver]:
    return [new if m is old else m for m in maneuvers]


__all__ = ["ManeuverDialog", "replace_maneuver", "fuel_text", "jd_to_qdatetime", "qdatetime_to_jd"]
