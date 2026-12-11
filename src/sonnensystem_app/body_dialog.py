"""Dialog „Körper hinzufügen / bearbeiten“ mit Live-Kennwerten und Bahnvorschau in der 3D-Szene."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QTabWidget, QVBoxLayout, QWidget)

from nbody_core.constants import AU_KM, KMS_TO_AU_PER_DAY, iso_to_jd, mass_kg_to_internal
from nbody_core.ephemeris import Ephemeris
from nbody_core.scenario import CustomBody

from . import custom_bodies as cb
from .scene import display_name
from .i18n import num, tr

TAB_TYPES = ("circularOrbit", "keplerElements", "stateVector")
BARY = "Barycenter"


def _parse(text: str) -> float:
    """Zahl mit Komma oder Punkt, auch 1,9e27."""
    return float(text.strip().replace(" ", "").replace(",", "."))


def _fmt(x: float) -> str:
    return num(f"{x:.6g}" if x != 0 else "0")


class _Num(QLineEdit):
    """Zahlenfeld mit Komma, wissenschaftlicher Schreibweise und roter Markierung bei Fehlern."""

    def __init__(self, value: float = 0.0, tip: str = ""):
        super().__init__(_fmt(value))
        self.setToolTip(tip)
        self.setMinimumWidth(110)

    def value(self) -> float:
        try:
            v = _parse(self.text())
            if not math.isfinite(v):
                raise ValueError
            self.setStyleSheet("")
            return v
        except ValueError:
            self.setStyleSheet("background: #ffd9d9;")
            raise

    def set(self, v: float) -> None:
        self.setText(_fmt(v))


def _angle(value: float = 0.0, lo: float = -360.0, hi: float = 360.0) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(3)
    w.setSuffix(" °")
    w.setValue(value)
    w.setKeyboardTracking(False)
    return w


class BodyDialog(QDialog):
    """Ein eigener Körper. ``previewChanged`` sendet (Zentralkörper, Bahnpunkte, Startort)
    relativ zum Zentralkörper in AE – oder None, wenn keine Vorschau möglich ist."""

    previewChanged = Signal(object)

    def __init__(self, parent, ephemeris: Ephemeris, standard_bodies: list[str], epoch: str,
                 body: CustomBody | None = None, existing_ids: list[str] = ()):
        super().__init__(parent)
        self.eph = ephemeris
        self.editing = body is not None
        self._epoch_jd = iso_to_jd(epoch)
        self.setWindowTitle(tr("Körper bearbeiten") if self.editing else tr("Körper hinzufügen"))
        self._id = body.id if body else cb.new_id(list(existing_ids))
        self._model = body.model if body else None
        self._extra = {}                                    # Raumschiffdaten, die hier nicht editiert werden
        self._result: CustomBody | None = None
        lay = QVBoxLayout(self)

        # ---------------------------------------------------------- Vorlage
        if not self.editing:
            row = QHBoxLayout()
            self.preset = QComboBox()
            self.preset.addItem(tr("— Vorlage wählen (optional) —"), None)
            for i, p in enumerate(cb.PRESETS):
                self.preset.addItem(tr(p.label), i)
                self.preset.setItemData(i + 1, tr(p.tip), Qt.ToolTipRole)
            self.preset.currentIndexChanged.connect(self._preset_chosen)
            self.preset.setToolTip(tr("Fertige Beispiele, die alle Felder ausfüllen – danach frei änderbar"))
            row.addWidget(QLabel(tr("Vorlage:")))
            row.addWidget(self.preset, 1)
            lay.addLayout(row)

        # ---------------------------------------------------------- Körper
        box = QGroupBox(tr("Körper"))
        form = QFormLayout(box)
        self.name = QLineEdit(tr("Neuer Körper"))
        form.addRow(tr("Name:"), self.name)
        self.kind = QComboBox()
        for key, label in cb.KINDS.items():
            self.kind.addItem(tr(label), key)
        form.addRow(tr("Typ:"), self.kind)
        self.kind.setToolTip(tr("Art des Körpers: bestimmt Darstellung, Farbe und den Steckbrief"))
        mrow = QHBoxLayout()
        self.massless = QCheckBox(tr("masselos (Testteilchen)"))
        self.massless.setToolTip(tr("Wird angezogen, zieht aber selbst nichts an – wie ein Raumschiff.\n"
                                 "Mit Masse verändert der Körper die Bahnen aller anderen."))
        self.mass = _Num(1.0, tr("Masse; z. B. 1 Jupitermasse = 1,898e27 kg"))
        self.mass_unit = QComboBox()
        for unit, kg in cb.MASS_UNITS.items():                # Anzeige übersetzt, Wert in den Daten
            self.mass_unit.addItem(tr(unit), kg)
        mrow.addWidget(self.massless)
        mrow.addWidget(self.mass, 1)
        mrow.addWidget(self.mass_unit)
        form.addRow(tr("Masse:"), mrow)
        self.mass_unit.setToolTip(tr("Einheit der Masse"))
        self.radius = _Num(1000.0, tr("Radius in km (für Darstellung und Kollisionen)"))
        form.addRow(tr("Radius (km):"), self.radius)
        lay.addWidget(box)

        # ---------------------------------------------------------- Bahn
        obox = QGroupBox(tr('Anfangsbedingung zum Startdatum {0}').format(epoch.replace('T', ' ').replace('Z', ' TDB')))
        olay = QVBoxLayout(obox)
        crow = QHBoxLayout()
        self.center = QComboBox()
        for name in standard_bodies:
            self.center.addItem(display_name(name), name)
        self.center.addItem(tr("Baryzentrum (nur Zustandsvektor)"), BARY)
        self.center.setToolTip(tr("Zentralkörper: Um ihn herum gelten die Bahnelemente bzw. der Zustandsvektor"))
        crow.addWidget(QLabel(tr("Zentralkörper:")))
        crow.addWidget(self.center, 1)
        olay.addLayout(crow)
        rrow = QHBoxLayout()
        self.reference = QComboBox()
        self.reference.addItem(tr("Ekliptik"), "ecliptic")
        self.reference.addItem(tr("Äquator des Zentralkörpers"), "equator")
        self.reference.setToolTip(tr("Bezugsebene für Inklination und Knoten. Äquator: z. B. 28,5° für einen Start "
                                     "von Cape Canaveral, 51,6° für die ISS, ≈ 98° für sonnensynchrone Bahnen; "
                                     "bei der Erde ist der Knoten dann die Rektaszension des aufsteigenden Knotens."))
        rrow.addWidget(QLabel(tr("Bezugsebene:")))
        rrow.addWidget(self.reference, 1)
        olay.addLayout(rrow)
        self.tabs = QTabWidget()
        olay.addWidget(self.tabs)

        w = QWidget()
        f = QFormLayout(w)
        self.c_alt = _Num(300.0, tr("Höhe über der Oberfläche des Zentralkörpers"))
        self.c_inc, self.c_node, self.c_lon = _angle(), _angle(), _angle()
        f.addRow(tr("Höhe (km):"), self.c_alt)
        f.addRow(tr("Inklination i:"), self.c_inc)
        f.addRow(tr("Knoten Ω:"), self.c_node)
        f.addRow(tr("Startlänge (ab Knoten):"), self.c_lon)
        self.tabs.addTab(w, tr("Kreisbahn"))

        w = QWidget()
        f = QFormLayout(w)
        arow = QHBoxLayout()
        self.k_a = _Num(1.5, tr("Große Halbachse; bei Hyperbeln (e > 1) negativ – das Vorzeichen wird ergänzt"))
        self.k_a_unit = QComboBox()
        self.k_a_unit.addItems([tr("AE"), tr("km")])
        arow.addWidget(self.k_a, 1)
        arow.addWidget(self.k_a_unit)
        f.addRow(tr("Große Halbachse a:"), arow)
        self.k_e = QDoubleSpinBox()
        self.k_e.setRange(0.0, 50.0)
        self.k_e.setDecimals(6)
        self.k_e.setSingleStep(0.01)
        self.k_e.setKeyboardTracking(False)
        self.k_e.setToolTip(tr("0 Kreis · < 1 Ellipse · > 1 Hyperbel (1 = Parabel nicht möglich)"))
        f.addRow(tr("Exzentrizität e:"), self.k_e)
        self.k_inc, self.k_node, self.k_peri = _angle(), _angle(), _angle()
        f.addRow(tr("Inklination i:"), self.k_inc)
        f.addRow(tr("Knoten Ω:"), self.k_node)
        f.addRow(tr("Argument des Perizentrums ω:"), self.k_peri)
        mrow = QHBoxLayout()
        self.k_anom = _angle(lo=-1e6, hi=1e6)            # Hyperbel: M unbeschränkt
        self.k_anom_kind = QComboBox()
        self.k_anom_kind.addItems([tr("mittlere Anomalie M"), tr("wahre Anomalie ν")])
        mrow.addWidget(self.k_anom, 1)
        mrow.addWidget(self.k_anom_kind)
        f.addRow(tr("Anomalie:"), mrow)
        self.tabs.addTab(w, tr("Bahnelemente"))

        w = QWidget()
        f = QFormLayout(w)
        prow = QHBoxLayout()
        self.s_pos = [_Num(v) for v in (1.5, 0.0, 0.0)]
        for x in self.s_pos:
            prow.addWidget(x)
        self.s_pos_unit = QComboBox()
        self.s_pos_unit.addItems([tr("AE"), tr("km")])
        prow.addWidget(self.s_pos_unit)
        f.addRow(tr("Ort x, y, z:"), prow)
        vrow = QHBoxLayout()
        self.s_vel = [_Num(v) for v in (0.0, 24.3, 0.0)]
        for x in self.s_vel:
            vrow.addWidget(x)
        vrow.addWidget(QLabel(tr("km/s")))
        f.addRow(tr("Geschwindigkeit:"), vrow)
        hint = QLabel(tr("Ekliptik J2000: x zum Frühlingspunkt, z zum Ekliptik-Nordpol; relativ zum Zentralkörper."))
        hint.setStyleSheet("color: #8a8f98; font-size: 11px;")
        hint.setWordWrap(True)
        f.addRow(hint)
        self.tabs.addTab(w, tr("Zustandsvektor"))
        lay.addWidget(obox)

        # ---------------------------------------------------------- Kennwerte
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color: #c2410c;")
        note = QLabel(tr("Die Vorschau zeigt die Kepler-Bahn um den Zentralkörper gestrichelt in der 3D-Ansicht. "
                      "Beim Übernehmen startet die Simulation neu am Startdatum."))
        note.setStyleSheet("color: #8a8f98; font-size: 11px;")
        note.setWordWrap(True)
        lay.addWidget(self.info)
        lay.addWidget(self.warn)
        lay.addWidget(note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(tr("Übernehmen"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.setMinimumWidth(560)

        self._load(body or cb.PRESETS[1].body, "kg")
        if not self.editing:
            self.name.setText(tr("Neuer Körper"))
        self._connect_all()
        self._update()

    # ------------------------------------------------------------ Verdrahtung
    def _connect_all(self) -> None:
        for w in self.findChildren(QLineEdit):
            w.textChanged.connect(self._update)
        for w in self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(self._update)
        for w in (self.kind, self.mass_unit, self.center, self.reference, self.k_a_unit, self.k_anom_kind,
                  self.s_pos_unit):
            w.currentIndexChanged.connect(self._update)
        self.massless.toggled.connect(self._update)
        self.tabs.currentChanged.connect(self._update)

    def _preset_chosen(self, i: int) -> None:
        k = self.preset.itemData(i)
        if k is None:
            return
        p = cb.PRESETS[k]
        self._load(p.body_for(self._epoch_jd), p.mass_unit)
        self._update()

    def _load(self, b: CustomBody, mass_unit: str) -> None:
        # Nicht blockSignals(): das würde auch das interne Umschalten des Reiters (QTabBar →
        # Seitenstapel) unterdrücken – Reiter und angezeigte Felder passten dann nicht zusammen.
        self._loading = True
        self.name.setText(b.name)
        self.kind.setCurrentIndex(max(self.kind.findData(b.kind), 0))
        self.massless.setChecked(b.mass_kg <= 0)
        self.mass_unit.setCurrentIndex(list(cb.MASS_UNITS).index(mass_unit if b.mass_kg > 0 else "kg"))
        self.mass.set(b.mass_kg / self.mass_unit.currentData() if b.mass_kg > 0 else 0.0)
        self.mass.setEnabled(b.mass_kg > 0)
        self.radius.set(b.radius_km)
        self.center.setCurrentIndex(max(self.center.findData(b.center), 0))
        init = b.init
        self.reference.setCurrentIndex(max(self.reference.findData(init.get("reference", "ecliptic")), 0))
        t = init["type"]
        self.tabs.setCurrentIndex(TAB_TYPES.index(t))
        if t == "circularOrbit":
            self.c_alt.set(init["altitudeKm"])
            self.c_inc.setValue(init.get("inclinationDeg", 0.0))
            self.c_node.setValue(init.get("ascendingNodeDeg", 0.0))
            self.c_lon.setValue(init.get("longitudeDeg", 0.0))
        elif t == "keplerElements":
            self.k_a_unit.setCurrentIndex(0)
            self.k_a.set(init["aAu"])
            self.k_e.setValue(init["e"])
            self.k_inc.setValue(init.get("incDeg", 0.0))
            self.k_node.setValue(init.get("OmegaDeg", 0.0))
            self.k_peri.setValue(init.get("omegaDeg", 0.0))
            self.k_anom_kind.setCurrentIndex(0)
            self.k_anom.setValue(init.get("MDeg", 0.0))
        else:
            self.s_pos_unit.setCurrentIndex(0)
            for w, v in zip(self.s_pos, init["positionAu"]):
                w.set(v)
            for w, v in zip(self.s_vel, init["velocityAuPerDay"]):
                w.set(v / KMS_TO_AU_PER_DAY)
        self._extra = {"dry_mass_kg": b.dry_mass_kg, "fuel_kg": b.fuel_kg, "isp_s": b.isp_s}
        self._loading = False

    # ---------------------------------------------------------- Auswertung
    def _build(self) -> CustomBody:
        """Körper aus den Eingaben; ValueError mit Klartext bei ungültigen Werten."""
        name = self.name.text().strip()
        if not name:
            raise ValueError(tr("Bitte einen Namen eingeben."))
        mass = 0.0 if self.massless.isChecked() else self.mass.value() * self.mass_unit.currentData()
        if mass < 0:
            raise ValueError(tr("Die Masse darf nicht negativ sein."))
        radius = self.radius.value()
        if radius < 0:
            raise ValueError(tr("Der Radius darf nicht negativ sein."))
        center = self.center.currentData()
        t = TAB_TYPES[self.tabs.currentIndex()]
        if t != "stateVector" and center == BARY:
            raise ValueError(tr("Bahnelemente und Kreisbahn brauchen einen Zentralkörper (nicht das Baryzentrum)."))
        if t == "circularOrbit":
            alt = self.c_alt.value()
            if alt < 0:
                raise ValueError(tr("Die Höhe darf nicht negativ sein."))
            init = {"type": t, "center": center, "altitudeKm": alt, "inclinationDeg": self.c_inc.value(),
                    "ascendingNodeDeg": self.c_node.value(), "longitudeDeg": self.c_lon.value()}
        elif t == "keplerElements":
            e = self.k_e.value()
            if abs(e - 1.0) < 1e-6:
                raise ValueError(tr("Parabelbahnen (e = 1) sind nicht möglich – e etwas kleiner oder größer wählen."))
            a = self.k_a.value() / (AU_KM if self.k_a_unit.currentIndex() == 1 else 1.0)
            if a == 0:
                raise ValueError(tr("Die große Halbachse darf nicht 0 sein."))
            a = -abs(a) if e > 1 else abs(a)               # Hyperbel: a < 0
            anom = self.k_anom.value()
            M = cb.true_to_mean_anomaly(anom, e) if self.k_anom_kind.currentIndex() == 1 else anom
            init = {"type": t, "center": center, "aAu": a, "e": e, "incDeg": self.k_inc.value(),
                    "OmegaDeg": self.k_node.value(), "omegaDeg": self.k_peri.value(), "MDeg": M}
        else:
            scale = 1.0 / AU_KM if self.s_pos_unit.currentIndex() == 1 else 1.0
            pos = [w.value() * scale for w in self.s_pos]
            vel = [w.value() * KMS_TO_AU_PER_DAY for w in self.s_vel]
            if not any(pos):
                raise ValueError(tr("Der Ort darf nicht im Zentralkörper liegen (0, 0, 0)."))
            init = {"type": t, "center": center, "positionAu": pos, "velocityAuPerDay": vel}
        if t != "stateVector" and self.reference.currentData() == "equator":
            init["reference"] = "equator"
        kind = self.kind.currentData()
        extra = self._extra if kind == "spacecraft" else {"dry_mass_kg": None, "fuel_kg": None, "isp_s": None}
        if kind == "spacecraft" and extra.get("dry_mass_kg") is None:
            extra = {"dry_mass_kg": 5000.0, "fuel_kg": 15000.0, "isp_s": 450.0}
        model = self._model if kind == "spacecraft" else None     # 3D-Modell bleibt beim Bearbeiten
        return CustomBody(id=self._id, name=name, kind=kind, init=init, mass_kg=mass, radius_km=radius,
                          model=model, **extra)

    def _update(self, *_args) -> None:
        if getattr(self, "_loading", False):
            return
        self.mass.setEnabled(not self.massless.isChecked())
        self.mass_unit.setEnabled(not self.massless.isChecked())
        self.reference.setEnabled(TAB_TYPES[self.tabs.currentIndex()] != "stateVector")
        ok = self.buttons.button(QDialogButtonBox.Ok)
        try:
            body = self._build()
        except ValueError as e:
            msg = str(e) if str(e) and not str(e).startswith("could not convert") else tr("Ungültige Zahl")
            self.info.setText("")
            self.warn.setText(msg)
            ok.setEnabled(False)
            self.previewChanged.emit(None)
            return
        center = body.center
        if center == BARY:
            gm, rad, cname = self.eph.bodies["Sun"].gm, 0.0, tr("Baryzentrum")
        else:
            const = self.eph.bodies.get(center) or self.eph.moons[center]
            gm, rad, cname = const.gm, const.radius, display_name(center)
        mu = gm + mass_kg_to_internal(body.mass_kg)
        rel = cb.relative_state(body, gm, rad)
        el = cb.orbit_summary(rel, mu)
        text, warn = cb.describe(el, rad, cname)
        if center == BARY:
            text += tr(" (Näherung: Bahn um die Sonnenmasse am Baryzentrum)")
        self.info.setText(text)
        self.warn.setText(warn)
        ok.setEnabled(True)
        pts = cb.conic_points(rel, mu) if el is not None else np.empty((0, 3))
        self.previewChanged.emit((None if center == BARY else center, pts, rel[:3].copy()))

    def _accept(self) -> None:
        try:
            self._result = self._build()
        except ValueError as e:
            self.warn.setText(str(e))
            return
        self.accept()

    def body(self) -> CustomBody | None:
        return self._result


def replace_body(bodies: list[CustomBody], body: CustomBody) -> list[CustomBody]:
    """Liste mit ``body`` an der Stelle des Körpers gleicher id (oder angehängt)."""
    out = [body if b.id == body.id else b for b in bodies]
    if not any(b.id == body.id for b in bodies):
        out.append(body)
    return out


__all__ = ["BodyDialog", "replace_body"]
