"""Rundgang durch die App (Menü „Hilfe › Rundgang durch die App“): eine geführte Vorführung wie ein
Demovideo, aber live. Das Drehbuch steht in ``texts/rundgang.json``:

    {"stations": [{"scenario": "today" | "keep" | "<Beispiel>.json",
                   "title": {"de": …, "en": …, "fr": …},
                   "steps": [{"seconds": 8, "do": [["view", "top"], ["rate", 30]],
                              "text": {"de": …, "en": …, "fr": …}}, …]}, …]}

``scenario``: ``today`` = „Sonnensystem heute“, ``keep`` = weiter mit dem Zustand der vorigen Station,
sonst ein Beispiel aus ``scenarios/``. Jeder Schritt führt seine Befehle aus (``VERBS``, siehe ``_do``), zeigt seinen
Text in der Rundgang-Leiste und geht nach ``seconds`` von selbst weiter (abschaltbar). Bild ab / Bild auf
(Präsentations-Fernbedienung) blättern ebenfalls.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QDateTime, QObject, Qt, QTimer, QTimeZone, Signal
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDockWidget, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from nbody_core import iso_to_jd
from nbody_core.resources import SCENARIO_DIR

from .i18n import language, tr

TOUR_FILE = Path(__file__).resolve().parent / "texts" / "rundgang.json"
VERBS = ("view", "focus", "zoom", "select", "rate", "run", "mode", "sky", "hide", "show", "nolabel", "follow", "tilt", "jump", "compare")
VIEWS = ("top", "oblique", "side")
TICK_MS = 100


@dataclass
class Step:
    seconds: float
    actions: list
    text: dict


@dataclass
class Station:
    scenario: str
    title: dict
    steps: list


def load_tour(path: Path = TOUR_FILE) -> list[Station]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Station(s["scenario"], s["title"],
                    [Step(float(st["seconds"]), [tuple(a) for a in st.get("do", [])], st["text"]) for st in s["steps"]])
            for s in data["stations"]]


def localized(texts: dict) -> str:
    return texts.get(language()) or texts.get("de", "")


def scenario_of(stations: list[Station], i: int) -> str:
    """Szenario, mit dem Station ``i`` beginnt (``keep``: das der letzten Station davor, die eines lädt)."""
    while i > 0 and stations[i].scenario == "keep":
        i -= 1
    return "today" if stations[i].scenario == "keep" else stations[i].scenario


class TourPlayer(QObject):
    """Spielt den Rundgang im Hauptfenster ``win`` ab; ``finished`` nach „Beenden“."""
    finished = Signal()

    def __init__(self, win, stations: list[Station] | None = None):
        super().__init__(win)
        self.win = win
        self.stations = stations if stations is not None else load_tour()
        self.station = 0
        self.step = 0
        self.elapsed = 0.0
        self.auto = True
        self._pending: list | None = None          # Befehle des Schritts, sobald die Szene bereit ist
        self._wait_t: float | None = None          # Sprung: warten, bis die Simulation dort ist
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._actions: list[QAction] = []
        self.dock: QDockWidget | None = None

    # ------------------------------------------------------------ Ablauf
    def start(self, station: int = 0) -> None:
        w = self.win
        if getattr(w, "_fullscreen", False):
            w._set_fullscreen(False)
        self._saved_state = w.saveState()
        self._saved_sky = w.chk_sky.isChecked()
        self._saved_sky_level = w.sky_slider.value()
        self._saved_labels = set(w.scene.no_labels)
        self._saved_follow = w.scene.follow_sun
        self._tour_hidden: set[str] = set()            # vom Rundgang ausgeblendete Körper (Station: wieder zeigen)
        # Kein Hinweisfenster „Zeitraffer zu hoch“ mitten in der Vorführung (Statuszeile genügt)
        self._saved_kepler = getattr(w, "_kepler_warned", False)
        w._kepler_warned = True
        for dock in (w.maneuver_dock, w.compare_dock, w.inspector_dock):
            dock.hide()
        w.factsheet_dock.show()
        self._build_dock()
        for keys, slot in (((QKeySequence(Qt.Key_PageDown),), self.next),
                           ((QKeySequence(Qt.Key_PageUp),), self.back)):
            act = QAction(self)
            act.setShortcuts(list(keys))
            act.triggered.connect(slot)
            w.addAction(act)
            self._actions.append(act)
        self._timer.start(TICK_MS)
        self.goto(station)

    def stop(self) -> None:
        w = self.win
        self._timer.stop()
        self._stop_comparison()
        for act in self._actions:
            w.removeAction(act)
        self._actions.clear()
        if self.dock is not None:
            w.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        self._show_hidden()
        w.scene.no_labels = self._saved_labels
        w.scene.follow_sun = self._saved_follow
        w.sky_slider.setValue(self._saved_sky_level)
        w.restoreState(self._saved_state)
        w.set_beginner(w._beginner, save=False)
        if w.chk_sky.isChecked() != self._saved_sky:
            w.chk_sky.setChecked(self._saved_sky)
        elif self._saved_sky:
            w._sky_toggled(True)                       # alte Helligkeit
        w._kepler_warned = w._kepler_warned and self._saved_kepler
        self.finished.emit()

    def goto(self, station: int) -> None:
        """Station (neu) beginnen: ihr Szenario laden und den ersten Schritt zeigen."""
        self.station = max(0, min(station, len(self.stations) - 1))
        self._load(scenario_of(self.stations, self.station))
        self._set_step(0)

    def next(self) -> None:
        st = self.stations[self.station]
        if self.step + 1 < len(st.steps):
            self._set_step(self.step + 1)
        elif self.station + 1 < len(self.stations):
            nxt = self.stations[self.station + 1]
            if nxt.scenario == "keep":
                self.station += 1
                self._set_step(0)
            else:
                self.goto(self.station + 1)

    def back(self) -> None:
        """Zurück: an den Anfang der Station; steht man schon dort, zur vorigen Station."""
        if self.step > 0 or self.station == 0:
            self.goto(self.station)
        else:
            self.goto(self.station - 1)

    def set_auto(self, on: bool) -> None:
        self.auto = bool(on)
        if self.dock is not None and self.chk_auto.isChecked() != self.auto:
            self.chk_auto.setChecked(self.auto)

    def is_last(self) -> bool:
        return self.station == len(self.stations) - 1 and self.step == len(self.stations[-1].steps) - 1

    def _set_step(self, i: int) -> None:
        self.step = i
        self.elapsed = 0.0
        self._pending = list(self.stations[self.station].steps[i].actions)
        self._wait_t = None
        self._update_panel()
        self._tick(advance=False)

    def _ready(self) -> bool:
        w = self.win
        if not w._names:                               # Szenario geladen, erster Schnappschuss fehlt noch
            return False
        if self._wait_t is not None:
            if w.timeline.now < self._wait_t - 0.5:
                return False
            self._wait_t = None
        return True

    def _tick(self, advance: bool = True) -> None:
        if not self._ready():
            return
        if self._pending is not None:
            actions, self._pending = self._pending, None
            for k, (verb, arg) in enumerate(actions):
                self._do(verb, arg)
                if verb == "jump":                     # Rest erst, wenn die Simulation am Ziel ist
                    self._pending = actions[k + 1:] or None
                    return
            return
        if not advance or not self.auto:
            return
        seconds = self.stations[self.station].steps[self.step].seconds
        self.elapsed += TICK_MS / 1000
        self.progress.setValue(min(1000, int(1000 * self.elapsed / seconds)))
        if self.elapsed >= seconds:
            if self.is_last():
                self.set_auto(False)
            else:
                self.next()

    # ------------------------------------------------------------ Befehle
    def _wants_sky(self) -> bool:
        """Braucht die Station, die gerade beginnt, den Sternhimmel? (Dann bleibt er an: Ein- und Ausschalten
        baut die große Sternkarte jedes Mal neu auf und hält die Oberfläche einige Sekunden an.)"""
        st = self.stations[self.station]
        if any(v == "sky" and a for v, a in st.steps[0].actions):
            return True
        if st.scenario not in ("today", "keep"):
            try:
                view = json.loads((SCENARIO_DIR / st.scenario).read_text(encoding="utf-8")).get("view") or {}
            except (OSError, ValueError):
                return False
            return view.get("sky") is True
        return False

    def _load(self, scenario: str) -> None:
        w = self.win
        self._stop_comparison()
        self._show_hidden()
        if w.chk_sky.isChecked() and not self._wants_sky():
            w.chk_sky.setChecked(False)
        w._dirty = False
        if scenario == "today":
            w._load_today()
            w.scene.view_oblique()
        else:
            w._open_path(SCENARIO_DIR / scenario)

    def _set_visible(self, name: str, on: bool) -> None:
        w = self.win
        item = w._items.get(name)
        if item is not None:                           # über das Häkchen: Liste und Szene bleiben einig
            item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
        elif on:
            w.scene.hidden.discard(name)
        else:
            w.scene.hidden.add(name)

    def _show_hidden(self) -> None:
        for name in sorted(self._tour_hidden):
            self._set_visible(name, True)
        self._tour_hidden.clear()

    def _stop_comparison(self) -> None:
        panel = self.win.compare_panel
        if panel.is_active():
            panel._toggle()

    def _do(self, verb: str, arg) -> None:
        w = self.win
        if verb == "view":
            {"top": w.scene.view_top, "oblique": w.scene.view_oblique, "side": w.scene.view_side}[arg]()
        elif verb == "focus":
            w._set_focus(arg)
        elif verb == "zoom":                           # Bildradius in AE bei Fokus Sonne (0: ganzes System)
            w.scene.view_radius_au = float(arg) or None
            w.scene.refocus()
        elif verb == "select":
            w._select_body(arg)
            w.factsheet_dock.show()
            w.factsheet_dock.raise_()
        elif verb == "rate":
            from .controller import RATE_PRESETS
            i = min(range(len(RATE_PRESETS)), key=lambda k: abs(math.log(RATE_PRESETS[k][1] / float(arg))))
            w.rate_combo.setCurrentIndex(i)
        elif verb == "run":                            # immer senden: kurz nach dem Laden kann die Anzeige
            if w._direction < 0:                       # noch einen alten Zustand der Simulation zeigen
                w._direction = 1
                w.controller.set_direction(1)
            w._running = bool(arg)
            w.controller.set_running(w._running)
            w._update_run_buttons()
        elif verb == "mode":
            from .geometry import DISTANCE_MODES
            w.mode_combo.setCurrentIndex(DISTANCE_MODES.index(arg))
        elif verb == "sky":                            # true/false oder Helligkeit 0,1 … 1 (schaltet ein)
            on = bool(arg)
            if on and not isinstance(arg, bool) and w.sky_slider.value() != int(round(100 * float(arg))):
                w.sky_slider.setValue(int(round(100 * float(arg))))
                if w.chk_sky.isChecked():              # Sternkarte nur bei neuer Helligkeit neu aufbauen
                    w._sky_toggled(True)
            if w.chk_sky.isChecked() != on:
                w.chk_sky.setChecked(on)
        elif verb == "hide":                           # Liste von Körpern
            for name in arg:
                if name not in w.scene.hidden:
                    self._tour_hidden.add(name)
                    self._set_visible(name, False)
        elif verb == "show":                           # Liste oder "all" (alle vom Rundgang verborgenen)
            if arg == "all":
                self._show_hidden()
            else:
                for name in arg:
                    self._tour_hidden.discard(name)
                    self._set_visible(name, True)
        elif verb == "nolabel":                        # Namen einzelner Körper ausblenden (Station: wieder an)
            w.scene.no_labels |= set(arg)
        elif verb == "jump":
            t = iso_to_jd(arg) - iso_to_jd(w.scenario.epoch)
            ms = int(round((iso_to_jd(arg) - 2440587.5) * 86400_000))
            w.jump_edit.setDateTime(QDateTime.fromMSecsSinceEpoch(ms, QTimeZone.utc()))
            w.controller.jump_to(t)
            self._wait_t = t
        elif verb == "tilt":                           # Grad über (+)/unter (−) der Äquator- bzw. Ringebene,
            deg, radii = (arg, None) if isinstance(arg, (int, float)) else arg      # optional [Grad, Radien]
            w.scene.view_tilt(float(deg), radii)
        elif verb == "follow":                         # Kamera dreht mit der Sonnenrichtung (Station: Ansicht)
            w.scene.follow_sun = bool(arg)
        elif verb == "compare":
            self._compare(arg)

    def _compare(self, arg) -> None:
        """``{"a": ["EULER", 1], "b": ["LEAPFROG", 1], "body": "Earth"}`` startet, ``false`` beendet."""
        from .comparison_panel import select_step

        w, panel = self.win, self.win.compare_panel
        if not arg:
            self._stop_comparison()
            w.compare_dock.hide()
            return
        for (key, dt), ic, sc in zip((arg["a"], arg["b"]), panel.integrators, panel.steps):
            ic.blockSignals(True)
            ic.setCurrentIndex(max(ic.findData(key), 0))
            ic.blockSignals(False)
            sc.blockSignals(True)
            select_step(sc, float(dt))
            sc.blockSignals(False)
        panel._update_step_enabled()
        panel._update_legend()
        if arg.get("body"):
            i = panel.body.findData(arg["body"])
            if i >= 0:
                panel.body.setCurrentIndex(i)
        w.compare_dock.show()
        w.compare_dock.raise_()
        if panel.is_active():
            panel.configChanged.emit(panel.configs())
        else:
            panel._toggle()

    # ------------------------------------------------------------ Leiste
    def _build_dock(self) -> None:
        w = self.win
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(10, 6, 10, 8)
        top = QHBoxLayout()
        self.title = QLabel()
        f = QFont(self.title.font())
        f.setPointSizeF(f.pointSizeF() * 1.35)
        f.setBold(True)
        self.title.setFont(f)
        self.where = QLabel()
        self.where.setStyleSheet("color: #8a8f98;")
        top.addWidget(self.title, 1)
        top.addWidget(self.where)
        lay.addLayout(top)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.PlainText)
        self.text.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        f = QFont(self.text.font())
        f.setPointSizeF(f.pointSizeF() * 1.2)
        self.text.setFont(f)
        self.text.setMinimumHeight(3 * self.text.fontMetrics().lineSpacing())
        lay.addWidget(self.text)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        lay.addWidget(self.progress)
        row = QHBoxLayout()
        self.btn_back = QPushButton(tr("◀ Zurück"))
        self.btn_back.setToolTip(tr("An den Anfang der Station, dort zur vorigen Station (Bild auf)"))
        self.btn_next = QPushButton(tr("Weiter ▶"))
        self.btn_next.setToolTip(tr("Nächster Schritt (Bild ab)"))
        self.chk_auto = QCheckBox(tr("Automatisch weiter"))
        self.chk_auto.setChecked(self.auto)
        self.chk_auto.setToolTip(tr("Ohne Haken bleibt jeder Schritt stehen, bis „Weiter“ gedrückt wird."))
        self.station_combo = QComboBox()
        for k, st in enumerate(self.stations):
            self.station_combo.addItem(f"{k + 1}. {localized(st.title)}")
        self.station_combo.setToolTip(tr("Zu einer Station springen"))
        self.btn_end = QPushButton(tr("Rundgang beenden"))
        self.btn_back.clicked.connect(self.back)
        self.btn_next.clicked.connect(self.next)
        self.chk_auto.toggled.connect(self.set_auto)
        self.station_combo.activated.connect(lambda i: self.goto(i))
        self.btn_end.clicked.connect(self.stop)
        for wd in (self.btn_back, self.btn_next, self.chk_auto):
            row.addWidget(wd)
        row.addStretch(1)
        row.addWidget(QLabel(tr("Station:")))
        row.addWidget(self.station_combo)
        row.addWidget(self.btn_end)
        lay.addLayout(row)
        self.dock = QDockWidget(tr("Rundgang"), w)
        self.dock.setObjectName("tour_dock")
        self.dock.setFeatures(QDockWidget.DockWidgetMovable)
        self.dock.setWidget(box)
        box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        w.addDockWidget(Qt.BottomDockWidgetArea, self.dock)
        self.dock.show()
        w.resizeDocks([self.dock], [box.sizeHint().height()], Qt.Vertical)

    def _update_panel(self) -> None:
        if self.dock is None:
            return
        st = self.stations[self.station]
        self.title.setText(localized(st.title))
        self.where.setText(tr("Station {0} von {1} · Schritt {2} von {3}").format(
            self.station + 1, len(self.stations), self.step + 1, len(st.steps)))
        self.text.setText(localized(st.steps[self.step].text))
        self.progress.setValue(0)
        self.station_combo.setCurrentIndex(self.station)
        self.btn_next.setEnabled(not self.is_last())

