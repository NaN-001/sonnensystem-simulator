"""Erzeugt das Beispielszenario ``scenarios/jupiter_swingby.json`` (Jupiter-Swing-by).

Vorgehen wie im Startassistenten („Raumschiff starten …“):
  1. Raumschiff in einer Kreisbahn 300 km über der Erde (Ekliptik, rechtläufig).
  2. Lehrbuch-Hohmann zum Jupiter und das nächste Startfenster nach dem 1. 6. 2027
     (Zweikörpernäherung, liefert den 30. 11. 2027).
  3. Schießverfahren im vollen N-Körper-Modell (``transfer.aim``): Startdatum, Zündpunkt
     und Δv so, dass das Schiff 200 000 km über Jupiters Wolkenobergrenze vorbeifliegt.
  4. Kontrolle: heliozentrische Bahnenergie des Schiffs vor und nach dem Vorbeiflug.

Aufruf:  .venv/bin/python tools/make_swingby.py   (Dauer etwa eine Minute)
Das Ergebnis hängt nur von den Ephemeriden und REBOUND ab; die Datei im Repository ist
damit erzeugt worden. Beim Laden wird nichts mehr optimiert – das Szenario enthält die
fertigen Zahlen und ist so exakt reproduzierbar.
"""
from __future__ import annotations

import dataclasses
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nbody_core import AU_KM, CustomBody, Maneuver, Scenario, iso_to_jd, jd_to_iso, save_scenario  # noqa: E402
from nbody_core.ephemeris import Ephemeris  # noqa: E402
from nbody_core.simulation import SolarSystemSimulation  # noqa: E402
from nbody_core.transfer import aim, hohmann, next_window  # noqa: E402

ALT_KM = 300.0
GOAL_KM = 200_000.0
OUT = ROOT / "scenarios" / "jupiter_swingby.json"

DESCRIPTION = (
    "Eine Sonde startet aus einer Erdumlaufbahn (300 km) im Startfenster Ende 2027 zum Jupiter. "
    "Sie erreicht ihn nach gut 3,8 Jahren nahe ihrem sonnenfernsten Punkt – langsamer als Jupiter "
    "selbst – und fliegt 200 000 km über seiner Wolkenobergrenze hinter ihm vorbei.\n\n"
    "Beobachten: Fokus auf Jupiter legen und den Vorbeiflug (27. 9. 2031) im Zeitraffer ansehen. "
    "Relativ zu Jupiter ist die Geschwindigkeit vorher und nachher gleich (v∞ ≈ 6,4 km/s), ihre Richtung "
    "dreht sich aber um rund 130°. Relativ zur Sonne steigt die Geschwindigkeit dadurch von 7,4 auf "
    "17,9 km/s, die Bahnenergie von −138 auf etwa −10 km²/s²: Das Aphel wandert von 5,6 AE auf rund "
    "70 AE, weit jenseits der Neptunbahn (im Inspektor: Bahnenergie, Apoapsis).\n\n"
    "Fragen: Woher kommt die Energie? Was passiert, wenn die Sonde vor Jupiter vorbeifliegt "
    "(Manöver leicht ändern und die Vorhersage beobachten)? Wie viel Treibstoff hätte die "
    "gleiche Geschwindigkeit gekostet?")


def ship(theta: float) -> CustomBody:
    return CustomBody(
        id="probe", name="Jupitersonde", kind="spacecraft", mass_kg=0.0, radius_km=0.0,
        init={"type": "circularOrbit", "center": "Earth", "altitudeKm": ALT_KM, "inclinationDeg": 0.0,
              "ascendingNodeDeg": 0.0, "longitudeDeg": theta},
        dry_mass_kg=2000.0, fuel_kg=18000.0, isp_s=450.0)


def helio_energy(sc: Scenario, eph: Ephemeris, t: float) -> tuple[float, float]:
    """(Bahnenergie km²/s², Geschwindigkeit km/s) des Schiffs relativ zur Sonne zur Zeit t (Tage)."""
    s = SolarSystemSimulation(sc, eph)
    s.integrate_to(t)
    r = s.state("probe") - s.state("Sun")
    k = AU_KM / 86400.0
    mu = eph.bodies["Sun"].gm
    e = 0.5 * float(np.dot(r[3:], r[3:])) - mu / float(np.linalg.norm(r[:3]))
    return e * k * k, float(np.linalg.norm(r[3:])) * k


def main() -> None:
    eph = Ephemeris.load()
    base = Scenario(epoch="2027-06-01T00:00:00Z", name="Jupiter-Swing-by 2027–2031", custom_bodies=[ship(0.0)])
    sim = SolarSystemSimulation(base, eph)
    helio = lambda n: sim.state(n) - sim.state("Sun")  # noqa: E731
    mu_s, mu_e = eph.bodies["Sun"].gm, eph.bodies["Earth"].gm
    r_park = (eph.bodies["Earth"].radius * AU_KM + ALT_KM) / AU_KM
    plan = hohmann("Jupiter", helio("Earth"), helio("Jupiter"), mu_s, mu_e, r_park)
    win = next_window(helio("Earth"), helio("Jupiter"), mu_s, plan.phase)
    ep = math.floor(sim.epoch_jd + win - 0.5) + 0.5                  # Mitternacht davor
    print(f"Hohmann: Δv {plan.delta_v:.3f} km/s, Flugzeit {plan.tof:.0f} d, Fenster {jd_to_iso(ep)[:10]}")

    draft = dataclasses.replace(base, epoch=jd_to_iso(ep))

    def make_sim(dt: float) -> SolarSystemSimulation:
        return SolarSystemSimulation(dataclasses.replace(draft, epoch=jd_to_iso(ep + dt)), eph)

    goal = eph.bodies["Jupiter"].radius + GOAL_KM / AU_KM
    res = aim(make_sim, "probe", "Jupiter", plan, r_park, goal, 1.6 * plan.tof, max_evaluations=800)
    alt = (res.distance - eph.bodies["Jupiter"].radius) * AU_KM
    print(f"Schießverfahren: {res.evaluations} Versuche, Höhe {alt:,.0f} km, Ankunft nach {res.t_arrival:.0f} d")
    if not res.success:
        sys.exit("Ziel nicht erreicht")

    epoch = jd_to_iso(ep + res.date_shift)
    burn = Maneuver(body="probe", time=epoch, delta_v_kms=(res.prograde, 0.0, res.normal), center="Earth")
    sc = dataclasses.replace(
        base, epoch=epoch, description=DESCRIPTION, custom_bodies=[ship(res.longitude)], maneuvers=[burn],
        view={"focus": "Sun", "distanceMode": "komprimiert", "daysPerSecond": 30.0, "forecastDays": 2000,
              "forecastBody": "probe"})
    # Kontrolle im fertigen Szenario (Datum auf die Sekunde gerundet)
    a = SolarSystemSimulation(sc, eph).forecast("probe", res.t_arrival + 100).approaches["Jupiter"]
    e0, v0 = helio_energy(sc, eph, a.t - 60)
    e1, v1 = helio_energy(sc, eph, a.t + 60)
    print(f"Kontrolle: Vorbeiflug {(a.distance - eph.bodies['Jupiter'].radius) * AU_KM:,.0f} km, "
          f"Energie {e0:.1f} → {e1:.1f} km²/s², Geschwindigkeit {v0:.2f} → {v1:.2f} km/s")
    if e1 <= e0:
        sys.exit("kein Energiegewinn – Vorbeiflug auf der falschen Seite")
    save_scenario(sc, OUT)
    print("geschrieben:", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
