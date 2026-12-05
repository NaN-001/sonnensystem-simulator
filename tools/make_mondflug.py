"""Erzeugt das Beispielszenario ``scenarios/mondflug.json`` (Flug in eine Mondumlaufbahn, 3D).

Gegenstück zu Notebook 4 der Einstiegsserie (dort in 2D und mit Erde und Mond allein), hier im vollen
Sonnensystem mit der echten, geneigten und exzentrischen Mondbahn:

  1. Raumschiff in einer Kreisbahn 200 km über der Erde, in der Bahnebene des Mondes.
  2. Transferzündung (TLI) eine Stunde nach dem Start mit festem Δv in Flugrichtung; die Flugzeit
     ergibt sich daraus (etwas mehr als Hohmann-Δv → gut 3 Tage statt 5).
  3. Schießverfahren: Der Ort des Schiffs auf seiner Erdbahn (und damit der Zündpunkt) wird per Bisektion
     so gewählt, dass das Schiff den Mond in 100 km Höhe passiert – auf der Seite, auf der es den Mond
     rechtläufig umrundet (Drehsinn wie der Mond um die Erde).
  4. Bremszündung (LOI) im mondnächsten Punkt gegen die Flugrichtung, so dass eine Kreisbahn entsteht.
  5. Kontrolle: Höhe über dem Mond in den drei Tagen danach.

Aufruf:  .venv/bin/python tools/make_mondflug.py   (Dauer wenige Sekunden)
Wie bei ``make_swingby.py`` enthält das Szenario die fertigen Zahlen; beim Laden wird nichts optimiert.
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
from nbody_core.simulation import CollisionError, SolarSystemSimulation  # noqa: E402

EPOCH = "2027-03-01T00:00:00Z"
ALT_KM = 200.0
GOAL_KM = 100.0
TLI_KMS = 3.15
T_TLI = 1.0 / 24                     # Tage nach dem Start
OUT = ROOT / "scenarios" / "mondflug.json"
KMS = AU_KM / 86400.0                # AE/Tag → km/s

EPH = Ephemeris.load()
R_MOON_KM = EPH.bodies["Moon"].radius * AU_KM


def moon_plane() -> tuple[float, float]:
    """(Neigung, aufsteigender Knoten) der Mondbahn um die Erde zur Epoche, Grad, Ekliptik."""
    s = SolarSystemSimulation(Scenario(epoch=EPOCH), EPH)
    rel = s.state("Moon") - s.state("Earth")
    h = np.cross(rel[:3], rel[3:])
    inc = math.degrees(math.acos(h[2] / np.linalg.norm(h)))
    node = math.degrees(math.atan2(h[0], -h[1])) % 360
    return inc, node


INC, NODE = moon_plane()


def ship(theta: float) -> CustomBody:
    return CustomBody(
        id="ship", name="Selene", kind="spacecraft", mass_kg=0.0, radius_km=0.0,
        init={"type": "circularOrbit", "center": "Earth", "altitudeKm": ALT_KM, "inclinationDeg": round(INC, 4),
              "ascendingNodeDeg": round(NODE, 4), "longitudeDeg": theta},
        dry_mass_kg=10000.0, fuel_kg=30000.0, isp_s=450.0)


def tli() -> Maneuver:
    return Maneuver(body="ship", time=jd_to_iso(iso_to_jd(EPOCH) + T_TLI), delta_v_kms=(TLI_KMS, 0.0, 0.0),
                    center="Earth")


def scenario(theta: float, maneuvers: list[Maneuver]) -> Scenario:
    return Scenario(epoch=EPOCH, name="Mondflug", custom_bodies=[ship(theta)], maneuvers=maneuvers)


def perilune(theta: float) -> tuple[float, float, float]:
    """(vorzeichenbehaftete Mittelpunktsentfernung km, Zeitpunkt Tage, Höhe km). Vorzeichen: + wenn das
    Schiff den Mond rechtläufig umrundet (Drehimpuls relativ zum Mond parallel zur Mondbahnnormale)."""
    s = SolarSystemSimulation(scenario(theta, [tli()]), EPH)
    s.integrate_to(T_TLI + 2.0)
    try:
        t, d = s.closest_approach("ship", "Moon", T_TLI + 7.0, dt=0.02, xtol=1e-9)
    except CollisionError as e:                       # Aufprall: Abstand 0
        return 0.0, e.t, -R_MOON_KM
    rel = s.state("ship") - s.state("Moon")
    earth_moon = s.state("Moon") - s.state("Earth")
    n = np.cross(earth_moon[:3], earth_moon[3:])
    sign = 1.0 if np.dot(np.cross(rel[:3], rel[3:]), n) > 0 else -1.0
    return sign * d * AU_KM, t, d * AU_KM - R_MOON_KM


def main() -> None:
    print(f"Mondbahn: Neigung {INC:.3f}°, Knoten {NODE:.3f}°")
    thetas = np.arange(0.0, 360.0, 5.0)
    scan = [(th, perilune(th)[0]) for th in thetas]
    goal = R_MOON_KM + GOAL_KM
    # Kandidaten: benachbarte Rasterpunkte, zwischen denen die vorzeichenbehaftete Entfernung durch +goal geht
    # und die nahe am Mond liegen (sonst verfehlt das Schiff den Mond weit)
    pairs = [(a, b) for (a, fa), (b, fb) in zip(scan, scan[1:])
             if (fa - goal) * (fb - goal) < 0 and min(abs(fa), abs(fb)) < 60000]
    if not pairs:
        for th, f in scan:
            print(f"  θ = {th:5.1f}°: {f:12.0f} km")
        sys.exit("kein Zündpunkt gefunden")
    lo, hi = pairs[0]
    flo = perilune(lo)[0] - goal
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        fm = perilune(mid)[0] - goal
        if (fm < 0) == (flo < 0):
            lo, flo = mid, fm
        else:
            hi = mid
        if hi - lo < 1e-7:
            break
    theta = round(0.5 * (lo + hi), 7)
    _signed, t_p, alt = perilune(theta)
    print(f"Zündpunkt θ = {theta:.6f}°, Perilun nach {(t_p - T_TLI) * 24:.1f} h in {alt:.2f} km Höhe")

    # Bremszündung im Perilun (Zeit auf die Sekunde gerundet wie im gespeicherten Szenario)
    t_loi = round((iso_to_jd(EPOCH) + t_p) * 86400) / 86400 - iso_to_jd(EPOCH)
    s = SolarSystemSimulation(scenario(theta, [tli()]), EPH)
    s.integrate_to(t_loi)
    rel = s.state("ship") - s.state("Moon")
    r, v = float(np.linalg.norm(rel[:3])), float(np.linalg.norm(rel[3:]))
    v_circ = math.sqrt((EPH.bodies["Moon"].gm + 0.0) / r)
    dv = round((v_circ - v) * KMS, 5)
    loi = Maneuver(body="ship", time=jd_to_iso(iso_to_jd(EPOCH) + t_loi), delta_v_kms=(dv, 0.0, 0.0), center="Moon")
    print(f"Bremszündung: {dv:.4f} km/s (v = {v * KMS:.3f} km/s, Kreisbahn {v_circ * KMS:.3f} km/s)")

    sc = dataclasses.replace(scenario(theta, [tli(), loi]), description=DESCRIPTION.format(**FACTS(t_p, alt, dv)),
                             translations=TRANSLATIONS(t_p, alt, dv),
                             view={"focus": "Earth", "distanceMode": "linear", "daysPerSecond": 0.1,
                                   "forecastDays": 6, "forecastBody": "ship"})
    # Kontrolle: Höhe über dem Mond nach dem Einschwenken
    s = SolarSystemSimulation(sc, EPH)
    hs = []
    for t in np.arange(t_loi + 0.01, t_loi + 3.0, 0.005):
        s.integrate_to(t)
        hs.append(s.distance("ship", "Moon") * AU_KM - R_MOON_KM)
    print(f"Kontrolle: Höhe über dem Mond in 3 Tagen {min(hs):.1f} … {max(hs):.1f} km")
    if not (50 < min(hs) and max(hs) < 200):
        sys.exit("Mondumlaufbahn nicht wie geplant")
    save_scenario(sc, OUT)
    print("geschrieben:", OUT.relative_to(ROOT))


def FACTS(t_p: float, alt: float, dv: float) -> dict:
    hours = (t_p - T_TLI) * 24
    return {"h": f"{hours:.0f}", "d": f"{hours / 24:.1f}".replace(".", ","), "dv": f"{-dv:.2f}".replace(".", ","),
            "h_en": f"{hours:.0f}", "d_en": f"{hours / 24:.1f}", "dv_en": f"{-dv:.2f}"}


DESCRIPTION = (
    "Das Raumschiff Selene kreist 200 km über der Erde, in der Bahnebene des Mondes. Eine Stunde nach dem "
    "Start zündet es 3,15 km/s in Flugrichtung (Transferzündung, TLI) und fliegt in {h} Stunden (≈ {d} Tagen) "
    "zum Mond. Der Zündpunkt ist so gewählt, dass es den Mond in 100 km Höhe passiert. Dort bremst es um "
    "{dv} km/s und schwenkt in eine Kreisbahn um den Mond ein.\n\n"
    "Beobachten: Fokus auf den Mond legen, sobald das Schiff ankommt. Ohne Bremszündung (Manöver auf der "
    "Zeitleiste löschen) fliegt es um den Mond herum und zurück in Richtung Erde.\n\n"
    "Ausprobieren im Integratorvergleich (Reiter neben „Manöver und Vorhersage“, Abweichung von: Selene): "
    "gleich nach dem Start Lauf A = Runge-Kutta 4 mit 10 Minuten wählen und mit „B = A, halber Schritt“ "
    "vergleichen, danach Adams-Bashforth 4 und Leapfrog mit derselben Schrittweite. Wie klein muss die "
    "Schrittweite sein, damit das Schiff mit festen Schritten am Mond ankommt? (Eine Erdumrundung in 200 km "
    "Höhe dauert 88 Minuten; IAS15 wählt seine Schritte selbst.)\n\n"
    "Wie Notebook 4 der Einstiegsserie, aber in 3D: mit Sonne, geneigter und elliptischer Mondbahn. "
    "Erzeugt mit tools/make_mondflug.py.")


def TRANSLATIONS(t_p: float, alt: float, dv: float) -> dict:
    f = FACTS(t_p, alt, dv)
    return {
        "en": {"name": "Flight to the Moon",
               "description": (
                   "The spacecraft Selene orbits 200 km above Earth, in the orbital plane of the Moon. One hour "
                   "after the start it fires 3.15 km/s in the direction of flight (trans-lunar injection, TLI) and "
                   "reaches the Moon in {h_en} hours (≈ {d_en} days). The burn point is chosen so that it passes "
                   "the Moon at an altitude of 100 km. There it brakes by {dv_en} km/s and enters a circular orbit "
                   "around the Moon.\n\n"
                   "Observe: Put the focus on the Moon once the spacecraft arrives. Without the braking burn "
                   "(delete the maneuver on the timeline) it swings around the Moon and back towards Earth.\n\n"
                   "Try it in the integrator comparison (tab next to “Maneuvers and forecast”, deviation of: "
                   "Selene): right after the start, choose run A = Runge-Kutta 4 with 10 minutes and compare with "
                   "“B = A, half step”, then Adams-Bashforth 4 and leapfrog with the same step. How small must the "
                   "step be for the spacecraft to reach the Moon with fixed steps? (One orbit around Earth at "
                   "200 km takes 88 minutes; IAS15 chooses its own steps.)\n\n"
                   "Like notebook 4 of the getting-started series, but in 3D: with the Sun and the inclined, "
                   "elliptical lunar orbit. Generated with tools/make_mondflug.py.").format(**f)},
        "fr": {"name": "Vol vers la Lune",
               "description": (
                   "Le vaisseau Selene tourne à 200 km au-dessus de la Terre, dans le plan de l’orbite lunaire. Une "
                   "heure après le départ, il allume son moteur : 3,15 km/s dans le sens du mouvement (injection "
                   "translunaire, TLI) ; il atteint la Lune en {h_en} heures (≈ {d} jours). Le point d’allumage est "
                   "choisi pour qu’il passe à 100 km d’altitude au-dessus de la Lune. Là, il freine de {dv} km/s "
                   "et se place sur une orbite circulaire autour de la Lune.\n\n"
                   "À observer : centrer la vue sur la Lune à l’arrivée du vaisseau. Sans la manœuvre de freinage "
                   "(la supprimer sur la frise chronologique), il contourne la Lune et repart vers la Terre.\n\n"
                   "À essayer dans la comparaison d’intégrateurs (onglet à côté de « Manœuvres et prévision », "
                   "écart pour : Selene) : juste après le départ, choisir pour le calcul A Runge-Kutta 4 avec "
                   "10 minutes et comparer avec « B = A, demi-pas », puis Adams-Bashforth 4 et saute-mouton avec "
                   "le même pas. Quelle doit être la taille du pas pour que le vaisseau atteigne la Lune avec des "
                   "pas fixes ? (Un tour de la Terre à 200 km dure 88 minutes ; IAS15 choisit lui-même ses pas.)\n\n"
                   "Comme le notebook 4 de la série d’initiation, mais en 3D : avec le Soleil et l’orbite lunaire "
                   "inclinée et elliptique. Généré avec tools/make_mondflug.py.").format(**f)},
    }


if __name__ == "__main__":
    main()
