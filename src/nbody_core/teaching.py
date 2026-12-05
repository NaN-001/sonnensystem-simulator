"""Einfache Integratoren für den Lehrmodus – bewusst kurz und lesbar.

Zustand: Positionen ``pos`` und Geschwindigkeiten ``vel`` als (N, 3)-Arrays,
``gm`` als (N,)-Array der Gravitationsparameter (G = 1, Einheiten AE/Tag).
Jeder Schritt hat die Signatur ``step(pos, vel, gm, h) -> (pos, vel)``; über ``acc`` lässt sich eine
andere Beschleunigungsfunktion ``acc(pos, gm, vel)`` einsetzen (die App nutzt das für Relativität und
Abplattung; die relativistische Korrektur hängt auch von den Geschwindigkeiten ab).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
from scipy.integrate import solve_ivp

# (pos, vel, gm, h, acc=…, memory=…) -> (pos, vel); acc/memory optional, daher offene Signatur
Step = Callable[..., tuple[np.ndarray, np.ndarray]]


def accelerations(pos: np.ndarray, gm: np.ndarray, vel: np.ndarray | None = None) -> np.ndarray:
    """a_i = sum_{j != i} GM_j (r_j - r_i) / |r_j - r_i|^3  (direkte Summation; ``vel`` wird nicht
    gebraucht)."""
    diff = pos[None, :, :] - pos[:, None, :]          # diff[i, j] = r_j - r_i
    dist3 = np.sum(diff**2, axis=-1) ** 1.5
    np.fill_diagonal(dist3, np.inf)
    return np.sum(gm[None, :, None] * diff / dist3[:, :, None], axis=1)


def energy(pos: np.ndarray, vel: np.ndarray, gm: np.ndarray) -> float:
    """Gesamtenergie mal G (kinetisch + potentiell), mit GM als Masse."""
    kin = 0.5 * np.sum(gm * np.sum(vel**2, axis=1))
    diff = pos[None, :, :] - pos[:, None, :]
    dist = np.sqrt(np.sum(diff**2, axis=-1))
    iu = np.triu_indices(len(gm), k=1)
    pot = -np.sum(gm[iu[0]] * gm[iu[1]] / dist[iu])
    return float(kin + pot)


def euler_step(pos, vel, gm, h, acc=accelerations):
    """Explizites Euler-Verfahren (Ordnung 1, nicht symplektisch)."""
    a = acc(pos, gm, vel)
    return pos + h * vel, vel + h * a


def leapfrog_step(pos, vel, gm, h, acc=accelerations):
    """Leapfrog, Kick-Drift-Kick (Ordnung 2, symplektisch, zeitumkehrbar). Hängt ``acc`` von den
    Geschwindigkeiten ab (Relativität), nimmt der zweite Stoß die Halbschritt-Geschwindigkeit."""
    vel_half = vel + 0.5 * h * acc(pos, gm, vel)
    pos_new = pos + h * vel_half
    vel_new = vel_half + 0.5 * h * acc(pos_new, gm, vel_half)
    return pos_new, vel_new


def rk4_step(pos, vel, gm, h, acc=accelerations):
    """Klassisches Runge-Kutta-Verfahren (Ordnung 4)."""
    def f(p, v):
        return v, acc(p, gm, v)

    k1p, k1v = f(pos, vel)
    k2p, k2v = f(pos + 0.5 * h * k1p, vel + 0.5 * h * k1v)
    k3p, k3v = f(pos + 0.5 * h * k2p, vel + 0.5 * h * k2v)
    k4p, k4v = f(pos + h * k3p, vel + h * k3v)
    return (pos + h / 6 * (k1p + 2 * k2p + 2 * k3p + k4p),
            vel + h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v))


#: Adams-Bashforth: Gewichte der Steigungen f_n, f_{n-1}, … (Summe 1)
AB_WEIGHTS = {2: (3 / 2, -1 / 2),
              3: (23 / 12, -16 / 12, 5 / 12),
              4: (55 / 24, -59 / 24, 37 / 24, -9 / 24)}


def adams_bashforth_step(pos, vel, gm, h, acc=accelerations, memory=None, order: int = 2):
    """Adams-Bashforth der Ordnung ``order`` (2–4) für das System (pos, vel)' = (vel, a): eine
    Kraftauswertung je Schritt. ``memory`` (Wörterbuch) hält die letzten Steigungen; solange es
    weniger als ``order`` sind (Anlauf, auch nach jedem Leeren), rechnet ein RK4-Schritt.

    Explizite Mehrschrittverfahren sind nicht symplektisch, und ihr Stabilitätsgebiet berührt die
    imaginäre Achse kaum: Bei Schwingungen (Umläufen) wächst die Amplitude langsam (AB2) oder ab einer
    Schrittweite von etwa 0,43/ω schnell (AB4, ω = 2π/Umlaufzeit)."""
    weights = AB_WEIGHTS[order]
    memory = {} if memory is None else memory
    a = acc(pos, gm, vel)
    hist = memory.setdefault("f", [])
    hist.append((vel, a))
    del hist[:-order]
    if len(hist) < order:                                   # Anlauf: RK4, erste Steigung schon da
        k2v = acc(pos + 0.5 * h * vel, gm, vel + 0.5 * h * a)
        k2p = vel + 0.5 * h * a
        k3v = acc(pos + 0.5 * h * k2p, gm, vel + 0.5 * h * k2v)
        k3p = vel + 0.5 * h * k2v
        k4v = acc(pos + h * k3p, gm, vel + h * k3v)
        k4p = vel + h * k3v
        return (pos + h / 6 * (vel + 2 * k2p + 2 * k3p + k4p),
                vel + h / 6 * (a + 2 * k2v + 2 * k3v + k4v))
    dp = sum(w * f[0] for w, f in zip(weights, reversed(hist)))
    dv = sum(w * f[1] for w, f in zip(weights, reversed(hist)))
    return pos + h * dp, vel + h * dv


def ab2_step(pos, vel, gm, h, acc=accelerations, memory=None):
    """Adams-Bashforth 2 (Ordnung 2, Mehrschrittverfahren, Anlauf mit RK4)."""
    return adams_bashforth_step(pos, vel, gm, h, acc, memory, 2)


def ab4_step(pos, vel, gm, h, acc=accelerations, memory=None):
    """Adams-Bashforth 4 (Ordnung 4, Mehrschrittverfahren, Anlauf mit RK4)."""
    return adams_bashforth_step(pos, vel, gm, h, acc, memory, 4)


STEPPERS: dict[str, Step] = {"euler": euler_step, "leapfrog": leapfrog_step, "rk4": rk4_step,
                             "ab2": ab2_step, "ab4": ab4_step}
#: Mehrschrittverfahren: Schrittfunktion mit Argument ``memory``
MULTISTEP = {"ab2", "ab4"}


def integrate_fixed(method: str, pos, vel, gm, h: float, n_steps: int, record_every: int = 1):
    """Integriert mit fester Schrittweite. Gibt (t, pos_hist, vel_hist) zurück."""
    step = STEPPERS[method]
    memory: dict = {}
    pos, vel, gm = np.array(pos, float), np.array(vel, float), np.asarray(gm, float)
    ts, ps, vs = [0.0], [pos.copy()], [vel.copy()]
    for k in range(1, n_steps + 1):
        pos, vel = step(pos, vel, gm, h, memory=memory) if method in MULTISTEP else step(pos, vel, gm, h)
        if k % record_every == 0 or k == n_steps:
            ts.append(k * h)
            ps.append(pos.copy())
            vs.append(vel.copy())
    return np.array(ts), np.array(ps), np.array(vs)


def integrate_dop853(pos, vel, gm, t_end: float, rtol: float = 1e-10, atol: float = 1e-12, t_eval=None):
    """Adaptives Dormand-Prince-Verfahren 8. Ordnung über SciPy."""
    pos, vel, gm = np.array(pos, float), np.array(vel, float), np.asarray(gm, float)
    n = len(gm)

    def rhs(_t, y):
        p = y[: 3 * n].reshape(n, 3)
        v = y[3 * n:].reshape(n, 3)
        return np.concatenate([v.ravel(), accelerations(p, gm).ravel()])

    sol = solve_ivp(rhs, (0.0, t_end), np.concatenate([pos.ravel(), vel.ravel()]),
                    method="DOP853", rtol=rtol, atol=atol, t_eval=t_eval)
    if not sol.success:
        raise RuntimeError(sol.message)
    ps = sol.y[: 3 * n].T.reshape(-1, n, 3)
    vs = sol.y[3 * n:].T.reshape(-1, n, 3)
    return sol.t, ps, vs
