"""Lambert-Problem und Porkchop-Diagramm (Meilenstein 5).

Lambert: Gesucht ist die Kepler-Bahn, die in der Flugzeit ``tof`` von ``r1`` nach ``r2`` führt
(ein Umlauf höchstens, rechtläufig). Lösung mit universellen Variablen (Curtis, „Orbital Mechanics
for Engineering Students“, Algorithmus 5.2): Die Gleichung F(z) = 0 ist für 0-Umlauf-Bahnen in z
monoton; statt Newton wird hier halbiert – robust und für ganze Raster auf einmal (NumPy).

Porkchop: Für jedes Paar (Abflugdatum, Flugzeit) die Lambert-Bahn von der Erde zum Ziel; daraus
die Überschussgeschwindigkeiten v∞ bei Abflug und Ankunft und das Δv
  Abflug aus der Parkbahn (Radius r_p):    √(v∞² + 2μ⊕/r_p) − √(μ⊕/r_p)
  Einschwenken in eine Kreisbahn (r_c):     √(v∞² + 2μ/r_c) − √(μ/r_c)
Planetenorte: Ephemeride (monatlich) und Kepler-Fortschreibung bis zum gewünschten Zeitpunkt.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .constants import AU_KM, DAY_S
from .kepler import propagate


def _stumpff(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Stumpff-Funktionen C(z), S(z), vektorisiert (Reihe nahe 0)."""
    z = np.asarray(z, dtype=float)
    small = np.abs(z) < 1e-6
    pos = z > 0
    sp = np.sqrt(np.where(pos & ~small, z, 1.0))
    sn = np.sqrt(np.where(~pos & ~small, -z, 1.0))
    c = np.where(pos, (1 - np.cos(sp)) / np.where(pos & ~small, z, 1.0),
                 (np.cosh(sn) - 1) / np.where(~pos & ~small, -z, 1.0))
    s = np.where(pos, (sp - np.sin(sp)) / sp ** 3, (np.sinh(sn) - sn) / sn ** 3)
    c = np.where(small, 0.5 - z / 24, c)
    s = np.where(small, 1 / 6 - z / 120, s)
    return c, s


def lambert(r1, r2, tof, mu: float, prograde: bool = True, iterations: int = 90):
    """Geschwindigkeiten (v1, v2) der Transferbahn von ``r1`` nach ``r2`` in der Zeit ``tof``.

    ``r1``, ``r2``: (..., 3), ``tof``: (...) – beliebige gemeinsame Form, Einheiten passend zu ``mu``
    (hier AE, Tage, AE³/Tag²). Liefert v1, v2 (..., 3) und eine Maske ``ok`` (False: keine Lösung,
    z. B. Flugzeit ≤ 0 oder r1, r2 genau entgegengesetzt)."""
    r1 = np.asarray(r1, dtype=float)
    r2 = np.asarray(r2, dtype=float)
    tof = np.asarray(tof, dtype=float)
    shape = np.broadcast_shapes(r1.shape[:-1], r2.shape[:-1], tof.shape)
    r1 = np.broadcast_to(r1, shape + (3,))
    r2 = np.broadcast_to(r2, shape + (3,))
    tof = np.broadcast_to(tof, shape)
    n1 = np.linalg.norm(r1, axis=-1)
    n2 = np.linalg.norm(r2, axis=-1)
    cos_d = np.clip(np.sum(r1 * r2, axis=-1) / (n1 * n2), -1.0, 1.0)
    cz = np.cross(r1, r2)[..., 2]
    dtheta = np.arccos(cos_d)
    flip = (cz < 0) if prograde else (cz >= 0)
    dtheta = np.where(flip, 2 * math.pi - dtheta, dtheta)
    denom = 1 - np.cos(dtheta)
    ok = (tof > 0) & (denom > 1e-12) & (np.abs(np.sin(dtheta)) > 1e-10)
    a_ = np.sin(dtheta) * np.sqrt(n1 * n2 / np.where(denom > 1e-12, denom, 1.0))
    sqmu = math.sqrt(mu)

    def y_of(z):
        c, s = _stumpff(z)
        return n1 + n2 + a_ * (z * s - 1) / np.sqrt(c), c, s

    def f_of(z):
        y, c, s = y_of(z)
        bad = y <= 0
        yy = np.where(bad, 1.0, y)
        f = (yy / c) ** 1.5 * s + a_ * np.sqrt(yy) - sqmu * tof
        return np.where(bad, -np.inf, f)

    lo = np.full(shape, -400.0)
    hi = np.full(shape, 4 * math.pi ** 2 - 1e-9)
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        fm = f_of(mid)
        up = fm < 0
        lo = np.where(up, mid, lo)
        hi = np.where(up, hi, mid)
    z = 0.5 * (lo + hi)
    y, _c, _s = y_of(z)
    ok &= (y > 0) & np.isfinite(f_of(z)) & (np.abs(f_of(z)) < 1e-6 * sqmu * np.maximum(tof, 1e-9))
    y = np.where(ok, y, 1.0)
    f = 1 - y / n1
    g = np.where(ok, a_ * np.sqrt(y / mu), 1.0)
    gdot = 1 - y / n2
    v1 = (r2 - f[..., None] * r1) / g[..., None]
    v2 = (gdot[..., None] * r2 - r1) / g[..., None]
    return v1, v2, ok


def helio_state(eph, name: str, jd: float) -> np.ndarray:
    """Heliozentrischer Zustand (AE, AE/Tag) eines Standardkörpers zur Zeit ``jd``: nächste
    Ephemeriden-Epoche, dann Kepler-Fortschreibung um die Sonne."""
    i = eph.nearest_index(jd)
    rel = eph.state(name, i) - eph.state("Sun", i)
    mu = eph.bodies["Sun"].gm + eph.bodies[name].gm
    return propagate(rel, mu, jd - eph.epochs[i])


def _kms(x):
    return np.asarray(x) * AU_KM / DAY_S


def escape_dv(v_inf_kms, mu: float, r: float):
    """Δv (km/s) aus einer Kreisbahn (Radius ``r`` AE, ``mu`` AE³/Tag²) auf eine Hyperbel mit v∞;
    gleich groß ist das Δv, um mit v∞ ankommend in diese Kreisbahn einzuschwenken."""
    v = np.asarray(v_inf_kms, dtype=float) / (AU_KM / DAY_S)
    return _kms(np.sqrt(v ** 2 + 2 * mu / r) - math.sqrt(mu / r))


@dataclass
class Porkchop:
    target: str
    dep_jd: np.ndarray            # (n,) Abflugdaten
    tof: np.ndarray               # (m,) Flugzeiten in Tagen
    v_inf_dep: np.ndarray         # (m, n, 3) AE/Tag, Überschuss beim Verlassen der Erde (heliozentrisch)
    v_inf_arr: np.ndarray         # (m, n) km/s bei Ankunft
    dv_dep: np.ndarray            # (m, n) km/s aus der Parkbahn
    dv_arr: np.ndarray            # (m, n) km/s Einschwenken in die Kreisbahn (0 ohne Einschwenken)
    ok: np.ndarray                # (m, n)

    @property
    def total(self) -> np.ndarray:
        return np.where(self.ok, self.dv_dep + self.dv_arr, np.nan)

    def best(self) -> tuple[int, int]:
        """Indizes (Flugzeit, Abflug) des kleinsten Gesamt-Δv."""
        t = self.total
        k = int(np.nanargmin(t))
        return divmod(k, t.shape[1])


def moon_arrival(v_inf_kms, eph, moon: str):
    """Ankunft an einem großen Mond: Das Schiff fällt mit v∞ (km/s, bezogen auf den Planeten) bis zur
    Mondbahn (Radius r_m) und trifft den Mond im günstigsten Fall tangential, in seiner Laufrichtung:
    v_rel = √(v∞² + 2μ_P/r_m) − √(μ_P/r_m). Liefert v_rel in km/s (Abschätzung für das Porkchop)."""
    planet = eph.moons[moon].planet
    i = eph.nearest_index(eph.epochs[len(eph.epochs) // 2])
    center = f"{planet}:center" if eph.has_center(planet) else planet
    r_m = float(np.linalg.norm(eph.state(moon, i)[:3] - eph.state(center, i)[:3]))
    mu_p = eph.bodies[planet].gm - sum(eph.moons[m].gm for m in eph.moons_of(planet))
    v = np.asarray(v_inf_kms, dtype=float) / (AU_KM / DAY_S)
    return _kms(np.abs(np.sqrt(v ** 2 + 2 * mu_p / r_m) - math.sqrt(mu_p / r_m)))


def porkchop(eph, target: str, dep_jd, tof, r_park: float, r_capture: float | None,
             moon: str | None = None) -> Porkchop:
    """Porkchop-Raster Erde → ``target`` (Standardkörper). ``r_park``: Parkbahnradius um die Erde (AE),
    ``r_capture``: Radius der Zielkreisbahn um das Ziel (AE) oder None (Vorbeiflug, kein Einschwenken).
    ``moon``: Ziel ist ein großer Mond von ``target``; ``r_capture`` gilt dann um den Mond, das
    Einschwenken wird mit ``moon_arrival`` abgeschätzt."""
    dep_jd = np.asarray(dep_jd, dtype=float)
    tof = np.asarray(tof, dtype=float)
    mu_s = eph.bodies["Sun"].gm
    earth = np.array([helio_state(eph, "Earth", jd) for jd in dep_jd])            # (n, 6)
    arr = dep_jd[None, :] + tof[:, None]                                             # (m, n)
    cache: dict[float, np.ndarray] = {}

    def tgt(jd):
        key = round(float(jd) * 8) / 8                                               # 3-Stunden-Raster
        if key not in cache:
            cache[key] = helio_state(eph, target, key)
        return cache[key]

    tstate = np.array([[tgt(jd) for jd in row] for row in arr])                     # (m, n, 6)
    v1, v2, ok = lambert(earth[None, :, :3], tstate[..., :3], tof[:, None], mu_s)
    v_inf_dep = v1 - earth[None, :, 3:]
    v_inf_arr = _kms(np.linalg.norm(v2 - tstate[..., 3:], axis=-1))
    dv_dep = escape_dv(_kms(np.linalg.norm(v_inf_dep, axis=-1)), eph.bodies["Earth"].gm, r_park)
    if r_capture is None:
        dv_arr = np.zeros_like(dv_dep)
    elif moon is not None:
        dv_arr = escape_dv(moon_arrival(v_inf_arr, eph, moon), eph.moons[moon].gm, r_capture)
    else:
        dv_arr = escape_dv(v_inf_arr, eph.bodies[target].gm, r_capture)
    return Porkchop(target, dep_jd, tof, v_inf_dep, v_inf_arr, dv_dep, dv_arr, ok)


@dataclass
class Capture:
    t: float                      # Tage ab Epoche: Perizentrum
    delta_v: float                # km/s, gegen die Flugrichtung (Bremsen)
    r_peri: float                 # AE, Perizentrumsabstand vom Mittelpunkt
    v_peri: float                 # km/s relativ zum Ziel


def capture_burn(sim, ship: str, target: str, t_guess: float) -> Capture | None:
    """Einschwenk-Manöver: genaues Perizentrum beim Vorbeiflug an ``target`` (Nullstelle von r·v nahe
    ``t_guess``, im vollen Modell) und das Bremsen dort auf die Kreisbahngeschwindigkeit.
    ``sim``: ``SolarSystemSimulation`` mit allen Manövern bis dahin (wird nicht verändert)."""
    def rv(s):
        d = s.state(ship) - s.state(target)
        return d, float(d[:3] @ d[3:])

    base = sim.clone()
    t0 = max(base.t, t_guess - 0.5)
    base.integrate_to(t0)
    if rv(base)[1] >= 0:
        return None
    lo, hi = t0, None
    for span in (0.5, 1.0, 2.0, 4.0):
        s = base.clone()
        s.integrate_to(t_guess + span)
        if rv(s)[1] > 0:
            hi = t_guess + span
            break
    if hi is None:
        return None
    for _ in range(40):                                    # Halbierung bis auf ≈ 0,1 s
        mid = 0.5 * (lo + hi)
        s = base.clone()
        s.integrate_to(mid)
        if rv(s)[1] < 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-6:
            break
    s = base.clone()
    s.integrate_to(0.5 * (lo + hi))
    d, _ = rv(s)
    r = float(np.linalg.norm(d[:3]))
    v = float(np.linalg.norm(d[3:]))
    mu = s.sim.particles[target].m
    return Capture(s.t, float(_kms(v - math.sqrt(mu / r))), r, float(_kms(v)))


__all__ = ["lambert", "helio_state", "escape_dv", "moon_arrival", "Porkchop", "porkchop", "Capture", "capture_burn"]
