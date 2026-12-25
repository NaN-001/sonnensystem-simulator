"""Erzeugt scenarios/janus_epimetheus.json: der Bahntausch der Saturnmonde Janus und Epimetheus im
mitdrehenden System (view.horseshoe, siehe sonnensystem_app/coorbital.py).
Aufruf: .venv/bin/python tools/make_bahntausch.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nbody_core.ephemeris import STANDARD_BODIES  # noqa: E402

de = "\n\n".join([
    "Janus und Epimetheus teilen sich eine Bahn um Saturn, rund 151.450 km vom Mittelpunkt, gleich außerhalb der "
    "Ringe. Ihre Bahnen liegen nur etwa 50 km auseinander – weniger, als die Monde groß sind. Der innere ist etwas "
    "schneller und holt den äußeren in vier Jahren ein. Trotzdem stoßen sie nie zusammen: Kurz vorher tauschen sie "
    "die Bahnen.",
    "Warum? Beim Annähern zieht der vordere Mond den hinteren (inneren) nach vorn. Der gewinnt Energie, steigt "
    "auf eine höhere Bahn und wird dort langsamer. Der äußere wird gebremst, sinkt ab und wird schneller. "
    "Danach wächst der Abstand wieder. Näher als etwa 15.000 km kommen sie sich nicht.",
    "Was du siehst: den Blick von Norden auf Saturn. Die Ansicht dreht sich mit dem mittleren Umlauf der beiden "
    "Monde (16 Stunden 40 Minuten) mit; darum kriechen sie nur, statt zu kreisen. Die Abweichung von der mittleren "
    "Bahn ist 300-fach überhöht, Exzentrizität und Neigung sind weggelassen. Epimetheus (blau) beschreibt "
    "ein großes Hufeisen, Janus (orange) nur einen kurzen Bogen: Er hat 3,6-mal so viel Masse und weicht "
    "entsprechend weniger aus (±11 km statt ±39 km). Die wahren Werte stehen unten rechts.",
    "Achte auf den Januar 2014, 2018 und 2022: Dann tauschen sie. Eine volle Runde (zwei Tausche) dauert acht Jahre, "
    "bei 1 Monat/s gut anderthalb Minuten. Zuletzt geschah es im Januar 2026, das nächste Mal ist es "
    "Anfang 2030 so weit.",
    "Fragen: Welcher Mond ist gerade innen, und in welche Richtung bewegt er sich in dieser Ansicht? Warum "
    "wird ein Mond langsamer, wenn er nach vorn gezogen wird? Wie verhalten sich die Ausschläge der beiden Bahnen zu den Massen?",
    "Hinweis: Die Bewegung folgt der Gleichung für Hufeisenbahnen, angepasst an die JPL-Ephemeriden 1950–2050 "
    "(Abweichung meist um 1°). Sie ist nicht Teil der N-Körper-Rechnung. Die übrigen Saturnmonde "
    "sind ausgeblendet, weil sie im Zeitraffer nur flackern würden. „Neu (Sonnensystem heute)“ zeigt wieder die "
    "wirklichen Bahnen."])
en = "\n\n".join([
    "Janus and Epimetheus share an orbit around Saturn, about 151,450 km from its centre, just outside the rings. "
    "Their orbits are only about 50 km apart – less than the size of the moons. The inner one is slightly faster and "
    "catches up with the outer one within four years. Yet they never collide: shortly before that, they swap orbits.",
    "Why? As they approach, the leading moon pulls the trailing (inner) one forward. It gains energy, climbs to a "
    "higher orbit and becomes slower there. The outer one is held back, sinks and becomes faster. Then the gap "
    "grows again. They never get closer than about 15,000 km.",
    "What you see: Saturn from the north. The view turns with the mean orbital motion of the two moons (16 hours "
    "40 minutes), so they creep instead of circling. The deviation from the mean orbit is exaggerated 300 times; "
    "eccentricity and inclination are left out. Epimetheus (blue) traces a large horseshoe, Janus (orange) only a short "
    "arc: it has 3.6 times the mass and moves aside correspondingly less (±11 km instead of ±39 km). The true "
    "values are shown at the bottom right.",
    "Watch January 2014, 2018 and 2022: that is when they swap. A full round (two swaps) takes eight years, a good "
    "minute and a half at 1 month/s. The latest swap was in January 2026, the next one is due in early 2030.",
    "Questions: Which moon is on the inside right now, and which way does it move in this view? Why does a moon become "
    "slower when it is pulled forward? How do the excursions of the two orbits relate to the masses?",
    "Note: the motion follows the equation for horseshoe orbits, fitted to the JPL ephemerides 1950–2050 (typically "
    "within about 1°). It is not part of the N-body computation. Saturn's other moons are hidden because they would only "
    "flicker at this speed. “New (solar system today)” shows the real orbits again."])
fr = "\n\n".join([
    "Janus et Épiméthée partagent une même orbite autour de Saturne, à environ 151 450 km du centre, juste à "
    "l’extérieur des anneaux. Leurs orbites ne sont séparées que d’une cinquantaine de kilomètres – moins que la taille "
    "des lunes. La lune intérieure, un peu plus rapide, rattrape l’autre en quatre ans. Pourtant elles ne se heurtent "
    "jamais : juste avant, elles échangent leurs orbites.",
    "Pourquoi ? À l’approche, la lune de devant tire vers l’avant celle de derrière (l’intérieure). Celle-ci gagne de "
    "l’énergie, monte sur une orbite plus haute et y devient plus lente. L’extérieure est freinée, descend et devient plus "
    "rapide. Puis l’écart grandit de nouveau. Elles ne s’approchent jamais à moins de 15 000 km environ.",
    "Ce que tu vois : Saturne vu du nord. La vue tourne avec le mouvement moyen des deux lunes (16 heures 40 minutes) ; "
    "elles rampent donc au lieu de tourner. L’écart à l’orbite moyenne est amplifié 300 fois ; l’excentricité et "
    "l’inclinaison sont omises. Épiméthée (bleu) décrit un grand fer à cheval, Janus (orange) seulement un petit arc : sa "
    "masse est 3,6 fois plus grande et il s’écarte d’autant moins (±11 km au lieu de ±39 km). Les valeurs réelles "
    "figurent en bas à droite.",
    "Observe janvier 2014, 2018 et 2022 : c’est alors qu’elles échangent. Un tour complet (deux échanges) dure huit ans, "
    "un peu plus d’une minute et demie à 1 mois/s. Le dernier échange a eu lieu en janvier 2026, le prochain est attendu "
    "début 2030.",
    "Questions : quelle lune est à l’intérieur en ce moment, et dans quel sens se déplace-t-elle dans cette vue ? Pourquoi une "
    "lune ralentit-elle quand on la tire vers l’avant ? Quel est le rapport entre les écarts des deux orbites et les masses ?",
    "Remarque : le mouvement suit l’équation des orbites en fer à cheval, ajustée aux éphémérides du JPL 1950–2050 (à "
    "environ 1° près en général). Il ne fait pas partie du calcul à N corps. Les autres lunes de Saturne sont masquées, "
    "car elles ne feraient que clignoter à cette vitesse. « Nouveau (système solaire aujourd’hui) » montre de nouveau les "
    "orbites réelles."])
sc = {
    "version": 1,
    "name": "Janus und Epimetheus: Bahntausch am Saturn",
    "description": de,
    "translations": {"en": {"name": "Janus and Epimetheus: swapping orbits at Saturn", "description": en},
                     "fr": {"name": "Janus et Épiméthée : échange d’orbites autour de Saturne", "description": fr}},
    "epoch": "2013-07-01T00:00:00Z",          # Nordseite der Ringe beleuchtet (2009–2025), Tausch nach 7 Monaten
    "frame": "ICRF-ecliptic-J2000-barycentric",
    "units": {"length": "au", "time": "day"},
    "integrator": {"type": "IAS15"},
    "standardBodies": list(STANDARD_BODIES),
    "customBodies": [],
    "maneuvers": [],
    "view": {"focus": "Saturn", "distanceMode": "linear", "daysPerSecond": 30.0, "forecastDays": 400,
             "viewRadiusAu": 0.00118, "bodyScale": 63.096, "camera": "pole",
             "horseshoe": {"moons": ["Janus", "Epimetheus"], "exaggeration": 300}},
}
(ROOT / "scenarios" / "janus_epimetheus.json").write_text(json.dumps(sc, ensure_ascii=False, indent=2) + "\n",
                                                         encoding="utf-8")
