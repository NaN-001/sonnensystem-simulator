"""Erzeugt scenarios/kepler_gesetze.json: die drei Keplerschen Gesetze an vier masselosen Körpern K1–K4
(nur die Sonne; K4 mit Flächensegmenten, view.areaSectors). Aufruf: .venv/bin/python tools/make_kepler.py"""
import json
from pathlib import Path

def body(id_, name, a, e, omega, M=0.0):
    return {"id": id_, "name": name, "kind": "planet", "massKg": 0.0, "radiusKm": 3000.0,
            "init": {"type": "keplerElements", "center": "Sun", "aAu": a, "e": e, "incDeg": 0.0,
                     "OmegaDeg": 0, "omegaDeg": omega, "MDeg": M}}

de = "\n\n".join([
    "Die drei Keplerschen Gesetze an vier gedachten Himmelskörpern K1 bis K4, die nur die Sonne spüren "
    "(masselos, ohne Planeten).",
    "1. Gesetz: Die Bahnen sind Ellipsen, die Sonne steht in einem Brennpunkt. K4 (große Halbachse 4 AE, "
    "Exzentrizität 0,7) kommt der Sonne bis auf 1,2 AE nahe und entfernt sich bis 6,8 AE.",
    "2. Gesetz: Der Fahrstrahl von der Sonne zum Körper überstreicht in gleichen Zeiten gleiche Flächen. "
    "Die farbigen Segmente bei K4 gehören je zu einem halben Jahr. Jedes hat dieselbe Fläche – die Zahl in AE² "
    "wird aus den gerechneten Orten bestimmt: schmal und lang weit draußen, kurz und breit nahe der Sonne, "
    "wo K4 viel schneller ist.",
    "3. Gesetz: Das Quadrat der Umlaufzeit wächst wie die dritte Potenz der großen Halbachse; in Jahren und AE "
    "gilt T² = a³. K1 (Kreis, 1 AE): 1 Jahr. K2 (Kreis, 2,52 AE): 4 Jahre (2,52³ ≈ 16 = 4²). K3 (Kreis, 4 AE) "
    "und K4 (Ellipse, 4 AE): beide 8 Jahre (4³ = 64 = 8²) – die Form der Bahn spielt keine Rolle. Ein Klick "
    "auf einen Körper zeigt a und die Umlaufzeit unter „Daten“.",
    "Fragen: Wie oft umrundet K1 die Sonne, während K4 einmal herumkommt? Wo ist K4 am schnellsten? Ändere mit "
    "„Körper bearbeiten“ die Exzentrizität von K4: Bleiben die Flächen gleich? Die Flächen erscheinen nur mit "
    "linearen Abständen (Reiter „Darstellung“) auch im Bild gleich groß."])
en = "\n\n".join([
    "Kepler's three laws, shown with four imaginary bodies K1 to K4 that feel only the Sun "
    "(massless, no planets).",
    "First law: orbits are ellipses with the Sun at one focus. K4 (semi-major axis 4 AU, eccentricity 0.7) "
    "comes as close as 1.2 AU to the Sun and recedes to 6.8 AU.",
    "Second law: the line from the Sun to the body sweeps out equal areas in equal times. Each coloured "
    "segment at K4 covers half a year. All have the same area – the number in AU² is computed from the "
    "simulated positions: narrow and long far out, short and wide near the Sun, where K4 moves much faster.",
    "Third law: the square of the orbital period grows like the cube of the semi-major axis; in years and AU, "
    "T² = a³. K1 (circle, 1 AU): 1 year. K2 (circle, 2.52 AU): 4 years (2.52³ ≈ 16 = 4²). K3 (circle, 4 AU) "
    "and K4 (ellipse, 4 AU): both 8 years (4³ = 64 = 8²) – the shape of the orbit does not matter. Click a "
    "body to see a and the period under “Data”.",
    "Questions: How many times does K1 go around the Sun while K4 completes one orbit? Where is K4 fastest? "
    "Change the eccentricity of K4 with “Edit body”: do the areas stay equal? The areas also look equal on "
    "screen only with linear distances (“Display” tab)."])
fr = "\n\n".join([
    "Les trois lois de Kepler, illustrées par quatre corps imaginaires K1 à K4 qui ne ressentent que le Soleil "
    "(sans masse, sans planètes).",
    "Première loi : les orbites sont des ellipses dont le Soleil occupe un foyer. K4 (demi-grand axe 4 UA, "
    "excentricité 0,7) s’approche du Soleil jusqu’à 1,2 UA et s’en éloigne jusqu’à 6,8 UA.",
    "Deuxième loi : le rayon Soleil–corps balaie des aires égales en des temps égaux. Chaque secteur coloré de "
    "K4 correspond à une demi-année. Tous ont la même aire – le nombre en UA² est calculé à partir des "
    "positions simulées : étroit et long loin du Soleil, court et large près de lui, là où K4 va bien plus vite.",
    "Troisième loi : le carré de la période croît comme le cube du demi-grand axe ; en années et en UA, "
    "T² = a³. K1 (cercle, 1 UA) : 1 an. K2 (cercle, 2,52 UA) : 4 ans (2,52³ ≈ 16 = 4²). K3 (cercle, 4 UA) "
    "et K4 (ellipse, 4 UA) : 8 ans tous les deux (4³ = 64 = 8²) – la forme de l’orbite ne compte pas. Un clic "
    "sur un corps affiche a et la période sous « Données ».",
    "Questions : combien de fois K1 fait-il le tour du Soleil pendant que K4 en fait un ? Où K4 est-il le plus "
    "rapide ? Modifie l’excentricité de K4 avec « Modifier le corps » : les aires restent-elles égales ? Les "
    "aires n’apparaissent égales à l’écran qu’avec les distances linéaires (onglet « Affichage »)."])
sc = {
    "version": 1,
    "name": "Die Keplerschen Gesetze",
    "description": de,
    "translations": {"en": {"name": "Kepler's laws", "description": en},
                     "fr": {"name": "Les lois de Kepler", "description": fr}},
    "epoch": "2030-01-01T00:00:00Z",
    "frame": "ICRF-ecliptic-J2000-barycentric",
    "units": {"length": "au", "time": "day"},
    "integrator": {"type": "IAS15"},
    "standardBodies": ["Sun"],
    "customBodies": [
        body("k1", "K1", 1.0, 0.0, 90.0),
        body("k2", "K2", 2.52, 0.0, 200.0),
        body("k3", "K3", 4.0, 0.0, 300.0),
        body("k4", "K4", 4.0, 0.7, 0.0),
    ],
    "view": {"focus": "Sun", "distanceMode": "linear", "daysPerSecond": 30.0, "forecastDays": 400,
             "viewRadiusAu": 5.0, "camera": "top",
             "areaSectors": {"body": "k4", "days": 182.625, "count": 16}},
}
(Path(__file__).resolve().parents[1] / "scenarios" / "kepler_gesetze.json").write_text(json.dumps(sc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
