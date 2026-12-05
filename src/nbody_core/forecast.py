"""Vorhersage einer Raumschiffbahn mit allen geplanten Manövern (Kopie der Simulation).

Die Vorhersage rechnet eine Kopie der REBOUND-Simulation immer mit IAS15 voraus – unabhängig
vom eingestellten Integrator, denn sie soll zeigen, wohin das Schiff *wirklich* fliegt.
Gespeichert werden die Orte aller Körper (für die Darstellung relativ zum Fokus) und für
jeden Zielkörper die nächste Annäherung.

Nächste Annäherung: Solange das Schiff zu Beginn in der Einflusssphäre (SOI) eines Körpers
liegt – etwa in der Erdumlaufbahn –, zählt dieser Abschnitt nicht; erst nach dem Verlassen
wird das Minimum gesucht. SOI nach Laplace: r_SOI = d · (m / M)^(2/5) mit dem Abstand d zum
Hauptkörper M (Sonne, beim Mond die Erde). Das Minimum wird zwischen zwei Schritten mit
geradliniger Relativbewegung verfeinert.

Aufwand: Ein Schiff in niedriger Umlaufbahn zwingt IAS15 zu Schritten von Minuten (≈ 600
Schritte pro Tag). Nach dem letzten Manöver endet die Vorhersage daher nach einem weiteren
Umlauf, sobald das Schiff stabil um einen Körper (nicht die Sonne) kreist.
"""
from __future__ import annotations

import math
import time
import warnings
from dataclasses import dataclass, field

import numpy as np
import rebound

from .constants import AU_KM, AU_PER_DAY_TO_KMS, KMS_TO_AU_PER_DAY

PRIMARY = {"Moon": "Earth"}           # Hauptkörper für die SOI (sonst die Sonne)


def impulse_vector(rel_pos: np.ndarray, rel_vel: np.ndarray, dv_kms) -> np.ndarray:
    """Δv (prograd, radial, normal) in km/s → Vektor in AE/Tag (Ekliptik), bezogen auf die
    Bewegung relativ zum Zentralkörper. Radial zeigt nach außen, senkrecht zu prograd."""
    prograde = rel_vel / np.linalg.norm(rel_vel)
    normal = np.cross(rel_pos, rel_vel)
    normal /= np.linalg.norm(normal)
    radial = np.cross(prograde, normal)
    return KMS_TO_AU_PER_DAY * (dv_kms[0] * prograde + dv_kms[1] * radial + dv_kms[2] * normal)


# Kurshaltung nur bei kleinen Abweichungen vom geplanten Zustand (sonst gilt das Δv wie angegeben)
GUIDANCE_MAX_KM = 100_000.0
GUIDANCE_MAX_KMS = 0.01


def guided_dv(sim: rebound.Simulation, body: str, center: str, dv_kms, guidance: dict | None) -> tuple:
    """Δv eines Manövers mit Kurshaltung (wie die Navigation einer echten Sonde).

    ``guidance["stateAu"]`` ist der geplante Zustand (x, y, z, vx, vy, vz in AE und AE/Tag) von
    ``body`` relativ zu ``center`` unmittelbar vor dem Manöver, ``guidance["gain"]`` die
    3 × 6-Matrix, um die sich das Δv (prograd, radial, normal; km/s) je Abweichung von diesem
    Zustand ändert, damit das Ziel des Manövers (z. B. ein Vorbeiflugpunkt) trotzdem erreicht
    wird. Nötig bei Bahnen mit mehreren nahen Vorbeiflügen: Dort wachsen schon Rundungsfehler
    von Vorbeiflug zu Vorbeiflug auf Tausende Kilometer an. Größere Abweichungen (geänderte
    Manöver, anderer Integrator) gleicht die Kurshaltung bewusst nicht aus."""
    if not guidance:
        return tuple(dv_kms)
    s, c = sim.particles[body], sim.particles[center]
    now = np.array([s.x - c.x, s.y - c.y, s.z - c.z, s.vx - c.vx, s.vy - c.vy, s.vz - c.vz])
    dx = now - np.asarray(guidance["stateAu"], dtype=float)
    if (np.linalg.norm(dx[:3]) * AU_KM > GUIDANCE_MAX_KM
            or np.linalg.norm(dx[3:]) * AU_PER_DAY_TO_KMS > GUIDANCE_MAX_KMS):
        return tuple(dv_kms)
    return tuple(np.asarray(dv_kms, dtype=float) + np.asarray(guidance["gain"], dtype=float) @ dx)


def apply_impulse(sim: rebound.Simulation, body: str, center: str, dv_kms) -> None:
    s, c = sim.particles[body], sim.particles[center]
    r = np.array(s.xyz) - np.array(c.xyz)
    v = np.array(s.vxyz) - np.array(c.vxyz)
    dv = impulse_vector(r, v, dv_kms)
    s.vx += dv[0]
    s.vy += dv[1]
    s.vz += dv[2]


def copy_simulation(sim: rebound.Simulation) -> rebound.Simulation:
    """Unabhängige Kopie (ohne die harmlose REBOUND-Warnung zu Funktionszeigern); Zusatzkräfte
    (Relativität, Abplattung, siehe ``physics``) werden wieder angehängt."""
    from .physics import forces_of

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        copy = sim.copy()
    forces = forces_of(sim)
    if forces is not None:
        forces.attach(copy)
    return copy


@dataclass
class Approach:
    body: str
    t: float                      # Tage ab Epoche
    distance: float               # AE (Mittelpunktsabstand)
    speed: float                  # Relativgeschwindigkeit AE/Tag


@dataclass
class PlannedBurn:
    t: float                      # Tage ab Epoche
    body: str
    center: str
    delta_v_kms: tuple[float, ...]                # drei Komponenten
    guidance: dict | None = None


@dataclass
class Forecast:
    body: str
    names: list[str]
    t: np.ndarray                 # (k,) Tage ab Epoche
    pos: np.ndarray               # (k, N, 3) baryzentrische Orte aller Körper, AE
    burns: list[tuple[float, int]] = field(default_factory=list)   # (t, Index in t) der Manöver von ``body``
    approaches: dict[str, Approach | None] = field(default_factory=dict)
    end_reason: str = "Zeitende"  # "Zeitende", "Umlaufbahn", "Kollision", "Rechenzeit"
    collision: str = ""           # Name des getroffenen Körpers
    t_requested: float = 0.0      # gewünschtes Ende (Tage ab Epoche)

    def path(self, relative_to: str | None = None) -> np.ndarray:
        """(k, 3) Orte des Schiffs, baryzentrisch oder relativ zu einem Körper (zeitgleich)."""
        i = self.names.index(self.body)
        if relative_to is None or relative_to not in self.names:
            return self.pos[:, i, :]
        return self.pos[:, i, :] - self.pos[:, self.names.index(relative_to), :]


def forecast(sim: rebound.Simulation, body: str, burns: list[PlannedBurn], t_end: float,
             targets: list[str] | None = None, max_points: int = 4000, time_budget_s: float = 3.0,
             max_steps: int = 600_000, copy: bool = True) -> Forecast:
    """Rechnet eine Kopie von ``sim`` bis ``t_end`` (Tage ab Epoche) mit den Manövern ``burns``.

    ``sim`` wird nicht verändert (mit ``copy=False`` dagegen direkt weitergerechnet – für eine
    schon angelegte Kopie). ``targets``: Körper, für die die nächste Annäherung gesucht wird
    (Standard: alle massiven Körper außer ``body``)."""
    s = copy_simulation(sim) if copy else sim
    s.integrator = "ias15"
    if s.dt == 0 or not math.isfinite(s.dt):
        s.dt = 1e-3
    s.dt = abs(s.dt)
    names = [p.name for p in s.particles]
    n = s.N
    ib = names.index(body)
    gm = np.array([p.m for p in s.particles])
    massive = [j for j in range(n) if gm[j] > 0 and j != ib]
    if targets is None:
        targets = [names[j] for j in massive]
    tj = np.array([names.index(x) for x in targets if x in names and x != body], dtype=int)

    def primary(j: int) -> int:
        p = PRIMARY.get(names[j], "Sun")
        return names.index(p) if p in names and names.index(p) != j else -1

    # Einflusssphären aller massiven Körper außer dem Hauptkörper Sonne
    sj = np.array([j for j in massive if primary(j) >= 0 and gm[primary(j)] > 0], dtype=int)
    sp = np.array([primary(j) for j in sj], dtype=int)
    sratio = np.array([(gm[j] / gm[p]) ** 0.4 for j, p in zip(sj, sp)])
    # erlaubte Sphären je Ziel: das Ziel selbst und sein Hauptkörper (Mondvorbeiflug in der Erd-SOI)
    allowed = np.array([[k in (j, primary(j)) for k in sj] for j in tj], dtype=bool).reshape(len(tj), len(sj))

    pending = sorted((b for b in burns if b.t >= s.t - 1e-12), key=lambda b: b.t)
    min_dt = max((t_end - s.t) / max_points, 1e-9)
    xyz = np.zeros((n, 3))
    vel = np.zeros((n, 3))

    times: list[float] = []
    frames: list[np.ndarray] = []
    burn_marks: list[tuple[float, int]] = []
    best_d = np.full(len(tj), np.inf)
    best_t = np.zeros(len(tj))
    best_v = np.zeros(len(tj))
    left = None                    # SOI des Körpers schon einmal verlassen?
    prev = None                    # (t, rel_pos, rel_vel) des letzten Schritts
    stop_at = None
    reason, hit = "Zeitende", ""
    last_kept = -math.inf
    last_angle_dir: np.ndarray | None = None
    t_wall = time.perf_counter()
    steps = 0

    def record(force: bool = False) -> None:
        nonlocal last_kept, last_angle_dir
        t = s.t
        keep = force or t - last_kept >= min_dt
        if not keep and t - last_kept >= min_dt / 50:
            # Enge Bahnen um einen Körper: höchstens ≈ 6° Bahnbogen zwischen zwei Punkten
            d = xyz[ib] - xyz[dominant()]
            u = d / np.linalg.norm(d)
            keep = last_angle_dir is None or float(u @ last_angle_dir) < math.cos(math.radians(6))
        if keep:
            times.append(t)
            frames.append(xyz.copy())
            last_kept = t
            d = xyz[ib] - xyz[dominant()]
            last_angle_dir = d / np.linalg.norm(d)

    def dominant() -> int:
        d2 = np.sum((xyz[massive] - xyz[ib]) ** 2, axis=1)
        return massive[int(np.argmax(gm[massive] / d2))]

    def track() -> None:
        nonlocal left, prev
        if len(tj) == 0:
            return
        rp = xyz[ib] - xyz[tj]
        rv = vel[ib] - vel[tj]
        d = np.linalg.norm(rp, axis=1)
        inside = np.zeros(len(sj), dtype=bool)
        if len(sj):
            soi = np.linalg.norm(xyz[sj] - xyz[sp], axis=1) * sratio
            inside = np.linalg.norm(xyz[sj] - xyz[ib], axis=1) < soi
        own = (inside[None, :] & (sj[None, :] == tj[:, None])).any(axis=1)     # in der SOI des Ziels
        blocked = (inside[None, :] & ~allowed).any(axis=1)                       # in fremder SOI
        if left is None:
            left = ~own
        left = left | ~own
        ok_now = left & ~blocked
        if prev is not None:
            # Echtes lokales Minimum: Der Abstand nahm am letzten Schritt ab (r·v < 0) und
            # nimmt jetzt zu (r·v ≥ 0). Ort und Zeit aus geradliniger Relativbewegung.
            t_prev, rp0, rv0 = prev
            h = s.t - t_prev
            turn = (np.sum(rp0 * rv0, axis=1) < 0) & (np.sum(rp * rv, axis=1) >= 0)
            vv = np.sum(rv0 * rv0, axis=1)
            tau = np.clip(-np.sum(rp0 * rv0, axis=1) / np.where(vv > 0, vv, 1.0), 0.0, h)
            dm = np.minimum(np.linalg.norm(rp0 + rv0 * tau[:, None], axis=1), d)
            upd = ok_now & turn & (dm < best_d)
            best_d[upd] = dm[upd]
            best_t[upd] = t_prev + tau[upd]
            best_v[upd] = np.linalg.norm(rv0, axis=1)[upd]
        prev = (s.t, rp, rv)

    s.serialize_particle_data(xyz=xyz, vxvyvz=vel)
    track()
    record(force=True)
    try:
        while s.t < t_end:
            end = t_end if stop_at is None else min(t_end, stop_at)
            if s.t >= end:
                break
            nxt = pending[0].t if pending else math.inf
            stop = min(end, nxt)
            if s.t + s.dt >= stop:
                s.integrate(stop, exact_finish_time=1)
            else:
                s.steps(1)
            steps += 1
            s.serialize_particle_data(xyz=xyz, vxvyvz=vel)
            track()
            fired = False
            while pending and s.t >= pending[0].t - 1e-12:
                b = pending.pop(0)
                record(force=True)
                apply_impulse(s, b.body, b.center, guided_dv(s, b.body, b.center, b.delta_v_kms, b.guidance))
                s.serialize_particle_data(xyz=xyz, vxvyvz=vel)
                if b.body == body:
                    burn_marks.append((s.t, len(times) - 1))
                prev = None
                fired = True
            if not fired:
                record()
            if not pending and stop_at is None and steps % 64 == 0:
                stop_at = _orbit_end(s, xyz, vel, gm, ib, massive, names)
            if steps >= max_steps or time.perf_counter() - t_wall > time_budget_s:
                reason = "Rechenzeit"
                break
        if stop_at is not None and reason == "Zeitende" and s.t >= stop_at - 1e-9 and s.t < t_end:
            reason = "Umlaufbahn"
    except rebound.Collision:
        s.serialize_particle_data(xyz=xyz, vxvyvz=vel)
        reason = "Kollision"
        hit = _collision_partner(s, ib, names)
    record(force=True)

    approaches = {}
    for k, j in enumerate(tj):
        approaches[names[j]] = (Approach(names[j], float(best_t[k]), float(best_d[k]), float(best_v[k]))
                                if math.isfinite(best_d[k]) else None)
    if hit and hit in approaches:
        approaches[hit] = Approach(hit, s.t, 0.0, 0.0)
    return Forecast(body=body, names=names, t=np.array(times), pos=np.array(frames), burns=burn_marks,
                    approaches=approaches, end_reason=reason, collision=hit, t_requested=t_end)


def _orbit_end(s, xyz, vel, gm, ib, massive, names) -> float | None:
    """Ende der Vorhersage, wenn das Schiff stabil um einen Körper (nicht die Sonne) kreist:
    gebunden, Apoapsis deutlich innerhalb der Einflusssphäre → noch ein Umlauf."""
    d2 = np.sum((xyz[massive] - xyz[ib]) ** 2, axis=1)
    j = massive[int(np.argmax(gm[massive] / d2))]
    if names[j] == "Sun":
        return None
    r = xyz[ib] - xyz[j]
    v = vel[ib] - vel[j]
    mu = gm[j]
    rn = float(np.linalg.norm(r))
    energy = 0.5 * float(v @ v) - mu / rn
    if energy >= 0:
        return None
    a = -mu / (2 * energy)
    h = np.cross(r, v)
    e = math.sqrt(max(0.0, 1 + 2 * energy * float(h @ h) / mu ** 2))
    p = PRIMARY.get(names[j], "Sun")
    if p not in names:
        return None
    ip = names.index(p)
    soi = float(np.linalg.norm(xyz[j] - xyz[ip])) * (gm[j] / gm[ip]) ** 0.4
    if a * (1 + e) > 0.5 * soi:
        return None
    return s.t + 2 * math.pi * math.sqrt(a ** 3 / mu)


def _collision_partner(s, ib, names) -> str:
    p = s.particles[ib]
    for j in range(s.N):
        if j != ib:
            q = s.particles[j]
            if math.dist(p.xyz, q.xyz) <= p.r + q.r:
                return names[j]
    return ""
