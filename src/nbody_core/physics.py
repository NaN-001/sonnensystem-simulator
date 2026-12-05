"""Zusätzliche Physik neben der Newtonschen Punktmassen-Gravitation (wahlweise je Szenario).

* **Relativität** (``relativity``): Die allgemeine Relativitätstheorie lässt unter anderem die Perihele
  der Planeten etwas schneller vorrücken (Merkur: 43″ je Jahrhundert). Nachgebildet mit der ersten
  post-Newtonschen Näherung für das Feld der Sonne (Schwarzschild, harmonische Koordinaten; Anderson
  u. a. 1975, wie ``gr`` in REBOUNDx), mit Ort r⃗ und Geschwindigkeit v⃗ relativ zur Sonne:

      a⃗ = GM☉ / (c² r³) · [(4 GM☉ / r − v²) r⃗ + 4 (r⃗ · v⃗) v⃗].

  Sie liefert das Periheldrehung Δω = 6π GM☉ / (c² a (1 − e²)) je Umlauf und dazu die richtigen
  Umlaufzeiten: Ausgehend von den DE440-Zuständen liegen Merkur und Erde nach 50 Jahren rund 20–30 km
  neben JPL (rein Newtonsch: 8000 bzw. 3000 km). Das einfachere Zusatzpotential −3 (GM☉)²/(c² r²)
  (Nobili und Roxburgh 1986) gibt zwar dieselbe Periheldrehung, verfälscht aber die Umlaufzeiten und
  lag deshalb nach 50 Jahren 27 000 km daneben. Die Kraft hängt von der Geschwindigkeit ab; REBOUND
  erfährt das über ``force_is_velocity_dependent``.
* **Abplattung** (``oblateness``): Rotierende Körper sind an den Polen abgeplattet; ihr Schwerefeld
  weicht deshalb vom Feld einer Punktmasse ab. Die zonalen Koeffizienten J₂ und J₄ beschreiben das:

      Φ_n(r⃗) = GM Jₙ Rⁿ Pₙ(u) / rⁿ⁺¹,   u = (r⃗ · k̂) / r   (k̂: Rotationspol, Pₙ: Legendre-Polynom),
      a⃗ = GM Jₙ Rⁿ / rⁿ⁺² · [(n + 1) Pₙ(u) r̂ − Pₙ'(u) (k̂ − u r̂)].

  Folgen: Bahnebenen von Satelliten und Monden präzedieren um den Pol des Planeten (sonnensynchrone
  Erdbahnen nutzen das), Perizentren rücken vor.

Beide Kräfte wirken paarweise entgegengesetzt gleich (die Rückwirkung auf Sonne bzw. Planet ist
enthalten) und gehen mit ``energy`` in die Gesamtenergie ein: die Abplattung als Potential, die
Relativität mit der post-Newtonschen Energie eines Körpers im Feld der Sonne,

    E_GR = m / c² · (3/8 v⁴ + 3/2 GM☉ v² / r + 1/2 (GM☉ / r)²).

So misst ΔE/E weiterhin die Rechengenauigkeit (bis auf Glieder der Ordnung m/M☉ · v²/c²). Die Pole bleiben fest (Stand J2000); die Pole der Planeten
wandern so langsam, dass das über Jahrhunderte keine Rolle spielt.

REBOUND ruft die Kräfte über ``additional_forces`` auf (``attach``), etwa 20- bis 30-mal je
IAS15-Schritt. Deshalb gibt es sie zweimal: als C-Funktion (``_forces.c``, übersetzt von
``tools/build_forces.py``; in den App-Paketen enthalten) und als NumPy-Fassung (``accelerations``),
die einspringt, wenn die Bibliothek fehlt (z. B. im Python-Paket auf einem JupyterHub), und die
Tests als Maßstab dient. Mit der Umgebungsvariablen ``NBODY_FORCES=numpy`` lässt sich NumPy erzwingen.
"""
from __future__ import annotations

import ctypes
import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rebound

from .constants import AU_KM, DAY_S

C_AU_PER_DAY = 299_792.458 * DAY_S / AU_KM          # Lichtgeschwindigkeit in AE/Tag (≈ 173,14)
OBLIQUITY_DEG = 23.4392911                          # Schiefe der Ekliptik J2000 (IAU 1976/IERS)

_e = math.radians(OBLIQUITY_DEG)
EQ_TO_ECL = np.array([[1.0, 0.0, 0.0],
                      [0.0, math.cos(_e), math.sin(_e)],
                      [0.0, -math.sin(_e), math.cos(_e)]])


@dataclass(frozen=True)
class Oblateness:
    j2: float
    j4: float
    radius_km: float              # Bezugsradius der Koeffizienten (Äquatorradius)
    pole_ra_deg: float            # Rotationspol (ICRF, J2000)
    pole_dec_deg: float
    source: str

    @property
    def pole(self) -> np.ndarray:
        """Einheitsvektor des Pols in Ekliptikkoordinaten J2000."""
        a, d = math.radians(self.pole_ra_deg), math.radians(self.pole_dec_deg)
        return EQ_TO_ECL @ np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])


# Zonale Koeffizienten (unnormiert). Planeten: Kopfdaten der JPL-Satellitenephemeriden, mit denen auch
# die Mondbahnen von Horizons gerechnet sind; Sonne: DE440; Erde: IERS 2010; Mond: GRAIL (Konopliv
# et al. 2013). Merkur und Venus sind praktisch kugelförmig (J₂ < 10⁻⁴ bzw. 10⁻⁵) und fehlen.
OBLATENESS: dict[str, Oblateness] = {
    "Sun":     Oblateness(2.1961391516529825e-7, 0.0, 696_000.0, 286.13, 63.87, "DE440"),
    "Earth":   Oblateness(1.08262545e-3, 0.0, 6378.137, 0.0, 90.0, "IERS 2010"),
    "Moon":    Oblateness(2.0330530e-4, 0.0, 1738.0, 269.9949, 66.5392, "GRAIL GL0660B"),
    "Mars":    Oblateness(1.956608633534895e-3, -1.53876451692e-5, 3396.0, 317.6808573437165, 52.88644453060407,
                          "MAR099"),
    "Jupiter": Oblateness(1.46965063e-2, -5.866085e-4, 71_492.0, 268.0566974810512, 64.49533881439783, "JUP365"),
    "Saturn":  Oblateness(1.629061510215236e-2, -9.351185734877162e-4, 60_330.0, 40.59487211316282,
                          83.53435144537646, "SAT441"),
    "Uranus":  Oblateness(3.510685384697763e-3, -3.416639735448987e-5, 25_559.0, 77.30990252631723,
                          15.17245819840212, "URA116"),
    "Neptune": Oblateness(3.536297303482466e-3, -3.595236402334314e-5, 24_764.0, 299.4129156863023,
                          43.35186141539896, "NEP097"),
}

PHYSICS_KEYS = ("moons", "relativity", "oblateness")

# Rotationspole nach der Rechte-Hand-Regel (Drehsinn), ICRF J2000, nach IAU 2015 (Archinal et al. 2018).
# Venus und Uranus drehen rückläufig: ihr Drehpol liegt dem IAU-Nordpol gegenüber.
SPIN_POLES = {
    "Sun": (286.13, 63.87), "Mercury": (281.0103, 61.4155), "Venus": (92.76, -67.16),
    "Earth": (0.0, 90.0), "Moon": (269.9949, 66.5392), "Mars": (317.68143, 52.8865),
    "Jupiter": (268.056595, 64.495303), "Saturn": (40.589, 83.537), "Uranus": (77.311, 15.175),
    "Neptune": (299.36, 43.46), "Pluto": (132.993, -6.163),
}


def equator_frame(name: str, planet: str | None = None) -> np.ndarray | None:
    """3×3-Matrix Äquatorsystem des Körpers → Ekliptik J2000 (Spalten x, y, z = Drehpol) oder None.

    x zeigt zum aufsteigenden Knoten des Körperäquators auf dem Himmelsäquator (IAU-Konvention), bei der
    Erde zum Frühlingspunkt – dann ist der Knoten einer Bahn ihre Rektaszension des aufsteigenden Knotens
    (RAAN) wie in der Raumfahrt. Monde (``planet`` angegeben) nehmen den Äquator ihres Planeten: Ihre
    Bahnen liegen (bis auf Triton) fast darin."""
    key = name if name in SPIN_POLES else planet
    if key not in SPIN_POLES:
        return None
    a, d = (math.radians(v) for v in SPIN_POLES[key])
    pole = np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
    x = np.array([1.0, 0.0, 0.0]) if key == "Earth" else np.array([-math.sin(a), math.cos(a), 0.0])
    x = x - (x @ pole) * pole
    x /= np.linalg.norm(x)
    return EQ_TO_ECL @ np.column_stack([x, np.cross(pole, x), pole])


def _legendre(n: int, u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pₙ(u) und Pₙ'(u) für n = 2, 4."""
    u2 = u * u
    if n == 2:
        return 1.5 * u2 - 0.5, 3.0 * u
    return (35.0 * u2 * u2 - 30.0 * u2 + 3.0) / 8.0, (140.0 * u2 * u - 60.0 * u) / 8.0


class ExtraForces:
    """Relativität und Abplattung für eine feste Körperliste (Reihenfolge wie in der Simulation)."""

    def __init__(self, names: list[str], relativity: bool, oblateness: bool):
        self.names = list(names)
        self.relativity = relativity and "Sun" in self.names
        self.sun = self.names.index("Sun") if self.relativity else -1
        terms = []                                    # (Index, n, Jₙ Rⁿ in AEⁿ, Pol)
        if oblateness:
            for i, name in enumerate(self.names):
                ob = OBLATENESS.get(name)
                if ob is None:
                    continue
                r = ob.radius_km / AU_KM
                for n, j in ((2, ob.j2), (4, ob.j4)):
                    if j:
                        terms.append((i, n, j * r ** n, ob.pole))
        self.terms = terms
        self.active = self.relativity or bool(terms)

    # ------------------------------------------------------------------ NumPy-Kern
    def accelerations(self, pos: np.ndarray, gm: np.ndarray, vel: np.ndarray | None = None) -> np.ndarray:
        """Zusatzbeschleunigungen (N, 3) in AE/Tag² für Orte ``pos`` und Geschwindigkeiten ``vel``
        (je (N, 3); ``vel`` nur für die Relativität nötig) und GM-Werte ``gm``."""
        acc = np.zeros_like(pos)
        if self.relativity:
            if vel is None:
                raise ValueError("Relativität braucht die Geschwindigkeiten")
            s = self.sun
            mu = gm[s]
            r = pos - pos[s]
            v = vel - vel[s]
            r2 = np.einsum("ij,ij->i", r, r)
            r2[s] = np.inf
            rn = np.sqrt(r2)
            v2 = np.einsum("ij,ij->i", v, v)
            rv = np.einsum("ij,ij->i", r, v)
            q = mu / (C_AU_PER_DAY ** 2 * rn * r2)
            a = q[:, None] * ((4.0 * mu / rn - v2)[:, None] * r + 4.0 * rv[:, None] * v)
            a[s] = 0.0
            acc += a
            if gm[s] > 0:
                acc[s] -= (gm[:, None] * a).sum(axis=0) / gm[s]
        for i, n, jrn, k in self.terms:
            r = pos - pos[i]
            d2 = np.einsum("ij,ij->i", r, r)
            d2[i] = np.inf
            d = np.sqrt(d2)
            rhat = r / d[:, None]
            u = rhat @ k
            p, dp = _legendre(n, u)
            a = (gm[i] * jrn / d ** (n + 2))[:, None] * ((n + 1) * p[:, None] * rhat - dp[:, None] * (k - u[:, None] * rhat))
            a[i] = 0.0
            acc += a
            if gm[i] > 0:
                acc[i] -= (gm[:, None] * a).sum(axis=0) / gm[i]
        return acc

    def energy(self, pos: np.ndarray, vel: np.ndarray, gm: np.ndarray) -> float:
        """Energieanteil der Zusatzkräfte (Einheiten wie ``rebound.Simulation.energy``, G = 1)."""
        e = self.relativity_energy(pos, vel, gm)
        return e + self.potential(pos, gm)

    def relativity_energy(self, pos: np.ndarray, vel: np.ndarray, gm: np.ndarray) -> float:
        """Post-Newtonsche Energie Σ m/c² (3/8 v⁴ + 3/2 μ v²/r + 1/2 μ²/r²) relativ zur Sonne."""
        if not self.relativity:
            return 0.0
        s = self.sun
        mu = gm[s]
        r = np.sqrt(np.einsum("ij,ij->i", pos - pos[s], pos - pos[s]))
        v2 = np.einsum("ij,ij->i", vel - vel[s], vel - vel[s])
        r[s] = np.inf
        terms = 0.375 * v2 * v2 + 1.5 * mu * v2 / r + 0.5 * (mu / r) ** 2
        terms[s] = 0.0
        return float(np.sum(gm * terms) / C_AU_PER_DAY ** 2)

    def potential(self, pos: np.ndarray, gm: np.ndarray) -> float:
        """Potentielle Energie der Abplattung (Einheiten wie ``rebound.Simulation.energy``, G = 1)."""
        e = 0.0
        for i, n, jrn, k in self.terms:
            r = pos - pos[i]
            d2 = np.einsum("ij,ij->i", r, r)
            d2[i] = np.inf
            d = np.sqrt(d2)
            p, _ = _legendre(n, (r @ k) / d)
            e += float(np.sum(gm[i] * gm * jrn * p / d ** (n + 1)))
        return e

    # ------------------------------------------------------------------ REBOUND
    def attach(self, sim: rebound.Simulation) -> None:
        """Als ``additional_forces`` an ``sim`` hängen. Kopien (``forecast.copy_simulation``) erhalten
        die Kräfte automatisch wieder (REBOUND kopiert keine Funktionszeiger)."""
        if not self.active:
            return
        lib = _library()
        if lib is not None:
            if len(self.terms) > _MAX_TERMS:
                raise ValueError("zu viele Abplattungsterme")
            if self._config is None:
                cfg = _Config()
                cfg.sun, cfg.nterms, cfg.c2 = self.sun, len(self.terms), C_AU_PER_DAY ** 2
                for t, (i, n, jrn, k) in enumerate(self.terms):
                    cfg.idx[t], cfg.n[t], cfg.jrn[t] = i, n, jrn
                    cfg.k[t][0], cfg.k[t][1], cfg.k[t][2] = (float(v) for v in k)
                self._config = cfg
            sim.force_is_velocity_dependent = 1 if self.relativity else 0
            sim.extras = ctypes.cast(ctypes.pointer(self._config), ctypes.c_void_p)
            sim.additional_forces = ctypes.cast(lib.nbx_forces, rebound.simulation.AFF)
        else:
            sim.force_is_velocity_dependent = 1 if self.relativity else 0
            sim.additional_forces = self._callback
        sim._afp.extra_forces = self             # hält Konfiguration am Leben; für copy_simulation

    _config: "_Config | None" = None

    @property
    def compiled(self) -> bool:
        """Rechnet die C-Fassung (sonst NumPy)?"""
        return _library() is not None

    def _callback(self, sim_pointer) -> None:
        sim = sim_pointer.contents
        p = _particles(sim)
        pos = np.stack([p["x"], p["y"], p["z"]], axis=1)
        vel = np.stack([p["vx"], p["vy"], p["vz"]], axis=1)
        a = self.accelerations(pos, p["m"].copy(), vel)
        p["ax"] += a[:, 0]
        p["ay"] += a[:, 1]
        p["az"] += a[:, 2]


_MAX_TERMS = 64


class _Config(ctypes.Structure):
    _fields_ = [("sun", ctypes.c_int), ("nterms", ctypes.c_int), ("c2", ctypes.c_double),
                ("idx", ctypes.c_int * _MAX_TERMS), ("n", ctypes.c_int * _MAX_TERMS),
                ("jrn", ctypes.c_double * _MAX_TERMS), ("k", (ctypes.c_double * 3) * _MAX_TERMS)]


_LIB: list = []
_C_VERSION = 2                     # muss zu nbx_version() in _forces.c passen


def _library():
    """Die übersetzte C-Fassung (oder None). Sucht ``_forces.{so,dylib,dll}`` neben diesem Modul."""
    if _LIB:
        return _LIB[0]
    lib = None
    if os.environ.get("NBODY_FORCES", "").lower() != "numpy":
        ext = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
        path = Path(__file__).with_name("_forces" + ext)
        try:
            lib = ctypes.CDLL(str(path)) if path.is_file() else None
        except OSError:
            lib = None
        if lib is not None:
            if lib.nbx_version() != _C_VERSION:          # veraltete Bibliothek: lieber NumPy
                lib = None
        if lib is not None:
            S, P = rebound.Simulation, rebound.Particle
            lib.nbx_set_layout.argtypes = [ctypes.c_longlong] * 9
            lib.nbx_set_layout(S._particles.offset, S.N.offset, S.N.size, S.extras.offset,
                               ctypes.sizeof(P), P.x.offset, P.vx.offset, P.ax.offset, P.m.offset)
            assert P.y.offset == P.x.offset + 8 and P.az.offset == P.ax.offset + 16
            assert P.vz.offset == P.vx.offset + 16
    _LIB.append(lib)
    return lib


def attach_counter(sim: rebound.Simulation, owner) -> None:
    """Zählt jede Kraftauswertung von REBOUND in ``owner.force_evaluations`` (Rückruf über
    ``additional_forces``; gehängte Zusatzkräfte rechnen darin weiter mit)."""
    forces = forces_of(sim)
    lib = _library() if forces is not None else None

    def counting(sim_pointer) -> None:
        owner.force_evaluations += 1
        if forces is not None:
            if lib is not None:
                lib.nbx_forces(sim_pointer)
            else:
                forces._callback(sim_pointer)

    sim.additional_forces = counting
    if forces is not None:
        sim._afp.extra_forces = forces           # für copy_simulation


def forces_of(sim: rebound.Simulation) -> ExtraForces | None:
    """Die an ``sim`` gehängten Zusatzkräfte (oder None)."""
    return getattr(getattr(sim, "_afp", None), "extra_forces", None)


_FIELDS = ("x", "y", "z", "vx", "vy", "vz", "ax", "ay", "az", "m")
_DTYPE = np.dtype({"names": list(_FIELDS), "formats": ["f8"] * len(_FIELDS),
                   "offsets": [getattr(rebound.Particle, f).offset for f in _FIELDS],
                   "itemsize": ctypes.sizeof(rebound.Particle)})


def _particles(sim: rebound.Simulation) -> np.ndarray:
    """NumPy-Sicht (ohne Kopie) auf die Teilchen von ``sim``: Felder x … az, m."""
    n = sim.N
    buf = (ctypes.c_char * (n * _DTYPE.itemsize)).from_address(ctypes.addressof(sim._particles.contents))
    return np.frombuffer(buf, dtype=_DTYPE)


def gr_precession_arcsec_per_century(a_au: float, e: float, gm_sun: float, period_days: float) -> float:
    """Erwartetes relativistisches Periheldrehung (Bogensekunden je julianisches Jahrhundert)."""
    per_orbit = 6.0 * math.pi * gm_sun / (C_AU_PER_DAY ** 2 * a_au * (1.0 - e * e))
    return math.degrees(per_orbit) * 3600.0 * 36525.0 / period_days


__all__ = ["C_AU_PER_DAY", "OBLATENESS", "Oblateness", "ExtraForces", "forces_of", "attach_counter", "PHYSICS_KEYS",
           "gr_precession_arcsec_per_century"]
