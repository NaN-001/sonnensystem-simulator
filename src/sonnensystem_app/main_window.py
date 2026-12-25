"""Hauptfenster: 3D-Szene in der Mitte, Docks für Zeit, Körper, Inspektor und Manöver."""
from __future__ import annotations

import dataclasses
import os
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QDateTime, QEvent, Qt, QTimer, QTimeZone, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QFont, QFontMetrics, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateTimeEdit, QDockWidget, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from nbody_core import (AU_KM, Scenario, ScenarioError, elements_from_state, iso_to_jd, jd_to_iso, load_scenario,
                        save_scenario)
from nbody_core.constants import AU_PER_DAY_TO_KMS
from nbody_core.ephemeris import MINOR_PLANETS
from nbody_core.forecast import Forecast
from nbody_core.rocket import propellant_used
from nbody_core.simulation import FIXED_STEP

from .controller import DEFAULT_RATE_INDEX, RATE_PRESETS, SimulationController

from .choices import PHYSICS_CHOICES, STEP_CHOICES
from . import user_integrators
from .geometry import DISTANCE_LABELS, DISTANCE_MODES, natural_center
from .smallbodies import GROUPS
from .scene import COMET_COLOR, SceneView, display_name
from . import custom_bodies as cb
from . import factsheets
from .body_dialog import BodyDialog, replace_body
from .launch_wizard import LaunchWizard
from .maneuver_dialog import ManeuverDialog, fuel_text, replace_maneuver
from .timeline import ManeuverTimeline
from nbody_core.resources import ROOT, SCENARIO_DIR
from .i18n import (LANGUAGES, install_qt_translations, language, num, save_language, set_language,
                   thousands, tr)

PROJECT_ROOT = ROOT
FRAME_MS = 33                         # ≈ 30 Bilder pro Sekunde
DOCK_MIN_HEIGHT = 120                 # Docks dürfen so weit schrumpfen (dann mit Rollbalken)
FORECAST_DAYS = 400                   # Standarddauer der Vorhersage
FORECAST_NEAR_AU = 1.0                # Annäherungen nur bis zu diesem Abstand auflisten

DEFAULT_SIZE = 28                                   # Vergrößerungsregler: 10^(2,8) ≈ ×631

KIND_LABELS = {"star": "Stern", "planet": "Planet", "moon": "Mond", "dwarf": "Zwergplanet",
               "spacecraft": "Raumschiff", "asteroid": "Asteroid", "comet": "Komet",
               "blackhole": "Schwarzes Loch"}


RELEASES_URL = "https://github.com/NaN-001/sonnensystem-simulator/releases/latest"
NOTEBOOK_GUIDES = {"de": "Sonnensystem-Notebooks-Kurzanleitung-de.pdf",   # Release-Dateien (sonst englisch)
                   "en": "Sonnensystem-Notebooks-Quick-Start-en.pdf"}


def beginner_preference() -> bool:
    """Einsteigeransicht? Beim allerersten Start ja; danach die gespeicherte Wahl. Die Umgebungsvariable
    ``SONNENSYSTEM_UI`` (``beginner``/``expert``) geht vor und verhindert das Speichern (Tests, Bildschirmfotos)."""
    env = os.environ.get("SONNENSYSTEM_UI")
    if env in ("beginner", "expert"):
        return env == "beginner"
    from PySide6.QtCore import QSettings

    return bool(QSettings("Sonnensystem", "Sonnensystem").value("ui/beginner", True, type=bool))


def save_beginner_preference(on: bool) -> None:
    if os.environ.get("SONNENSYSTEM_UI") in ("beginner", "expert"):
        return
    from PySide6.QtCore import QSettings

    QSettings("Sonnensystem", "Sonnensystem").setValue("ui/beginner", bool(on))


def _mono_font(size: int | None = None, bold: bool = False) -> QFont:
    """Festbreitenschrift: alle Ziffern gleich breit, Zahlen springen nicht."""
    f = QFont()
    f.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono", "Liberation Mono"])   # macOS, Windows, Linux
    f.setStyleHint(QFont.Monospace)
    if size:
        f.setPixelSize(size)
    f.setBold(bold)
    return f


def _fixed_label(sample: str, font: QFont, align=Qt.AlignLeft) -> QLabel:
    """Label mit fester Breite (nach Mustertext) – Inhaltsänderungen verschieben kein Layout."""
    lab = QLabel("")
    lab.setFont(font)
    lab.setFixedWidth(QFontMetrics(font).horizontalAdvance(sample) + 8)
    lab.setAlignment(align | Qt.AlignVCenter)
    return lab


def _fmt(x: float, unit: str = "", digits: int = 4) -> str:
    if not np.isfinite(x):
        return "∞"
    return num(f"{x:.{digits}g}") + ((" " + unit) if unit else "")


class MainWindow(QMainWindow):
    def __init__(self, scenario: Scenario, controller: SimulationController | None = None,
                 path: str | Path | None = None, attach: bool = False):
        """``attach``: an einen schon laufenden Controller anhängen (Neuaufbau beim Sprachwechsel)."""
        super().__init__()
        self._path: Path | None = None                 # Datei des Szenarios (None: neu oder Beispiel)
        self._example = False
        self._dirty = False
        self.setWindowTitle(tr("Sonnensystem – N-Körper-Simulator"))
        self.resize(1400, 860)
        self.controller = controller or SimulationController()
        self.scenario = scenario
        self.selected: str | None = None
        self._names: list[str] = []
        self._custom_names: dict[str, str] = {}
        self._parents: dict[str, str] = {}             # Mond -> Planet
        self._items: dict = {}                         # Name -> Eintrag der Körperliste
        if not attach:                                 # eigene Integratoren vor dem ersten Szenario laden
            _keys, self._integrator_errors = user_integrators.reload()
            scenario = self._known_integrator(scenario)
            self.scenario = scenario
        else:
            self._integrator_errors = []

        self.scene = SceneView(self)
        self.setCentralWidget(self.scene)
        self.scene.bodyClicked.connect(self._select_body)
        self.scene.bodyDoubleClicked.connect(lambda n: (self._select_body(n), self._set_focus(n)))
        self.scene.exitClicked.connect(lambda: self._set_fullscreen(False))
        self._beginner = beginner_preference()
        self._build_time_dock()
        self._build_body_dock()
        self._build_inspector_dock()
        self._build_maneuver_dock()
        self._build_comparison_dock()
        self._build_menu()
        avail = self.screen().availableGeometry()      # nie größer als der Bildschirm (Windows: Taskleiste)
        self.resize(min(1400, int(avail.width() * 0.95)), min(860, int(avail.height() * 0.92)))

        if not attach:
            self.controller.start(scenario)
        self._apply_scenario(scenario)
        self.set_beginner(self._beginner, save=False)
        if self._integrator_errors:
            QTimer.singleShot(800, lambda: self._report_integrators([], self._integrator_errors))
        snap = self.controller.latest() if attach else None
        if snap is not None:                           # Zustand des laufenden Controllers übernehmen
            self._running, self._direction = snap.running, snap.direction
            self._update_run_buttons()
        if path is not None:
            p = Path(path).resolve()
            self._example = p.parent == SCENARIO_DIR.resolve()
            self._path = None if self._example else p
        if not attach:
            self._apply_view(scenario.view)
        self._update_title()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(FRAME_MS)

    # ======================================================= Einsteigeransicht
    def set_beginner(self, on: bool, save: bool = True) -> None:
        """Einsteigeransicht: Manöver, Integratorvergleich, Bahndaten, Integratoren, eigene Körper und der
        Startassistent verschwinden; 3D-Ansicht, Zeit, Körperliste, Darstellung und Steckbrief bleiben.
        Die Wahl wird gespeichert (``save``) und gilt beim nächsten Start."""
        on = bool(on)
        self._beginner = on
        if self.beginner_action.isChecked() != on:
            self.beginner_action.blockSignals(True)
            self.beginner_action.setChecked(on)
            self.beginner_action.blockSignals(False)
        if not getattr(self, "_fullscreen", False):
            for dock in (self.maneuver_dock, self.compare_dock, self.inspector_dock):
                dock.setVisible(not on)
            if not on:
                self.maneuver_dock.raise_()
                self.factsheet_dock.raise_()
        for w in (self.integrator_combo, self.step_combo, self._physics_box):
            self._body_form.setRowVisible(w, not on)
        for w in (self.btn_add, self.btn_edit, self.btn_remove, self.btn_launch, self.energy_label):
            w.setVisible(not on)
        self.btn_expert.setVisible(on)
        self.integrator_menu.menuAction().setVisible(not on)
        if save:
            save_beginner_preference(on)

    # ================================================================ Docks
    def _dock(self, title: str, widget: QWidget, area, scroll: bool = True) -> QDockWidget:
        """Dock mit ``widget``. ``scroll``: in einen Scrollbereich gesetzt, damit das Fenster auch auf
        niedrigen Bildschirmen passt (Windows mit 150 % Skalierung: rund 1000 Punkte Höhe) – sonst
        quetschte Qt die Docks beim Maximieren unter ihre Mindesthöhe und Bedienelemente überlappten."""
        dock = QDockWidget(title, self)
        dock.setObjectName(f"dock{len(self.findChildren(QDockWidget))}")   # sprachunabhängig (saveState)
        if scroll:
            area_widget = QScrollArea()
            area_widget.setWidgetResizable(True)
            area_widget.setFrameShape(QFrame.NoFrame)
            area_widget.setWidget(widget)
            # Breite wie bisher (keine waagrechte Leiste), nur die Höhe darf schrumpfen
            bar = area_widget.verticalScrollBar().sizeHint().width()
            area_widget.setMinimumWidth(widget.minimumSizeHint().width() + bar)
            area_widget.setMinimumHeight(min(widget.minimumSizeHint().height(), DOCK_MIN_HEIGHT))
            widget = area_widget
        dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable
                         | QDockWidget.DockWidgetClosable)
        self.addDockWidget(area, dock)
        return dock

    def _build_time_dock(self) -> None:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(8, 4, 8, 4)
        self.btn_back = QPushButton("◀◀")
        self.btn_back.setToolTip(tr("Rückwärts laufen lassen"))
        self.btn_play = QPushButton("▶")
        self.btn_play.setToolTip(tr("Start/Pause (Leertaste)"))      # Taste: Fensteraktion (auch im Vollbild)
        for b in (self.btn_back, self.btn_play):
            b.setFixedWidth(48)
        self.rate_combo = QComboBox()
        for label, _ in RATE_PRESETS:
            self.rate_combo.addItem(tr(label))
        self.rate_combo.setCurrentIndex(DEFAULT_RATE_INDEX)
        self.rate_combo.setToolTip(tr("Zeitraffer: wie viel Simulationszeit je Sekunde vergeht (Tasten + und −).\n"
                                      "Bei hohem Zeitraffer werden Spuren zu Bahnellipsen."))
        self.date_label = _fixed_label(tr("2028-12-12  19:13:27 TDB"), _mono_font(15, bold=True), Qt.AlignCenter)
        self.jump_edit = QDateTimeEdit()
        self.jump_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.jump_edit.setTimeZone(QTimeZone.utc())
        self.jump_edit.setCalendarPopup(True)
        self.jump_edit.setToolTip(tr("Zieldatum (Weltzeit) für „Springen“"))
        self.btn_jump = QPushButton(tr("Springen"))
        self.btn_jump.setToolTip(
            tr("Rechnet vom aktuellen Zustand mit dem eingestellten Integrator bis zu diesem Datum –\n"
            "auch rückwärts. Das ist KEIN Zurücksetzen: Fehler eines ungenauen Verfahrens\n"
            "bleiben erhalten (Euler ist nicht zeitumkehrbar). Zurücksetzen: „⟲ Neustart“.\n"
            "Liegt das Ziel vor einem ausgeführten Manöver, wird ab Startdatum neu gerechnet."))
        self.btn_reset = QPushButton(tr("⟲ Neustart"))
        self.btn_reset.setToolTip(tr("Simulation am Startdatum neu aus den JPL-Daten aufbauen (⌘R).\n"
                                  "Der gewählte Integrator bleibt eingestellt."))
        self.btn_reset.clicked.connect(self._restart)
        self.rate_label = _fixed_label(tr("erreicht: 365,25 Tage/s"), _mono_font(12), Qt.AlignRight)
        self.rate_label.setStyleSheet("color: #8a8f98;")
        self.energy_label = _fixed_label("ΔE/E = 1.0e-15", _mono_font(12), Qt.AlignRight)
        self.energy_label.setToolTip(tr("Relativer Fehler der Gesamtenergie seit Start (Integratorgüte)"))

        lay.addWidget(self.btn_back)
        lay.addWidget(self.btn_play)
        lay.addWidget(self.btn_reset)
        lay.addWidget(QLabel(tr("Zeitraffer:")))
        lay.addWidget(self.rate_combo)
        lay.addSpacing(16)
        lay.addWidget(self.date_label)
        lay.addSpacing(16)
        lay.addWidget(self.jump_edit)
        lay.addWidget(self.btn_jump)
        lay.addStretch(1)
        lay.addWidget(self.rate_label)
        lay.addSpacing(12)
        lay.addWidget(self.energy_label)
        self.time_dock = self._dock(tr("Zeitsteuerung"), w, Qt.TopDockWidgetArea, scroll=False)

        self._running = False
        self._direction = 1
        self.btn_play.clicked.connect(self._toggle_run)
        self.btn_back.clicked.connect(self._toggle_direction)
        self.rate_combo.currentIndexChanged.connect(
            lambda i: self.controller.set_rate(RATE_PRESETS[i][1]))
        self.btn_jump.clicked.connect(self._jump)

    def _build_body_dock(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.body_tree = QTreeWidget()
        self.body_tree.setHeaderLabels([tr("Körper"), tr("Art")])
        self.body_tree.setToolTip(tr("Klick: auswählen (Steckbrief) · Doppelklick: hinfliegen\n"
                                     "Häkchen: ein-/ausblenden · Rechtsklick: weitere Befehle"))
        self.body_tree.setRootIsDecorated(True)          # Monde als Unterpunkte ihres Planeten
        self.body_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.body_tree.itemChanged.connect(self._visibility_changed)
        self.body_tree.currentItemChanged.connect(self._selection_changed)
        self.body_tree.itemDoubleClicked.connect(lambda item, _c: self._set_focus(item.data(0, Qt.UserRole)))
        self.body_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.body_tree.customContextMenuRequested.connect(self._body_menu)
        lay.addWidget(self.body_tree, 1)
        brow = QHBoxLayout()
        self.btn_add = QPushButton(tr("+ Körper …"))
        self.btn_add.setToolTip(tr('Eigenen Körper hinzufügen (höchstens {0}): Asteroid, Komet, Planet, Stern oder Raumschiff').format(cb.MAX_CUSTOM_BODIES))
        self.btn_add.clicked.connect(self._add_body)
        self.btn_edit = QPushButton(tr("Bearbeiten …"))
        self.btn_edit.clicked.connect(self._edit_body)
        self.btn_remove = QPushButton(tr("Entfernen"))
        self.btn_remove.clicked.connect(self._remove_body)
        for b in (self.btn_add, self.btn_edit, self.btn_remove):
            brow.addWidget(b)
        lay.addLayout(brow)
        self.btn_launch = QPushButton(tr("Raumschiff starten …"))
        self.btn_launch.setToolTip(tr("Startassistent: Parkbahn um die Erde, Abflugmanöver, Hohmann-Hilfe für\n"
                                   "einen Planeten mit Startfenster und Feinabstimmung, Vorhersage"))
        self.btn_launch.clicked.connect(self._launch_wizard)
        lay.addWidget(self.btn_launch)

        form = self._body_form = QFormLayout()
        self.focus_combo = QComboBox()
        self.focus_combo.currentIndexChanged.connect(
            lambda i: self._set_focus(self.focus_combo.itemData(i)) if i >= 0 else None)
        form.addRow(tr("Fokus:"), self.focus_combo)
        self.focus_combo.setToolTip(tr("Körper in der Bildmitte: Die Ansicht folgt ihm (wie Doppelklick)"))
        dform = QFormLayout()                       # → Reiter „Darstellung“
        self._dform = dform
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([tr(label) for label in DISTANCE_LABELS])
        self.mode_combo.currentIndexChanged.connect(self._mode_changed)
        self.mode_combo.setToolTip(tr("Komprimiert: r^0,4 · Logarithmisch: log(1 + r/0,01 AE) · "
                                   "Linear: maßstabsgetreu"))
        dform.addRow(tr("Abstände:"), self.mode_combo)
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(0, 40)            # 10^(v/10): 1 … 10 000
        self.size_slider.setValue(DEFAULT_SIZE)     # ×631
        self.size_label = QLabel()
        self.size_slider.valueChanged.connect(self._size_changed)
        self.size_slider.setToolTip(tr("Körper vergrößert zeichnen: In wahrer Größe wären Planeten und Monde\n"
                                       "neben ihren Bahnen unsichtbar klein. Die Sonne wird höchstens 20-fach vergrößert."))
        size_row = QHBoxLayout()
        size_row.addWidget(self.size_slider, 1)
        size_row.addWidget(self.size_label)
        dform.addRow(tr("Größe:"), size_row)
        self.chk_trails = QCheckBox(tr("Spuren"))
        self.chk_trails.setChecked(True)
        self.chk_trails.setToolTip(tr("Zurückgelegten Weg als Linie zeigen (etwa ein Umlauf)"))
        self.chk_trails.toggled.connect(lambda v: setattr(self.scene, "show_trails", v))
        self.chk_labels = QCheckBox(tr("Namen"))
        self.chk_labels.setChecked(True)
        self.chk_labels.setToolTip(tr("Namen neben den Körpern; bei Überlappung bleibt der wichtigere stehen"))
        self.chk_labels.toggled.connect(lambda v: setattr(self.scene, "show_labels", v))
        chk_row = QHBoxLayout()
        chk_row.addWidget(self.chk_trails)
        chk_row.addWidget(self.chk_labels)
        dform.addRow(chk_row)
        self.integrator_combo = QComboBox()
        self._fill_integrator_combo()
        self.step_combo = QComboBox()
        for label, dt in STEP_CHOICES:
            self.step_combo.addItem(tr(label), dt)
        self.step_combo.setCurrentIndex(2)
        self.step_combo.setToolTip(tr("Schrittweite (nur bei Verfahren mit fester Schrittweite)"))
        self.integrator_combo.currentIndexChanged.connect(self._integrator_changed)
        self.step_combo.currentIndexChanged.connect(self._integrator_changed)
        form.addRow(tr("Integrator:"), self.integrator_combo)
        form.addRow(tr("Schritt:"), self.step_combo)
        self.physics_checks: dict[str, QCheckBox] = {}
        phys_col = QVBoxLayout()
        phys_col.setSpacing(2)
        phys_col.setContentsMargins(0, 0, 0, 0)
        for key, label, tip in PHYSICS_CHOICES:
            chk = QCheckBox(tr(label))
            chk.setToolTip(tr(tip))
            chk.toggled.connect(self._physics_changed)
            self.physics_checks[key] = chk
            phys_col.addWidget(chk)
        self._physics_box = QWidget()
        self._physics_box.setLayout(phys_col)
        form.addRow(tr("Physik:"), self._physics_box)
        self.btn_top = QPushButton(tr("Draufsicht"))
        self.btn_top.setToolTip(tr("Blick senkrecht auf die Ekliptik (T)"))
        self.btn_top.clicked.connect(self.scene.view_top)
        self.btn_side = QPushButton(tr("Seitenansicht"))
        self.btn_side.setToolTip(tr("Blick in der Ekliptikebene – Bahnneigungen werden sichtbar (S)"))
        self.btn_side.clicked.connect(self.scene.view_side)
        self.btn_oblique = QPushButton(tr("Schräg"))
        self.btn_oblique.setToolTip(tr("Blick schräg von oben (30° über der Ekliptik) – zeigt die räumliche Lage am besten (O)"))
        self.btn_oblique.clicked.connect(self.scene.view_oblique)
        view_row = QHBoxLayout()
        view_row.addWidget(self.btn_top)
        view_row.addWidget(self.btn_oblique)
        view_row.addWidget(self.btn_side)
        form.addRow(view_row)
        hint = QLabel(tr("Klick: auswählen · Doppelklick: Fokus\nZiehen: drehen · Scrollen: zoomen\nRechtsklick: ganze Bahn ein/aus"))
        hint.setStyleSheet("color: #8a8f98; font-size: 11px;")
        form.addRow(hint)
        self.btn_expert = QPushButton(tr("Alle Werkzeuge zeigen …"))
        self.btn_expert.setToolTip(tr("Einsteigeransicht verlassen: Manöver, Raumschiffe, Integratoren, Integratorvergleich\n"
                                      "und die Bahndaten einblenden (Ansicht → Einsteigeransicht)"))
        self.btn_expert.clicked.connect(lambda: self.set_beginner(False))
        form.addRow(self.btn_expert)
        lay.addLayout(form)
        self._size_changed(self.size_slider.value())
        self.body_dock = self._dock(tr("Körper"), w, Qt.LeftDockWidgetArea)
        self._build_display_dock()

    def _build_display_dock(self) -> None:
        """Reiter „Darstellung“: Abstände, Größen, Texturen, Sternhimmel, Kleinkörper."""
        w = QWidget()
        lay = QVBoxLayout(w)
        form = self._dform
        self.chk_textures = QCheckBox(tr("Oberflächen (Texturen)"))
        self.chk_textures.setChecked(True)
        self.chk_textures.setToolTip(tr("Karten aus Missionsdaten, mit Achsneigung und Eigendrehung nach IAU.\n"
                                     "Ausgeschaltet: einfarbige Kugeln."))
        self.chk_textures.toggled.connect(self.scene.set_textures)
        self.chk_lights = QCheckBox(tr("Stadtlichter auf der Nachtseite der Erde"))
        self.chk_lights.setChecked(True)
        self.chk_lights.setToolTip(tr("NASA Black Marble 2016 (Satellit Suomi NPP): nächtliche Beleuchtung,\n"
                                   "nur auf der Nachtseite eingeblendet, mit weichem Übergang in der Dämmerung."))
        self.chk_lights.toggled.connect(lambda v: setattr(self.scene, "show_city_lights", v))
        form.addRow(self.chk_textures)
        form.addRow(self.chk_lights)
        # optionales HD-Paket (hd_textures.py): schärfere Karten, wenn ein Körper groß im Bild ist
        self.chk_hd = QCheckBox(tr("HD-Oberflächen beim Heranzoomen"))
        self.chk_hd.setToolTip(tr("Sonne, Erde, Mond, Merkur, Mars, Saturn, Io, Europa, Ganymed, Kallisto und Titan in\n"
                                  "bis zu 8192 Bildpunkten Breite, geladen erst, wenn der Körper groß im Bild\n"
                                  "ist, und wieder freigegeben, wenn er klein wird.\n"
                                  "Bedeckt Erde, Mond oder Mars etwa ein Fünftel des Fensters, kommt ein\n"
                                  "Höhenrelief dazu: Krater und Gebirge werfen Licht und Schatten (überhöht).\n"
                                  "Die Sonne (SDO-Aufnahmen mit Sonnenflecken) zeigt dann Protuberanzen am\n"
                                  "Rand und ganz nah eine Granulation (Modell).\n"
                                  "Braucht das HD-Paket (einmal herunterladen, etwa 85 MB)."))
        self.chk_hd.toggled.connect(self._hd_toggled)
        self.btn_hd = QPushButton()
        self.btn_hd.clicked.connect(self._hd_button)
        self.btn_hd.setToolTip(tr("HD-Paket herunterladen oder entfernen"))
        hd_row = QHBoxLayout()
        hd_row.addWidget(self.chk_hd, 1)
        hd_row.addWidget(self.btn_hd)
        form.addRow(hd_row)
        self._update_hd_widgets()
        self.chk_sky = QCheckBox(tr("Sternhimmel"))
        self.chk_sky.setToolTip(tr("NASA Deep Star Maps 2020 (Hipparcos, Tycho, Gaia), richtig orientiert:\n"
                                "Planeten stehen vor den Sternbildern, in denen man sie am Himmel sieht."))
        self.sky_slider = QSlider(Qt.Horizontal)
        self.sky_slider.setRange(10, 100)
        self.sky_slider.setValue(int(self.scene.sky_brightness * 100))
        self.sky_slider.setToolTip(tr("Helligkeit des Sternhimmels"))
        self.sky_slider.setEnabled(False)
        self.chk_sky.toggled.connect(self._sky_toggled)
        self.sky_slider.sliderReleased.connect(lambda: self._sky_toggled(self.chk_sky.isChecked()))
        sky_row = QHBoxLayout()
        sky_row.addWidget(self.chk_sky)
        sky_row.addWidget(self.sky_slider, 1)
        form.addRow(sky_row)
        self.chk_near = QCheckBox(tr("Nahe Sterne räumlich (Parallaxe)"))
        self.chk_near.setToolTip(
            tr("Die Sterne bis 20 Lichtjahre und die mit bloßem Auge sichtbaren bis 100 Lichtjahre stehen an\n"
               "ihrem wahren Ort im Raum statt auf der unendlich fernen Sternkarte (HYG-Datenbank).\n"
               "Zwischen den Planeten ändert das nichts Sichtbares: selbst Proxima Centauri verschiebt sich\n"
               "von der Sonne bis Neptun nur um ⅓ Bildpunkt. Zoomt man aber hinaus, bis die Oortsche Wolke\n"
               "im Bild ist, wandern die nahen Sterne beim Drehen deutlich vor dem Hintergrund.\n"
               "Blickpunkt: die Kamera (im komprimierten Maßstab mit ihrem wahren, zurückgerechneten Abstand),\n"
               "im logarithmischen Maßstab der Körper im Fokus."))
        self.chk_near.setEnabled(False)
        self.chk_near.toggled.connect(self._near_toggled)
        self.chk_near_names = QCheckBox(tr("Namen"))
        self.chk_near_names.setToolTip(tr("Namen der nächsten Sterne und der hellsten Sterne bis 100 Lichtjahre"))
        self.chk_near_names.setEnabled(False)
        self.chk_near_names.toggled.connect(self._near_toggled)
        near_row = QHBoxLayout()
        near_row.addWidget(self.chk_near)
        near_row.addWidget(self.chk_near_names)
        near_row.addStretch(1)
        form.addRow(near_row)
        self.chk_moons = QCheckBox(tr("Große Monde der Planeten"))
        self.chk_moons.setChecked(True)
        self.chk_moons.setToolTip(
            tr("22 Monde von Mars bis Pluto auf präzedierenden Keplerbahnen (JPL-Bahnelemente,\n"
            "an die JPL-Ephemeriden angepasst). Sie sind nicht Teil der N-Körper-Rechnung:\n"
            "Ihre Masse steckt im Schwerpunkt des Planetensystems, ein Raumschiff spürt sie\n"
            "nicht einzeln. Mit „Physik → Große Monde als eigene Körper“ werden die 13 größten\n"
            "echte Körper. Einzelne Monde lassen sich in der Körperliste ausblenden."))
        self.chk_moons.toggled.connect(self._moons_toggled)
        form.addRow(self.chk_moons)
        lay.addLayout(form)

        title = QLabel(tr("Kleinkörper (Keplerbahnen, JPL-Daten)"))
        title.setStyleSheet("font-weight: 600; margin-top: 8px;")
        lay.addWidget(title)
        self.chk_small: dict[str, QCheckBox] = {}
        tips = {"belt": tr("≈ 20 000 Asteroiden mit H < 14 – Kirkwood-Lücken (Resonanzen mit Jupiter)"),
                "trojans": tr("≈ 4 500 Trojaner in Jupiters Lagrange-Punkten L4 (60° voraus) und L5 (60° hinterher)"),
                "centaurs": tr("Zentauren: instabile Bahnen zwischen Jupiter und Neptun"),
                "kuiper": tr("≈ 8 400 transneptunische Objekte (Kuipergürtel, gestreute Scheibe)")}
        for key, (label, _cls, color) in GROUPS.items():
            row = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {color}; font-size: 14px;")
            dot.setFixedWidth(16)
            chk = QCheckBox(tr(label))
            chk.setToolTip(tips[key])
            chk.toggled.connect(lambda on, k=key: self._small_toggled(k, on))
            row.addWidget(dot)
            row.addWidget(chk, 1)
            lay.addLayout(row)
            self.chk_small[key] = chk
        row = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {COMET_COLOR}; font-size: 14px;")
        dot.setFixedWidth(16)
        self.chk_comets = QCheckBox(tr("Periodische Kometen"))
        self.chk_comets.setToolTip(tr("15 bekannte periodische Kometen (Halley, Encke, Tschurjumow-Gerassimenko, "
                                      "Swift-Tuttle …) auf Bahnen von JPL Horizons, mit Planetenstörungen gerechnet.\n"
                                      "Sie sind nicht Teil der N-Körper-Rechnung. Einzelne Kometen lassen sich in der "
                                      "Körperliste (Gruppe „Periodische Kometen“) ein- und ausblenden. Ein Rechtsklick auf einen Kometen\n"
                                      "zeigt seine ganze Bahn, ein zweiter blendet sie wieder aus."))
        self.chk_comets.toggled.connect(self._comets_toggled)
        row.addWidget(dot)
        row.addWidget(self.chk_comets, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addSpacing(16)
        self.chk_tails = QCheckBox(tr("Schweife in Sonnennähe"))
        self.chk_tails.setChecked(True)
        self.chk_tails.setToolTip(tr("Innerhalb von etwa 3 AE wachsen Koma und Schweife (schematisch, Länge ∝ 1/r²):\n"
                                     "blau der Ionenschweif – vom Sonnenwind gerade von der Sonne weggeblasen,\n"
                                     "gelblich der breitere Staubschweif – gekrümmt, bleibt hinter dem Kometen zurück."))
        self.chk_tails.toggled.connect(self.scene.set_comet_tails)
        self.chk_comets.toggled.connect(self.chk_tails.setEnabled)
        self.chk_tails.setEnabled(False)
        row.addWidget(self.chk_tails, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet("color: #8cb8ff; font-size: 14px;")
        dot.setFixedWidth(16)
        self.chk_helio = QCheckBox(tr("Heliosphäre (schematisch)"))
        self.chk_helio.setToolTip(tr("Die Blase, die der Sonnenwind ins interstellare Gas bläst – zur Herkunft des "
                                     "interstellaren Winds hin gestaucht, nach hinten ein langer Schweif.\n"
                                     "Orange die Termination Shock (≈ 90 AE), blau die Heliopause (≈ 120 AE; "
                                     "Voyager 1 und 2 haben sie 2012 und 2018 durchquert).\n"
                                     "Am besten herausgezoomt im komprimierten oder logarithmischen Abstandsmodus."))
        self.chk_helio.toggled.connect(self._heliosphere_toggled)
        row.addWidget(dot)
        row.addWidget(self.chk_helio, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet("color: #c9cdd3; font-size: 14px;")
        dot.setFixedWidth(16)
        self.chk_oort = QCheckBox(tr("Oortsche Wolke (schematisch)"))
        self.chk_oort.setToolTip(tr("Nie beobachtet – Modellvorstellung: 2 000–100 000 AE.\n"
                                 "Am besten im logarithmischen Abstandsmodus und herausgezoomt betrachten;\n"
                                 "im linearen Modus liegt sie ≈ 3 000-mal weiter draußen als Neptun."))
        self.chk_oort.toggled.connect(lambda on: self._small_toggled("oort", on))
        row.addWidget(dot)
        row.addWidget(self.chk_oort, 1)
        lay.addLayout(row)
        lay.addStretch(1)
        btn_src = QPushButton(tr("Bildquellen …"))
        btn_src.clicked.connect(self._show_sources)
        lay.addWidget(btn_src)
        self.display_dock = self._dock(tr("Darstellung"), w, Qt.LeftDockWidgetArea)
        self.tabifyDockWidget(self.body_dock, self.display_dock)
        self.body_dock.raise_()

    # ------------------------------------------------------------ HD-Paket
    def _update_hd_widgets(self) -> None:
        from . import hd_textures as hd
        installed, downloaded = hd.installed(), hd.user_dir().is_dir()
        self.chk_hd.blockSignals(True)
        self.chk_hd.setEnabled(installed)
        self.chk_hd.setChecked(installed and self.scene.hd_enabled)
        self.chk_hd.blockSignals(False)
        old = downloaded and hd.outdated()
        self.btn_hd.setText(tr("Aktualisieren …") if old else tr("Entfernen") if downloaded else tr("Herunterladen …"))
        self.btn_hd.setToolTip(tr("Das installierte HD-Paket stammt aus einer älteren Version; die neue Fassung "
                                  "enthält weitere Karten") if old else "")
        self.btn_hd.setVisible(downloaded or not installed)       # Entwicklungsstand: data/textures/hd

    def _hd_toggled(self, on: bool) -> None:
        self.scene.hd_enabled = on
        if not on:
            self.scene.reset_hd()

    def _hd_button(self) -> None:
        from . import hd_textures as hd
        if hd.outdated():
            if QMessageBox.question(self, tr("HD-Paket"), tr(
                    "Das installierte HD-Paket stammt aus einer älteren Version. Die neue Fassung (etwa 85 MB)\n"
                    "enthält weitere Karten, etwa Saturn mit dem Sechseck am Nordpol. Jetzt von GitHub laden?")
                    ) != QMessageBox.Yes:
                return
            self.scene.reset_hd()
            self._download_hd()
            return
        if hd.user_dir().is_dir():
            if QMessageBox.question(self, tr("HD-Paket"), tr("Das HD-Paket entfernen?")) != QMessageBox.Yes:
                return
            self.scene.reset_hd()
            hd.remove()
            self._update_hd_widgets()
            return
        if QMessageBox.question(self, tr("HD-Paket"), tr(
                "Das HD-Paket (etwa 85 MB) von GitHub herunterladen?\n\n"
                "Es enthält die Sonne (mit Protuberanzen), Erde mit Stadtlichtern, Mond,\n"
                "Merkur, Mars, Saturn, Io, Europa, Ganymed, Kallisto und Titan in bis zu 8192\n"
                "Bildpunkten Breite sowie Höhenreliefs von Erde, Mond und Mars und wird im\n"
                "Benutzerverzeichnis gespeichert:\n{0}").format(hd.user_dir()) + "\n\n" + self._hd_gpu_note()
                ) != QMessageBox.Yes:
            return
        self._download_hd()

    def _hd_gpu_note(self) -> str:
        """Hinweis zur Grafik: HD-Karten und Relief sind bis 8192 px breit; schafft die Grafik weniger
        (``scene._max_texture``, z. B. Raspberry Pi: 4096), lädt die Szene sie verkleinert
        (``scene._read_limited``), unter ``scene.RELIEF_MIN_TEXTURE`` gar nicht."""
        from .scene import RELIEF_MIN_TEXTURE
        limit = self.scene._max_texture
        if limit is not None and limit < RELIEF_MIN_TEXTURE:
            return tr("Achtung: Diese Grafik verarbeitet Texturen nur bis {0} Bildpunkte Breite –\n"
                      "zu wenig für die HD-Karten und das Höhenrelief; es bleibt bei den\n"
                      "normalen Karten.").format(limit)
        if limit is not None and limit < 8192:
            return tr("Hinweis: Diese Grafik verarbeitet Texturen nur bis {0} Bildpunkte Breite.\n"
                      "Die HD-Karten und das Höhenrelief werden deshalb auf {0} verkleinert –\n"
                      "schärfer als die normalen Karten, aber nicht ganz so scharf wie auf\n"
                      "stärkerer Grafik.").format(limit)
        return tr("Hinweis: Auf schwächerer Grafik (z. B. Raspberry Pi) werden die HD-Karten\n"
                  "verkleinert geladen, auf sehr schwacher gar nicht.")

    def _download_hd(self) -> None:
        """Herunterladen in einem Hintergrund-Thread; der Fortschrittsdialog fragt den Stand ab."""
        import threading

        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QProgressDialog

        from . import hd_textures as hd
        state = {"done": 0, "total": 0, "cancel": False, "error": None, "finished": False}

        def progress(done, total):
            state["done"], state["total"] = done, total
            return not state["cancel"]

        def work():
            try:
                hd.download(progress)
            except Exception as e:                       # Netzwerk, Prüfsumme, Abbruch
                state["error"] = e
            state["finished"] = True

        dlg = QProgressDialog(tr("HD-Paket wird heruntergeladen …"), tr("Abbrechen"), 0, 100, self)
        dlg.setWindowTitle(tr("HD-Paket"))
        dlg.setMinimumDuration(0)
        dlg.canceled.connect(lambda: state.update(cancel=True))
        threading.Thread(target=work, daemon=True).start()
        timer = QTimer(self)

        def poll():
            if state["total"]:
                dlg.setValue(int(100 * state["done"] / state["total"]))
            if not state["finished"]:
                return
            timer.stop()
            dlg.reset()
            self.scene.reset_hd()
            self._update_hd_widgets()
            err = state["error"]
            if isinstance(err, InterruptedError):
                return
            if err is not None:
                QMessageBox.warning(self, tr("HD-Paket"), tr("Herunterladen fehlgeschlagen:\n{0}").format(err))
            else:
                QMessageBox.information(self, tr("HD-Paket"), tr("Das HD-Paket ist installiert. Sonne, Erde, Mond, Merkur,\n"
                                                                 "Mars, Saturn, die vier großen Jupitermonde und Titan werden\n"
                                                                 "beim Heranzoomen jetzt schärfer dargestellt, Erde,\n"
                                                                 "Mond und Mars mit Höhenrelief, die Sonne mit\n"
                                                                 "Protuberanzen.")
                                        + ("\n\n" + self._hd_gpu_note()
                                           if (self.scene._max_texture or 8192) < 8192 else ""))
        timer.timeout.connect(poll)
        timer.start(100)

    def _sky_toggled(self, on: bool) -> None:
        self.sky_slider.setEnabled(on)
        self.chk_near.setEnabled(on)
        self.chk_near_names.setEnabled(on and self.chk_near.isChecked())
        if not self.scene.set_sky(on, self.sky_slider.value() / 100):
            self.chk_sky.setChecked(False)
            QMessageBox.information(self, tr("Sternhimmel"), tr("Die Sternkarte fehlt. Bitte einmal\n"
                                    "  .venv/bin/python tools/fetch_assets.py --only stars\nausführen."))
        self.scene.render()

    def _near_toggled(self, *_args) -> None:
        on = self.chk_near.isChecked()
        self.chk_near_names.setEnabled(on and self.chk_sky.isChecked())
        if not self.scene.set_near_stars(on, self.chk_near_names.isChecked()):
            self.chk_near.setChecked(False)
            QMessageBox.information(self, tr("Nahe Sterne"), tr("Der Katalog der nahen Sterne fehlt. Bitte einmal\n"
                                    "  .venv/bin/python tools/fetch_assets.py --only nearstars\nausführen."))
            return
        self.scene.render()

    def _heliosphere_toggled(self, on: bool) -> None:
        self.scene.set_heliosphere(on)
        self.scene.render()
        if on:                                           # Steckbrief zeigen, bis wieder ein Körper gewählt wird
            self.factsheet.setHtml(factsheets.to_html("group:heliosphere", None, tr("Heliosphäre (schematisch)"),
                                                      tr("Grenze des Sonnenwinds")))

    def _small_toggled(self, key: str, on: bool) -> None:
        if not self.scene.set_small_bodies(key, on):
            self.chk_small[key].setChecked(False)
            QMessageBox.information(self, tr("Kleinkörper"), tr("Die Bahndaten fehlen. Bitte einmal\n"
                                    "  .venv/bin/python tools/fetch_assets.py --only smallbodies\nausführen."))
            return
        if on:                                           # Steckbrief der Gruppe zeigen, bis wieder ein Körper gewählt wird
            title = tr(GROUPS[key][0]) if key in GROUPS else tr("Oortsche Wolke (schematisch)")
            self.factsheet.setHtml(factsheets.to_html(f"group:{key}", None, title, tr("Kleinkörper")))

    def _show_sources(self) -> None:
        import json
        from .scene import TEXTURE_DIR
        path = TEXTURE_DIR / "SOURCES.json"
        if not path.exists():
            QMessageBox.information(self, tr("Bildquellen"), tr("Keine Quellenangaben gefunden."))
            return
        src = json.loads(path.read_text(encoding="utf-8"))
        names = {"sun.jpg": tr("Sonne"), "mercury.jpg": tr("Merkur"), "venus.jpg": tr("Venus (Wolkendecke)"),
                 "earth.jpg": tr("Erde"), "earth_night.png": tr("Erde (Stadtlichter)"), "moon.jpg": tr("Mond"), "mars.jpg": "Mars", "jupiter.jpg": "Jupiter",
                 "saturn.jpg": "Saturn", "saturn_ring_alpha.png": tr("Saturnringe"), "uranus.jpg": "Uranus",
                 "neptune.jpg": tr("Neptun"), "pluto.jpg": "Pluto", "stars_8k.jpg": tr("Sternhimmel"), "stars_16k.jpg": tr("Sternhimmel"),
                 "small_bodies.npz": tr("Kleinkörper (Bahnelemente)"), "satellites.json": tr("Große Monde (Bahnen)"),
                 "comets.npz": tr("Periodische Kometen (Bahnen)"), "nearby_stars.json": tr("Nahe Sterne (Parallaxe)"),
                 "galaxy_m31": tr("Andromedagalaxie (im Sternhimmel)"), "galaxy_m33": tr("Dreiecksgalaxie (im Sternhimmel)")}
        from .scene import display_name as _dn
        names.update({k: _dn(k[6:-4].capitalize()) for k in src if k.startswith(("moons/", "minor/"))})
        from . import hd_textures as hd
        for k, v in hd.sources().items():                  # optionales HD-Paket
            src["hd/" + k] = v
            names["hd/" + k] = names.get(k, names.get("moons/" + k, k)) + " (HD)"
        names.update({"hd/earth_relief.jpg": tr("Erde (Relief)"), "hd/moon_relief.jpg": tr("Mond (Relief)"),
                      "hd/mars_relief.jpg": tr("Mars (Relief)"), "hd/sun_granulation.png": tr("Sonne (Granulation)"),
                      "hd/sun_prominences.png": tr("Sonne (Protuberanzen)")})
        rows = "".join(
            "<tr><td style='padding:4px 14px 4px 0; vertical-align:top'><b>{0}</b></td><td style='padding:4px 14px 4px 0; vertical-align:top'>{1}</td><td style='padding:4px 0; vertical-align:top'>{2}<br><a href='{3}'>{4}</a></td></tr>".format(names.get(k, k), v['credit'] + (f"<br><i>{v['note']}</i>" if v.get('note') else ""), v['license'], v['info'], v['info']) for k, v in src.items())
        text = (tr('<p>Die Oberflächen, der Sternhimmel und die Kleinkörperdaten stammen aus diesen Quellen. Für Inhalte unter CC BY ist bei Weitergabe die Quelle zu nennen.</p><table>{0}</table><p>Oortsche Wolke: schematisches Modell (nicht beobachtet).<br>Rotationsmodelle: IAU WGCCRE 2015 (Archinal et al. 2018); große Monde rotieren gebunden (Nullmeridian zum Planeten). Graue Flächen auf Uranus- und Neptunmonden: nie fotografiert.</p>').format(rows))
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Bildquellen"))
        dlg.resize(940, 640)
        view = QTextBrowser(dlg)
        view.setOpenExternalLinks(True)
        view.setHtml("<div style='font-size:13px'>{0}</div>".format(text))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok, parent=dlg)
        buttons.accepted.connect(dlg.accept)
        v = QVBoxLayout(dlg)
        v.addWidget(view)
        v.addWidget(buttons)
        dlg.exec()

    def _build_inspector_dock(self) -> None:
        w = QWidget()
        self.insp_form = QFormLayout(w)
        self.insp_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.insp_labels: dict[str, QLabel] = {}
        rows = [("name", tr("Körper")), ("kind", tr("Art")), ("center", tr("Zentralkörper")),
                ("dist", tr("Abstand")), ("speed", tr("Geschwindigkeit")), ("a", tr("Große Halbachse a")),
                ("e", tr("Exzentrizität e")), ("inc", tr("Inklination i")), ("period", tr("Umlaufzeit")),
                ("peri", tr("Periapsis")), ("apo", tr("Apoapsis")), ("energy", tr("Bahnenergie")),
                ("dv", tr("Verbrauchtes Δv")), ("fuel", tr("Treibstoff"))]
        for key, title in rows:
            lab = QLabel("–")
            lab.setFont(_mono_font(12))
            # Breite nicht vom Inhalt abhängig machen (sonst wackelt die 3D-Ansicht)
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.insp_labels[key] = lab
            self.insp_form.addRow(title + ":", lab)
        w.setMinimumWidth(400)
        w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        data = QWidget()
        dv = QVBoxLayout(data)
        dv.setContentsMargins(0, 0, 0, 0)
        dv.addWidget(w)
        dv.addStretch(1)
        # Reiter „Steckbrief“: Beschreibung des ausgewählten Körpers und der Lehrtext des Szenarios
        outer = QWidget()
        v = QVBoxLayout(outer)
        v.setContentsMargins(0, 0, 0, 0)
        self.factsheet = QTextBrowser()
        self.factsheet.setOpenLinks(False)
        self.factsheet.setFrameShape(QFrame.NoFrame)
        self.factsheet.setMinimumHeight(80)          # niedrige Bildschirme: Fenster muss in ≈ 600 Punkte passen
        self._factsheet_key = None
        split = QSplitter(Qt.Vertical)              # Steckbrief oben, Szenario-Text unten; Teiler verschiebbar
        split.setChildrenCollapsible(False)
        split.addWidget(self.factsheet)
        v.addWidget(split, 1)
        box = QGroupBox(tr("Szenario"))
        bl = QVBoxLayout(box)
        self.info_name = QLabel()
        self.info_name.setWordWrap(True)
        f = self.info_name.font()
        f.setBold(True)
        self.info_name.setFont(f)
        self.info_text = QLabel()
        self.info_text.setWordWrap(True)
        self.info_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.info_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for lab in (self.info_name, self.info_text):
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bl.addWidget(self.info_name)
        scroll = QScrollArea()                     # lange Lehrtexte scrollen, statt das Formular zu quetschen
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.info_text)
        bl.addWidget(scroll, 1)
        split.addWidget(box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        self.factsheet_dock = self._dock(tr("Steckbrief"), outer, Qt.RightDockWidgetArea)
        self.inspector_dock = self._dock(tr("Daten"), data, Qt.RightDockWidgetArea)
        self.tabifyDockWidget(self.factsheet_dock, self.inspector_dock)
        self.factsheet_dock.raise_()

    def _build_maneuver_dock(self) -> None:
        w = QWidget()
        vbox = QVBoxLayout(w)
        vbox.setContentsMargins(6, 4, 6, 4)
        self.timeline = ManeuverTimeline()
        self.timeline.selected.connect(lambda row: self.man_table.selectRow(row))
        self.timeline.activated.connect(lambda row: (self.man_table.selectRow(row), self._edit_maneuver()))
        self.timeline.dragging.connect(self._timeline_dragging)
        self.timeline.moved.connect(self._timeline_moved)
        vbox.addWidget(self.timeline)
        outer = QHBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        vbox.addLayout(outer, 1)

        left = QVBoxLayout()
        self.man_table = QTableWidget(0, 6)
        self.man_table.setHorizontalHeaderLabels(
            [tr("Zeitpunkt (TDB)"), tr("Körper"), tr("Bezug"), tr("Δv prograd / radial / normal (km/s)"), tr("|Δv| (km/s)"), tr("Status")])
        self.man_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.man_table.horizontalHeader().setStretchLastSection(True)
        self.man_table.verticalHeader().setVisible(False)
        self.man_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.man_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.man_table.setSelectionMode(QTableWidget.SingleSelection)
        self.man_table.itemSelectionChanged.connect(self._update_maneuver_buttons)
        self.man_table.cellDoubleClicked.connect(lambda *_: self._edit_maneuver())
        left.addWidget(self.man_table, 1)
        row = QHBoxLayout()
        self.btn_man_add = QPushButton(tr("+ Manöver …"))
        self.btn_man_edit = QPushButton(tr("Bearbeiten …"))
        self.btn_man_del = QPushButton(tr("Löschen"))
        self.btn_man_add.clicked.connect(self._add_maneuver)
        self.btn_man_edit.clicked.connect(self._edit_maneuver)
        self.btn_man_del.clicked.connect(self._delete_maneuver)
        self.btn_man_add.setToolTip(tr("Ein Triebwerksmanöver planen: Zeitpunkt, Körper und Δv (prograd, radial, normal)"))
        self.btn_man_edit.setToolTip(tr("Ausgewähltes Manöver ändern (auch Doppelklick in der Tabelle)"))
        self.btn_man_del.setToolTip(tr("Ausgewähltes Manöver löschen"))
        for b in (self.btn_man_add, self.btn_man_edit, self.btn_man_del):
            row.addWidget(b)
        row.addStretch(1)
        left.addLayout(row)
        outer.addLayout(left, 3)

        right = QVBoxLayout()
        row = QHBoxLayout()
        self.chk_forecast = QCheckBox(tr("Vorhersage für"))
        self.chk_forecast.setChecked(True)
        self.chk_forecast.setToolTip(tr("Bahn mit allen geplanten Manövern vorausrechnen (IAS15, unabhängig vom\n"
                                     "eingestellten Integrator) und gestrichelt zeigen"))
        self.fc_body = QComboBox()
        self.fc_days = QSpinBox()
        self.fc_days.setRange(10, 20 * 365)
        self.fc_days.setValue(FORECAST_DAYS)
        self.fc_days.setSuffix(tr(" Tage"))
        self.fc_days.setKeyboardTracking(False)
        self.fc_body.setToolTip(tr("Körper, dessen künftige Bahn vorausgerechnet wird"))
        self.fc_days.setToolTip(tr("Wie weit die Vorhersage in die Zukunft reicht"))
        row.addWidget(self.chk_forecast)
        row.addWidget(self.fc_body, 1)
        row.addWidget(QLabel(tr("über")))
        row.addWidget(self.fc_days)
        right.addLayout(row)
        self.fc_table = QTableWidget(0, 3)
        self.fc_table.setHorizontalHeaderLabels([tr("Nächste Annäherung an"), tr("Zeitpunkt (TDB)"), tr("Abstand · Relativgeschw.")])
        self.fc_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.fc_table.horizontalHeader().setStretchLastSection(True)
        self.fc_table.verticalHeader().setVisible(False)
        self.fc_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.fc_table.setSelectionMode(QTableWidget.NoSelection)
        right.addWidget(self.fc_table, 1)
        self.fc_status = QLabel("")
        self.fc_status.setWordWrap(True)
        self.fc_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        right.addWidget(self.fc_status)
        outer.addLayout(right, 2)
        self.chk_forecast.toggled.connect(lambda _on: self._request_forecast())
        self.fc_body.currentIndexChanged.connect(lambda _i: self._request_forecast())
        self.fc_days.valueChanged.connect(lambda _v: self._request_forecast())

        w.setMinimumHeight(210)
        self.maneuver_dock = self._dock(tr("Manöver und Vorhersage"), w, Qt.BottomDockWidgetArea)
        self.resizeDocks([self.maneuver_dock], [270], Qt.Vertical)
        self._man_rows: list = []
        self._fc_shown = 0                 # Kennung der angezeigten Vorhersage
        self._fc_pending = 0               # zuletzt angeforderte Vorhersage
        self._fc_requested_at = 0.0
        self._fc_generation = -1
        self._fc_drafts = None             # Manöverentwurf aus dem Dialog
        self._forecast = None
        self._update_maneuver_buttons()

    def _build_comparison_dock(self) -> None:
        from .comparison_panel import ComparisonPanel

        self.compare_panel = ComparisonPanel()
        self.compare_panel.configChanged.connect(self._comparison_changed)
        self.compare_panel.showInSceneChanged.connect(self.scene.set_show_comparison)
        self.compare_panel.showLinesChanged.connect(self.scene.set_show_comparison_lines)
        self.compare_dock = self._dock(tr("Integratorvergleich"), self.compare_panel, Qt.BottomDockWidgetArea)
        self.tabifyDockWidget(self.maneuver_dock, self.compare_dock)
        self.maneuver_dock.raise_()

    def _comparison_changed(self, configs) -> None:
        self.controller.set_comparison(configs)
        if configs:
            self.compare_dock.raise_()
            self.statusBar().showMessage(
                tr("Integratorvergleich: ") + tr(" gegen ").join(self.compare_panel.run_label(k) for k in range(len(configs)))
                + tr(" – ab dem jetzigen Zustand, Referenz IAS15"), 8000)

    def _build_menu(self) -> None:
        m_file = self.file_menu = self.menuBar().addMenu(tr("Datei"))

        def action(text, slot, key=None, menu=m_file):
            act = QAction(text, self)
            if key is not None:
                act.setShortcut(QKeySequence(key))
            act.triggered.connect(slot)
            menu.addAction(act)
            return act

        action(tr("Neu (Sonnensystem heute)"), self._new_scenario, QKeySequence.New)
        action(tr("Öffnen …"), self._open_scenario, QKeySequence.Open)
        self.examples_menu = m_file.addMenu(tr("Beispiele"))
        self.examples_menu.setToolTipsVisible(True)
        self.examples_menu.aboutToShow.connect(self._fill_examples_menu)
        m_file.addSeparator()
        action(tr("Speichern"), self._save, QKeySequence.Save)
        action(tr("Speichern unter …"), self._save_as, QKeySequence("Shift+Ctrl+S"))
        action(tr("Aktuellen Zustand als Szenario speichern …"), self._save_snapshot)
        m_file.addSeparator()
        action(tr("Szenario-Eigenschaften …"), self._edit_properties)
        action(tr("Szenario neu starten"), self._restart, QKeySequence("Ctrl+R"))
        m_file.addSeparator()
        # Beenden: unter macOS wandert der Eintrag ins App-Menü (⌘Q), unter Windows und Linux steht er
        # hier mit Strg+Q; das Kürzel wirkt auch im Vollbild, wenn die Menüleiste ausgeblendet ist.
        self.quit_action = action(tr("Beenden"), self.close, "Ctrl+Q")
        self.quit_action.setMenuRole(QAction.QuitRole)
        self.addAction(self.quit_action)
        m_view = self.view_menu = self.menuBar().addMenu(tr("Ansicht"))
        self.beginner_action = QAction(tr("Einsteigeransicht"), self)
        self.beginner_action.setCheckable(True)
        self.beginner_action.setChecked(self._beginner)
        self.beginner_action.setToolTip(tr("Nur 3D-Ansicht, Zeit, Körperliste, Darstellung und Steckbrief"))
        self.beginner_action.toggled.connect(lambda on: self.set_beginner(on))
        m_view.addAction(self.beginner_action)
        m_view.addSeparator()
        for dock in (self.time_dock, self.body_dock, self.display_dock, self.factsheet_dock, self.inspector_dock, self.maneuver_dock,
                     self.compare_dock):
            m_view.addAction(dock.toggleViewAction())
        m_view.addSeparator()
        self.fullscreen_action = QAction(tr("Vollbild (nur 3D-Ansicht)"), self)
        self.fullscreen_action.setCheckable(True)
        keys = [QKeySequence(QKeySequence.FullScreen), QKeySequence("F11")]   # macOS: ⌃⌘F
        self.fullscreen_action.setShortcuts([k for i, k in enumerate(keys) if k not in keys[:i] and not k.isEmpty()])
        self.fullscreen_action.toggled.connect(self._set_fullscreen)
        m_view.addAction(self.fullscreen_action)
        # Zurück zum kleinen Fenster – auch wenn das Fenster selbst bildschirmfüllend oder maximiert ist
        # (Raspberry Pi über Bildschirmfreigabe: ohne Titelleiste kein Knopf dafür).
        self.normal_window_action = QAction(tr("Normales Fenster (verkleinern)"), self)
        self.normal_window_action.triggered.connect(self._normal_window)
        m_view.addAction(self.normal_window_action)
        m_view.addSeparator()
        for text, key, slot in ((tr("Draufsicht"), "T", self.scene.view_top),
                                (tr("Schrägansicht"), "O", self.scene.view_oblique),
                                (tr("Seitenansicht"), "S", self.scene.view_side),
                                (tr("Fokus auf ausgewählten Körper"), "F", self._focus_selected),
                                (tr("Fokus auf die Sonne"), "H", lambda: self._set_focus("Sun"))):
            act = QAction(text, self)
            act.setShortcut(QKeySequence(key))
            act.triggered.connect(slot)
            m_view.addAction(act)
        # Tasten, die auch bei ausgeblendeten Bedienelementen (Vollbild) wirken: am Fenster selbst
        for text, keys, slot in (("Start/Pause", ["Space"], self._toggle_run),
                                 (tr("Zeitraffer schneller"), ["+", "="], lambda: self._step_rate(+1)),
                                 (tr("Zeitraffer langsamer"), ["-"], lambda: self._step_rate(-1)),
                                 (tr("Vollbild beenden"), ["Esc"], lambda: self.fullscreen_action.setChecked(False))):
            act = QAction(text, self)
            act.setShortcuts([QKeySequence(k) for k in keys])
            act.triggered.connect(slot)
            self.addAction(act)
        self.addAction(self.fullscreen_action)        # Tastenkürzel auch bei ausgeblendeter Menüleiste
        m_int = self.integrator_menu = self.menuBar().addMenu(tr("Integratoren"))
        action(tr("Ordner für eigene Integratoren öffnen"), self._open_integrator_folder, menu=m_int)
        action(tr("Eigene Integratoren neu laden"), self._reload_integrators, menu=m_int)
        m_lang = self.menuBar().addMenu(tr("Sprache"))
        group = QActionGroup(self)
        for code, label in LANGUAGES.items():
            act = QAction(label, self, checkable=True)
            act.setChecked(code == language())
            act.triggered.connect(lambda _on, c=code: self._switch_language(c))
            group.addAction(act)
            m_lang.addAction(act)
        m_help = self.menuBar().addMenu(tr("Hilfe"))
        tour = QAction(tr("Rundgang durch die App"), self)
        tour.setToolTip(tr("Geführte Vorführung: Beispiele, Kamerafahrten und Erklärungen, Schritt für Schritt"))
        tour.triggered.connect(self._start_tour)
        m_help.addAction(tour)
        glossary = QAction(tr("Glossar …"), self)
        glossary.setShortcut(QKeySequence("F1"))
        glossary.triggered.connect(self._glossary)
        m_help.addAction(glossary)
        docs = QAction(tr("Kurzanleitung und Handbuch (Download-Seite) …"), self)
        docs.setToolTip(tr("Öffnet die Download-Seite im Browser: Kurzanleitung und Handbuch als PDF"))
        docs.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        m_help.addAction(docs)
        notebooks = QAction(tr("Jupyter-Notebooks …"), self)
        notebooks.setToolTip(tr("Wie man die Jupyter-Notebooks zur App herunterlädt und mit JupyterLab startet"))
        notebooks.triggered.connect(self._notebooks)
        m_help.addAction(notebooks)
        updates = QAction(tr("Nach Updates suchen …"), self)
        updates.setToolTip(tr("Fragt bei GitHub nach der neuesten Version und öffnet auf Wunsch die Download-Seite"))
        updates.triggered.connect(self._check_updates)
        m_help.addAction(updates)
        m_help.addSeparator()
        about = QAction(tr("Über Sonnensystem"), self)
        about.setMenuRole(QAction.AboutRole)              # macOS: im App-Menü „Sonnensystem“
        about.triggered.connect(self._about)
        m_help.addAction(about)

    def _start_tour(self) -> None:
        """Rundgang starten (läuft er schon: von vorn). Ungespeicherte Änderungen vorher sichern."""
        if getattr(self, "tour", None) is not None:
            self.tour.goto(0)
            return
        if not self._maybe_save():
            return
        from .tour import TourPlayer

        self.tour = TourPlayer(self)
        self.tour.finished.connect(self._tour_finished)
        self.tour.start()

    def _tour_finished(self) -> None:
        self.tour = None
        self.statusBar().showMessage(tr("Rundgang beendet – „Hilfe › Rundgang durch die App“ startet ihn erneut"), 8000)

    def _glossary(self) -> None:
        from .glossary import GlossaryDialog

        dlg = getattr(self, "_glossary_dlg", None)
        if dlg is None:                                # nicht modal: neben der Arbeit offen lassen
            dlg = self._glossary_dlg = GlossaryDialog(self)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def notebook_guide_url(self) -> str:
        """Notebook-Kurzanleitung der neuesten Version in der Sprache der Oberfläche (Französisch: englisch)."""
        return f"{RELEASES_URL}/download/{NOTEBOOK_GUIDES.get(language(), NOTEBOOK_GUIDES['en'])}"

    def _notebooks(self) -> None:
        """Hilfe › Jupyter-Notebooks: kurz erklären, Kurzanleitung (PDF) oder Download-Seite öffnen."""
        box = QMessageBox(QMessageBox.Information, tr("Jupyter-Notebooks"), tr("Jupyter-Notebooks"), parent=self)
        box.setInformativeText(tr(
            "Zur App gehören Jupyter-Notebooks zur Numerik von Bewegungsgleichungen – vom Euler-Verfahren "
            "bis zum Flug eines Raumschiffs zum Mond, deutsch und englisch, mit eingeklappten Lösungen.") + "\n\n" + tr(
            "Sie sind ein eigener Download: „Sonnensystem-Notebooks.zip“ auf der Download-Seite. Die zweiseitige "
            "Notebook-Kurzanleitung (PDF) zeigt, wie man sie auf dem eigenen Rechner mit JupyterLab startet – "
            "Vorkenntnisse in Python-Installationen sind nicht nötig."))
        guide = box.addButton(tr("Kurzanleitung öffnen"), QMessageBox.AcceptRole)
        page = box.addButton(tr("Download-Seite öffnen"), QMessageBox.ActionRole)
        box.setDefaultButton(guide)
        box.addButton(tr("Schließen"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is guide:
            QDesktopServices.openUrl(QUrl(self.notebook_guide_url()))
        elif box.clickedButton() is page:
            QDesktopServices.openUrl(QUrl(RELEASES_URL))

    def _about(self) -> None:
        import rebound

        from . import __version__

        box = QMessageBox(self)
        box.setWindowTitle(tr("Über Sonnensystem"))
        icon = PROJECT_ROOT / "packaging" / "Sonnensystem.png"
        if icon.is_file():
            from PySide6.QtGui import QPixmap
            box.setIconPixmap(QPixmap(str(icon)).scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        box.setText(tr('Sonnensystem {0}').format(__version__))
        box.setInformativeText(
            tr('Interaktiver N-Körper-Simulator für die Lehre: Sonne, Planeten, Mond, Pluto und die größten Kleinplaneten, eigene Körper, Raumschiffe mit Manövern und ein Integratorvergleich.\n\nRechnung mit REBOUND {0} (IAS15 u.\xa0a.), Anfangsdaten aus den JPL-Ephemeriden DE440. Bildquellen: Reiter „Darstellung“ → „Bildquellen …“.').format(rebound.__version__)
            + "\n\n" + tr("Von J. Michael Fried, entwickelt durch Vibe Coding mit Hilfe von Claude Code (Anthropic).")
            + "\n\n" + tr("Freie Software unter der GNU General Public License, Version 3 oder neuer (GPL-3.0-or-later) – ohne jede Gewährleistung."))
        check = box.addButton(tr("Nach Updates suchen …"), QMessageBox.ActionRole)
        box.addButton(tr("Schließen"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is check:
            self._check_updates()

    def _check_updates(self) -> None:
        """Neueste Version bei GitHub erfragen (Hintergrund-Thread), Ergebnis melden, ggf. Download-Seite öffnen."""
        import threading

        from PySide6.QtCore import QTimer

        from . import __version__, updates
        state: dict = {"result": None, "error": None, "finished": False}

        def work():
            try:
                state["result"] = updates.latest_release()
            except Exception as e:                       # offline, Zeitüberschreitung, Antwort unerwartet
                state["error"] = e
            state["finished"] = True

        self.statusBar().showMessage(tr("Suche nach Updates …"))
        threading.Thread(target=work, daemon=True).start()
        timer = QTimer(self)

        def poll():
            if not state["finished"]:
                return
            timer.stop()
            self.statusBar().clearMessage()
            if state["error"] is not None:
                text = tr("Die neueste Version ließ sich nicht abfragen:\n{0}\n\n"
                          "Download-Seite trotzdem im Browser öffnen?").format(state["error"])
                if self._update_dialog(QMessageBox.Warning, text, offer=True):
                    QDesktopServices.openUrl(QUrl(updates.RELEASES_URL))
                return
            version, url = state["result"]
            if updates.is_newer(version, __version__):
                text = tr("Sonnensystem {0} ist erschienen (installiert: {1}).\n\n"
                          "Download-Seite im Browser öffnen?").format(version, __version__)
                if self._update_dialog(QMessageBox.Question, text, offer=True):
                    QDesktopServices.openUrl(QUrl(url))
            else:
                self._update_dialog(QMessageBox.Information,
                                    tr("Sonnensystem {0} ist die neueste Version.").format(__version__), offer=False)

        timer.timeout.connect(poll)
        timer.start(100)

    def _update_dialog(self, icon, text: str, offer: bool) -> bool:
        """Meldung der Update-Suche mit übersetzten Knöpfen; True = „Download-Seite öffnen“ gewählt."""
        box = QMessageBox(icon, tr("Nach Updates suchen"), text, parent=self)
        page = box.addButton(tr("Download-Seite öffnen"), QMessageBox.AcceptRole) if offer else None
        close = box.addButton(tr("Schließen"), QMessageBox.RejectRole)
        box.setDefaultButton(page if page is not None and icon == QMessageBox.Question else close)
        box.exec()
        return page is not None and box.clickedButton() is page

    # ============================================================ Szenario
    def _known_integrator(self, scenario: Scenario, warn: bool = False) -> Scenario:
        """Szenario mit einem nicht angemeldeten eigenen Integrator: auf IAS15 zurückfallen."""
        from nbody_core.simulation import known_integrator
        typ = str(scenario.integrator.get("type", "IAS15")).upper()
        if known_integrator(typ):
            return scenario
        if warn:
            QMessageBox.warning(self, tr("Integrator fehlt"), tr(
                "Das Szenario verlangt den eigenen Integrator {0}, der nicht geladen ist. Es wird mit "
                "IAS15 gerechnet.\n\nEigene Integratoren liegen im Ordner {1} "
                "(Menü „Integratoren“).").format(typ, user_integrators.folder()))
        return dataclasses.replace(scenario, integrator={"type": "IAS15"})

    def load(self, scenario: Scenario) -> None:
        scenario = self._known_integrator(scenario, warn=True)
        self.scenario = scenario
        self.controller.load(scenario)
        self._apply_scenario(scenario)

    def _apply_scenario(self, scenario: Scenario) -> None:
        self._running, self._direction = False, 1
        self._update_run_buttons()
        self._custom_names = {b.id: b.name for b in scenario.custom_bodies}
        self.scene.craft_models = {b.id: b.model for b in scenario.custom_bodies if b.model}
        self._sync_integrator_widgets(scenario)
        self._sync_physics_widgets(scenario)
        self._names = []                              # wird beim ersten Schnappschuss gesetzt
        self._update_title()
        self._show_scenario_info()
        jd = iso_to_jd(scenario.epoch)
        ms = int(round((jd - 2440587.5) * 86400_000))
        self.jump_edit.setDateTime(QDateTime.fromMSecsSinceEpoch(ms, QTimeZone.utc()))

        self._fill_maneuvers()
        self._fill_forecast_bodies()
        self._forecast = None
        self.scene.set_forecast(None)
        self._fc_generation = -1           # neue Vorhersage beim ersten Schnappschuss

    # ------------------------------------------------------------ Dateien
    def _text(self, key: str) -> str:
        """Name/Beschreibung des Szenarios in der eingestellten Sprache (sonst Grundfassung)."""
        return self.scenario.localized(key, language())

    def _update_title(self) -> None:
        name = self._text("name") or tr("ohne Namen")
        where = tr(" (Beispiel)") if self._example else (f" – {self._path.name}" if self._path else "")
        self.setWindowTitle(tr('Sonnensystem – {0}{1}[*]').format(name, where))
        self.setWindowModified(self._dirty)

    def _set_dirty(self, dirty: bool = True) -> None:
        self._dirty = dirty
        self._update_title()

    def _show_scenario_info(self) -> None:
        self.info_name.setText(self._text("name") or tr("ohne Namen"))
        self.info_text.setText(self._text("description") or tr("Keine Beschreibung – siehe „Datei → Szenario-Eigenschaften“."))
        self.info_text.setStyleSheet("" if self._text("description") else "color: #8a8f98;")

    def _maybe_save(self) -> bool:
        """Bei ungespeicherten Änderungen nachfragen. False: abbrechen."""
        if not self._dirty:
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("Ungespeicherte Änderungen"))
        box.setText(tr('Änderungen an „{0}“ speichern?').format(self._text("name") or tr("ohne Namen")))
        box.setInformativeText(tr("Eigene Körper, Manöver oder Eigenschaften wurden geändert."))
        save = box.addButton(tr("Speichern …"), QMessageBox.AcceptRole)
        box.addButton(tr("Verwerfen"), QMessageBox.DestructiveRole)
        cancel = box.addButton(tr("Abbrechen"), QMessageBox.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is cancel:
            return False
        if box.clickedButton() is save:
            return self._save()
        return True

    def _open_path(self, path: str | Path) -> bool:
        try:
            scenario = load_scenario(path)
        except (ScenarioError, OSError, ValueError, KeyError) as e:
            QMessageBox.warning(self, tr("Szenario fehlerhaft"), f"{Path(path).name}: {e}")
            return False
        p = Path(path).resolve()
        self._example = p.parent == SCENARIO_DIR.resolve()
        self._path = None if self._example else p       # Beispiele nicht überschreiben
        self._dirty = False
        self.scene.set_focus("Sun", animate=False)
        self.load(scenario)
        self._apply_view(scenario.view)
        self.statusBar().showMessage(tr('Geöffnet: {0}').format(scenario.name or p.name), 8000)
        return True

    def open_file(self, path: str | Path) -> None:
        """Szenario öffnen, das von außen kommt (Finder, Dock-Symbol); fragt bei ungespeicherten Änderungen."""
        self.raise_()
        self.activateWindow()
        if self._maybe_save():
            self._open_path(path)

    def _open_scenario(self) -> None:
        if not self._maybe_save():
            return
        start = str(self._path.parent if self._path else self._documents())
        path, _ = QFileDialog.getOpenFileName(self, tr("Szenario öffnen"), start, tr("Szenario (*.json)"))
        if path:
            self._open_path(path)

    def _open_example(self, path: Path) -> None:
        if self._maybe_save():
            self._open_path(path)

    def _fill_examples_menu(self) -> None:
        import html

        self.examples_menu.clear()
        items = []
        for f in sorted(SCENARIO_DIR.glob("*.json")):
            try:
                sc = load_scenario(f)
            except (ScenarioError, OSError, ValueError, KeyError):
                continue
            items.append((sc.localized("name", language()) or f.stem, sc.localized("description", language()), f))
        for name, desc, f in sorted(items, key=lambda x: x[0].lower()):
            act = self.examples_menu.addAction(name)
            act.setToolTip(f"<p>{html.escape(desc)}</p>" if desc else f.name)
            act.triggered.connect(lambda _c=False, f=f: self._open_example(f))
        if not items:
            self.examples_menu.addAction(tr("(keine Beispiele gefunden)")).setEnabled(False)

    def _new_scenario(self) -> None:
        if self._maybe_save():
            self._load_today()

    def _load_today(self) -> None:
        """„Sonnensystem heute“ laden (ohne Rückfrage; auch für den Rundgang)."""
        from datetime import datetime, timezone

        today = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
        self._path, self._example, self._dirty = None, False, False
        self.scene.set_focus("Sun", animate=False)
        self.scene.full_orbits = set()
        self.scene.no_labels = set()
        self.scene.follow_sun = False
        if self.scene.horseshoe is not None:           # Maßstab des Bahntauschs (linear, ×63) zurücknehmen
            self.mode_combo.setCurrentIndex(DISTANCE_MODES.index("komprimiert"))
            self.size_slider.setValue(DEFAULT_SIZE)
            self._scenario_scale = False
        self._set_horseshoe(None)
        self.scene.start_view = None
        self.scene.view_radius_au = None
        self.load(Scenario(epoch=today, name=tr("Sonnensystem heute")))

    @staticmethod
    def _documents() -> Path:
        from PySide6.QtCore import QStandardPaths

        return Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or Path.home())

    def _current_view(self) -> dict:
        view = {"focus": self.scene.focus, "distanceMode": self.scene.distance_mode,
                "daysPerSecond": RATE_PRESETS[self.rate_combo.currentIndex()][1],
                "forecastDays": self.fc_days.value()}
        if self.fc_body.currentData():
            view["forecastBody"] = self.fc_body.currentData()
        if self.scene.full_orbits:                     # per Rechtsklick gezeigte ganze Bahnen
            view["orbits"] = sorted(self.scene.full_orbits)
        if self.scene.view_radius_au:
            view["viewRadiusAu"] = self.scene.view_radius_au
        if self.size_slider.value() != DEFAULT_SIZE:   # Vergrößerung beim Laden wiederherstellen
            view["bodyScale"] = round(self.scene.size_factor, 3)
        ghosts = (self.scenario.view or {}).get("ghosts") if isinstance(self.scenario.view, dict) else None
        if ghosts:                                     # Geisterkörper bleiben beim Bearbeiten erhalten
            view["ghosts"] = list(ghosts)
        if self.chk_sky.isChecked():                   # Sternhimmel an: beim Laden wieder einschalten
            view["sky"] = True
            if self.chk_near.isChecked():              # nahe Sterne räumlich (Parallaxe)
                view["nearStars"] = "names" if self.chk_near_names.isChecked() else True
        if self.scene.no_labels:                       # einzeln ausgeblendete Namen
            view["noLabels"] = sorted(self.scene.no_labels)
        if self.scene.follow_sun:                      # Kamera dreht mit der Sonnenrichtung
            view["followSun"] = True
        if self.scene.start_view:                      # Blickrichtung aus dem Szenario
            view["camera"] = self.scene.start_view
        if self.scene.horseshoe:                       # Bahntausch im mitdrehenden System
            view["horseshoe"] = dict(self.scene.horseshoe)
        if self.scene.area_sectors:                    # Flächensegmente (Kepler II)
            view["areaSectors"] = dict(self.scene.area_sectors)
        return view

    def _apply_view(self, view: dict) -> None:
        orbits = (view or {}).get("orbits")
        self.scene.full_orbits = {str(n) for n in orbits} if isinstance(orbits, list) else set()
        labels = (view or {}).get("noLabels")
        self.scene.no_labels = {str(n) for n in labels} if isinstance(labels, list) else set()
        self.scene.follow_sun = (view or {}).get("followSun") is True
        from . import sectors as sectormod
        self.scene.area_sectors = sectormod.parse((view or {}).get("areaSectors"))   # Kepler II
        self.scene._sector_hist = None
        self._set_horseshoe((view or {}).get("horseshoe"))
        radius = (view or {}).get("viewRadiusAu")
        self.scene.view_radius_au = float(radius) if isinstance(radius, (int, float)) and radius > 0 else None
        focus = (view or {}).get("focus")
        self.scene.view_radius_body = focus if isinstance(focus, str) else None
        camera = (view or {}).get("camera")
        self.scene.start_view = camera if camera in ("top", "oblique", "side", "pole") else None
        if self.scene.start_view:                      # Blickrichtung beim Laden („pole“ braucht den Fokus)
            getattr(self.scene, f"view_{camera}")()
        scale = (view or {}).get("bodyScale")
        if isinstance(scale, (int, float)) and scale > 0:   # Szenario gibt die Vergrößerung vor
            import math
            self.size_slider.setValue(min(max(round(10 * math.log10(scale)), 0), 40))
            self._scenario_scale = True
        elif getattr(self, "_scenario_scale", False):      # voriges Szenario hatte sie verstellt
            self.size_slider.setValue(DEFAULT_SIZE)
            self._scenario_scale = False
        self.scene._want_zoom = True
        if not view:
            return
        mode = view.get("distanceMode")
        if mode in DISTANCE_MODES:
            self.mode_combo.setCurrentIndex(DISTANCE_MODES.index(mode))
        rate = view.get("daysPerSecond")
        if isinstance(rate, (int, float)) and rate > 0:
            import math
            i = min(range(len(RATE_PRESETS)), key=lambda k: abs(math.log(RATE_PRESETS[k][1] / rate)))
            self.rate_combo.setCurrentIndex(i)
        days = view.get("forecastDays")
        if isinstance(days, (int, float)):
            self.fc_days.setValue(int(days))
        if view.get("sky") is True and not self.chk_sky.isChecked():
            self.chk_sky.setChecked(True)
        if view.get("nearStars") in (True, "names") and self.chk_sky.isChecked():
            self.chk_near_names.setChecked(view["nearStars"] == "names")
            self.chk_near.setChecked(True)
        self._pending_view = {k: view[k] for k in ("focus", "forecastBody") if k in view}

    def _set_horseshoe(self, value) -> None:
        """Ansicht „horseshoe“ (Bahntausch von Janus und Epimetheus). Die übrigen Monde des Planeten kreisen im
        Zeitraffer so schnell, dass sie nur flackern: Sie sind solange ausgeblendet (Häkchen in der Körperliste),
        das nächste Szenario zeigt sie wieder."""
        from . import coorbital

        cfg = coorbital.parse(value)
        sats = {s.name: s for s in self.controller.satellites}
        self.scene.horseshoe = cfg = cfg if coorbital.usable(cfg, sats) else None
        for name in getattr(self, "_horseshoe_hidden", ()):
            self._show_body(name, True)
        self._horseshoe_hidden = []
        if cfg is None:
            return
        self.chk_moons.setChecked(True)
        for name in cfg["moons"]:
            self._show_body(name, True)
        planet = sats[cfg["moons"][0]].planet
        self._horseshoe_hidden = [n for n, s in sats.items() if s.planet == planet and n not in cfg["moons"]
                                  and n not in self.scene.hidden]
        for name in self._horseshoe_hidden:
            self._show_body(name, False)

    def _show_body(self, name: str, on: bool) -> None:
        (self.scene.hidden.discard if on else self.scene.hidden.add)(name)
        item = getattr(self, "_items", {}).get(name)
        if item is not None:
            item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _write(self, scenario: Scenario, path: Path) -> bool:
        try:
            save_scenario(scenario, path)
        except OSError as e:
            QMessageBox.warning(self, tr("Speichern fehlgeschlagen"), f"{path}: {e}")
            return False
        return True

    def _ask_path(self, title: str, suggestion: str) -> Path | None:
        import re

        stem = re.sub(r"[^\w\-]+", "_", suggestion.lower()).strip("_") or "szenario"
        start = (self._path.parent if self._path else self._documents()) / f"{stem}.json"
        path, _ = QFileDialog.getSaveFileName(self, title, str(start), tr("Szenario (*.json)"))
        if not path:
            return None
        p = Path(path)
        return p if p.suffix == ".json" else p.with_suffix(".json")

    def _save(self) -> bool:
        if self._path is None:
            return self._save_as()
        scenario = dataclasses.replace(self.scenario, view=self._current_view())
        if not self._write(scenario, self._path):
            return False
        self.scenario = scenario
        self._set_dirty(False)
        self.statusBar().showMessage(tr('Gespeichert: {0}').format(self._path), 8000)
        return True

    def _save_as(self) -> bool:
        path = self._ask_path(tr("Szenario speichern unter"), self.scenario.name)
        if path is None:
            return False
        if path.resolve().parent == SCENARIO_DIR.resolve():
            QMessageBox.information(self, tr("Speichern"), tr("Der Ordner „scenarios“ enthält die mitgelieferten Beispiele – "
                                    "bitte einen anderen Ort wählen (z. B. Dokumente)."))
            return False
        self._path, self._example = path.resolve(), False
        return self._save()

    def _save_snapshot(self) -> None:
        snap = self.controller.latest()
        when = snap.date[:16].replace("T", " ") if snap else ""
        result = self.controller.snapshot_scenario(tr('{0} – Stand {1}').format(self._text("name") or tr('Szenario'), when))
        if isinstance(result, str):
            QMessageBox.warning(self, tr("Zustand speichern"), result)
            return
        # Beschreibungen übernehmen; der Name ist neu („– Stand …“), übersetzte Namen passen nicht mehr
        desc_tr = {lang: {"description": d["description"]} for lang, d in self.scenario.translations.items()
                   if d.get("description")}
        scenario = dataclasses.replace(result, description=self.scenario.description, view=self._current_view(),
                                       translations=desc_tr)
        path = self._ask_path(tr("Aktuellen Zustand als Szenario speichern"), scenario.name)
        if path is None or not self._write(scenario, path):
            return
        if QMessageBox.question(
                self, tr("Zustand gespeichert"),
                tr('Gespeichert: {0}\n\nStartdatum {1}; eigene Körper als Zustandsvektoren, {2} ausstehende(s) Manöver.\n\nDas neue Szenario jetzt öffnen?').format(path.name, scenario.epoch.replace('T', ' ').replace('Z', ' TDB'), len(scenario.maneuvers))) == QMessageBox.Yes and self._maybe_save():
            self._open_path(path)

    def _edit_properties(self) -> None:
        from .scenario_dialog import ScenarioDialog

        # bearbeitet wird die Fassung, die gerade angezeigt wird: Übersetzung, falls vorhanden, sonst Grundfassung
        lang = language()
        has_tr = lang in self.scenario.translations
        old = (self._text("name"), self._text("description"))
        dlg = ScenarioDialog(self, *old, self.scenario.epoch)
        if dlg.exec() != ScenarioDialog.Accepted:
            return
        name, desc = dlg.values()
        if (name, desc) != old:
            if has_tr:
                trs = {k: dict(v) for k, v in self.scenario.translations.items()}
                trs[lang].update(name=name, description=desc)
                self.scenario = dataclasses.replace(self.scenario, translations=trs)
            else:
                self.scenario = dataclasses.replace(self.scenario, name=name, description=desc)
            self._show_scenario_info()
            self._set_dirty()

    def _populate_bodies(self, names: list[str], kinds: list[str], parents: dict[str, str] | None = None) -> None:
        self._names = list(names)
        self._parents = dict(parents or {})
        self.scene.set_bodies(names, self._custom_names, kinds)
        self.compare_panel.set_bodies([n for n, k in zip(names, kinds) if n not in (parents or {}) and k != "comet"],
                                      self._custom_names)
        self.body_tree.blockSignals(True)
        self.body_tree.clear()
        self._items: dict[str, QTreeWidgetItem] = {}
        self._comet_group = None
        self._minor_group = None
        for name, kind in zip(names, kinds):
            item = QTreeWidgetItem([display_name(name, self._custom_names), tr(KIND_LABELS.get(kind, kind))])
            item.setData(0, Qt.UserRole, name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            if name in self._parents and not self.chk_moons.isChecked():
                self.scene.hidden.add(name)
            if kind == "comet" and not self.chk_comets.isChecked():
                self.scene.hidden.add(name)
            if name in MINOR_PLANETS and not getattr(self, "_show_minor", False):   # wie Kometen: erst auf Wunsch
                self.scene.hidden.add(name)
            item.setCheckState(0, Qt.Unchecked if name in self.scene.hidden else Qt.Checked)
            parent = self._items.get(self._parents.get(name, ""))
            if kind == "comet":
                if self._comet_group is None:
                    self._comet_group = QTreeWidgetItem([tr("Periodische Kometen"), ""])
                    self._comet_group.setFlags(self._comet_group.flags() | Qt.ItemIsUserCheckable
                                               | Qt.ItemIsAutoTristate)
                    self._comet_group.setCheckState(0, Qt.Unchecked)
                    self.body_tree.addTopLevelItem(self._comet_group)
                parent = self._comet_group
            elif name in MINOR_PLANETS:                   # zugeklappte Gruppe: die Liste bleibt kurz
                if self._minor_group is None:
                    self._minor_group = QTreeWidgetItem([tr("Größte Kleinplaneten"), ""])
                    self._minor_group.setToolTip(0, tr("Die fünf größten Körper des Asteroidengürtels und fünf "
                                                       "große Körper jenseits des Neptuns"))
                    self._minor_group.setFlags(self._minor_group.flags() | Qt.ItemIsUserCheckable
                                               | Qt.ItemIsAutoTristate)
                    self._minor_group.setCheckState(0, Qt.Unchecked)
                    self.body_tree.addTopLevelItem(self._minor_group)
                parent = self._minor_group
            if parent is not None:
                parent.addChild(item)
            else:
                self.body_tree.addTopLevelItem(item)
            self._items[name] = item
        self.body_tree.blockSignals(False)
        self.focus_combo.blockSignals(True)
        self.focus_combo.clear()
        for name in names:                        # Monde direkt hinter ihrem Planeten, eingerückt
            if name in self._parents:
                continue
            self.focus_combo.addItem(display_name(name, self._custom_names), name)
            for moon in (m for m in names if self._parents.get(m) == name):
                self.focus_combo.addItem("    " + display_name(moon, self._custom_names), moon)
        self.focus_combo.setCurrentIndex(max(self.focus_combo.findData(self.scene.focus), 0))
        self.focus_combo.blockSignals(False)
        if self.scene.focus not in names:
            self.scene.focus = names[0]
        # Raumschiff vorauswählen, sonst Erde
        pick = next((n for n, k in zip(names, kinds) if k == "spacecraft"), "Earth" if "Earth" in names else names[0])
        pending = getattr(self, "_pending_select", None)
        if pending in self._items:
            pick, self._pending_select = pending, None
        self.body_tree.setCurrentItem(self._items[pick])
        self._update_body_buttons()
        view, self._pending_view = getattr(self, "_pending_view", None) or {}, None
        if view.get("forecastBody") and self.fc_body.findData(view["forecastBody"]) >= 0:
            self.fc_body.setCurrentIndex(self.fc_body.findData(view["forecastBody"]))
        if view.get("focus") in names:
            self._set_focus(view["focus"])
            if self.scene.start_view:                  # Szenario gibt die Blickrichtung vor: kein Anflug zur Tagseite
                self.scene._fly = False
                getattr(self.scene, f"view_{self.scene.start_view}")()

    # ======================================================== Bedienelemente
    # ================================================================ Vollbild
    def _step_rate(self, step: int) -> None:
        i = min(max(self.rate_combo.currentIndex() + step, 0), self.rate_combo.count() - 1)
        self.rate_combo.setCurrentIndex(i)              # im Vollbild zeigt die Einblendung das Tempo

    def _set_fullscreen(self, on: bool) -> None:
        """Nur die 3D-Ansicht bildschirmfüllend; Bedienung über Tasten (Einblendung oben links)."""
        if on == getattr(self, "_fullscreen", False):
            return
        self._fullscreen = on
        if on:
            self._normal_state = self.saveState()
            self._was_maximized = self.isMaximized()
            for dock in self.findChildren(QDockWidget):
                dock.hide()
            self.menuBar().hide()
            self.statusBar().hide()
            self.showFullScreen()
            # Windows: Nach dem Wechsel hatte das Fenster mitunter keine Tastatur, Esc kam nie an.
            # Darum Fenster aktivieren, die 3D-Ansicht fokussieren und Esc/F11 programmweit abfangen.
            QApplication.instance().installEventFilter(self)
            QTimer.singleShot(0, self._grab_keyboard_focus)
        else:
            QApplication.instance().removeEventFilter(self)
            self.scene.set_hud(None)
            self.restoreState(self._normal_state)
            self.menuBar().show()
            self.statusBar().show()
            if self.isFullScreen():
                self.showMaximized() if self._was_maximized else self.showNormal()
        if self.fullscreen_action.isChecked() != on:
            self.fullscreen_action.setChecked(on)

    def _normal_window(self) -> None:
        """Vollbild verlassen und das Fenster auf eine handliche Größe in der Bildschirmmitte bringen."""
        leaving = getattr(self, "_fullscreen", False) or self.isFullScreen()
        if getattr(self, "_fullscreen", False):
            self._set_fullscreen(False)
        self.showNormal()
        self._resize_handy()
        if leaving:                                  # macOS: die Übergangsanimation setzt die Größe danach neu
            QTimer.singleShot(1200, self._resize_handy)

    def _resize_handy(self) -> None:
        if self.isFullScreen() or self.isMaximized():
            self.showNormal()
        avail = self.screen().availableGeometry()
        w = min(max(self.minimumSizeHint().width(), int(avail.width() * 0.75)), avail.width())
        h = min(max(self.minimumSizeHint().height(), int(avail.height() * 0.75)), avail.height())
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)

    def _grab_keyboard_focus(self) -> None:
        if getattr(self, "_fullscreen", False):
            self.raise_()
            self.activateWindow()
            self.scene.setFocus(Qt.OtherFocusReason)

    def eventFilter(self, obj, ev) -> bool:
        """Nur im Vollbild installiert: Esc und F11 beenden es, egal welches Element die Tastatur hat."""
        if (ev.type() in (QEvent.KeyPress, QEvent.ShortcutOverride) and getattr(self, "_fullscreen", False)
                and ev.key() in (Qt.Key_Escape, Qt.Key_F11)):
            if ev.type() == QEvent.KeyPress:
                QTimer.singleShot(0, lambda: self._set_fullscreen(False))
            ev.accept()
            return True
        return super().eventFilter(obj, ev)

    def changeEvent(self, ev) -> None:
        # macOS: Vollbild auch über den grünen Knopf beendet → Bedienelemente zurückholen
        if ev.type() == QEvent.WindowStateChange and getattr(self, "_fullscreen", False) and not self.isFullScreen():
            self._set_fullscreen(False)
        super().changeEvent(ev)

    def _hud_text(self, snap) -> str:
        rate = self.rate_combo.currentText() if snap.running else tr("angehalten")
        return (tr('{0}\nZeitraffer: {1}\nLeertaste Start/Pause · +/− Tempo · Esc zurück · {2} beenden').format(snap.date.replace('T', '  ').replace('Z', ' TDB'), rate, self.quit_action.shortcut().toString(QKeySequence.NativeText)))

    def _toggle_run(self) -> None:
        self._running = not self._running
        self.controller.set_running(self._running)
        self._update_run_buttons()

    def _toggle_direction(self) -> None:
        self._direction = -self._direction
        self.controller.set_direction(self._direction)
        if not self._running:
            self._toggle_run()
        self._update_run_buttons()

    def _update_run_buttons(self) -> None:
        self.btn_play.setText("❚❚" if self._running else "▶")
        self.btn_back.setText("▶▶" if self._direction < 0 else "◀◀")
        self.btn_back.setToolTip(tr("Vorwärts laufen lassen") if self._direction < 0 else tr("Rückwärts laufen lassen"))

    def _jump(self) -> None:
        ms = self.jump_edit.dateTime().toMSecsSinceEpoch()
        jd = ms / 86400_000 + 2440587.5
        self.controller.jump_to(jd - iso_to_jd(self.scenario.epoch))

    def _set_focus(self, name: str | None) -> None:
        """Fokus setzen: Kamera gleitet zum Körper und verfolgt ihn (erneut: neu zoomen)."""
        if not name:
            return
        if name == self.scene.focus:
            self.scene.refocus(fly=True)
        else:
            self.scene.set_focus(name)
        i = self.focus_combo.findData(name)
        if i >= 0 and self.focus_combo.currentIndex() != i:
            self.focus_combo.blockSignals(True)
            self.focus_combo.setCurrentIndex(i)
            self.focus_combo.blockSignals(False)

    def _restart(self) -> None:
        """Simulation am Startdatum neu aufbauen (gewählter Integrator bleibt)."""
        self.load(self.scenario)
        self.statusBar().showMessage(tr("Neu gestartet am Startdatum"), 6000)

    def _ask_integrator_mode(self, label: str) -> str | None:
        """Fragt, ob neu ab Startdatum oder ab jetzt gerechnet wird. None = abgebrochen."""
        remembered = getattr(self, "_integrator_mode", None)
        if remembered:
            return remembered
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Integrator wechseln"))
        box.setText(tr('Wechsel zu {0}').format(label))
        box.setInformativeText(
            tr("„Neu ab Startdatum“ rechnet die Simulation mit dem neuen Verfahren von vorn – "
            "Ergebnisse verschiedener Verfahren sind dann vergleichbar.\n\n"
            "„Ab jetzt weiterrechnen“ übernimmt den aktuellen Zustand, auch Fehler, die das "
            "bisherige Verfahren schon gemacht hat."))
        b_restart = box.addButton(tr("Neu ab Startdatum"), QMessageBox.AcceptRole)
        b_continue = box.addButton(tr("Ab jetzt weiterrechnen"), QMessageBox.ActionRole)
        box.addButton(tr("Abbrechen"), QMessageBox.RejectRole)
        box.setDefaultButton(b_restart)
        chk = QCheckBox(tr("Nicht mehr fragen (bis zum Programmende)"))
        box.setCheckBox(chk)
        box.exec()
        clicked = box.clickedButton()
        mode = "restart" if clicked is b_restart else "continue" if clicked is b_continue else None
        if mode and chk.isChecked():
            self._integrator_mode = mode
        return mode

    def _integrator_changed(self, _i: int = 0) -> None:
        key = self.integrator_combo.currentData()
        fixed = key in FIXED_STEP
        dt = self.step_combo.currentData() if fixed else None
        cfg = {"type": key, **({"dtDays": dt} if fixed else {})}
        if cfg == self.scenario.integrator:
            return
        label = self.integrator_combo.currentText() + (tr(', Schritt {0}').format(self.step_combo.currentText()) if fixed else "")
        mode = self._ask_integrator_mode(label)
        if mode is None:                                   # Abbrechen: Auswahl zurücksetzen
            self._sync_integrator_widgets(self.scenario)
            return
        self.step_combo.setEnabled(fixed)
        self.integrator_combo.setToolTip(self.integrator_combo.currentData(Qt.ToolTipRole) or "")
        if mode == "restart":
            # Kopie: der Rechen-Thread arbeitet bis zum Neuaufbau noch mit dem alten Szenario-Objekt
            self.scenario = dataclasses.replace(self.scenario, integrator=cfg)
            self._restart()
        else:
            self.controller.set_integrator(key, dt)        # der Rechen-Thread ändert sein Szenario …
            self.scenario = dataclasses.replace(self.scenario, integrator=cfg)   # … das Fenster seine Kopie
        self._set_dirty()

    def _physics_changed(self, _checked: bool = False) -> None:
        physics = {k: True for k, chk in self.physics_checks.items() if chk.isChecked()}
        if physics == {k: v for k, v in self.scenario.physics.items() if v}:
            return
        # Kopie: der Rechen-Thread arbeitet bis zum Neuaufbau noch mit dem alten Szenario-Objekt
        self.scenario = dataclasses.replace(self.scenario, physics=physics)
        self.controller.set_physics(self.scenario)
        self.statusBar().showMessage(tr("Simulation wird mit der neuen Physik neu gerechnet …"), 6000)
        self._set_dirty()

    def _sync_physics_widgets(self, scenario: Scenario) -> None:
        for key, chk in self.physics_checks.items():
            chk.blockSignals(True)
            chk.setChecked(scenario.uses(key))
            chk.blockSignals(False)

    def _fill_integrator_combo(self) -> None:
        """Eingebaute und eigene Integratoren in die Auswahl (ohne Signal; Auswahl bleibt)."""
        combo = self.integrator_combo
        combo.blockSignals(True)
        combo.clear()
        for i, (key, label, tip) in enumerate(user_integrators.integrator_choices()):
            combo.addItem(label, key)
            combo.setItemData(i, tip, Qt.ToolTipRole)
        combo.blockSignals(False)

    def _open_integrator_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        try:
            folder = user_integrators.ensure_folder()
        except OSError as e:
            QMessageBox.warning(self, tr("Integratoren"), tr('Ordner nicht anlegbar: {0}').format(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        self._reload_integrators(quiet=True)

    def _reload_integrators(self, _checked: bool = False, quiet: bool = False) -> None:
        keys, errors = user_integrators.reload()
        self._fill_integrator_combo()
        self._sync_integrator_widgets(self.scenario)
        self.compare_panel.refresh_integrators()
        if errors or not quiet:
            self._report_integrators(keys, errors)

    def _report_integrators(self, keys: list[str], errors: list[str]) -> None:
        folder = user_integrators.folder()
        text = (tr('Geladen: {0}').format(", ".join(keys)) if keys
                else tr("Keine eigenen Integratoren gefunden."))
        text += "\n" + tr('Ordner: {0}').format(folder)
        if errors:
            text += "\n\n" + tr("Fehler:") + "\n" + "\n".join(errors)
        box = QMessageBox(QMessageBox.Warning if errors else QMessageBox.Information,
                          tr("Eigene Integratoren"), text, QMessageBox.Ok, self)
        box.exec()

    def _sync_integrator_widgets(self, scenario: Scenario) -> None:
        cfg = scenario.integrator
        key = cfg.get("type", "IAS15").upper()
        dt = float(cfg.get("dtDays", 1.0))
        for w in (self.integrator_combo, self.step_combo):
            w.blockSignals(True)
        i = self.integrator_combo.findData(key)
        self.integrator_combo.setCurrentIndex(max(i, 0))
        j = min(range(len(STEP_CHOICES)), key=lambda k: abs(STEP_CHOICES[k][1] - dt))
        self.step_combo.setCurrentIndex(j)
        self.step_combo.setEnabled(key in FIXED_STEP)
        self.integrator_combo.setToolTip(self.integrator_combo.itemData(max(i, 0), Qt.ToolTipRole) or "")
        for w in (self.integrator_combo, self.step_combo):
            w.blockSignals(False)

    def _mode_changed(self, i: int) -> None:
        self.scene.distance_mode = DISTANCE_MODES[i]
        self.scene.refocus()

    def _select_body(self, name: str) -> None:
        """Körper in der Liste (und damit im Inspektor) auswählen."""
        item = getattr(self, "_items", {}).get(name)
        if item is not None:
            if item.parent() is not None:
                item.parent().setExpanded(True)
            self.body_tree.setCurrentItem(item)
            self.body_tree.scrollToItem(item)

    def _focus_selected(self) -> None:
        if self.selected:
            self._set_focus(self.selected)

    def _size_changed(self, v: int) -> None:
        self.scene.size_factor = 10 ** (v / 10)
        self.size_label.setText("×" + thousands(self.scene.size_factor))

    def _comets_toggled(self, on: bool) -> None:
        """Alle Kometen ein-/ausblenden (über das Häkchen der Gruppe in der Körperliste)."""
        group = getattr(self, "_comet_group", None)
        if group is not None:
            group.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
            for k in range(group.childCount()):           # AutoTristate meldet nicht immer jedes Kind
                group.child(k).setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _moons_toggled(self, on: bool) -> None:
        """Alle großen Monde ein-/ausblenden (über die Häkchen der Körperliste)."""
        for moon in getattr(self, "_parents", {}):
            item = self._items.get(moon)
            if item is not None:
                item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _visibility_changed(self, item: QTreeWidgetItem, column: int) -> None:
        name = item.data(0, Qt.UserRole)
        if not name:                                     # Gruppeneintrag (Kometen, Kleinplaneten)
            if item is getattr(self, "_minor_group", None):
                self._show_minor = item.checkState(0) != Qt.Unchecked
            return
        if item.checkState(0) == Qt.Checked:
            self.scene.hidden.discard(name)
        else:
            self.scene.hidden.add(name)
        for i in range(item.childCount()):              # Monde folgen ihrem Planeten
            item.child(i).setCheckState(0, item.checkState(0))

    def _selection_changed(self, current: QTreeWidgetItem | None, _previous) -> None:
        self.selected = current.data(0, Qt.UserRole) if current else None
        self._update_body_buttons()
        i = self.fc_body.findData(self.selected) if self.selected else -1
        if i >= 0 and i != self.fc_body.currentIndex():
            self.fc_body.setCurrentIndex(i)               # Vorhersage folgt dem gewählten eigenen Körper

    # ======================================================== eigene Körper
    def _custom_ids(self) -> list[str]:
        return [b.id for b in self.scenario.custom_bodies]

    def _update_body_buttons(self) -> None:
        own = self.selected in self._custom_ids()
        self.btn_edit.setEnabled(own)
        self.btn_remove.setEnabled(own)
        self.btn_add.setEnabled(cb.can_add(len(self.scenario.custom_bodies)))
        self.btn_launch.setEnabled(cb.can_add(len(self.scenario.custom_bodies)) and "Earth" in self.scenario.standard_bodies)
        tip = tr("Eigene Körper lassen sich bearbeiten und entfernen; Standardkörper über das Häkchen ausblenden.")
        self.btn_edit.setToolTip(tip if not own else tr("Anfangsbedingung, Masse und Name ändern"))
        self.btn_remove.setToolTip(tip if not own else tr("Körper und seine Manöver entfernen"))

    def _body_menu(self, point) -> None:
        from PySide6.QtWidgets import QMenu

        item = self.body_tree.itemAt(point)
        name = item.data(0, Qt.UserRole) if item else None
        menu = QMenu(self)
        if name:
            menu.addAction(tr("Fokus"), lambda: self._set_focus(name))
            act = menu.addAction(tr("Name anzeigen"), lambda on: self._set_label(name, on))
            act.setCheckable(True)
            act.setChecked(name not in self.scene.no_labels)
            act.setToolTip(tr("Namen dieses Körpers in der 3D-Ansicht zeigen (alle Namen: Reiter „Darstellung“)"))
        if name in self._custom_ids():
            menu.addAction(tr("Bearbeiten …"), self._edit_body)
            menu.addAction(tr("Entfernen"), self._remove_body)
        menu.addSeparator()
        act = menu.addAction(tr("Körper hinzufügen …"), self._add_body)
        act.setEnabled(cb.can_add(len(self.scenario.custom_bodies)))
        act = menu.addAction(tr("Raumschiff starten …"), self._launch_wizard)
        act.setEnabled(self.btn_launch.isEnabled())
        menu.exec(self.body_tree.viewport().mapToGlobal(point))

    def _set_label(self, name: str, on: bool) -> None:
        """Namen eines einzelnen Körpers in der 3D-Ansicht zeigen oder verbergen (Teil der Szenario-Ansicht)."""
        if on:
            self.scene.no_labels.discard(name)
        else:
            self.scene.no_labels.add(name)

    def _body_dialog(self, body=None):
        dlg = BodyDialog(self, self.controller.ephemeris, self.scenario.body_names, self.scenario.epoch,
                         body=body, existing_ids=self._custom_ids())
        dlg.previewChanged.connect(self.scene.set_preview)
        try:
            accepted = dlg.exec() == BodyDialog.Accepted
        finally:
            self.scene.set_preview(None)
        return dlg.body() if accepted else None

    def _apply_custom_bodies(self, bodies, maneuvers=None, message: str = "") -> bool:
        """Neues Szenario mit geänderten eigenen Körpern laden (Neustart am Startdatum)."""
        new = dataclasses.replace(self.scenario, custom_bodies=bodies,
                                  maneuvers=list(self.scenario.maneuvers if maneuvers is None else maneuvers))
        try:
            new.validate()
        except ScenarioError as e:
            QMessageBox.warning(self, tr("Körper"), str(e))
            return False
        self.load(new)
        self._set_dirty()
        self.statusBar().showMessage(message + tr(" – Simulation neu gestartet am Startdatum"), 8000)
        return True

    def _add_body(self) -> None:
        if not cb.can_add(len(self.scenario.custom_bodies)):
            QMessageBox.information(self, tr("Körper hinzufügen"),
                                    tr('Es sind bereits {0} eigene Körper angelegt (Höchstzahl).').format(cb.MAX_CUSTOM_BODIES))
            return
        body = self._body_dialog()
        if body is not None and self._apply_custom_bodies(self.scenario.custom_bodies + [body],
                                                          message=tr('„{0}“ hinzugefügt').format(body.name)):
            self._pending_select = body.id

    def _edit_body(self) -> None:
        old = next((b for b in self.scenario.custom_bodies if b.id == self.selected), None)
        if old is None:
            return
        body = self._body_dialog(old)
        if body is not None and self._apply_custom_bodies(replace_body(self.scenario.custom_bodies, body),
                                                          message=tr('„{0}“ geändert').format(body.name)):
            self._pending_select = body.id

    def _launch_wizard(self) -> None:
        if not cb.can_add(len(self.scenario.custom_bodies)):
            QMessageBox.information(self, tr("Raumschiff starten"),
                                    tr('Es sind bereits {0} eigene Körper angelegt (Höchstzahl).').format(cb.MAX_CUSTOM_BODIES))
            return
        dlg = LaunchWizard(self, self.scenario, self.controller.ephemeris)
        self._fc_hold = True                               # Szene zeigt die Vorhersage des Entwurfs
        dlg.forecastChanged.connect(lambda fc: self.scene.set_forecast(fc, whole=True))
        dlg._recompute()
        try:
            ok = dlg.exec() == LaunchWizard.Accepted
        finally:
            self._fc_hold = False
            self.scene.set_forecast(None)
        if not ok:
            self._fc_shown = 0
            self._request_forecast()
            return
        new = dlg.new_scenario()
        try:
            new.validate()
        except ScenarioError as e:
            QMessageBox.warning(self, tr("Raumschiff starten"), str(e))
            return
        ship = new.custom_bodies[-1]
        self.load(new)
        self._set_dirty()
        self._pending_select = ship.id
        self.statusBar().showMessage(tr('„{0}“ in der Parkbahn – Start mit ▶; Abflug am {1}').format(ship.name, next(m for m in new.maneuvers if m.body == ship.id).time.replace('T', ' ').replace('Z', '')), 10000)

    def _remove_body(self) -> None:
        old = next((b for b in self.scenario.custom_bodies if b.id == self.selected), None)
        if old is None:
            return
        mans = [m for m in self.scenario.maneuvers if m.body == old.id]
        text = tr('„{0}“ entfernen?').format(old.name)
        if mans:
            text += tr('\n\nAuch seine {0} geplanten Manöver werden gelöscht.').format(len(mans))
        if QMessageBox.question(self, tr("Körper entfernen"), text) != QMessageBox.Yes:
            return
        if self.scene.focus == old.id:
            self.scene.set_focus("Sun", animate=False)
        self._apply_custom_bodies([b for b in self.scenario.custom_bodies if b.id != old.id],
                                  [m for m in self.scenario.maneuvers if m.body != old.id],
                                  message=tr('„{0}“ entfernt').format(old.name))

    # ============================================================ Manöver
    def _body_by_id(self, bid):
        return next((b for b in self.scenario.custom_bodies if b.id == bid), None)

    def _fuel_left(self, bid: str, dv_used: float) -> str:
        b = self._body_by_id(bid)
        if b is None or not b.dry_mass_kg or not b.isp_s:
            return "–"
        fuel = b.fuel_kg or 0.0
        left = fuel - propellant_used(dv_used, b.dry_mass_kg, fuel, b.isp_s)
        if left < 0:
            return tr("leer – Δv über dem Vorrat")
        return tr('{0} von {1} kg').format(thousands(left), thousands(fuel))

    def _fill_maneuvers(self) -> None:
        """Manövertabelle (zeitlich sortiert wie in der Simulation) mit Treibstoffprüfung."""
        rows = sorted(self.scenario.maneuvers, key=lambda m: iso_to_jd(m.time))
        self._man_rows = rows
        self._man_status = []
        total: dict[str, float] = {}
        self.man_table.setRowCount(len(rows))
        for r, m in enumerate(rows):
            dv = float(np.linalg.norm(m.delta_v_kms))
            total[m.body] = total.get(m.body, 0.0) + dv
            _text, ok = fuel_text(self._body_by_id(m.body), total[m.body])
            self._man_status.append(tr("geplant") if ok else tr("geplant ⚠ Treibstoff reicht nicht"))
            cells = [m.time.replace("T", " ").replace("Z", ""), self._custom_names.get(m.body, m.body),
                     display_name(m.center) if m.center else tr("automatisch"),
                     num(" / ".join(f"{x:+.4f}" for x in m.delta_v_kms)),
                     num(f"{dv:.4f}"), self._man_status[-1]]
            for c, text in enumerate(cells):
                self.man_table.setItem(r, c, QTableWidgetItem(text))
        self.timeline.set_maneuvers(iso_to_jd(self.scenario.epoch), rows,
                                    [f"{self._custom_names.get(m.body, m.body)}: Δv "
                                     f"{float(np.linalg.norm(m.delta_v_kms)):.4f} km/s am "
                                     f"{m.time.replace('T', ' ').replace('Z', '')}".replace(".", ",", 1) for m in rows])
        self._update_maneuver_buttons()

    def _selected_maneuver(self):
        rows = self.man_table.selectionModel().selectedRows() if self.man_table.selectionModel() else []
        return self._man_rows[rows[0].row()] if rows and rows[0].row() < len(self._man_rows) else None

    def _update_maneuver_buttons(self) -> None:
        has_body = bool(getattr(self, "scenario", None) and self.scenario.custom_bodies)
        sel = self._selected_maneuver() is not None if hasattr(self, "_man_rows") else False
        self.btn_man_add.setEnabled(has_body)
        self.btn_man_add.setToolTip(tr("Impulsives Manöver für einen eigenen Körper planen") if has_body
                                    else tr("Zuerst einen eigenen Körper (z. B. ein Raumschiff) anlegen"))
        self.btn_man_edit.setEnabled(sel)
        self.btn_man_del.setEnabled(sel)
        if hasattr(self, "timeline") and hasattr(self, "_man_rows"):
            rows = self.man_table.selectionModel().selectedRows() if self.man_table.selectionModel() else []
            self.timeline.set_current(rows[0].row() if rows else -1)

    def _fill_forecast_bodies(self) -> None:
        keep = self.fc_body.currentData()
        self.fc_body.blockSignals(True)
        self.fc_body.clear()
        bodies = sorted(self.scenario.custom_bodies, key=lambda b: b.kind != "spacecraft")
        for b in bodies:
            self.fc_body.addItem(b.name, b.id)
        i = self.fc_body.findData(keep)
        self.fc_body.setCurrentIndex(i if i >= 0 else 0)
        self.fc_body.blockSignals(False)
        self.chk_forecast.setEnabled(bool(bodies))

    def _maneuver_dialog(self, maneuver=None):
        snap = self.controller.latest()
        body = maneuver.body if maneuver else (self.selected if self._body_by_id(self.selected) else
                                               self.fc_body.currentData())
        dlg = ManeuverDialog(self, self.scenario, maneuver, body=body, t_now_jd=snap.jd if snap else None)
        dlg.draftChanged.connect(lambda m: self._preview_maneuvers(dlg.all_maneuvers(m), m.body))
        try:
            ok = dlg.exec() == ManeuverDialog.Accepted
        finally:
            self._fc_drafts = None
        result = dlg.maneuver() if ok else None
        if result is None:
            self._request_forecast()
        return result

    def _preview_maneuvers(self, maneuvers, body: str) -> None:
        i = self.fc_body.findData(body)
        if i >= 0 and i != self.fc_body.currentIndex():
            self.fc_body.blockSignals(True)
            self.fc_body.setCurrentIndex(i)
            self.fc_body.blockSignals(False)
        self._fc_drafts = maneuvers
        self._request_forecast()

    def _apply_maneuvers(self, maneuvers, message: str) -> bool:
        new = dataclasses.replace(self.scenario, maneuvers=list(maneuvers))
        try:
            new.validate()
        except ScenarioError as e:
            QMessageBox.warning(self, tr("Manöver"), str(e))
            return False
        self.scenario = new
        self.controller.set_maneuvers(new)
        self._set_dirty()
        self._fill_maneuvers()
        self._request_forecast()
        self.statusBar().showMessage(message, 6000)
        return True

    def _add_maneuver(self) -> None:
        if not self.scenario.custom_bodies:
            return
        m = self._maneuver_dialog()
        if m is not None:
            self._apply_maneuvers(self.scenario.maneuvers + [m], tr("Manöver geplant"))

    def _edit_maneuver(self) -> None:
        old = self._selected_maneuver()
        if old is None:
            return
        m = self._maneuver_dialog(old)
        if m is not None:
            self._apply_maneuvers(replace_maneuver(self.scenario.maneuvers, old, m), tr("Manöver geändert"))

    def _delete_maneuver(self) -> None:
        old = self._selected_maneuver()
        if old is None:
            return
        if QMessageBox.question(self, tr("Manöver löschen"),
                                tr('Manöver am {0} löschen?').format(old.time.replace('T', ' ').replace('Z', ''))) != QMessageBox.Yes:
            return
        self._apply_maneuvers([m for m in self.scenario.maneuvers if m is not old], tr("Manöver gelöscht"))

    def _timeline_dragging(self, row: int, t: float) -> None:
        """Manöver wird auf der Zeitleiste gezogen: Vorhersage mit dem Entwurf."""
        old = self._man_rows[row]
        moved = dataclasses.replace(old, time=jd_to_iso(iso_to_jd(self.scenario.epoch) + t))
        self._preview_maneuvers(replace_maneuver(self.scenario.maneuvers, old, moved), old.body)

    def _timeline_moved(self, row: int, t: float) -> None:
        old = self._man_rows[row]
        moved = dataclasses.replace(old, time=jd_to_iso(iso_to_jd(self.scenario.epoch) + t))
        self._fc_drafts = None
        if self._apply_maneuvers(replace_maneuver(self.scenario.maneuvers, old, moved),
                                 tr('Manöver verschoben auf {0}').format(moved.time.replace('T', ' ').replace('Z', ''))):
            self.man_table.selectRow(self._man_rows.index(moved) if moved in self._man_rows else -1)
        else:
            self._request_forecast()

    # ---------------------------------------------------------- Vorhersage
    def _request_forecast(self) -> None:
        body = self.fc_body.currentData()
        if not self.chk_forecast.isChecked() or body is None:
            self._forecast = None
            self.scene.set_forecast(None)
            self.timeline.set_forecast(None)
            self.fc_table.setRowCount(0)
            self.fc_status.setText("")
            return
        self._fc_requested_at = time.perf_counter()
        self._fc_pending = self.controller.request_forecast(body, self.fc_days.value(), self._fc_drafts)

    def _check_kepler_orbits(self) -> None:
        """Hinweis, sobald Spuren wegen zu hohen Zeitraffers durch Bahnellipsen ersetzt werden
        (scene._update_trails): einmal je Sitzung als Meldung, sonst in der Statuszeile."""
        kepler = set(self.scene.kepler_orbits)
        if kepler == getattr(self, "_last_kepler", set()):
            return
        new = kepler - getattr(self, "_last_kepler", set())
        self._last_kepler = kepler
        if not new:
            return
        names = ", ".join(display_name(n, self._custom_names) for n in self._names if n in new)
        self.statusBar().showMessage(tr("Zeitraffer zu hoch für saubere Spuren – Bahnellipsen statt Spuren: {0}")
                                     .format(names), 10000)
        # Beim Bahntausch stört die Meldung: Es geht um Körper, die nicht im Bild sind (Merkur …)
        if (not getattr(self, "_kepler_warned", False) and not getattr(self, "_fullscreen", False)
                and self.scene.horseshoe is None):
            self._kepler_warned = True
            QTimer.singleShot(0, lambda: QMessageBox.information(self, tr("Hinweis"), tr(
                "Der Zeitraffer ist für saubere Spuren zu hoch: Zwischen zwei Bildern legen\n"
                "{0} mehr als ein Zweiunddreißigstel ihres Umlaufs zurück,\n"
                "die gerechneten Spuren wären nur noch eckige Linienzüge.\n\n"
                "Für diese Körper zeigt das Programm deshalb ihre Kepler-Bahnellipse – die Bahn\n"
                "um den Zentralkörper, die aus dem gerechneten Ort und der Geschwindigkeit folgt.\n"
                "Bei langsamerem Zeitraffer erscheinen wieder die Spuren.").format(names)))

    def _tick_forecast(self, snap) -> None:
        if snap.generation != self._fc_generation:
            self._fc_generation = snap.generation
            self._request_forecast()
        elif (self._forecast is not None and snap.t > self._forecast.t[-1]
              and time.perf_counter() - self._fc_requested_at > 1.0):
            self._request_forecast()                       # Vorhersage abgelaufen: weiterrechnen
        res = self.controller.latest_forecast()
        if (res is None or res[0] == self._fc_shown or not self.chk_forecast.isChecked()
                or getattr(self, "_fc_hold", False)):
            return
        self._fc_shown = res[0]
        self._show_forecast(res[1], snap)

    def _show_forecast(self, fc, snap) -> None:
        if not isinstance(fc, Forecast):
            self.fc_status.setText(str(fc))
            return
        if fc.body != self.fc_body.currentData():
            return
        self._forecast = fc
        self.scene.set_forecast(fc)
        self.timeline.set_forecast(fc)
        epoch_jd = iso_to_jd(self.scenario.epoch)
        eph = self.controller.ephemeris.bodies
        rows = sorted((a for a in fc.approaches.values() if a is not None and a.distance < FORECAST_NEAR_AU),
                      key=lambda a: a.t)
        self.fc_table.setRowCount(len(rows))
        for r, a in enumerate(rows):
            if a.distance < 0.01:
                rad = eph[a.body].radius if a.body in eph else 0.0
                dist = thousands(a.distance * AU_KM) + " km"
                if rad and a.distance < 20 * rad:
                    dist += tr(' ({0} km Höhe)').format(thousands((a.distance - rad) * AU_KM))
            else:
                dist = _fmt(a.distance, tr("AE"))
            cells = [display_name(a.body), jd_to_iso(epoch_jd + a.t).replace("T", " ")[:16],
                     f"{dist} · {_fmt(a.speed * AU_PER_DAY_TO_KMS, 'km/s')}"]
            for c, text in enumerate(cells):
                self.fc_table.setItem(r, c, QTableWidgetItem(text))
        end = jd_to_iso(epoch_jd + fc.t[-1]).replace("T", " ")[:16]
        color = ""
        if fc.end_reason == "Kollision":
            text, color = tr('⚠ Aufschlag auf {0} am {1}').format(display_name(fc.collision), end), "#eb6263"
        elif fc.end_reason == "Umlaufbahn":
            text = tr('Stabile Umlaufbahn um {0} – Vorhersage nach einem Umlauf beendet').format(display_name(self._dominant(fc)))
        elif fc.end_reason == "Rechenzeit":
            text = tr('Vorhersage bis {0} (Abbruch: Rechenzeit – enge Umlaufbahn braucht sehr kleine Schritte)').format(end)
        else:
            text = tr('Vorhersage bis {0}').format(end)
        mans = self._fc_drafts if self._fc_drafts is not None else self.scenario.maneuvers
        total = sum(float(np.linalg.norm(m.delta_v_kms)) for m in mans if m.body == fc.body)
        fuel, ok = fuel_text(self._body_by_id(fc.body), total)
        if fuel:
            text += tr('\nΔv gesamt {0} km/s · ').format(num(f'{total:.3f}')) + fuel
            color = color or ("" if ok else "#eb6263")
        self.fc_status.setText(text)
        self.fc_status.setStyleSheet(f"color: {color};" if color else "")

    def _dominant(self, fc) -> str:
        eph = self.controller.ephemeris.bodies
        i = fc.names.index(fc.body)
        best, name = -1.0, "Sun"
        for j, n in enumerate(fc.names):
            if n in eph and j != i:
                d2 = float(np.sum((fc.pos[-1, j] - fc.pos[-1, i]) ** 2))
                if d2 > 0 and eph[n].gm / d2 > best:
                    best, name = eph[n].gm / d2, n
        return name

    # ================================================================ Takt
    def _tick(self) -> None:
        snap = self.controller.latest()
        if snap is None:
            return
        if snap.names != self._names:
            self._populate_bodies(snap.names, snap.kinds, getattr(snap, "parents", {}))
        if snap.running != self._running and snap.message:
            self._running = snap.running
            self._update_run_buttons()
        if snap.alert_id != getattr(self, "_last_alert_id", 0):
            self._last_alert_id = snap.alert_id
            QTimer.singleShot(0, lambda text=snap.alert: QMessageBox.information(self, tr("Hinweis"), text))
        if snap.message and snap.message != getattr(self, "_last_message", None):
            self.statusBar().showMessage(snap.message, 10000)
        self._last_message = snap.message
        self.scene.update_snapshot(snap)
        self._check_kepler_orbits()
        self.compare_panel.update_view(snap.comparison)
        self.date_label.setText(snap.date.replace("T", "  ").replace("Z", " TDB"))
        self.rate_label.setText(tr('erreicht: {0} Tage/s').format(num(f'{snap.effective_rate:.3g}'))
                                if snap.running else tr("angehalten"))
        self.energy_label.setText(f"ΔE/E = {snap.energy_error:.1e}")
        if getattr(self, "_fullscreen", False):
            self.scene.set_hud(self._hud_text(snap))
        for r in range(self.man_table.rowCount()):
            if r < len(snap.maneuvers_done):
                item = self.man_table.item(r, 5)
                text = tr("ausgeführt ✓") if snap.maneuvers_done[r] else self._man_status[r]
                if item.text() != text:
                    item.setText(text)
        self.timeline.set_done(list(snap.maneuvers_done))
        self.timeline.set_now(snap.t)
        self._tick_forecast(snap)
        self._update_inspector(snap)

    def _update_factsheet(self, snap) -> None:
        """Steckbrief neu setzen, wenn sich Auswahl, Art oder Name geändert haben."""
        if self.selected not in snap.names:
            key = None
        else:
            kind = snap.kinds[snap.names.index(self.selected)]
            key = (self.selected, kind, display_name(self.selected, self._custom_names))
        if key == self._factsheet_key:                  # nur bei Änderung (eine Gruppe darf stehen bleiben)
            return
        self._factsheet_key = key
        if key is None:
            self.factsheet.setHtml("<p style='color:#8a8f98'>" + tr("Einen Körper in der Liste oder in der 3D-Ansicht "
                                                                    "anklicken – hier steht dann sein Steckbrief.") + "</p>")
            return
        name, kind, title = key
        custom = name in self._custom_names
        self.factsheet.setHtml(factsheets.to_html("" if custom else name, kind, title,
                                                  tr(KIND_LABELS.get(kind, kind))))

    def _update_inspector(self, snap) -> None:
        self._update_factsheet(snap)
        L = self.insp_labels
        if self.selected not in snap.names:
            for lab in L.values():
                lab.setText("–")
            return
        i = snap.names.index(self.selected)
        L["name"].setText(display_name(self.selected, self._custom_names))
        L["kind"].setText(tr(KIND_LABELS.get(snap.kinds[i], snap.kinds[i])))
        c = natural_center(snap.names, snap.state, snap.gm, i)
        dv = snap.delta_v_used.get(self.selected)
        L["dv"].setText(_fmt(dv, "km/s") if dv is not None and snap.kinds[i] == "spacecraft" else "–")
        L["fuel"].setText(self._fuel_left(self.selected, dv or 0.0) if snap.kinds[i] == "spacecraft" else "–")
        if c < 0:
            for key in ("center", "dist", "speed", "a", "e", "inc", "period", "peri", "apo", "energy"):
                L[key].setText("–")
            return
        rel = snap.state[i] - snap.state[c]
        mu = snap.gm[c] + snap.gm[i]
        r_au = float(np.linalg.norm(rel[:3]))
        v_kms = float(np.linalg.norm(rel[3:])) * AU_PER_DAY_TO_KMS
        L["center"].setText(display_name(snap.names[c], self._custom_names))
        L["dist"].setText(f"{_fmt(r_au, tr('AE'))}  ({_fmt(r_au * AU_KM, 'km')})" if r_au > 0.01
                          else _fmt(r_au * AU_KM, "km"))
        L["speed"].setText(_fmt(v_kms, "km/s"))
        try:
            el = elements_from_state(rel, mu)
        except ValueError:
            for key in ("a", "e", "inc", "period", "peri", "apo", "energy"):
                L[key].setText("–")
            return
        small = el.periapsis < 0.01
        dist = (lambda x: _fmt(x * AU_KM, "km")) if small else (lambda x: _fmt(x, tr("AE")))
        L["a"].setText(dist(el.a) if el.bound else tr('{0} (Hyperbel)').format(dist(el.a)))
        L["e"].setText(_fmt(el.e, digits=4))
        L["inc"].setText(_fmt(el.inc, "°", 4))
        L["period"].setText(_fmt(el.period, tr("Tage")) if el.period < 1000 else _fmt(el.period / 365.25, tr("Jahre")))
        L["peri"].setText(dist(el.periapsis))
        L["apo"].setText(dist(el.apoapsis))
        eps = el.specific_energy * AU_PER_DAY_TO_KMS ** 2
        L["energy"].setText(f"{_fmt(eps, 'km²/s²')}  ({tr('gebunden') if el.bound else tr('ungebunden')})")

    # ================================================================ Sprache
    def _switch_language(self, code: str) -> None:
        """Sprache umstellen und das Fenster neu aufbauen; die Simulation läuft weiter."""
        if code == language():
            return
        if getattr(self, "tour", None) is not None:  # Texte des Rundgangs hängen an der Sprache
            self.tour.stop()
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        save_language(code)
        set_language(code)
        install_qt_translations(app)
        if getattr(self, "_fullscreen", False):
            self._set_fullscreen(False)
        new = MainWindow(self.scenario, controller=self.controller, attach=True)
        new._path, new._example, new._dirty = self._path, self._example, self._dirty
        new._apply_view(self._current_view())
        new._pending_select = self.selected
        # Darstellungsoptionen in derselben Reihenfolge übertragen (gleicher Aufbau beider Fenster)
        kinds = (QCheckBox, QComboBox, QSlider, QSpinBox)
        old_w = [w for w in self.display_dock.widget().findChildren(QWidget) if isinstance(w, kinds)]
        new_w = [w for w in new.display_dock.widget().findChildren(QWidget) if isinstance(w, kinds)]
        for a, b in zip(old_w, new_w):
            if isinstance(a, QCheckBox):
                b.setChecked(a.isChecked())
            elif isinstance(a, QComboBox):
                b.setCurrentIndex(a.currentIndex())
            else:
                b.setValue(a.value())
        new.compare_panel.restore_ui_state(self.compare_panel.ui_state())
        new.restoreGeometry(self.saveGeometry())
        new.restoreState(self.saveState())
        new._update_title()
        app.window = new                                # hält das neue Fenster am Leben (auch FileOpen)
        # Das alte Fenster nur verbergen, nicht löschen: sofortiges Löschen gibt Teile des VTK-Widgets
        # doppelt frei (Absturz). Es bleibt bis zum Programmende bestehen, wie ein geschlossenes Fenster.
        app._retired_windows = getattr(app, "_retired_windows", []) + [self]
        self._detached = True
        new.show()
        self.close()

    def closeEvent(self, event) -> None:
        if getattr(self, "_detached", False):         # Sprachwechsel: Controller gehört dem neuen Fenster
            self.timer.stop()
            super().closeEvent(event)
            return
        if not self._maybe_save():
            event.ignore()
            return
        if getattr(self, "tour", None) is not None:
            self.tour._timer.stop()
        self.timer.stop()
        self.controller.shutdown()
        self.scene.close()
        super().closeEvent(event)
