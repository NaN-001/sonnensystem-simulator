"""N-Körper-Simulation des Sonnensystems auf Basis von REBOUND.

Konventionen
------------
* Länge AE, Zeit Tage, Massen als GM in AE^3/Tag^2 (REBOUND mit G = 1).
* Bezugssystem: baryzentrisch, Ekliptik J2000 (wie die Ephemeriden).
* ``t`` zählt Tage ab der Epoche des Szenarios (t = 0 bei der Epoche).
* Raumschiffe und eigene Körper ohne Masse sind Testteilchen: Sie werden
  angezogen, wirken aber nicht zurück.
* Reihenfolge der Teilchen: Standardkörper, dann (mit ``physics.moons``) die großen Monde,
  dann die eigenen Körper. Mit Monden sind Jupiter bis Pluto die Planeten selbst (GM ohne die
  mitgerechneten Monde), sonst die Schwerpunkte ihrer Systeme.
* Relativität und Abplattung (``physics.relativity``/``oblateness``) wirken über
  ``physics.ExtraForces`` und zählen in ``energy`` mit.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import rebound

from .constants import AU_KM, iso_to_jd, jd_to_iso, mass_kg_to_internal
from .ephemeris import Ephemeris
from .forecast import guided_dv
from .integrators import IntegratorError, check_step_result, custom_integrators, get_integrator
from .physics import ExtraForces
from .scenario import CustomBody, Maneuver, Scenario

INTEGRATORS = {"IAS15": "ias15", "WHFAST": "whfast", "LEAPFROG": "leapfrog", "BS": "bs",
               "EULER": "none", "RK4": "none", "AB2": "none", "AB4": "none"}
# Lehrverfahren aus teaching.py: REBOUND dient dann nur als Zustandsspeicher ("none"),
# die Schritte rechnet NumPy (direkte Summation, keine Kollisionserkennung).
OWN_STEPPERS = {"EULER": "euler", "RK4": "rk4", "AB2": "ab2", "AB4": "ab4"}


class _FixedStep:
    """Verfahren mit fester Schrittweite ``dtDays``: die eingebauten und alle eigenen Integratoren
    (``nbody_core.integrators``). Verhält sich bei ``in`` wie eine Menge."""
    BUILTIN = frozenset({"WHFAST", "LEAPFROG", "EULER", "RK4", "AB2", "AB4"})

    def __contains__(self, typ) -> bool:
        return typ in self.BUILTIN or get_integrator(str(typ)) is not None

    def __iter__(self):
        return iter(sorted(self.BUILTIN) + [i.key for i in custom_integrators()])


FIXED_STEP = _FixedStep()


def known_integrator(typ: str) -> bool:
    return typ in INTEGRATORS or get_integrator(typ) is not None


def _rebound_name(typ: str) -> str:
    if typ in INTEGRATORS:
        return INTEGRATORS[typ]
    if get_integrator(typ) is not None:
        return "none"                    # eigener Integrator: REBOUND nur als Zustandsspeicher
    raise IntegratorError(f"Unbekannter Integrator {typ!r}; eingebaut: {', '.join(INTEGRATORS)}"
                          + (f"; eigene: {', '.join(i.key for i in custom_integrators())}"
                             if custom_integrators() else "; eigene Integratoren sind nicht angemeldet"))


def orbit_kwargs(init: dict, center_radius_au: float) -> dict:
    """Argumente für ``rebound.Simulation.add`` aus einer Anfangsbedingung „circularOrbit“
    oder „keplerElements“ (gemeinsam für Simulation und Bahnvorschau der Oberfläche).

    Hyperbeln bekommen die wahre Anomalie f statt M: REBOUND liefert für e > 1 und M = 0
    (Start im Perizentrum) NaN."""
    deg = math.radians
    if init["type"] == "circularOrbit":
        return {"a": center_radius_au + float(init["altitudeKm"]) / AU_KM, "e": 0.0,
                "inc": deg(init.get("inclinationDeg", 0.0)), "Omega": deg(init.get("ascendingNodeDeg", 0.0)),
                "theta": deg(init.get("longitudeDeg", 0.0))}
    a, e = float(init["aAu"]), float(init["e"])
    out = {"a": a, "e": e, "inc": deg(init.get("incDeg", 0.0)), "Omega": deg(init.get("OmegaDeg", 0.0)),
           "omega": deg(init.get("omegaDeg", 0.0))}
    M = deg(init.get("MDeg", 0.0))
    if e > 1.0:
        F = math.asinh(M / e) if M else 0.0                       # Newton für e·sinh F − F = M
        for _ in range(100):
            dF = (e * math.sinh(F) - F - M) / (e * math.cosh(F) - 1.0)
            F -= dF
            if abs(dF) < 1e-14:
                break
        out["f"] = 2.0 * math.atan(math.sqrt((e + 1) / (e - 1)) * math.tanh(F / 2))
    else:
        out["M"] = M
    return out


def orbit_state(init: dict, center_gm: float, center_radius_au: float, m: float = 0.0,
                center: str | None = None) -> np.ndarray:
    """Zustand (AE, AE/Tag) relativ zum Zentralkörper aus „circularOrbit“ oder „keplerElements“.

    Neigung und Knoten beziehen sich auf die Ekliptik, mit ``init["reference"] == "equator"`` auf den
    Äquator des Zentralkörpers ``center`` (Erde: Knoten = Rektaszension des aufsteigenden Knotens).
    μ = GM_Zentrum + GM_Körper wie bei ``rebound.Simulation.add(primary=…)``."""
    from .ephemeris import MOON_PLANET
    from .physics import equator_frame

    s = rebound.Simulation()
    s.G = 1.0
    s.add(m=center_gm)
    s.add(primary=s.particles[0], m=m, **orbit_kwargs(init, center_radius_au))
    p = s.particles[1]
    rel = np.array([p.x, p.y, p.z, p.vx, p.vy, p.vz])
    if init.get("reference", "ecliptic") == "equator":
        frame = equator_frame(center or "", MOON_PLANET.get(center or ""))
        if frame is None:
            raise ValueError(f"Für {center!r} ist kein Äquator bekannt")
        rel = np.concatenate([frame @ rel[:3], frame @ rel[3:]])
    return rel


class CollisionError(RuntimeError):
    def __init__(self, t: float, pairs: list[tuple[str, str]]):
        self.t = t
        self.pairs = pairs
        names = ", ".join(f"{a}–{b}" for a, b in pairs) or "unbekannt"
        super().__init__(f"Kollision bei t = {t:.6f} Tagen: {names}")


@dataclass
class _ScheduledManeuver:
    t: float                     # Tage ab Epoche
    maneuver: Maneuver
    center: str
    done: bool = False


class SolarSystemSimulation:
    def __init__(self, scenario: Scenario, ephemeris: Ephemeris | None = None):
        self.scenario = scenario.validate()
        self.ephemeris = ephemeris or Ephemeris.load()
        self.epoch_jd = scenario.epoch_jd
        if not self.ephemeris.covers(self.epoch_jd):
            raise ValueError(f"Epoche {scenario.epoch} liegt außerhalb der Ephemeriden")
        self.sim = self._build()
        self._maneuvers = self._schedule()
        self.delta_v_used_kms: dict[str, float] = {b.id: 0.0 for b in scenario.custom_bodies}
        self._reset_counters()

    def _reset_counters(self) -> None:
        #: Zahl der Kraftauswertungen (je eine für alle Körper). Lehr- und eigene Verfahren zählen
        #: immer, REBOUND-Verfahren erst nach ``count_force_evaluations()``.
        self.force_evaluations = 0
        self._memory: dict = {}                   # Gedächtnis der Mehrschrittverfahren
        self._memory_state: tuple | None = None   # (t, h, pos, vel) am Ende des letzten Schritts

    # ------------------------------------------------------------------ Aufbau
    def _build(self) -> rebound.Simulation:
        eph, sc = self.ephemeris, self.scenario
        sim = rebound.Simulation()
        sim.G = 1.0
        typ = sc.integrator.get("type", "IAS15").upper()
        sim.integrator = _rebound_name(typ)
        if typ in FIXED_STEP or typ == "BS":
            sim.dt = float(sc.integrator.get("dtDays", 1.0))
        sim.collision = "direct"
        sim.collision_resolve = "halt"

        # Standardkörper (und ggf. die großen Monde) an der nächstgelegenen Ephemeriden-Epoche
        # einsetzen ...
        idx = eph.nearest_index(self.epoch_jd)
        sim.t = eph.epochs[idx] - self.epoch_jd
        moons = [m for m in sc.moons if m in eph.moons]
        for name in sc.standard_bodies:
            group = [m for m in moons if eph.moons[m].planet == name]
            if group and eph.has_center(name):          # Planet selbst statt Systemschwerpunkt
                state = eph.state(f"{name}:center", idx)
                gm = eph.bodies[name].gm - sum(eph.moons[m].gm for m in group)
            else:
                state, gm = eph.state(name, idx), eph.bodies[name].gm
            x, y, z, vx, vy, vz = state
            sim.add(m=gm, x=x, y=y, z=z, vx=vx, vy=vy, vz=vz, r=eph.bodies[name].radius, name=name)
        for name in moons:
            x, y, z, vx, vy, vz = eph.state(name, idx)
            sim.add(m=eph.moons[name].gm, x=x, y=y, z=z, vx=vx, vy=vy, vz=vz, r=eph.moons[name].radius, name=name)
        self.forces = ExtraForces([p.name for p in sim.particles], sc.uses("relativity"), sc.uses("oblateness"))
        self.forces.attach(sim)
        # ... und bis zur Epoche des Szenarios integrieren.
        if sim.t != 0.0:
            sim.integrate(0.0, exact_finish_time=1)
        sim.t = 0.0

        # Eigene Körper: massive zuerst, danach die Testteilchen.
        massive = [b for b in sc.custom_bodies if b.massive]
        massless = [b for b in sc.custom_bodies if not b.massive]
        for b in massive:
            self._add_custom(sim, b)
        if massless:
            sim.N_active = sim.N
            sim.testparticle_type = 0
            for b in massless:
                self._add_custom(sim, b)
        return sim

    @staticmethod
    def _add_custom(sim: rebound.Simulation, b: CustomBody) -> None:
        init = b.init
        m = mass_kg_to_internal(b.mass_kg)
        r = b.radius_km / AU_KM
        kind = init["type"]
        if kind == "stateVector":
            pos = np.asarray(init["positionAu"], dtype=float)
            vel = np.asarray(init["velocityAuPerDay"], dtype=float)
            if b.center != "Barycenter":
                c = sim.particles[b.center]
                pos = pos + np.array(c.xyz)
                vel = vel + np.array(c.vxyz)
            sim.add(m=m, x=pos[0], y=pos[1], z=pos[2], vx=vel[0], vy=vel[1], vz=vel[2], r=r, name=b.id)
            return
        c = sim.particles[b.center]
        rel = orbit_state(init, c.m, c.r, m, b.center)
        sim.add(m=m, r=r, name=b.id, x=c.x + rel[0], y=c.y + rel[1], z=c.z + rel[2],
                vx=c.vx + rel[3], vy=c.vy + rel[4], vz=c.vz + rel[5])

    def _schedule(self) -> list[_ScheduledManeuver]:
        by_id = {b.id: b for b in self.scenario.custom_bodies}
        items = [
            _ScheduledManeuver(
                t=iso_to_jd(m.time) - self.epoch_jd,
                maneuver=m,
                center=m.center or (by_id[m.body].center if by_id[m.body].center != "Barycenter" else "Sun"),
            )
            for m in self.scenario.maneuvers
        ]
        return sorted(items, key=lambda s: s.t)

    # --------------------------------------------------------------- Zugriffe
    @property
    def t(self) -> float:
        """Tage seit der Epoche des Szenarios."""
        return self.sim.t

    @property
    def jd(self) -> float:
        return self.epoch_jd + self.sim.t

    @property
    def date(self) -> str:
        return jd_to_iso(self.jd)

    @property
    def names(self) -> list[str]:
        return [p.name for p in self.sim.particles]

    def state(self, name: str) -> np.ndarray:
        p = self.sim.particles[name]
        return np.array([p.x, p.y, p.z, p.vx, p.vy, p.vz])

    def positions(self) -> np.ndarray:
        """Positionen aller Körper als (N, 3)-Array in AE."""
        return np.array([p.xyz for p in self.sim.particles])

    def distance(self, a: str, b: str) -> float:
        pa, pb = self.sim.particles[a], self.sim.particles[b]
        return math.dist(pa.xyz, pb.xyz)

    def orbital_elements(self, body: str, center: str):
        """Oskulierende Bahnelemente von ``body`` relativ zu ``center``
        (``kepler.OrbitalElements``; μ = GM_center + GM_body)."""
        from .kepler import elements_from_state

        b, c = self.sim.particles[body], self.sim.particles[center]
        rel = np.array([b.x - c.x, b.y - c.y, b.z - c.z, b.vx - c.vx, b.vy - c.vy, b.vz - c.vz])
        return elements_from_state(rel, c.m + b.m)

    def energy(self) -> float:
        """Gesamtenergie (in Einheiten mit G = 1; nur Verhältnisse sind aussagekräftig), samt der
        Energieanteile von Relativität und Abplattung."""
        e = self.sim.energy()
        if self.forces.active:
            ps = self.sim.particles
            pos = np.array([p.xyz for p in ps])
            vel = np.array([p.vxyz for p in ps])
            gm = np.array([p.m for p in ps])
            e += self.forces.energy(pos, vel, gm)
        return e

    # ---------------------------------------------------------- Zeitentwicklung
    @property
    def integrator(self) -> tuple[str, float | None]:
        """(Typ, Schrittweite in Tagen oder None bei adaptiven Verfahren)."""
        typ = self.scenario.integrator.get("type", "IAS15").upper()
        return typ, (float(self.sim.dt) if typ in FIXED_STEP else None)

    def set_integrator(self, typ: str, dt_days: float | None = None) -> None:
        """Wechselt den Integrator im laufenden Betrieb (Zustand bleibt erhalten).

        Die Einstellung wird auch ins Szenario übernommen (Neustart/Speichern).
        """
        typ = typ.upper()
        self.sim.integrator = _rebound_name(typ)
        self._memory_state = None                   # Mehrschrittverfahren laufen neu an
        cfg: dict[str, Any] = {"type": typ}
        if typ in FIXED_STEP:
            dt = float(dt_days if dt_days is not None else self.scenario.integrator.get("dtDays", 1.0))
            if dt <= 0:
                raise ValueError("Schrittweite muss positiv sein")
            self.sim.dt = dt
            cfg["dtDays"] = dt
        self.scenario.integrator = cfg

    def clone(self, integrator: dict | None = None) -> "SolarSystemSimulation":
        """Unabhängige Kopie im jetzigen Zustand (gleiche Zeit, gleiche Manöver samt
        Erledigt-Status), wahlweise mit anderem Integrator, z. B. ``{"type": "EULER",
        "dtDays": 1.0}``. Grundlage des Integratorvergleichs: gleiche Anfangsdaten."""
        from .forecast import copy_simulation

        new = object.__new__(SolarSystemSimulation)
        cfg = dict(integrator if integrator is not None else self.scenario.integrator)
        new.scenario = dataclasses.replace(self.scenario, integrator=cfg)
        new.ephemeris = self.ephemeris
        new.epoch_jd = self.epoch_jd
        new.sim = copy_simulation(self.sim)
        new.forces = self.forces
        new._maneuvers = [dataclasses.replace(s) for s in self._maneuvers]
        new.delta_v_used_kms = dict(self.delta_v_used_kms)
        new._reset_counters()
        new.set_integrator(cfg.get("type", "IAS15"), cfg.get("dtDays"))
        return new

    def integrate_to(self, t: float, exact: bool = True) -> None:
        """Integriert bis t (Tage ab Epoche) und führt fällige Manöver aus.

        Rückwärts darf nur integriert werden, solange kein bereits
        ausgeführtes Manöver übersprungen würde. Mit ``exact=False`` dürfen
        Verfahren mit fester Schrittweite über t hinaus rechnen (volle Schritte,
        nötig für die Animation); Manöver werden trotzdem exakt getroffen.
        """
        if t >= self.sim.t:
            for s in self._maneuvers:
                if not s.done and self.sim.t <= s.t <= t:
                    self._integrate(s.t)
                    m = s.maneuver
                    self.apply_impulse(m.body, s.center, guided_dv(self.sim, m.body, s.center, m.delta_v_kms, m.guidance))
                    s.done = True
            # Volle Schritte dürfen nicht über ein noch ausstehendes Manöver hinausschießen – es würde
            # sonst übersprungen. Dann diesmal genau bei t anhalten.
            if not exact and any(not s.done and t < s.t <= t + abs(self.sim.dt) for s in self._maneuvers):
                exact = True
        elif any(s.done and s.t > t for s in self._maneuvers):
            raise NotImplementedError("Rückwärtsrechnung über ausgeführte Manöver hinweg ist nicht möglich")
        self._integrate(t, exact)

    def _integrate(self, t: float, exact: bool = True) -> None:
        typ = self.scenario.integrator.get("type", "IAS15").upper()
        if typ in OWN_STEPPERS or get_integrator(typ) is not None:
            self._integrate_own(typ, t, exact)
            return
        try:
            self.sim.integrate(t, exact_finish_time=1 if exact else 0)
        except rebound.Collision:
            raise CollisionError(self.sim.t, self._overlapping_pairs()) from None

    def _integrate_own(self, typ: str, t: float, exact: bool) -> None:
        """Feste Schritte mit einem Lehrverfahren (Euler, RK4, AB2, AB4) aus ``teaching`` oder einem
        eigenen Integrator (``nbody_core.integrators``)."""
        from .teaching import MULTISTEP, STEPPERS, accelerations

        sim = self.sim
        if t == sim.t:
            return
        direction = 1.0 if t > sim.t else -1.0
        h = direction * abs(float(sim.dt))
        ps = sim.particles
        n = sim.N
        pos = np.array([ps[i].xyz for i in range(n)])
        vel = np.array([ps[i].vxyz for i in range(n)])
        gm = np.array([ps[i].m for i in range(n)])
        extra = self.forces.accelerations if self.forces.active else None

        def acc(p, g, v=None):
            self.force_evaluations += 1
            a = accelerations(p, g)
            return a + extra(p, g, v) if extra is not None else a

        custom = get_integrator(typ) if typ not in OWN_STEPPERS else None
        step = custom.step if custom else STEPPERS[OWN_STEPPERS[typ]]
        multistep = custom.multistep if custom else OWN_STEPPERS[typ] in MULTISTEP
        if multistep:
            # Gedächtnis nur behalten, wenn der Zustand noch genau der am Ende des letzten Schritts ist
            # (sonst: Manöver, Sprung, Körper verändert, anderer Integrator …)
            st = self._memory_state
            if (st is None or st[0] != sim.t or st[1] != h or st[2].shape != pos.shape
                    or not np.array_equal(st[2], pos) or not np.array_equal(st[3], vel)):
                self._memory = {}
        now = sim.t
        last_h = h
        while (t - now) * direction > 1e-12:
            hh = h
            if exact and (t - now - h) * direction < 0:          # letzten Schritt kürzen
                hh = t - now
            if multistep and hh != last_h:
                self._memory = {}
            last_h = hh
            if custom is None:
                if multistep:
                    pos, vel = step(pos, vel, gm, hh, acc=acc, memory=self._memory)
                else:
                    pos, vel = step(pos, vel, gm, hh, acc=acc)
            else:
                try:
                    if multistep:
                        result = step(pos.copy(), vel.copy(), gm.copy(), hh, acc, self._memory)
                    else:
                        result = step(pos.copy(), vel.copy(), gm.copy(), hh, acc)
                except Exception as e:
                    raise IntegratorError(f"{typ}: {type(e).__name__}: {e}") from e
                pos, vel = check_step_result(typ, result, n)
            now += hh
        for i in range(n):
            ps[i].xyz = pos[i]
            ps[i].vxyz = vel[i]
        sim.t = now
        if multistep:
            self._memory_state = (now, last_h, np.array([p.xyz for p in ps]), np.array([p.vxyz for p in ps]))

    def count_force_evaluations(self) -> None:
        """Kraftauswertungen auch bei den REBOUND-Verfahren zählen (``force_evaluations``), über einen
        Rückruf in ``additional_forces`` – etwas langsamer, deshalb nur auf Wunsch (Integratorvergleich)."""
        from .physics import attach_counter

        attach_counter(self.sim, self)

    def angular_momentum(self) -> np.ndarray:
        """Gesamtdrehimpuls Σ m r × v (mit GM als Masse, G = 1), Vektor (3,). Abplattung überträgt
        Drehimpuls auf die (nicht modellierte) Eigendrehung der Körper; dann ist er nicht streng erhalten."""
        ps = self.sim.particles
        pos = np.array([p.xyz for p in ps])
        vel = np.array([p.vxyz for p in ps])
        gm = np.array([p.m for p in ps])
        return np.sum(gm[:, None] * np.cross(pos, vel), axis=0)

    def _overlapping_pairs(self) -> list[tuple[str, str]]:
        ps = list(self.sim.particles)
        out = []
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                if math.dist(ps[i].xyz, ps[j].xyz) <= ps[i].r + ps[j].r:
                    out.append((ps[i].name, ps[j].name))
        return out

    def apply_impulse(self, body: str, center: str, dv_kms: tuple[float, float, float]) -> None:
        """Impulsives Manöver: dv_kms = (prograd, radial, normal) in km/s,
        bezogen auf die Bewegung relativ zum Zentralkörper ``center``."""
        from .forecast import apply_impulse

        apply_impulse(self.sim, body, center, dv_kms)
        self.delta_v_used_kms[body] = self.delta_v_used_kms.get(body, 0.0) + float(np.linalg.norm(dv_kms))

    def replace_maneuvers(self, maneuvers: list[Maneuver]) -> bool:
        """Übernimmt geänderte Manöver in die laufende Simulation, ohne neu zu rechnen.

        Möglich, solange die Vergangenheit gleich bleibt: Alle schon ausgeführten Manöver
        müssen unverändert erhalten sein, und neue oder geänderte dürfen nicht vor dem
        aktuellen Zeitpunkt liegen. Sonst ``False`` – dann muss der Aufrufer am Startdatum
        neu aufbauen und bis jetzt rechnen."""
        from collections import Counter

        scenario = dataclasses.replace(self.scenario, maneuvers=list(maneuvers)).validate()
        old, self.scenario = self.scenario, scenario
        new = self._schedule()

        def key(s: _ScheduledManeuver):
            m = s.maneuver
            return m.body, round(s.t, 9), tuple(float(x) for x in m.delta_v_kms), s.center

        done = Counter(key(s) for s in self._maneuvers if s.done)
        for s in new:
            if done[key(s)] > 0:
                done[key(s)] -= 1
                s.done = True
            elif s.t < self.sim.t - 1e-12:
                self.scenario = old
                return False
        if +done:                                   # ausgeführtes Manöver entfernt oder geändert
            self.scenario = old
            return False
        self._maneuvers = new
        return True

    def snapshot(self, name: str | None = None) -> Scenario:
        """Aktueller Zustand als neues Szenario (Startdatum = jetzt, auf die Sekunde gerundet).

        Standardkörper kommen beim Laden wieder aus den Ephemeriden. Eigene Körper werden
        deshalb als Zustandsvektor relativ zu dem Standardkörper gespeichert, der sie am
        stärksten anzieht (Raumschiff in der Erdumlaufbahn: Erde) – so bleiben sie an ihm,
        auch wenn die gerechneten Planetenorte minimal von DE440 abweichen. Noch nicht
        ausgeführte Manöver bleiben erhalten; der verbrauchte Treibstoff wird abgezogen."""
        from .forecast import copy_simulation
        from .rocket import propellant_used

        epoch = jd_to_iso(self.jd)
        t_new = iso_to_jd(epoch) - self.epoch_jd
        s = copy_simulation(self.sim)
        if abs(t_new - s.t) > 0:                          # ≤ 0,5 s bis zur vollen Sekunde
            s.integrator = "ias15"
            s.dt = math.copysign(1e-5, t_new - s.t)
            s.integrate(t_new, exact_finish_time=1)
        ps = s.particles
        std = [n for n in self.scenario.body_names if n in self.names]
        bodies = []
        for b in self.scenario.custom_bodies:
            p = ps[b.id]
            center = max(std, key=lambda n: ps[n].m / max(math.dist(ps[n].xyz, p.xyz) ** 2, 1e-300))
            c = ps[center]
            init = {"type": "stateVector", "center": center,
                    "positionAu": [p.x - c.x, p.y - c.y, p.z - c.z],
                    "velocityAuPerDay": [p.vx - c.vx, p.vy - c.vy, p.vz - c.vz]}
            extra: dict[str, Any] = {}
            if b.kind == "spacecraft" and b.dry_mass_kg and b.isp_s and b.fuel_kg is not None:
                used = propellant_used(self.delta_v_used_kms.get(b.id, 0.0), b.dry_mass_kg, b.fuel_kg, b.isp_s)
                extra["fuel_kg"] = max(0.0, b.fuel_kg - used)
            bodies.append(dataclasses.replace(b, init=init, **extra))
        pending = [m.maneuver for m in self._maneuvers if not m.done and m.t >= t_new]
        return dataclasses.replace(
            self.scenario, epoch=epoch, custom_bodies=bodies, maneuvers=pending,
            name=name or f"{self.scenario.name or 'Szenario'} – Stand {epoch[:16].replace('T', ' ')}",
            integrator=dict(self.scenario.integrator), view=dict(self.scenario.view)).validate()

    def pending_burns(self, maneuvers: list[Maneuver] | None = None):
        """Noch nicht ausgeführte Manöver als ``forecast.PlannedBurn`` (ab jetzt).

        Mit ``maneuvers`` wird statt des Szenarios diese Liste verplant (Entwürfe der
        Oberfläche, z. B. beim Verschieben auf der Zeitleiste); bereits ausgeführte
        Manöver vor dem aktuellen Zeitpunkt zählen dann nicht."""
        from .forecast import PlannedBurn

        if maneuvers is None:
            items = [(s.t, s.maneuver, s.center) for s in self._maneuvers if not s.done]
        else:
            by_id = {b.id: b for b in self.scenario.custom_bodies}
            items = [(iso_to_jd(m.time) - self.epoch_jd, m,
                      m.center or (by_id[m.body].center if m.body in by_id and by_id[m.body].center != "Barycenter"
                                   else "Sun"))
                     for m in maneuvers]
        return [PlannedBurn(t, m.body, c, tuple(m.delta_v_kms), m.guidance) for t, m, c in items
                if t >= self.sim.t - 1e-12]

    def forecast(self, body: str, days: float, maneuvers: list[Maneuver] | None = None, **kwargs):
        """Vorhersage ab jetzt über ``days`` Tage mit allen geplanten Manövern
        (siehe ``forecast.forecast``); die Simulation selbst bleibt unverändert."""
        from .forecast import forecast

        return forecast(self.sim, body, self.pending_burns(maneuvers), self.sim.t + days, **kwargs)

    def forecast_job(self, body: str, days: float, maneuvers: list[Maneuver] | None = None, **kwargs):
        """Wie ``forecast``, aber zweigeteilt für einen Hintergrund-Thread: Die Kopie entsteht
        sofort (im Thread, der die Simulation besitzt); die zurückgegebene Funktion rechnet
        sie ohne weiteren Zugriff auf diese Simulation."""
        from .forecast import copy_simulation, forecast

        sim = copy_simulation(self.sim)
        burns = self.pending_burns(maneuvers)
        t_end = self.sim.t + days
        return lambda: forecast(sim, body, burns, t_end, copy=False, **kwargs)

    def closest_approach(self, body: str, target: str, t_end: float, dt: float = 1.0,
                         xtol: float = 1e-6) -> tuple[float, float]:
        """Nächste Annäherung von ``body`` an ``target`` zwischen jetzt und ``t_end``.

        Erst grob im Raster ``dt`` (Tage), dann fein per Brent-Verfahren.
        Gibt (Zeitpunkt in Tagen ab Epoche, Abstand in AE) zurück; die
        Simulation steht danach in der Regel auf diesem Zeitpunkt. Fällige
        Manöver im Intervall werden ausgeführt (das Raster läuft über
        ``integrate_to``). Liegt das Minimum vor einem dabei ausgeführten
        Manöver, wird der Rasterwert zurückgegeben und die Simulation bleibt
        bei ``t_end`` (Rückwärtsrechnen über Manöver ist nicht möglich).
        """
        from scipy.optimize import minimize_scalar

        t_start = self.sim.t
        best_d, best_t = math.inf, t_start
        for t in np.arange(t_start, t_end + 0.5 * dt, dt):
            self.integrate_to(min(t, t_end))
            d = self.distance(body, target)
            if d < best_d:
                best_d, best_t = d, self.sim.t
        last_burn = max((s.t for s in self._maneuvers if s.done), default=-math.inf)
        if best_t < last_burn:
            return best_t, best_d
        lo = max(best_t - dt, t_start, last_burn)
        hi = min(best_t + dt, t_end)

        def f(t: float) -> float:
            self.integrate_to(t)
            return self.distance(body, target)

        res = minimize_scalar(f, bounds=(lo, hi), method="bounded", options={"xatol": xtol})
        if res.fun > best_d:            # Randfall: Rasterpunkt war schon das Minimum
            self.integrate_to(best_t)
            return best_t, best_d
        self.integrate_to(res.x)
        return float(res.x), float(res.fun)

    def predict(self, body: str, days: float, samples: int = 400) -> np.ndarray:
        """Vorhersagebahn eines Körpers (Kopie der Simulation, ohne weitere Manöver).

        Gibt ein (samples, 3)-Array baryzentrischer Positionen zurück.
        """
        from .forecast import copy_simulation

        sim = copy_simulation(self.sim)
        out = np.empty((samples, 3))
        for k, t in enumerate(np.linspace(sim.t, sim.t + days, samples)):
            sim.integrate(t, exact_finish_time=1)
            out[k] = sim.particles[body].xyz
        return out
