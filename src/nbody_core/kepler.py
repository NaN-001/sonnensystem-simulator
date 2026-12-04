"""Analytische Lösung des Zweikörperproblems (Referenz für Genauigkeitsvergleiche).

Die Propagation arbeitet direkt mit Zustandsvektoren über die Lagrange-
Koeffizienten f und g und die Differenz der exzentrischen Anomalie. Anders als
der Umweg über Bahnelemente bleibt sie auch bei fast kreisförmigen Bahnen mit
fast verschwindender Inklination genau (dort sind Ω und ω schlecht bestimmt).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

_TOL = 1e-11


@dataclass(frozen=True)
class OrbitalElements:
    """Oskulierende Bahnelemente (Winkel in Grad, Längen in AE, Zeiten in Tagen).

    Konventionen für die Sonderfälle: Bei Inklination ≈ 0 ist ``Omega = 0`` und
    ``omega`` die Länge des Perizentrums; bei Exzentrizität ≈ 0 ist ``omega = 0``
    und die wahre Anomalie wird vom aufsteigenden Knoten (bzw. der x-Achse) gezählt.
    Für Hyperbeln ist ``a < 0``, ``period`` und ``apoapsis`` sind unendlich.
    """
    a: float
    e: float
    inc: float
    Omega: float
    omega: float
    true_anomaly: float
    mean_anomaly: float
    period: float
    periapsis: float
    apoapsis: float
    specific_energy: float      # AE²/Tag²; < 0 gebunden, > 0 ungebunden

    @property
    def bound(self) -> bool:
        return self.specific_energy < 0


def elements_from_state(state: np.ndarray, mu: float) -> OrbitalElements:
    """Bahnelemente aus einem relativen Zustandsvektor (x, y, z, vx, vy, vz).

    ``mu`` = G(M + m) in AE³/Tag². Bezugsebene ist die x-y-Ebene (hier: Ekliptik).
    """
    r = np.asarray(state[:3], dtype=float)
    v = np.asarray(state[3:], dtype=float)
    rn, vn2 = float(np.linalg.norm(r)), float(v @ v)
    h = np.cross(r, v)
    hn = float(np.linalg.norm(h))
    if hn < _TOL * rn * math.sqrt(vn2 + 1e-300):
        raise ValueError("Radiale Bewegung: Bahnelemente sind nicht definiert")
    h_hat = h / hn
    node = np.array([-h[1], h[0], 0.0])
    nn = float(np.linalg.norm(node))
    e_vec = ((vn2 - mu / rn) * r - float(r @ v) * v) / mu
    e = float(np.linalg.norm(e_vec))
    energy = 0.5 * vn2 - mu / rn
    a = -mu / (2.0 * energy) if abs(energy) > 1e-300 else math.inf
    inc = math.acos(max(-1.0, min(1.0, h[2] / hn)))

    equatorial = nn < _TOL * hn
    circular = e < 1e-10
    n_hat = np.array([1.0, 0.0, 0.0]) if equatorial else node / nn
    Omega = 0.0 if equatorial else math.atan2(node[1], node[0])

    def angle(frm: np.ndarray, to: np.ndarray) -> float:
        return math.atan2(float(np.cross(frm, to) @ h_hat), float(frm @ to))

    if circular:
        omega = 0.0
        f = angle(n_hat, r)
    else:
        omega = angle(n_hat, e_vec)
        f = angle(e_vec / e, r)

    if e < 1.0:
        E = 2.0 * math.atan(math.sqrt((1.0 - e) / (1.0 + e)) * math.tan(f / 2.0))
        M = E - e * math.sin(E)
        period = 2.0 * math.pi * math.sqrt(a**3 / mu)
        apo = a * (1.0 + e)
    else:
        H = 2.0 * math.atanh(math.sqrt((e - 1.0) / (e + 1.0)) * math.tan(f / 2.0))
        M = e * math.sinh(H) - H
        period, apo = math.inf, math.inf
    q = hn**2 / (mu * (1.0 + e))               # Perizentrumsabstand, auch für Parabel/Hyperbel

    wrap = lambda x: math.degrees(x) % 360.0
    return OrbitalElements(a=a, e=e, inc=math.degrees(inc), Omega=wrap(Omega), omega=wrap(omega),
                           true_anomaly=wrap(f), mean_anomaly=math.degrees(M) if e >= 1 else wrap(M),
                           period=period, periapsis=q, apoapsis=apo, specific_energy=energy)


def propagate(state: np.ndarray, mu: float, t: float, tol: float = 1e-15) -> np.ndarray:
    """Zustand (x, y, z, vx, vy, vz) relativ zum Zentralkörper nach der Zeit t.

    Nur für gebundene (elliptische) Bahnen. ``mu`` = G(M + m).
    """
    r0 = np.asarray(state[:3], dtype=float)
    v0 = np.asarray(state[3:], dtype=float)
    r0n = float(np.linalg.norm(r0))
    sqmu = math.sqrt(mu)
    a = 1.0 / (2.0 / r0n - float(v0 @ v0) / mu)
    if a <= 0:
        raise ValueError("Nur elliptische Bahnen (a > 0) werden unterstützt")
    sqa = math.sqrt(a)
    n = sqmu / a**1.5
    sigma0 = float(r0 @ v0) / sqmu

    # Ganze Umläufe abspalten, damit die Kepler-Gleichung nur ΔE ∈ [0, 2π) löst.
    period = 2.0 * math.pi / n
    k = math.floor(t / period)
    tau = t - k * period
    M = n * tau

    # Kepler-Gleichung in ΔE:  M = ΔE − (1 − r0/a) sin ΔE + σ0/√a (1 − cos ΔE)
    c1, c2 = 1.0 - r0n / a, sigma0 / sqa
    dE = M
    for _ in range(100):
        s, c = math.sin(dE), math.cos(dE)
        F = dE - c1 * s + c2 * (1.0 - c) - M
        dF = 1.0 - c1 * c + c2 * s
        step = F / dF
        dE -= step
        if abs(step) < tol:
            break
    s, c = math.sin(dE), math.cos(dE)
    r = a + (r0n - a) * c + sigma0 * sqa * s

    f = 1.0 - a / r0n * (1.0 - c)
    g = tau + (s - dE) / n
    fdot = -sqmu * sqa / (r * r0n) * s
    gdot = 1.0 - a / r * (1.0 - c)
    return np.concatenate([f * r0 + g * v0, fdot * r0 + gdot * v0])
