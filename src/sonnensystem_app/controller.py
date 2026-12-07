"""Simulations-Thread: rechnet unabhängig von der Oberfläche und stellt Schnappschüsse bereit.

REBOUND wird über ctypes aufgerufen; ctypes gibt während des C-Aufrufs die GIL frei,
sodass die Oberfläche flüssig bleibt, während der Thread integriert.
"""
from __future__ import annotations

import dataclasses
import queue
import threading
from concurrent.futures import ThreadPoolExecutor
import time
from dataclasses import dataclass, field

import numpy as np

from nbody_core import CollisionError, Scenario, SolarSystemSimulation
from nbody_core.comparison import IntegratorComparison, RunConfig, RunHistory
from nbody_core.simulation import FIXED_STEP
from nbody_core.ephemeris import MOON_PLANET, Ephemeris
from nbody_core.integrators import IntegratorError

from . import comets as cometmod
from . import satellites as satmod
from .i18n import tr

RATE_PRESETS = [                      # (Beschriftung, Tage pro Sekunde)
    ("1 s/s (Echtzeit)", 1 / 86400),
    ("1 min/s", 1 / 1440),
    ("1 h/s", 1 / 24),
    ("6 h/s", 0.25),
    ("1 Tag/s", 1.0),
    ("1 Woche/s", 7.0),
    ("1 Monat/s", 30.0),
    ("3 Monate/s", 91.3),
    ("1 Jahr/s", 365.25),
]
DEFAULT_RATE_INDEX = 5


@dataclass
class Snapshot:
    t: float                          # Tage ab Epoche
    date: str
    jd: float                         # Julianisches Datum (TDB)
    names: list[str]
    kinds: list[str]                  # "star", "planet", "moon", "dwarf", "spacecraft", …
    state: np.ndarray                 # (N, 6) baryzentrisch, AE und AE/Tag
    gm: np.ndarray                    # (N,)  AE³/Tag²
    radius: np.ndarray                # (N,)  AE
    energy_error: float
    delta_v_used: dict[str, float]
    maneuvers_done: list[bool]
    running: bool
    direction: int
    rate: float                       # gewünscht, Tage/s
    effective_rate: float             # erreicht, Tage/s
    generation: int                   # steigt bei Neuladen/Sprung (Spuren verwerfen)
    not_launched: set = field(default_factory=set)   # Körper mit geplanten, aber noch keinem ausgeführten Manöver
    alert: str = ""                   # Meldung, die die Oberfläche als Hinweisfenster zeigen soll
    alert_id: int = 0                 # steigt mit jeder neuen Meldung
    integrator: str = "IAS15"
    dt: float | None = None           # Schrittweite in Tagen (nur feste Schrittweite)
    message: str = ""
    parents: dict = field(default_factory=dict)      # Mond -> Planet (kinematisch oder echter Körper)
    real_moons: set = field(default_factory=set)     # Monde, die als echte Körper mitgerechnet werden
    comparison: ComparisonView | None = None
    # Geisterkörper (Szenario-Ansicht „ghosts“): Name -> (Ort (3,), Bahnstück (k, 3)) im Bezugssystem der
    # Simulation – die ungestörte Bahn aus den Ephemeriden, an die gerechnete Sonne geheftet
    ghosts: dict = field(default_factory=dict)


# Zwergplaneten nach IAU (Ceres, Pluto, Eris, Haumea, Makemake) und die großen Kandidaten Gonggong und
# Quaoar; Vesta, Pallas, Hygiea und Interamnia als Asteroiden (Hygiea ist ein Kandidat, hier Asteroid).
STANDARD_KINDS = {"Sun": "star", "Moon": "moon", "Pluto": "dwarf",
                  **{n: "dwarf" for n in ("Ceres", "Eris", "Haumea", "Makemake", "Gonggong", "Quaoar")},
                  **{n: "asteroid" for n in ("Vesta", "Pallas", "Hygiea", "Interamnia")}}
COMPARISON_HISTORY_S = 0.1            # Verlauf des Integratorvergleichs höchstens 10× je Sekunde kopieren


@dataclass
class ComparisonView:
    """Integratorvergleich für die Oberfläche (Teil des Schnappschusses)."""
    names: list[str]                  # Körper der Läufe (ohne kinematische Monde)
    labels: list[str]
    positions: list[np.ndarray]       # je Lauf (N, 3) baryzentrisch, AE
    energy_error: list[float]
    deviation_km: list[np.ndarray]    # je Lauf (N,)
    errors: list[str]
    histories: list[RunHistory]
    version: int                      # steigt, wenn ``histories`` neu kopiert wurden
    started: int                      # steigt bei jedem (Neu-)Start des Vergleichs
    reference: np.ndarray | None = None   # (N, 3) Orte der IAS15-Referenz (für die 3D-Ansicht)
    angmom_error: list[float] = field(default_factory=list)  # |ΔL/L₀| je Lauf
    evaluations: list[int] = field(default_factory=list)     # Kraftauswertungen je Lauf


@dataclass
class _Command:
    kind: str
    value: object = None


class SimulationController:
    """Besitzt die Simulation und den Rechen-Thread. Thread-sicher über eine Befehlswarteschlange."""

    def __init__(self, ephemeris: Ephemeris | None = None, satellites: list | None = None, comets=False):
        self.ephemeris = ephemeris or Ephemeris.load()
        # Große Planetenmonde: kinematisch um den Systemschwerpunkt (siehe satellites.py)
        self.satellites = satmod.load() if satellites is None else satellites
        # Periodische Kometen: kinematisch auf Keplerbahnen nach Horizons-Elementen (siehe comets.py)
        self.comets = cometmod.load() if comets is False else comets
        self._commands: "queue.Queue[_Command]" = queue.Queue()
        self._lock = threading.Lock()
        self._snapshot: Snapshot | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.scenario: Scenario | None = None
        # Vorhersagen rechnet ein eigener Thread an einer Kopie (nur die jeweils neueste Anfrage)
        self._fc_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Vorhersage")
        self._fc_request = 0
        self._fc_result: tuple[int, object] | None = None

    # ------------------------------------------------------------ Steuerung (GUI-Thread)
    def start(self, scenario: Scenario) -> None:
        self.load(scenario)
        self._thread = threading.Thread(target=self._run, name="Simulation", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        self._fc_request += 1                            # wartende Vorhersagen verwerfen
        if self._thread:
            self._thread.join(timeout=2.0)
        self._fc_pool.shutdown(wait=False, cancel_futures=True)

    def load(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self._commands.put(_Command("load", scenario))

    def set_running(self, running: bool) -> None:
        self._commands.put(_Command("run", bool(running)))

    def set_rate(self, days_per_second: float) -> None:
        self._commands.put(_Command("rate", float(days_per_second)))

    def set_direction(self, direction: int) -> None:
        self._commands.put(_Command("direction", 1 if direction >= 0 else -1))

    def set_integrator(self, typ: str, dt_days: float | None = None) -> None:
        self._commands.put(_Command("integrator", (typ, dt_days)))

    def set_comparison(self, configs: list[RunConfig] | None) -> None:
        """Integratorvergleich ab dem jetzigen Zustand starten (Liste der Läufe) oder beenden (None).
        Nach Sprung, Neuladen, Richtungswechsel oder geänderten Manövern startet er neu."""
        self._commands.put(_Command("compare", list(configs) if configs else None))

    def jump_to(self, t_days: float) -> None:
        self._commands.put(_Command("jump", float(t_days)))

    def set_maneuvers(self, scenario: Scenario) -> None:
        """Geänderte Manöver übernehmen (ohne Neustart, wenn die Vergangenheit gleich bleibt)."""
        self.scenario = scenario
        self._commands.put(_Command("maneuvers", scenario))

    def set_physics(self, scenario: Scenario) -> None:
        """Geänderte Physik (Monde, Relativität, Abplattung) übernehmen: die Simulation wird mit
        der neuen Physik vom Startdatum bis zur jetzigen Zeit neu gerechnet."""
        self.scenario = scenario
        self._commands.put(_Command("physics", scenario))

    def snapshot_scenario(self, name: str | None = None, timeout: float = 10.0):
        """Aktueller Zustand als neues Szenario (``SolarSystemSimulation.snapshot``), im Rechen-Thread
        erzeugt. Rückgabe: Scenario oder Fehlertext."""
        box: dict = {"done": threading.Event()}
        self._commands.put(_Command("snapshot", (name, box)))
        if not box["done"].wait(timeout):
            return tr("Zeitüberschreitung beim Abfragen des Zustands")
        return box["result"]

    def request_forecast(self, body: str, days: float, maneuvers: list | None = None) -> int:
        """Vorhersage ab dem aktuellen Zustand anfordern; ``maneuvers``: Entwurf statt der
        Manöver des Szenarios. Rückgabe: Kennung, das Ergebnis liefert ``latest_forecast``."""
        self._fc_request += 1
        self._commands.put(_Command("forecast", (self._fc_request, body, float(days), maneuvers)))
        return self._fc_request

    def latest_forecast(self) -> tuple[int, object] | None:
        """(Kennung der Anfrage, ``forecast.Forecast`` oder Fehlertext) der neuesten fertigen Vorhersage."""
        with self._lock:
            return self._fc_result

    def _run_forecast(self, req: int, job) -> None:
        if req != self._fc_request:                      # inzwischen neuer angefordert
            return
        try:
            result = job()
        except Exception as e:                           # Vorhersage darf die App nicht stören
            result = tr('Vorhersage fehlgeschlagen: {0}').format(e)
        with self._lock:
            if self._fc_result is None or req > self._fc_result[0]:
                self._fc_result = (req, result)

    def latest(self) -> Snapshot | None:
        with self._lock:
            return self._snapshot

    # ------------------------------------------------------------------- Thread
    def _run(self) -> None:
        sim: SolarSystemSimulation | None = None
        e0 = 1.0
        running, direction = False, 1
        rate = RATE_PRESETS[DEFAULT_RATE_INDEX][1]
        generation, message = 0, ""
        last = time.perf_counter()
        eff_rate = 0.0
        alert, alert_id = "", 0
        target = 0.0          # Sollzeit; bei fester Schrittweite darf sim.t ihr um < 1 Schritt vorauslaufen
        cmp_configs: list[RunConfig] | None = None
        cmp: IntegratorComparison | None = None
        cmp_generation, cmp_started, cmp_version = -1, 0, 0
        cmp_hist: list[RunHistory] = []
        cmp_hist_at = 0.0
        while not self._stop.is_set():
            # Befehle abarbeiten
            try:
                while True:
                    cmd = self._commands.get_nowait()
                    if cmd.kind == "load":
                        sim = SolarSystemSimulation(cmd.value, self.ephemeris)
                        e0 = sim.energy()
                        running, generation, message = False, generation + 1, tr("Szenario geladen")
                    elif cmd.kind == "run":
                        running = cmd.value
                        message = ""
                    elif cmd.kind == "rate":
                        rate = cmd.value
                    elif cmd.kind == "direction":
                        direction = cmd.value
                        generation += 1
                    elif cmd.kind == "integrator" and sim is not None:
                        try:
                            sim.set_integrator(*cmd.value)
                            typ, dt = sim.integrator
                            message = tr('Integrator: {0}').format(typ) + (tr(', Schritt {0:g} Tage').format(dt) if dt else "")
                        except ValueError as e:
                            message = str(e)
                    elif cmd.kind == "maneuvers" and sim is not None:
                        if not sim.replace_maneuvers(cmd.value.maneuvers):
                            t_now = sim.t                 # Vergangenheit geändert: neu aufbauen
                            sim = SolarSystemSimulation(dataclasses.replace(
                                cmd.value, integrator=dict(sim.scenario.integrator)), self.ephemeris)
                            e0 = sim.energy()
                            err = self._safe_integrate(sim, t_now)
                            if err:
                                running, alert, alert_id = False, err, alert_id + 1
                            generation += 1
                        cmp = None                        # Vergleich mit den neuen Manövern neu starten
                        message = tr("Manöver übernommen")
                    elif cmd.kind == "physics" and sim is not None:
                        t_now = sim.t
                        sim = SolarSystemSimulation(dataclasses.replace(
                            cmd.value, integrator=dict(sim.scenario.integrator)), self.ephemeris)
                        e0 = sim.energy()
                        err = self._safe_integrate(sim, t_now)
                        if err:
                            running, alert, alert_id = False, err, alert_id + 1
                        generation += 1
                        cmp = None
                        message = tr("Physik übernommen")
                    elif cmd.kind == "compare":
                        cmp_configs, cmp = cmd.value, None
                    elif cmd.kind == "snapshot":
                        name, box = cmd.value
                        try:
                            box["result"] = sim.snapshot(name) if sim is not None else tr("Keine Simulation geladen")
                        except Exception as e:
                            box["result"] = tr('Zustand nicht speicherbar: {0}').format(e)
                        box["done"].set()
                    elif cmd.kind == "forecast" and sim is not None:
                        req, body, days, drafts = cmd.value
                        if req == self._fc_request and body in sim.names:
                            try:
                                job = sim.forecast_job(body, days, drafts)
                            except Exception as e:
                                with self._lock:
                                    self._fc_result = (req, tr('Vorhersage fehlgeschlagen: {0}').format(e))
                            else:
                                self._fc_pool.submit(self._run_forecast, req, job)
                    elif cmd.kind == "jump" and sim is not None:
                        sim, err = self._jump(sim, cmd.value)
                        if err:
                            alert, alert_id = err, alert_id + 1
                        message = err or tr('Gesprungen zu {0}').format(sim.date.replace('T', ' ').replace('Z', ' TDB'))
                        generation += 1
            except queue.Empty:
                pass
            if sim is not None and not running:
                target = sim.t

            now = time.perf_counter()
            dt_wall = min(now - last, 0.1)
            last = now
            if sim is not None and running:
                t0 = sim.t
                exact = sim.integrator[0] not in FIXED_STEP       # feste Schritte nicht verkürzen
                if exact or abs(target - sim.t) > 10 * (sim.integrator[1] or 0) + rate:
                    target = sim.t                                # nach Wechsel/Sprung neu ansetzen
                target += direction * rate * dt_wall
                err = ""
                if (target - sim.t) * direction > 0:              # Sollzeit hat sim.t überholt
                    err = self._safe_integrate(sim, target, exact)
                if err:
                    running, message = False, err
                    alert, alert_id = err, alert_id + 1
                inst = abs(sim.t - t0) / dt_wall if dt_wall > 0 else 0.0
                alpha = min(1.0, dt_wall / 1.0)                   # Mittel über ≈ 1 s
                eff_rate += alpha * (inst - eff_rate)
            elif not running:
                eff_rate = 0.0

            # Integratorvergleich: neu starten oder auf die Zeit der Hauptsimulation nachziehen
            if sim is not None and cmp_configs:
                if cmp is None or cmp_generation != generation:
                    try:
                        cmp = IntegratorComparison.start(sim, cmp_configs)
                    except Exception as e:                 # z. B. ungültige Schrittweite
                        cmp_configs, cmp, message = None, None, tr('Vergleich nicht möglich: {0}').format(e)
                    else:
                        cmp_generation, cmp_started, cmp_hist_at = generation, cmp_started + 1, 0.0
                elif running:
                    cmp.advance(sim.t)
            elif cmp is not None:
                cmp = None

            if sim is not None:
                snap = self._make_snapshot(sim, e0, running, direction, rate, eff_rate, generation, message)
                add_satellites(snap, self.satellites)
                add_comets(snap, self.comets)
                if cmp is not None:
                    if now - cmp_hist_at >= COMPARISON_HISTORY_S or len(cmp_hist) != len(cmp.runs) \
                            or cmp_hist_at == 0.0:
                        cmp_hist = [r.history() for r in cmp.runs]
                        cmp_hist_at, cmp_version = now, cmp_version + 1
                    snap.comparison = ComparisonView(
                        names=list(cmp.names), labels=[r.label for r in cmp.runs],
                        positions=[r.sim.positions() for r in cmp.runs],
                        energy_error=[r.energy_error for r in cmp.runs],
                        deviation_km=[r.deviation_km.copy() for r in cmp.runs],
                        errors=[r.error for r in cmp.runs], histories=cmp_hist,
                        version=cmp_version, started=cmp_started,
                        reference=cmp.runs[0].ref.positions() if cmp.runs else None,
                        angmom_error=[r.angmom_error for r in cmp.runs],
                        evaluations=[r.evaluations for r in cmp.runs])
                snap.alert, snap.alert_id = alert, alert_id
                with self._lock:
                    self._snapshot = snap

            spent = time.perf_counter() - now
            time.sleep(max(0.0, 1 / 120 - spent))

    def _jump(self, sim: SolarSystemSimulation, t: float) -> tuple[SolarSystemSimulation, str]:
        """Springt nach t. Liegt t vor einem bereits ausgeführten Manöver, wird die
        Simulation am Startdatum neu aufgebaut und bis t gerechnet (Manöver werden
        dabei erneut ausgeführt)."""
        if any(m.done and m.t > t for m in sim._maneuvers):
            sim = SolarSystemSimulation(sim.scenario, self.ephemeris)   # Integratorwahl steckt im Szenario
        return sim, self._safe_integrate(sim, t)

    @staticmethod
    def _safe_integrate(sim: SolarSystemSimulation, t: float, exact: bool = True) -> str:
        try:
            sim.integrate_to(t, exact)
        except CollisionError as e:
            return str(e)
        except NotImplementedError:
            return (tr("Der Rückwärtslauf hält beim letzten ausgeführten Manöver an. "
                    "Frühere Zeitpunkte erreichen Sie über das Datumsfeld und „Springen“."))
        except IntegratorError as e:                     # Fehler in einem eigenen Integrator
            return tr('Eigener Integrator fehlerhaft: {0}').format(e)
        return ""

    @staticmethod
    def _make_snapshot(sim, e0, running, direction, rate, eff_rate, generation, message) -> Snapshot:
        ps = sim.sim.particles
        n = sim.sim.N
        state = np.empty((n, 6))
        gm = np.empty(n)
        radius = np.empty(n)
        names = []
        for i in range(n):
            p = ps[i]
            state[i] = (p.x, p.y, p.z, p.vx, p.vy, p.vz)
            gm[i] = p.m
            radius[i] = p.r
            names.append(p.name)
        custom = {b.id: b.kind for b in sim.scenario.custom_bodies}
        kinds = [custom.get(nm, "moon" if nm in MOON_PLANET else STANDARD_KINDS.get(nm, "planet"))
                 for nm in names]
        snap = Snapshot(
            t=sim.t, date=sim.date, jd=sim.jd, names=names, kinds=kinds, state=state, gm=gm, radius=radius,
            energy_error=abs(sim.energy() / e0 - 1.0) if e0 else 0.0,
            delta_v_used=dict(sim.delta_v_used_kms),
            maneuvers_done=[s.done for s in sim._maneuvers],
            not_launched={b for b in {s.maneuver.body for s in sim._maneuvers}
                          if not any(s.done for s in sim._maneuvers if s.maneuver.body == b)},
            running=running, direction=direction, rate=rate, effective_rate=eff_rate,
            generation=generation, integrator=sim.integrator[0], dt=sim.integrator[1], message=message,
        )
        for nm in names:                                  # große Monde als echte Körper
            if nm in MOON_PLANET and MOON_PLANET[nm] in names:
                snap.parents[nm] = MOON_PLANET[nm]
                snap.real_moons.add(nm)
        view = sim.scenario.view if isinstance(sim.scenario.view, dict) else {}
        if view.get("ghosts") and "Sun" in names:
            snap.ghosts = ghost_states(sim.ephemeris, [g for g in view["ghosts"] if g in names], sim.jd, sim.t,
                                       state[names.index("Sun"), :3])
        return snap


GHOST_TRACK_POINTS = 160


def ghost_states(eph: Ephemeris, names: list[str], jd: float, t: float, sun: np.ndarray) -> dict:
    """Ungestörte Orte der Körper ``names``: heliozentrisch aus den Ephemeriden (so, als gäbe es die
    eigenen Körper nicht), an die gerechnete Sonne ``sun`` geheftet – der Abstand zum echten Körper zeigt
    dann, wie weit ein Störer (etwa ein Schwarzes Loch) ihn von seiner Bahn gebracht hat. Dazu das
    Bahnstück seit dem Start (höchstens 85 % eines Umlaufs). Ohne Ephemeriden für ``jd``: nichts."""
    out = {}
    for name in names:
        helio = eph.interpolate(name, jd)
        sun_e = eph.interpolate("Sun", jd)
        if helio is None or sun_e is None:
            continue
        rel = helio - sun_e
        mu = eph.bodies["Sun"].gm
        a = 1.0 / (2.0 / np.linalg.norm(rel[:3]) - float(rel[3:] @ rel[3:]) / mu)
        period = 2.0 * np.pi * np.sqrt(a**3 / mu) if a > 0 else 365.25
        span = min(abs(t), 0.85 * period)
        track = None
        if span > 0:
            step = max(round(0.85 * period / GHOST_TRACK_POINTS, 1), 0.1)   # gerundet: festes Raster
            rel_track = _ghost_track(eph, name, jd, t, span, step)
            if rel_track is not None:
                track = sun + np.vstack([rel_track, rel[None, :3]])
        out[name] = (sun + rel[:3], track if track is not None else np.empty((0, 3)))
    return out


_GHOST_CACHE: dict = {}


def _ghost_track(eph: Ephemeris, name: str, jd: float, t: float, span: float, h: float):
    """Heliozentrisches Bahnstück von ``jd - span`` bis vor ``jd`` (Laufrichtung nach ``t``) auf einem
    festen Zeitraster der Weite ``h`` ab dem Start ``jd - t``. Die Rasterpunkte werden zwischengespeichert:
    sonst kostete jeder Schnappschuss Hunderte Kepler-Rechnungen, und die Oberfläche stockte."""
    if h <= 0:
        return None
    jd0, sgn = jd - t, 1.0 if t >= 0 else -1.0
    key = (id(eph), name, round(jd0, 6), round(h, 9))
    cache = _GHOST_CACHE.get(key)
    if cache is None:
        if len(_GHOST_CACHE) > 32:
            _GHOST_CACHE.clear()
        cache = _GHOST_CACHE[key] = {}
    k_end = int(np.floor((abs(t) - 1e-9) / h))                   # letzter Rasterpunkt vor jd
    k_start = int(np.ceil((abs(t) - span) / h - 1e-9))
    ks = range(max(k_start, 0), k_end + 1)
    missing = [k for k in ks if k not in cache]
    if missing:
        times = jd0 + sgn * h * np.asarray(missing, dtype=float)
        tr_b, tr_s = eph.interpolate(name, times), eph.interpolate("Sun", times)
        if tr_b is None or tr_s is None:
            return None
        for k, row in zip(missing, (tr_b - tr_s)[:, :3]):
            cache[k] = row
    if not ks:
        return np.empty((0, 3))
    return np.array([cache[k] for k in ks])


def add_comets(snap: Snapshot, comets) -> None:
    """Hängt die periodischen Kometen (Art "comet", masselos) an den Schnappschuss an."""
    if not comets or "Sun" not in snap.names:
        return
    sun = snap.state[snap.names.index("Sun")]
    states = comets.states(snap.jd) + sun
    snap.names.extend(comets.names)
    snap.kinds.extend(["comet"] * len(comets))
    snap.state = np.vstack([snap.state, states])
    snap.gm = np.concatenate([snap.gm, np.zeros(len(comets))])
    snap.radius = np.concatenate([snap.radius, cometmod.radius_au(comets.radius_km)])


def add_satellites(snap: Snapshot, sats: list) -> None:
    """Hängt die großen Monde an den Schnappschuss an.

    Ab Mars führt die N-Körper-Rechnung die Systemschwerpunkte (Planet + Monde). Planet und
    Monde werden massengewichtet um diesen Schwerpunkt verteilt; der Planet behält als GM
    die Gesamtmasse abzüglich der Monde."""
    if not sats:
        return
    by_planet: dict[str, list] = {}
    for s in sats:
        if s.planet in snap.names and s.name not in snap.names:
            by_planet.setdefault(s.planet, []).append(s)
    if not by_planet:
        return
    rows, gms, radii = [], [], []
    for planet, group in by_planet.items():
        i = snap.names.index(planet)
        planet_state, moon_states = satmod.place_system(snap.state[i], snap.gm[i], group, snap.jd)
        snap.state[i] = planet_state
        snap.gm[i] -= sum(s.gm for s in group)
        for s, st in zip(group, moon_states):
            snap.names.append(s.name)
            snap.kinds.append("moon")
            snap.parents[s.name] = planet
            rows.append(st)
            gms.append(s.gm)
            radii.append(s.radius)
    snap.state = np.vstack([snap.state, rows])
    snap.gm = np.concatenate([snap.gm, gms])
    snap.radius = np.concatenate([snap.radius, radii])
