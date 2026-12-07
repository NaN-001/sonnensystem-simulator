"""Kleinkörper als Punktwolken: Asteroiden, Jupiter-Trojaner, Zentauren, Kuipergürtel
(echte Bahnelemente aus der JPL-SBDB) und eine schematische Oortsche Wolke.

Die Kleinkörper sind masselos und laufen auf ungestörten Keplerbahnen um die Sonne
(vektorisiert, ≈ 1 ms für 34 000 Objekte). Sie beeinflussen die N-Körper-Rechnung nicht.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from nbody_core.ephemeris import MINOR_PLANETS
from nbody_core.resources import DATA_DIR

DATA = DATA_DIR / "small_bodies.npz"
GM_SUN = 0.01720209895 ** 2                     # Gaußsche Gravitationskonstante², AE³/Tag²

# Gruppe -> (Anzeigename, SBDB-Klassen, Farbe)
GROUPS = {
    "belt": ("Asteroiden (Hauptgürtel u. a.)", None, "#a8a29e"),
    "trojans": ("Jupiter-Trojaner", {"TJN"}, "#f2a600"),
    "centaurs": ("Zentauren", {"CEN"}, "#9887ef"),
    "kuiper": ("Kuipergürtel (TNO)", {"TNO"}, "#7dd3fc"),
}


@dataclass
class OrbitSet:
    """Bahnelemente einer Gruppe, vorbereitet für schnelle Positionsrechnung."""
    a: np.ndarray
    e: np.ndarray
    M0: np.ndarray                               # mittlere Anomalie zur Epoche [rad]
    n: np.ndarray                                # mittlere Bewegung [rad/Tag]
    epoch: np.ndarray                            # JD
    P: np.ndarray                                # (N, 3) Richtung Perihel
    Q: np.ndarray                                # (N, 3) senkrecht dazu in der Bahnebene

    def __len__(self) -> int:
        return len(self.a)

    @classmethod
    def from_elements(cls, a, e, inc, Omega, omega, M, epoch) -> "OrbitSet":
        a, e = np.asarray(a, float), np.asarray(e, float)
        i, O, w = (np.radians(np.asarray(x, float)) for x in (inc, Omega, omega))
        cO, sO, ci, si, cw, sw = np.cos(O), np.sin(O), np.cos(i), np.sin(i), np.cos(w), np.sin(w)
        P = np.column_stack([cO * cw - sO * sw * ci, sO * cw + cO * sw * ci, sw * si])
        Q = np.column_stack([-cO * sw - sO * cw * ci, -sO * sw + cO * cw * ci, cw * si])
        return cls(a=a, e=e, M0=np.radians(np.asarray(M, float)), n=np.sqrt(GM_SUN / a ** 3),
                   epoch=np.asarray(epoch, float), P=P, Q=Q)

    def positions(self, jd: float) -> np.ndarray:
        """Heliozentrische Orte (N, 3) in AE, Ekliptik J2000, zum Zeitpunkt jd."""
        M = np.mod(self.M0 + self.n * (jd - self.epoch), 2 * np.pi)
        e = self.e
        E = np.where(e < 0.8, M, np.pi)
        for _ in range(30):                       # Newton; konvergiert auch für e ≈ 0,99
            dE = (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
            E -= dE
            if np.max(np.abs(dE)) < 1e-12:
                break
        x = self.a * (np.cos(E) - e)
        y = self.a * np.sqrt(1 - e * e) * np.sin(E)
        return x[:, None] * self.P + y[:, None] * self.Q


def load_groups(path: Path = DATA) -> dict[str, OrbitSet]:
    """Liest data/small_bodies.npz und teilt nach GROUPS auf (nur gebundene Bahnen)."""
    if not path.exists():
        return {}
    d = np.load(path)
    cls = d["cls"]
    ok = (d["e"] < 1.0) & (d["a"] > 0)
    # die zehn größten Kleinplaneten sind Standardkörper (Kugel mit Namen) – nicht doppelt als Punkt
    short = np.array([str(n).split(" (")[0].split(" ", 1)[-1] for n in d["names"]])
    ok &= ~np.isin(short, list(MINOR_PLANETS))
    out = {}
    assigned = np.zeros(len(cls), bool)
    for key, (_label, classes, _color) in GROUPS.items():
        if classes is None:
            continue
        sel = ok & np.isin(cls, list(classes))
        assigned |= sel
        out[key] = OrbitSet.from_elements(d["a"][sel], d["e"][sel], d["inc"][sel], d["Omega"][sel],
                                          d["omega"][sel], d["M"][sel], d["epoch_jd"][sel])
    sel = ok & ~assigned
    out["belt"] = OrbitSet.from_elements(d["a"][sel], d["e"][sel], d["inc"][sel], d["Omega"][sel],
                                         d["omega"][sel], d["M"][sel], d["epoch_jd"][sel])
    return {k: out[k] for k in GROUPS if k in out}


def oort_cloud(n: int = 8000, seed: int = 7) -> np.ndarray:
    """Schematische Oortsche Wolke (heliozentrisch, AE). Nicht beobachtet – Modellvorstellung:

    innere (Hills-)Wolke 2 000–20 000 AE, zur Ekliptik hin abgeflacht;
    äußere Wolke 20 000–100 000 AE, kugelförmig. Abstände log-gleichverteilt."""
    rng = np.random.default_rng(seed)
    n_in = n // 3
    r_in = 10 ** rng.uniform(np.log10(2e3), np.log10(2e4), n_in)
    r_out = 10 ** rng.uniform(np.log10(2e4), np.log10(1e5), n - n_in)
    lat_in = np.arcsin(np.clip(rng.normal(0, 0.35, n_in), -1, 1))       # abgeflacht
    lat_out = np.arcsin(rng.uniform(-1, 1, n - n_in))                   # isotrop
    r = np.concatenate([r_in, r_out])
    lat = np.concatenate([lat_in, lat_out])
    lon = rng.uniform(0, 2 * np.pi, n)
    return np.column_stack([r * np.cos(lat) * np.cos(lon), r * np.cos(lat) * np.sin(lon), r * np.sin(lat)])
