"""Startassistent: Raumschiff aus einer Erdumlaufbahn starten (Konzept, Abschnitt „Raumschiff-Szenario“).

1. Parkbahn: Startdatum, Höhe, Inklination, Startpunkt θ in der Bahn.
2. Abflugmanöver: Zündzeitpunkt und Δv (prograd, radial, normal).
3. Hilfe für ein Ziel: Lehrbuch-Hohmann (Δv, Flugzeit, Phasenwinkel, nächstes Startfenster,
   Zündpunkt θ*) und Feinabstimmung im vollen N-Körper-Modell (Schießverfahren).
4. Vorhersage: wird bei jeder Änderung neu gerechnet und gestrichelt in der Szene gezeigt,
   dazu die nächste Annäherung an das Ziel und die Treibstoffbilanz.
Meilenstein 5: Porkchop-Diagramm (Lambert-Bahnen, Abflugdatum × Flugzeit) statt Lehrbuch-Hohmann –
dann mit geneigter Parkbahn, deren Ebene die Abflugrichtung enthält; Einschwenken in eine Kreisbahn
am Ziel als zweites Manöver (genau im Perizentrum, beim Starten berechnet); mit „Große Monde als
eigene Körper“ auch die 13 großen Monde als Ziele.

Das Startdatum ist das des ganzen Szenarios: Übernehmen startet die Simulation dort neu.
"""
from __future__ import annotations

import dataclasses
import math

from PySide6.QtCore import Qt, QTimer, QTimeZone, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QProgressDialog, QPushButton, QSpinBox, QVBoxLayout)

from nbody_core import AU_KM, CustomBody, Maneuver, Scenario, iso_to_jd, jd_to_iso
from nbody_core.constants import AU_PER_DAY_TO_KMS
from nbody_core.ephemeris import MOON_PLANET, Ephemeris
from nbody_core.lambert import capture_burn
from nbody_core.rocket import delta_v
from nbody_core.simulation import CollisionError, SolarSystemSimulation
from nbody_core.transfer import (aim, departure_geometry, departure_longitude, hohmann, lambert_plan, next_window,
                                 phase_angle)

from . import custom_bodies as cb
from .maneuver_dialog import de, fuel_text, jd_to_qdatetime, qdatetime_to_jd
from .porkchop_dialog import PorkchopDialog
from .scene import display_name
from .i18n import thousands, tr

TARGETS = ["Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]
NONE = "__none__"


def _spin(lo, hi, value, decimals=0, suffix="", step=1.0) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(decimals)
    w.setSingleStep(step)
    w.setSuffix(suffix)
    w.setValue(value)
    w.setKeyboardTracking(False)
    w.setAlignment(Qt.AlignRight)
    return w


class LaunchWizard(QDialog):
    forecastChanged = Signal(object)       # Forecast des Entwurfs oder None

    def __init__(self, parent, scenario: Scenario, ephemeris: Ephemeris):
        super().__init__(parent)
        self.setWindowTitle(tr("Startassistent: Raumschiff aus der Erdumlaufbahn"))
        self.scenario = scenario
        self.eph = ephemeris
        ids = [b.id for b in scenario.custom_bodies]
        self._id = cb.new_id(ids)
        names = {b.name for b in scenario.custom_bodies}
        name = tr("Raumschiff")
        k = 2
        while name in names:
            name, k = tr('Raumschiff {0}').format(k), k + 1
        self._sim: SolarSystemSimulation | None = None
        self._forecast = None
        self._plan = None
        self._theta_star = None
        self._lambert = None                       # (Ziel, Plan) aus dem Porkchop-Diagramm
        self._capture: Maneuver | None = None
        self._capture_estimate = None

        grid = QGridLayout(self)
        # ------------------------------------------------------- Raumschiff
        box = QGroupBox(tr("1  Raumschiff"))
        f = QFormLayout(box)
        self.name = QLineEdit(name)
        self.dry = _spin(1, 1e7, 5000, suffix=" kg", step=100)
        self.fuel = _spin(0, 1e8, 15000, suffix=" kg", step=1000)
        self.isp = _spin(50, 20000, 450, suffix=" s", step=10)
        self.isp.setToolTip(tr("Spezifischer Impuls: Wasserstoff/Sauerstoff ≈ 450 s, Kerosin ≈ 340 s, Ionentriebwerk ≈ 3000 s"))
        self.dv_max = QLabel()
        f.addRow(tr("Name:"), self.name)
        f.addRow(tr("Trockenmasse:"), self.dry)
        f.addRow(tr("Treibstoff:"), self.fuel)
        f.addRow(tr("Isp:"), self.isp)
        f.addRow(tr("Δv-Vorrat:"), self.dv_max)
        grid.addWidget(box, 0, 0)

        # ------------------------------------------------------- Parkbahn
        box = QGroupBox(tr("2  Parkbahn um die Erde"))
        f = QFormLayout(box)
        self.date = QDateTimeEdit()
        self.date.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.date.setCalendarPopup(True)
        self.date.setTimeZone(QTimeZone.utc())
        self.date.setDateTime(jd_to_qdatetime(scenario.epoch_jd))
        lo, hi = ephemeris.epochs[0], ephemeris.epochs[-1]
        self.date.setDateTimeRange(jd_to_qdatetime(lo), jd_to_qdatetime(hi))
        self.date.setToolTip(tr("Startdatum des ganzen Szenarios (TDB). Ändern startet die Simulation dort neu."))
        self.alt = _spin(120, 500_000, 300, suffix=" km", step=50)
        self.inc = _spin(0, 180, 0, decimals=2, suffix=" °")
        self.inc.setToolTip(tr("Gegen die Ekliptik (nicht den Erdäquator). 0°: Bahn in der Ekliptik, rechtläufig."))
        self.node = _spin(0, 360, 0, decimals=3, suffix=" °")
        self.node.setWrapping(True)
        self.node.setToolTip(tr("Länge des aufsteigenden Knotens der Parkbahn (Ekliptik). Das Porkchop-Diagramm legt\n"
                                "Neigung und Knoten so, dass die Abflugrichtung in der Bahnebene liegt."))
        self.theta = _spin(0, 360, 0, decimals=6, suffix=" °")
        self.theta.setWrapping(True)
        self.theta.setToolTip(tr("Bahnlänge des Schiffs zum Startdatum, gezählt ab der x-Achse (Frühlingspunkt)"))
        self.park = QLabel()
        f.addRow(tr("Startdatum (TDB):"), self.date)
        f.addRow(tr("Höhe:"), self.alt)
        f.addRow(tr("Inklination:"), self.inc)
        f.addRow(tr("Knoten Ω:"), self.node)
        f.addRow(tr("Startpunkt θ:"), self.theta)
        f.addRow(self.park)
        self.epoch_note = QLabel()
        self.epoch_note.setWordWrap(True)
        self.epoch_note.setStyleSheet("color: #b7791f;")
        grid.addWidget(box, 1, 0)

        # ------------------------------------------------------- Abflug
        box = QGroupBox(tr("3  Abflugmanöver"))
        f = QFormLayout(box)
        self.delay = _spin(0, 1e6, 0, decimals=1, suffix=" min", step=5)
        self.delay.setToolTip(tr("Zündung so viele Minuten nach dem Startdatum"))
        # Viele Stellen: Ein Vorbeiflug reagiert empfindlich (1 cm/s → Hunderte km am Mars)
        self.dv = [_spin(-30, 30, 0, decimals=7, suffix=" km/s", step=0.01) for _ in range(3)]
        self.dv[0].setValue(3.6)
        f.addRow(tr("Zündung nach:"), self.delay)
        for w, label in zip(self.dv, (tr("Δv prograd:"), tr("Δv radial:"), tr("Δv normal:"))):
            f.addRow(label, w)
        grid.addWidget(box, 2, 0)

        # ------------------------------------------------------- Ziel
        box = QGroupBox(tr("4  Ziel (Hilfe)"))
        v = QVBoxLayout(box)
        row = QHBoxLayout()
        self.target = QComboBox()
        self.target.addItem(tr("– ohne Ziel –"), NONE)
        for t in TARGETS:
            self.target.addItem(display_name(t), t)
        if scenario.uses("moons"):                     # echte Mondteilchen: auch Monde als Ziel
            for m in ephemeris.moons:
                self.target.addItem(tr('{0} (Mond von {1})').format(display_name(m), display_name(MOON_PLANET[m])), m)
        self.target.setCurrentIndex(self.target.findData("Mars"))
        self.target.setToolTip(tr("Ziel der Reise: Der Assistent rechnet dafür die Lehrbuch-Werte, das Startfenster\n"
                                  "und auf Wunsch ein Porkchop-Diagramm"))
        row.addWidget(QLabel(tr("Ziel:")))
        row.addWidget(self.target, 1)
        v.addLayout(row)
        self.plan = QLabel()
        self.plan.setWordWrap(True)
        self.plan.setTextFormat(Qt.RichText)
        v.addWidget(self.plan)
        self.btn_window = QPushButton(tr("Startdatum ins nächste Startfenster legen"))
        self.btn_take = QPushButton(tr("Lehrbuch-Δv und Zündpunkt θ* übernehmen"))
        self.btn_window.setToolTip(tr("Startdatum auf den nächsten Tag legen, an dem der Phasenwinkel für den\n"
                                      "Hohmann-Transfer passt"))
        self.btn_take.setToolTip(tr("Δv und Zündpunkt aus der Lehrbuchrechnung (Kreisbahnen in der Ekliptik)\n"
                                    "eintragen; „Feinabstimmung“ korrigiert sie danach im vollen Modell"))
        self.btn_pork = QPushButton(tr("Porkchop-Diagramm …"))
        self.btn_pork.setToolTip(tr("Lambert-Bahnen für viele Abflugdaten und Flugzeiten: gesamtes Δv (Abflug und ggf.\n"
                                    "Einschwenken) als Farbbild – günstigste Bahn wählen und übernehmen."))
        row = QHBoxLayout()
        self.goal_alt = _spin(0, 1e7, 500, suffix=" km", step=100)
        self.goal_alt.setToolTip(tr("Gewünschte Vorbeiflughöhe über der Oberfläche des Ziels"))
        self.capture = QCheckBox(tr("Am Ziel einschwenken (Kreisbahn in dieser Höhe)"))
        self.capture.setToolTip(tr("Zweites Manöver im Perizentrum: Bremsen auf Kreisbahngeschwindigkeit. Wird beim\n"
                                   "Starten genau berechnet; Porkchop und Feinabstimmung zählen es mit."))
        self.btn_aim = QPushButton(tr("Feinabstimmung …"))
        self.btn_aim.setToolTip(tr("Schießverfahren: Startdatum (± 30 Tage), Zündpunkt, Δv prograd und normal so\n"
                                "anpassen, dass das Schiff im vollen N-Körper-Modell mit möglichst wenig Δv in der\n"
                                "gewünschten Höhe am Ziel vorbeifliegt (wie in Notebook 03). Dauert einige Sekunden."))
        row.addWidget(QLabel(tr("Höhe am Ziel:")))
        row.addWidget(self.goal_alt)
        row.addWidget(self.btn_aim, 1)
        for b in (self.btn_window, self.btn_take, self.btn_pork):
            v.addWidget(b)
        v.addLayout(row)
        v.addWidget(self.capture)
        v.addStretch(1)
        grid.addWidget(box, 0, 1, 2, 1)

        # ------------------------------------------------------- Vorhersage
        box = QGroupBox(tr("5  Vorhersage"))
        f = QFormLayout(box)
        self.days = QSpinBox()
        self.days.setRange(10, 20 * 365)
        self.days.setValue(400)
        self.days.setToolTip(tr("Zeitraum der Vorhersage im Assistenten"))
        self.days.setSuffix(tr(" Tage"))
        self.days.setKeyboardTracking(False)
        self.result_label = QLabel()
        self.result_label.setWordWrap(True)
        self.fuel_label = QLabel()
        self.fuel_label.setWordWrap(True)
        f.addRow(tr("Dauer:"), self.days)
        f.addRow(self.result_label)
        f.addRow(self.fuel_label)
        grid.addWidget(box, 2, 1)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(tr("Starten"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        grid.addWidget(self.epoch_note, 3, 0, 1, 2)
        grid.addWidget(self.buttons, 4, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.plan.setMinimumWidth(380)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._recompute)
        for w in (self.dry, self.fuel, self.isp, self.alt, self.inc, self.node, self.theta, self.delay, *self.dv,
                  self.goal_alt):
            w.valueChanged.connect(self._schedule)
        self.capture.toggled.connect(self._schedule)
        self._days_manual = False
        self.days.valueChanged.connect(lambda _v: (setattr(self, "_days_manual", True), self._schedule()))
        self.date.dateTimeChanged.connect(self._epoch_changed)
        self.target.currentIndexChanged.connect(self._target_changed)
        self.btn_window.clicked.connect(self._go_window)
        self.btn_take.clicked.connect(self._take_hohmann)
        self.btn_pork.clicked.connect(self._porkchop)
        self.btn_aim.clicked.connect(self._aim)
        self._epoch_changed()
        self._take_hohmann()
        self._recompute()

    # ------------------------------------------------------------ Entwurf
    def epoch(self) -> str:
        jd = qdatetime_to_jd(self.date.dateTime())
        if abs(jd - self.scenario.epoch_jd) < 0.5 / 86400:
            return self.scenario.epoch                     # unverändert: Originaltext behalten
        return jd_to_iso(jd)

    def body(self) -> CustomBody:
        return CustomBody(
            id=self._id, name=self.name.text().strip() or "Raumschiff", kind="spacecraft", mass_kg=0.0, radius_km=0.0,
            init={"type": "circularOrbit", "center": "Earth", "altitudeKm": self.alt.value(),
                  "inclinationDeg": self.inc.value(), "ascendingNodeDeg": self.node.value(),
                  "longitudeDeg": self.theta.value()},
            dry_mass_kg=self.dry.value(), fuel_kg=self.fuel.value(), isp_s=self.isp.value())

    def maneuver(self) -> Maneuver:
        epoch = self.epoch()
        delay = self.delay.value()
        time = epoch if delay == 0 else jd_to_iso(iso_to_jd(epoch) + round(delay * 60) / 86400.0)
        return Maneuver(body=self._id, time=time, delta_v_kms=tuple(w.value() for w in self.dv),
                        center="Earth")

    def kept_maneuvers(self) -> list[Maneuver]:
        """Vorhandene Manöver, die nach dem (evtl. neuen) Startdatum liegen."""
        jd = iso_to_jd(self.epoch())
        return [m for m in self.scenario.maneuvers if iso_to_jd(m.time) >= jd]

    def new_scenario(self, with_capture: bool = True) -> Scenario:
        extra = [self._capture] if with_capture and self._capture is not None else []
        return dataclasses.replace(self.scenario, epoch=self.epoch(),
                                   custom_bodies=self.scenario.custom_bodies + [self.body()],
                                   maneuvers=self.kept_maneuvers() + [self.maneuver()] + extra)

    def _base(self) -> SolarSystemSimulation:
        """Simulation zum Startdatum mit dem Schiff in der Parkbahn, ohne Manöver."""
        sc = dataclasses.replace(self.new_scenario(False), maneuvers=[], integrator={"type": "IAS15"})
        return SolarSystemSimulation(sc, self.eph)

    def _planet(self, tgt: str) -> str:
        """Heliozentrisches Ziel: bei einem Mond sein Planet."""
        return MOON_PLANET.get(tgt, tgt)

    def _radius(self, tgt: str) -> float:
        return self.eph.moons[tgt].radius if tgt in self.eph.moons else self.eph.bodies[tgt].radius

    def _r_park(self) -> float:
        return (self.eph.bodies["Earth"].radius * AU_KM + self.alt.value()) / AU_KM

    def _target_changed(self, *_args) -> None:
        self._lambert = None
        self._schedule()

    # ------------------------------------------------------------ Anzeige
    def _schedule(self, *_args) -> None:
        self._timer.start()

    def _epoch_changed(self, *_args) -> None:
        dropped = len(self.scenario.maneuvers) - len(self.kept_maneuvers())
        changed = self.epoch() != self.scenario.epoch
        note = ""
        if changed:
            note = tr("Neues Startdatum: Die ganze Simulation beginnt dort neu.")
            if dropped:
                note += tr(' {0} vorhandene(s) Manöver davor entfällt.').format(dropped)
        self.epoch_note.setText(note)
        self.epoch_note.setVisible(bool(note))
        self._schedule()

    def _helio(self, sim: SolarSystemSimulation, name: str):
        return sim.state(name) - sim.state("Sun")

    def _update_plan(self, sim: SolarSystemSimulation) -> None:
        tgt = self.target.currentData()
        r_park = (self.eph.bodies["Earth"].radius * AU_KM + self.alt.value()) / AU_KM
        mu_e = self.eph.bodies["Earth"].gm
        T = 2 * math.pi * math.sqrt(r_park ** 3 / mu_e) * 1440
        v_park = math.sqrt(mu_e / r_park) * AU_PER_DAY_TO_KMS
        self.park.setText(tr('Kreisbahn: {0} km/s, Umlauf {1} min').format(de(v_park, '.3f'), de(T, '.1f')))
        self._park_period_min = T
        has = tgt != NONE
        for b in (self.btn_window, self.btn_take, self.btn_aim, self.goal_alt):
            b.setEnabled(has)
        if not has:
            self._plan = None
            self.plan.setText(tr("Ohne Ziel: Δv frei wählen und die Vorhersage beobachten."))
            return
        planet = self._planet(tgt)
        earth, target = self._helio(sim, "Earth"), self._helio(sim, planet)
        mu_s = self.eph.bodies["Sun"].gm
        plan = hohmann(planet, earth, target, mu_s, mu_e, r_park)
        self._plan = plan
        self._theta_star = th_hoh = departure_longitude(earth[3:], plan, mu_e, r_park)
        lam = self._lambert[1] if self._lambert is not None and self._lambert[0] == tgt else None
        phi = phase_angle(earth, target)
        win = next_window(earth, target, mu_s, plan.phase, horizon_days=3 * 365 + 2 * 800)
        self._window = win
        epoch_jd = sim.epoch_jd
        if win is None:
            wtext = tr("kein Fenster in den nächsten Jahren gefunden")
        elif win < 3:
            wtext = tr("<b>jetzt</b> (Phasenwinkel passt)")
        else:
            wtext = tr('{0} (in {1} Tagen)').format(jd_to_iso(epoch_jd + win)[:10], de(win, '.0f'))
        tof = plan.tof
        tof_text = tr('{0} Tage').format(de(tof, '.0f')) if tof < 1000 else tr('{0} Jahre').format(de(tof / 365.25, '.1f'))
        lam_text = ""
        if lam is not None:
            self._plan = lam
            self._theta_star, inc, node = departure_geometry(lam, mu_e, r_park)
            lam_text = tr('<b>Porkchop-Bahn</b> (Lambert): Flugzeit {0} Tage · Δv aus der Parkbahn <b>{1} km/s</b> · '
                          'Ankunft mit v∞ = {2} km/s<br>Parkbahn: Neigung {3}°, Knoten {4}°, Zündpunkt θ* = {5}°<br><br>').format(
                de(lam.tof, '.0f'), de(lam.delta_v, '.3f'), de(lam.v_arrival, '.2f'), de(inc, '.1f'), de(node, '.1f'),
                de(self._theta_star, '.1f'))
            tof = lam.tof
        self.plan.setText(lam_text +
            tr('<b>Lehrbuch-Hohmann</b> (Kreisbahnen in der Ekliptik)<br>Δv aus der Parkbahn <b>{0} km/s</b> · v∞ = {1} km/s<br>Flugzeit {2} · Ankunft mit {3} km/s relativ zum Ziel<br>Phasenwinkel nötig {4}°, jetzt {5}°<br>Nächstes Startfenster: {6}<br>Zündpunkt θ* = {7}° ({8})').format(de(plan.delta_v, '.3f'), de(plan.v_inf, '.2f'), tof_text, de(plan.v_arrival, '.2f'), de(plan.phase, '.1f'), de(phi, '.1f'), wtext, de(th_hoh, '.1f'), tr('Abflug entgegen der Erdbewegung') if plan.inner else tr('Abflug in Richtung der Erdbewegung')))
        if not self._days_manual:                        # Dauer folgt der Flugzeit, bis man sie selbst setzt
            self.days.blockSignals(True)
            self.days.setValue(int(min(20 * 365, max(60, 1.3 * tof))))
            self.days.blockSignals(False)

    def _recompute(self) -> None:
        dv = delta_v(self.dry.value(), self.fuel.value(), self.isp.value())
        self.dv_max.setText(tr('{0} km/s (Raketengleichung)').format(de(dv, '.3f')))
        self._capture = None                               # Entwurf geändert: Einschwenken neu berechnen
        try:
            sim = SolarSystemSimulation(self.new_scenario(False), self.eph)
        except (ValueError, CollisionError) as e:
            self.result_label.setText(str(e))
            self.forecastChanged.emit(None)
            return
        self._update_plan(sim)
        try:
            fc = sim.forecast(self._id, self.days.value())
        except Exception as e:                            # z. B. Start in der Erde
            self.result_label.setText(tr('Vorhersage nicht möglich: {0}').format(e))
            self.forecastChanged.emit(None)
            return
        self._forecast = fc
        self.forecastChanged.emit(fc)
        tgt = self.target.currentData()
        lines = []
        if fc.end_reason == "Kollision":
            lines.append(tr("<span style='color:#eb6263'>⚠ Aufschlag auf {0} nach {1} h</span>").format(display_name(fc.collision), de(fc.t[-1] * 24, '.1f')))
        elif fc.end_reason == "Umlaufbahn":
            lines.append(tr("Das Schiff bleibt in einer Umlaufbahn (Δv zu klein für die Flucht)."))
        if tgt != NONE:
            a = fc.approaches.get(tgt)
            if a is None:
                lines.append(tr('Kein Vorbeiflug an {0} in diesem Zeitraum.').format(display_name(tgt)))
            else:
                r = self.eph.bodies[tgt].radius
                d_km = a.distance * AU_KM
                dist = (tr('{0} km ({1} km über der Oberfläche)').format(thousands(d_km), thousands((a.distance - r) * AU_KM))
                        if a.distance < 0.01 else de(a.distance, '.3f') + " " + tr("AE"))
                lines.append(tr('Nächste Annäherung an {0}: <b>{1}</b> am {2} (nach {3} Tagen), {4} km/s').format(display_name(tgt), dist, jd_to_iso(sim.epoch_jd + a.t)[:10], de(a.t, '.0f'), de(a.speed * AU_PER_DAY_TO_KMS, '.2f')))
        self._capture_estimate = None
        if tgt != NONE and self.capture.isChecked():
            a = fc.approaches.get(tgt)
            if a is not None and a.distance > 0 and fc.end_reason != "Kollision":
                mu = sim.sim.particles[tgt].m
                est = (a.speed - math.sqrt(mu / a.distance)) * AU_PER_DAY_TO_KMS
                self._capture_estimate = (a.t, est)
                lines.append(tr('Einschwenken in die Kreisbahn: ≈ <b>{0} km/s</b> (genau beim Starten berechnet)').format(de(est, '.2f')))
            else:
                lines.append(tr("Einschwenken: erst möglich, wenn die Vorhersage am Ziel vorbeiführt."))
        moon = fc.approaches.get("Moon")
        if moon is not None and moon.distance < 0.0003:
            lines.append(tr('Nahe am Mond vorbei: {0} km').format(thousands(moon.distance * AU_KM)))
        self.result_label.setText("<br>".join(lines) or "–")
        total = math.sqrt(sum(w.value() ** 2 for w in self.dv))
        cap = self._capture_estimate[1] if self._capture_estimate else 0.0
        text, ok = fuel_text(self.body(), total + max(cap, 0.0))
        head = (tr('Abflug {0} + Einschwenken {1} km/s · ').format(de(total, '.3f'), de(cap, '.3f')) if cap
                else tr('Abflug {0} km/s · ').format(de(total, '.3f')))
        self.fuel_label.setText(head + text)
        self.fuel_label.setStyleSheet("" if ok else "color: #eb6263;")

    # ------------------------------------------------------------ Knöpfe
    def _go_window(self) -> None:
        win = getattr(self, "_window", None)
        if win is None:
            return
        self._lambert = None
        jd = qdatetime_to_jd(self.date.dateTime()) + win
        self.date.setDateTime(jd_to_qdatetime(round(jd * 1440) / 1440))
        self._recompute()
        self._take_hohmann()

    def _take_hohmann(self) -> None:
        if self._lambert is not None:                  # zurück zur Lehrbuchrechnung: Parkbahn in der Ekliptik
            self._lambert = None
            self._plan = None
            for w in (self.inc, self.node):
                w.blockSignals(True)
                w.setValue(0.0)
                w.blockSignals(False)
        if self._plan is None or self._theta_star is None:
            try:
                self._update_plan(SolarSystemSimulation(self.new_scenario(False), self.eph))
            except (ValueError, CollisionError):
                return
            if self._plan is None:
                return
        # Bis zur Zündung läuft das Schiff weiter: Startpunkt um den Bahnbogen zurücknehmen
        lead = 360.0 * self.delay.value() / self._park_period_min
        self.theta.setValue((self._theta_star - lead) % 360.0)
        self.dv[0].setValue(round(self._plan.delta_v, 4))
        self.dv[1].setValue(0.0)
        self.dv[2].setValue(0.0)
        self._schedule()

    def _aim(self) -> None:
        tgt = self.target.currentData()
        if tgt == NONE or self._plan is None:
            return
        epoch_jd = qdatetime_to_jd(self.date.dateTime())
        draft = dataclasses.replace(self.new_scenario(False), maneuvers=[], integrator={"type": "IAS15"})

        def make_sim(dt: float) -> SolarSystemSimulation:
            return SolarSystemSimulation(dataclasses.replace(draft, epoch=jd_to_iso(epoch_jd + dt)), self.eph)

        r_park = self._r_park()
        radius = self._radius(tgt)
        goal = radius + self.goal_alt.value() / AU_KM
        lambert = self._lambert is not None
        # äußere Planeten: wirklicher Abstand ≠ Lehrbuch-Kreisbahn, Ankunft oft deutlich nach t_H,
        # und die Bahn reagiert empfindlicher – längeres Fenster, mehr Versuche
        far = self._plan.tof > 500
        evals = 800 if far else 300
        days = max(self.days.value(), (1.6 if far else 1.3) * self._plan.tof)
        n_max = evals + 80
        prog = QProgressDialog(tr("Schießverfahren …"), tr("Abbrechen"), 0, n_max, self)
        prog.setWindowTitle(tr("Feinabstimmung"))
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setMinimumWidth(460)

        def progress(k: int, d: float) -> bool:
            prog.setValue(min(k, n_max))
            prog.setLabelText(tr('Schießverfahren im N-Körper-Modell: Versuch {0}\nbester Vorbeiflug bisher {1} km über der Oberfläche').format(k, thousands((d - radius) * AU_KM)))
            QApplication.processEvents()
            return not prog.wasCanceled()

        res = aim(make_sim, self._id, tgt, self._plan, r_park, goal, days, max_evaluations=evals, progress=progress,
                  date_span=6.0 if lambert else 30.0, capture=self.capture.isChecked())
        prog.close()
        widgets = (self.date, self.delay, self.theta, *self.dv)
        for w in widgets:
            w.blockSignals(True)
        self.date.setDateTime(jd_to_qdatetime(iso_to_jd(jd_to_iso(epoch_jd + res.date_shift))))  # wie in make_sim
        self.delay.setValue(0.0)
        self.theta.setValue(res.longitude)
        self.dv[0].setValue(res.prograde)
        self.dv[1].setValue(0.0)
        self.dv[2].setValue(res.normal)
        if res.t_arrival * 1.15 > self.days.value():      # Vorbeiflug soll in der Vorhersage liegen
            self.days.blockSignals(True)
            self.days.setValue(int(min(20 * 365, res.t_arrival * 1.15)))
            self.days.blockSignals(False)
        for w in widgets:
            w.blockSignals(False)
        self._epoch_changed()
        self._recompute()
        if not res.success:
            QMessageBox.information(
                self, tr("Feinabstimmung"),
                tr("Die gewünschte Höhe wurde nicht erreicht. Liegt das Startdatum nahe am Startfenster? "
                "Sonst „Startdatum ins nächste Startfenster legen“ und erneut versuchen."))

    def _porkchop(self) -> None:
        tgt = self.target.currentData()
        if tgt == NONE:
            return
        planet = self._planet(tgt)
        moon = tgt if tgt != planet else None
        mu_s = self.eph.bodies["Sun"].gm
        r_park = self._r_park()
        r_cap = self._radius(tgt) + self.goal_alt.value() / AU_KM if self.capture.isChecked() else None
        try:
            sim = SolarSystemSimulation(self.new_scenario(False), self.eph)
        except (ValueError, CollisionError):
            return
        earth, target = self._helio(sim, "Earth"), self._helio(sim, planet)
        plan = hohmann(planet, earth, target, mu_s, self.eph.bodies["Earth"].gm, r_park)
        t_e = 2 * math.pi * math.sqrt(plan.r1 ** 3 / mu_s)
        t_p = 2 * math.pi * math.sqrt(plan.r2 ** 3 / mu_s)
        synodic = 1.0 / abs(1.0 / t_e - 1.0 / t_p)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            dlg = PorkchopDialog(self, self.eph, planet, moon, qdatetime_to_jd(self.date.dateTime()), plan.tof, synodic,
                                 r_park, r_cap)
        finally:
            QApplication.restoreOverrideCursor()
        if dlg.exec() != QDialog.Accepted or dlg.choice is None or dlg.result is None:
            return
        i, j = dlg.choice
        pc = dlg.result
        lam = lambert_plan(planet, pc, i, j, self.eph, r_park)
        theta, inc, node = departure_geometry(lam, self.eph.bodies["Earth"].gm, r_park)
        self._lambert = (tgt, lam)
        widgets = (self.date, self.delay, self.inc, self.node, self.theta, *self.dv)
        for w in widgets:
            w.blockSignals(True)
        self.date.setDateTime(jd_to_qdatetime(round(float(pc.dep_jd[j]) * 1440) / 1440))
        self.delay.setValue(0.0)
        self.inc.setValue(inc)
        self.node.setValue(node)
        self.theta.setValue(theta)
        self.dv[0].setValue(round(lam.delta_v, 4))
        self.dv[1].setValue(0.0)
        self.dv[2].setValue(0.0)
        if not self._days_manual or self.days.value() < 1.15 * lam.tof:
            self.days.blockSignals(True)
            self.days.setValue(int(min(20 * 365, max(60, 1.3 * lam.tof))))
            self.days.blockSignals(False)
        for w in widgets:
            w.blockSignals(False)
        self._epoch_changed()
        self._recompute()

    def accept(self) -> None:
        """Starten: mit Einschwenken erst das genaue Manöver im Perizentrum berechnen."""
        self._capture = None
        tgt = self.target.currentData()
        if tgt != NONE and self.capture.isChecked():
            est = self._capture_estimate
            cap = None
            if est is not None:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    sim = SolarSystemSimulation(self.new_scenario(False), self.eph)
                    cap = capture_burn(sim, self._id, tgt, est[0])
                finally:
                    QApplication.restoreOverrideCursor()
            if cap is None:
                QMessageBox.warning(self, tr("Einschwenken"), tr(
                    "Das Einschwenken lässt sich nicht berechnen: Die Vorhersage führt nicht am Ziel vorbei. "
                    "Feinabstimmung verwenden oder das Häkchen „Am Ziel einschwenken“ entfernen."))
                return
            jd = iso_to_jd(self.epoch()) + cap.t
            self._capture = Maneuver(body=self._id, time=jd_to_iso(jd), delta_v_kms=(-cap.delta_v, 0.0, 0.0), center=tgt)
        super().accept()


__all__ = ["LaunchWizard", "TARGETS"]
