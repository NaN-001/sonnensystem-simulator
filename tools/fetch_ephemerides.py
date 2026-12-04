"""Holt baryzentrische Zustandsvektoren (DE440) von JPL Horizons und schreibt
data/ephemerides.json.

Aufruf (aus dem Projektordner):
    .venv/bin/python tools/fetch_ephemerides.py [--start 1950-01-01] [--stop 2100-01-01] [--step "1 y"]

Bezugssystem: ICRF, Ekliptik und Äquinoktium J2000, Ursprung Baryzentrum
des Sonnensystems (Horizons CENTER='500@0'), Einheiten AE und AE/Tag,
Zeitskala TDB.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://ssd.jpl.nasa.gov/api/horizons.api"

# Name -> (Horizons-ID, GM in km^3/s^2 aus DE440, mittlerer Radius in km).
# Für Mars bis Pluto werden die Systembaryzentren benutzt, weil die GM-Werte
# das ganze System (Planet + Monde) umfassen.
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
    with urllib.request.urlopen(url, timeout=120) as resp:
        payload = json.load(resp)
    text = payload.get("result", "")
    if "$$SOE" not in text:
        raise RuntimeError(f"Horizons-Antwort ohne Daten für {command}:\n{text[:2000]}")
    block = text.split("$$SOE", 1)[1].split("$$EOE", 1)[0]
    rows = []
    for line in block.strip().splitlines():
        cols = [c.strip() for c in line.split(",")]
        jd = float(cols[0])
        state = [float(v) for v in cols[2:8]]
        rows.append((jd, state))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", default="1950-01-01")
    ap.add_argument("--stop", default="2100-01-01")
    ap.add_argument("--step", default="1 y")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data" / "ephemerides.json"))
    args = ap.parse_args()

    epochs_jd: list[float] | None = None
    states: dict[str, list[list[float]]] = {}
    for name, (hid, _gm, _r) in BODIES.items():
        print(f"Hole {name} ({hid}) ...", flush=True)
        rows = query(hid, args.start, args.stop, args.step)
        jds = [jd for jd, _ in rows]
        if epochs_jd is None:
            epochs_jd = jds
        elif jds != epochs_jd:
            raise RuntimeError(f"Epochen für {name} weichen ab")
        states[name] = [s for _, s in rows]
        time.sleep(0.5)  # Horizons schonen

    data = {
        "meta": {
            "source": "JPL Horizons API, Ephemeride DE440",
            "frame": "ICRF, ecliptic and equinox J2000, solar-system barycenter",
            "time_scale": "TDB",
            "units": {"position": "au", "velocity": "au/day", "gm": "km^3/s^2", "radius": "km"},
            "start": args.start, "stop": args.stop, "step": args.step,
            "retrieved": time.strftime("%Y-%m-%d"),
        },
        "bodies": {
            name: {"horizons_id": hid, "gm_km3_s2": gm, "radius_km": r}
            for name, (hid, gm, r) in BODIES.items()
        },
        "epochs_jd_tdb": epochs_jd,
        "states": states,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    print(f"{len(epochs_jd)} Epochen x {len(BODIES)} Körper -> {out} ({out.stat().st_size/1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
