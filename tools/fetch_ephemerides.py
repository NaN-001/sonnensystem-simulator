"""Holt baryzentrische Zustandsvektoren (DE440 und JPL-Satellitenephemeriden) von JPL Horizons und
schreibt data/ephemerides.npz.

Aufruf (aus dem Projektordner):
    .venv/bin/python tools/fetch_ephemerides.py [--start 1950-01-01] [--stop 2100-01-01] [--step "1 mo"]
    .venv/bin/python tools/fetch_ephemerides.py --add Ceres Vesta …   (nur anhängen)

Bezugssystem: ICRF, Ekliptik und Äquinoktium J2000, Ursprung Baryzentrum des Sonnensystems
(Horizons CENTER='500@0'), Einheiten AE und AE/Tag, Zeitskala TDB. Monatliche Epochen: Die Simulation
startet an der nächstgelegenen Epoche und rechnet höchstens gut zwei Wochen bis zum Startdatum.

Drei Gruppen von Zeitreihen:
* Standardkörper (Sonne, Planeten, Mond, Pluto, die zehn größten Kleinplaneten) – ab Mars die Schwerpunkte der Planetensysteme, weil
  die GM-Werte von DE440 das ganze System (Planet + Monde) umfassen;
* Planetenzentren (``Jupiter:center`` …) für die Rechnung mit echten Monden;
* die 13 großen Monde (GM ≥ 80 km³/s²), die dann als eigene Körper mitgerechnet werden. Phobos,
  Deimos, Mimas, Enceladus, Tethys, Dione und Miranda bleiben kinematisch (satellites.json).
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

API = "https://ssd.jpl.nasa.gov/api/horizons.api"
ROOT = Path(__file__).resolve().parents[1]

# Name -> (Horizons-ID, GM in km^3/s^2 aus DE440, mittlerer Radius in km).
BODIES = {
    "Sun":     ("10",  132712440041.279419, 695700.0),
    "Mercury": ("199", 22031.868551,        2440.53),
    "Venus":   ("299", 324858.592000,       6051.8),
    "Earth":   ("399", 398600.435507,       6371.0),
    "Moon":    ("301", 4902.800118,         1737.4),
    "Mars":    ("4",   42828.375816,        3389.5),
    "Jupiter": ("5",   126712764.100000,    69911.0),
    "Saturn":  ("6",   37940584.841800,     58232.0),
    "Uranus":  ("7",   5794556.400000,      25362.0),
    "Neptune": ("8",   6836527.100580,      24622.0),
    "Pluto":   ("9",   975.500000,          1188.3),
    # Die zehn größten Kleinplaneten (Horizons-Kleinkörperdatenbank, ``;`` = Nummer). GM: DE440 für
    # Ceres, Vesta, Pallas, Hygiea; sonst aus den Massen der Satellitenbahnen (Eris: Holler et al. 2021,
    # Haumea: Ragozzine & Brown 2009, Gonggong: Kiss et al. 2019, Quaoar: Fraser et al. 2013), für
    # Makemake ein Schätzwert, Interamnia: Vernazza et al. 2021. Radien: mittlere Radien. Die Werte
    # sind für die Bahnen unerheblich (zu leicht), sie bestimmen nur die Anziehung auf Raumschiffe.
    "Ceres":      ("1;",      62.62890, 469.7),
    "Vesta":      ("4;",      17.28824, 262.7),
    "Pallas":     ("2;",      13.66588, 256.0),
    "Hygiea":     ("10;",      5.78,    216.5),
    "Interamnia": ("704;",     2.34,    166.0),
    "Eris":       ("136199;", 1108.0,  1163.0),
    "Haumea":     ("136108;", 267.4,    798.0),
    "Makemake":   ("136472;", 207.0,    715.0),
    "Gonggong":   ("225088;", 116.8,    615.0),
    "Quaoar":     ("50000;",   93.4,    545.0),
}
CENTERS = {"Jupiter": "599", "Saturn": "699", "Uranus": "799", "Neptune": "899", "Pluto": "999"}
# Mond -> (Horizons-ID, Planet); GM und Radius aus data/satellites.json (JPL-Satellitenparameter)
MOONS = {
    "Io": ("501", "Jupiter"), "Europa": ("502", "Jupiter"), "Ganymede": ("503", "Jupiter"),
    "Callisto": ("504", "Jupiter"), "Rhea": ("605", "Saturn"), "Titan": ("606", "Saturn"),
    "Iapetus": ("608", "Saturn"), "Ariel": ("701", "Uranus"), "Umbriel": ("702", "Uranus"),
    "Titania": ("703", "Uranus"), "Oberon": ("704", "Uranus"), "Triton": ("801", "Neptune"),
    "Charon": ("901", "Pluto"),
}


def query(command: str, start: str, stop: str, step: str) -> list[tuple[float, list[float]]]:
    params = {
        "format": "json",
        "COMMAND": f"'{command}'",
        "OBJ_DATA": "'NO'",
        "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'VECTORS'",
        "CENTER": "'500@0'",
        "REF_PLANE": "'ECLIPTIC'",
        "REF_SYSTEM": "'ICRF'",
        "START_TIME": f"'{start}'",
        "STOP_TIME": f"'{stop}'",
        "STEP_SIZE": f"'{step}'",
        "OUT_UNITS": "'AU-D'",
        "VEC_TABLE": "'2'",
        "VEC_CORR": "'NONE'",
        "CSV_FORMAT": "'YES'",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=300) as resp:
                payload = json.load(resp)
            break
        except OSError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    text = payload.get("result", "")
    if "$$SOE" not in text:
        raise RuntimeError(f"Horizons-Antwort ohne Daten für {command}:\n{text[:2000]}")
    block = text.split("$$SOE", 1)[1].split("$$EOE", 1)[0]
    rows = []
    for line in block.strip().splitlines():
        cols = [c.strip() for c in line.split(",")]
        rows.append((float(cols[0]), [float(v) for v in cols[2:8]]))
    return rows


def add_bodies(names: list[str], path: Path) -> int:
    """Hängt Standardkörper an eine vorhandene ephemerides.npz an (gleiche Epochen)."""
    with np.load(path, allow_pickle=False) as d:
        old_names = [str(n) for n in d["names"]]
        epochs = d["epochs"].tolist()
        states = list(d["states"])
        meta = json.loads(str(d["meta"]))
    jd0, jd1 = epochs[0], epochs[-1]
    for name in names:
        hid, gm, r = BODIES[name]
        print(f"Hole {name} ({hid}) …", flush=True)
        rows = query(hid, f"JD{jd0}", f"JD{jd1}", meta["step"])
        if len(rows) != len(epochs) or max(abs(a - b) for (a, _), b in zip(rows, epochs)) > 1e-6:
            raise RuntimeError(f"Epochen für {name} weichen ab")
        series = np.array([s for _, s in rows])
        if name in old_names:
            states[old_names.index(name)] = series
        else:
            old_names.append(name)
            states.append(series)
        meta["bodies"][name] = {"horizons_id": hid, "gm_km3_s2": gm, "radius_km": r}
        time.sleep(0.5)
    meta["added"] = {**meta.get("added", {}), **{n: time.strftime("%Y-%m-%d") for n in names}}
    if "Kleinkörper" not in meta["source"]:
        meta["source"] += "; JPL-Kleinkörperdatenbank (Kleinplaneten)"
    buf = io.BytesIO()
    np.savez_compressed(buf, names=np.array(old_names), epochs=np.array(epochs),
                        states=np.array(states, dtype=np.float64), meta=np.array(json.dumps(meta)))
    path.write_bytes(buf.getvalue())
    print(f"{len(epochs)} Epochen × {len(old_names)} Zeitreihen → {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="1950-01-01")
    ap.add_argument("--stop", default="2100-01-01")
    ap.add_argument("--step", default="1 mo")
    ap.add_argument("--out", default=str(ROOT / "data" / "ephemerides.npz"))
    ap.add_argument("--add", nargs="+", metavar="NAME",
                    help="nur diese Körper (aus BODIES) holen und an die vorhandene Datei anhängen; die übrigen "
                         "Zeitreihen bleiben unverändert")
    args = ap.parse_args()
    if args.add:
        return add_bodies(args.add, Path(args.out))

    sats = json.loads((ROOT / "data" / "satellites.json").read_text(encoding="utf-8"))["satellites"]
    series = {name: hid for name, (hid, _gm, _r) in BODIES.items()}
    series |= {f"{p}:center": hid for p, hid in CENTERS.items()}
    series |= {name: hid for name, (hid, _p) in MOONS.items()}

    epochs: list[float] | None = None
    states = []
    for name, hid in series.items():
        print(f"Hole {name} ({hid}) …", flush=True)
        rows = query(hid, args.start, args.stop, args.step)
        jds = [jd for jd, _ in rows]
        if epochs is None:
            epochs = jds
        elif jds != epochs:
            raise RuntimeError(f"Epochen für {name} weichen ab")
        states.append([s for _, s in rows])
        time.sleep(0.5)                                   # Horizons schonen

    meta = {
        "source": "JPL Horizons API: DE440 (Planeten, Mond), JUP365, SAT441, URA182, NEP098, PLU060 (Monde)",
        "frame": "ICRF, ecliptic and equinox J2000, solar-system barycenter",
        "time_scale": "TDB",
        "units": {"position": "au", "velocity": "au/day", "gm": "km^3/s^2", "radius": "km"},
        "start": args.start, "stop": args.stop, "step": args.step,
        "retrieved": time.strftime("%Y-%m-%d"),
        "bodies": {name: {"horizons_id": hid, "gm_km3_s2": gm, "radius_km": r}
                   for name, (hid, gm, r) in BODIES.items()},
        "centers": {p: {"horizons_id": hid} for p, hid in CENTERS.items()},
        "moons": {name: {"horizons_id": hid, "planet": planet, "gm_km3_s2": sats[name]["gm_km3_s2"],
                         "radius_km": sats[name]["radius_km"]} for name, (hid, planet) in MOONS.items()},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    np.savez_compressed(buf, names=np.array(list(series)), epochs=np.array(epochs),
                        states=np.array(states, dtype=np.float64), meta=np.array(json.dumps(meta)))
    out.write_bytes(buf.getvalue())
    print(f"{len(epochs)} Epochen × {len(series)} Zeitreihen → {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
