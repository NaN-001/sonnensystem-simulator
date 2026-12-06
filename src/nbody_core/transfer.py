"""Hohmann-Transfer aus einer Erdumlaufbahn: Lehrbuchrechnung, Startfenster, Startpunkt,
Feinabstimmung im vollen N-Körper-Modell (Schießverfahren). Siehe Notebook 03.

Lehrbuch: Erde und Ziel auf Kreisbahnen in der Ekliptik (Radien = große Halbachsen zur
Epoche). Das Raumschiff verlässt die Erde auf einer Hyperbel mit Überschuss v∞ = |v_P − v_1|;
aus der Parkbahn (Radius r_p) braucht es Δv = √(v∞² + 2μ⊕/r_p) − √(μ⊕/r_p).

Startpunkt: Die Asymptote der Fluchthyperbel muss in Richtung der Erdbewegung zeigen (äußere
Ziele) bzw. entgegen (innere Ziele). Sie ist um ν∞ = arccos(−1/e), e = 1 + r_p v∞²/μ⊕, gegen
das Perigäum gedreht; dort – bei der Bahnlänge θ* = Asymptotenrichtung − ν∞ – wird gezündet
(rechtläufige Parkbahn in der Ekliptik).

Startfenster: Der Phasenwinkel φ = λ_Ziel − λ_Erde muss beim Start φ0 = 180° − 360°·t_H/T_Ziel
betragen. Erde und Ziel werden dafür als Zweikörperbahnen um die Sonne fortgeschrieben.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .constants import AU_KM, DAY_S
from .kepler import elements_from_state, propagate


@dataclass
class Hohmann:
    target: str
    r1: float                 # AE, Erde
    r2: float                 # AE, Ziel
    v_inf: float              # km/s, Überschuss beim Verlassen der Erde (Betrag)
    delta_v: float            # km/s aus der Parkbahn (prograd)
    tof: float                # Flugzeit in Tagen
    phase: float              # benötigter Phasenwinkel φ0 in Grad (−180 … 180)
    v_arrival: float          # km/s relativ zum Ziel bei Ankunft (ohne dessen Anziehung)
    inner: bool               # Ziel innerhalb der Erdbahn
    asymptote: tuple | None = None   # Lambert: Richtung von v∞ beim Abflug (heliozentrisch), sonst ±Erdbewegung


def _kms(x_au_per_day: float) -> float:
    return x_au_per_day * AU_KM / DAY_S


def hohmann(target: str, earth_rel_sun: np.ndarray, target_rel_sun: np.ndarray, mu_sun: float,
            mu_earth: float, r_park: float) -> Hohmann:
    """Lehrbuch-Hohmann aus heliozentrischen Zuständen (AE, AE/Tag) und GM-Werten (AE³/Tag²);
    ``r_park``: Radius der Parkbahn in AE."""
    r1 = elements_from_state(earth_rel_sun, mu_sun).a
    r2 = elements_from_state(target_rel_sun, mu_sun).a
    a_t = (r1 + r2) / 2
    v1 = math.sqrt(mu_sun / r1)
    v_p = math.sqrt(mu_sun * (2 / r1 - 1 / a_t))
    v_inf = abs(v_p - v1)
    v_park = math.sqrt(mu_earth / r_park)
    dv = math.sqrt(v_inf ** 2 + 2 * mu_earth / r_park) - v_park
    tof = math.pi * math.sqrt(a_t ** 3 / mu_sun)
    t2 = 2 * math.pi * math.sqrt(r2 ** 3 / mu_sun)
    phase = (180.0 - 360.0 * tof / t2 + 180.0) % 360.0 - 180.0
    v2 = math.sqrt(mu_sun / r2)
    v_a = math.sqrt(mu_sun * (2 / r2 - 1 / a_t))
    return Hohmann(target, r1, r2, _kms(v_inf), _kms(dv), tof, phase, _kms(abs(v2 - v_a)), r2 < r1)


def phase_angle(earth_rel_sun: np.ndarray, target_rel_sun: np.ndarray) -> float:
    """φ = λ_Ziel − λ_Erde in Grad (−180 … 180), ekliptikale Längen."""
    lam = lambda s: math.atan2(s[1], s[0])
    return (math.degrees(lam(target_rel_sun) - lam(earth_rel_sun)) + 180.0) % 360.0 - 180.0


def next_window(earth_rel_sun: np.ndarray, target_rel_sun: np.ndarray, mu_sun: float, phase0: float,
                after_days: float = 0.0, horizon_days: float = 3000.0, step: float = 1.0) -> float | None:
    """Tage ab jetzt bis zum ersten Startfenster (φ = φ0) nach ``after_days`` – Zweikörpernäherung."""
    prev = None
    t = after_days
    while t <= horizon_days:
        e = propagate(earth_rel_sun, mu_sun, t)
        p = propagate(target_rel_sun, mu_sun, t)
        d = (phase_angle(e, p) - phase0 + 180.0) % 360.0 - 180.0
        if prev is not None and prev[1] * d <= 0 and abs(prev[1] - d) < 90:
            t0, d0 = prev                                     # linear zwischen den Rasterpunkten
            return t0 + (t - t0) * d0 / (d0 - d) if d0 != d else t
        prev = (t, d)
        t += step
    return None


def departure_longitude(earth_vel_rel_sun: np.ndarray, plan: Hohmann, mu_earth: float, r_park: float) -> float:
    """Bahnlänge θ* (Grad) des Zündpunkts in einer rechtläufigen Parkbahn in der Ekliptik."""
    v_inf = plan.v_inf * DAY_S / AU_KM
    e = 1.0 + r_park * v_inf ** 2 / mu_earth
    nu_inf = math.degrees(math.acos(-1.0 / e))
    if plan.asymptote is not None:                   # Lambert-Bahn: geneigte Parkbahn, siehe departure_geometry
        return departure_geometry(plan, mu_earth, r_park)[0]
    v = -earth_vel_rel_sun if plan.inner else earth_vel_rel_sun
    return (math.degrees(math.atan2(v[1], v[0])) - nu_inf) % 360.0


def departure_geometry(plan: Hohmann, mu_earth: float, r_park: float) -> tuple[float, float, float]:
    """Parkbahn für einen Lambert-Plan: (θ*, Neigung, Knoten) in Grad, Ekliptik.

    Die Asymptote der Fluchthyperbel muss in Richtung v∞ zeigen; v∞ liegt oft weit außerhalb der
    Ekliptik (Mars 2028: 27°). Die Bahnebene mit der kleinsten Neigung, die diese Richtung enthält,
    hat i = |δ| (Breite von v∞); die Richtung liegt dann im nördlichsten (bzw. südlichsten) Punkt,
    Argument der Breite u = 90° (bzw. 270°), Knoten Ω = λ ∓ 90°. Gezündet wird ν∞ vor der Asymptote:
    θ* = Ω + u − ν∞ (wahre Länge, wie REBOUND „theta“)."""
    d = np.asarray(plan.asymptote, dtype=float)
    d = d / np.linalg.norm(d)
    lam = math.degrees(math.atan2(d[1], d[0]))
    dec = math.degrees(math.asin(max(-1.0, min(1.0, d[2]))))
    v_inf = plan.v_inf * DAY_S / AU_KM
    e = 1.0 + r_park * v_inf ** 2 / mu_earth
    nu_inf = math.degrees(math.acos(-1.0 / e))
    if dec >= 0:
        node, u = lam - 90.0, 90.0
    else:
        node, u = lam + 90.0, 270.0
    return (node + u - nu_inf) % 360.0, abs(dec), node % 360.0


def lambert_plan(target: str, pc, i: int, j: int, eph, r_park: float) -> Hohmann:
    """Plan für Startpunkt und Feinabstimmung aus einem Porkchop-Punkt (Flugzeit-Index ``i``,
    Abflug-Index ``j``): v∞ und seine Richtung aus der Lambert-Bahn statt aus der Lehrbuch-Hohmann."""
    from .lambert import helio_state

    vinf = np.asarray(pc.v_inf_dep[i, j], dtype=float)
    earth = helio_state(eph, "Earth", float(pc.dep_jd[j]))
    tgt = helio_state(eph, target, float(pc.dep_jd[j]) + float(pc.tof[i]))
    return Hohmann(target, float(np.linalg.norm(earth[:3])), float(np.linalg.norm(tgt[:3])),
                   _kms(float(np.linalg.norm(vinf))), float(pc.dv_dep[i, j]), float(pc.tof[i]), float("nan"),
                   float(pc.v_inf_arr[i, j]), bool(vinf @ earth[3:] < 0), tuple(vinf))


@dataclass
class AimResult:
    date_shift: float         # Tage, Verschiebung des Startdatums
    longitude: float          # Grad, Zündpunkt in der Parkbahn (Zündung am Startdatum)
    prograde: float           # km/s
    normal: float             # km/s
    distance: float           # AE, erreichter Mittelpunktsabstand zum Ziel
    t_arrival: float          # Tage ab (verschobenem) Startdatum
    evaluations: int
    success: bool


def aim(make_sim, ship: str, target: str, plan: Hohmann, r_park: float, distance_goal: float, days: float,
        date_span: float = 30.0, max_evaluations: int = 300, progress=None, capture: bool = False) -> AimResult:
    """Schießverfahren wie in Notebook 03: Startdatum (± ``date_span`` Tage), Zündpunkt θ,
    Δv prograd und normal so wählen, dass das Schiff im vollen N-Körper-Modell im Abstand
    ``distance_goal`` (AE, vom Mittelpunkt) am Ziel vorbeifliegt – bei möglichst wenig Δv.

    ``make_sim(Δt)``: ``SolarSystemSimulation`` mit dem Startdatum um Δt Tage verschoben, das
    Schiff in seiner Kreisbahn um die Erde, ohne Manöver; gezündet wird sofort.
    Zielfunktion: |Δv| + ((d − d_Ziel)/s)² mit s = max(20 000 km, d_Ziel) – ein Fehlabstand
    von s kostet so viel wie 1 km/s. ``capture``: das Einschwenken in eine Kreisbahn im Abstand
    ``distance_goal`` zählt mit (Ankunftsgeschwindigkeit − Kreisbahngeschwindigkeit), sonst wiche das
    Verfahren auf schnelle Bahnen aus, die beim Abflug sparen und am Ziel viel teurer sind. Erst ein grobes Raster über Datum und θ (θ* je Datum aus
    der Fluchthyperbel), dann Nelder-Mead. ``progress(k, d)`` darf ``False`` liefern (Abbruch)."""
    from scipy.optimize import minimize

    from .forecast import PlannedBurn, forecast

    scale = max(20_000.0 / AU_KM, distance_goal)
    count = {"n": 0}
    best: dict = {"f": math.inf}
    stage = {"polish": False}
    sims: dict[float, object] = {}

    class _Stop(Exception):
        pass

    def base(dt: float):
        key = round(float(dt), 9)
        if key not in sims:
            if len(sims) > 64:
                sims.clear()
            sims[key] = make_sim(key)
        return sims[key]

    def theta_star(dt: float) -> float:
        sim = base(dt)
        v = sim.state("Earth")[3:] - sim.state("Sun")[3:]
        return departure_longitude(v, plan, sim.ephemeris.bodies["Earth"].gm, r_park)

    def objective(x) -> float:
        dt, theta, dvp, dvn = (float(v) for v in x)
        count["n"] += 1
        sim = base(dt)
        s = _copy_with_longitude(sim, ship, theta)
        burn = PlannedBurn(sim.t, ship, "Earth", (dvp, 0.0, dvn))
        fc = forecast(s, ship, [burn], sim.t + days, targets=[target], time_budget_s=5.0, copy=False)
        a = fc.approaches.get(target)
        if fc.end_reason == "Kollision":
            d, t = (0.0, fc.t[-1]) if fc.collision == target else (math.inf, fc.t[-1])
        elif a is None:
            i, j = fc.names.index(ship), fc.names.index(target)
            dd = np.linalg.norm(fc.pos[:, i] - fc.pos[:, j], axis=1)
            k = int(np.argmin(dd))
            d, t = float(dd[k]), float(fc.t[k])
            if k >= len(dd) - 2:                          # Minimum nur am Fensterende: kein Vorbeiflug
                d *= 3.0
        else:
            d, t = a.distance, a.t
        arrive = 0.0
        if capture and a is not None and fc.end_reason != "Kollision":
            mu = s.particles[target].m
            arrive = max(0.0, _kms(a.speed) - _kms(math.sqrt(mu / max(d, 1e-12))))
        if stage["polish"]:                               # 2. Stufe: nur noch treffen
            f = 1e3 if not math.isfinite(d) else abs(d - distance_goal) / distance_goal
        else:
            f = 1e3 if not math.isfinite(d) else math.hypot(dvp, dvn) + arrive + ((d - distance_goal) / scale) ** 2
        if f < best["f"]:
            best.update(f=f, x=np.array([dt, theta, dvp, dvn]), d=d, t=t)
        if progress is not None and progress(count["n"], best["d"]) is False:
            raise _Stop
        return f

    try:
        # Raster 1: Datum × Δv beim Zündpunkt θ* (die Lehrbuch-Kreisbahn des Ziels weicht von
        # seinem wirklichen Abstand ab – Jupiter 4,95 … 5,46 AE –, daher auch Δv variieren)
        raster = []
        for dt in np.arange(-date_span, date_span + 1e-9, max(date_span / 6, 1.0)):
            th0 = theta_star(dt)
            for f in (0.99, 1.0, 1.01, 1.02, 1.04):
                x = (dt, th0, plan.delta_v * f, 0.0)
                raster.append((objective(x), x))
        raster.sort(key=lambda r: r[0])
        # Raster 2: um die besten Punkte auch den Zündpunkt verschieben
        for _f, (dt, th0, dvp, _n) in raster[:3]:
            for dth in (-20.0, -10.0, 10.0, 20.0):
                x = (dt, th0 + dth, dvp, 0.0)
                raster.append((objective(x), x))
        raster.sort(key=lambda r: r[0])
        budget = max_evaluations - count["n"]
        for _f, x_start in raster[:2]:
            x0 = np.array(x_start, float)
            simplex = np.array([x0, x0 + [2.0, 0, 0, 0], x0 + [0, 4.0, 0, 0], x0 + [0, 0, 0.03, 0], x0 + [0, 0, 0, 0.03]])
            minimize(objective, x0, method="Nelder-Mead",
                     options={"initial_simplex": simplex, "maxfev": budget // 2, "xatol": 1e-6, "fatol": 1e-7})
        # 2. Stufe: Datum fest, Zündpunkt und Δv fein nachstellen, bis die Höhe stimmt
        stage["polish"] = True
        dt0, *y0 = best["x"]
        best["f"] = math.inf
        y0 = np.array(y0, float)
        simplex = np.array([y0, y0 + [0.05, 0, 0], y0 + [0, 5e-4, 0], y0 + [0, 0, 5e-4]])
        minimize(lambda y: objective([dt0, *y]), y0, method="Nelder-Mead",
                 options={"initial_simplex": simplex, "maxfev": 80, "xatol": 1e-8, "fatol": 1e-5})
    except _Stop:
        pass
    dt, theta, dvp, dvn = best["x"]
    return AimResult(float(dt), float(theta) % 360.0, float(dvp), float(dvn), best["d"], best["t"], count["n"],
                     abs(best["d"] - distance_goal) < 0.25 * distance_goal)


def _copy_with_longitude(sim, ship: str, theta: float):
    """Kopie der REBOUND-Simulation, das Schiff auf seiner Kreisbahn bei Bahnlänge ``theta`` (Grad)."""

    from .forecast import copy_simulation
    from .simulation import orbit_state

    body = next(b for b in sim.scenario.custom_bodies if b.id == ship)
    s = copy_simulation(sim.sim)
    c = s.particles[body.center]
    q = s.particles[ship]
    rel = orbit_state({**body.init, "longitudeDeg": theta}, c.m, c.r, q.m, body.center)
    q.xyz = (c.x + rel[0], c.y + rel[1], c.z + rel[2])
    q.vxyz = (c.vx + rel[3], c.vy + rel[4], c.vz + rel[5])
    return s


__all__ = ["Hohmann", "hohmann", "lambert_plan", "departure_geometry", "phase_angle", "next_window", "departure_longitude", "AimResult", "aim"]
