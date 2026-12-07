"""Namen und Lehrtexte der Missionsszenarien (Deutsch, Englisch, Französisch).

Die Zahlen aus der Simulation stammen aus der Ausgabe von ``tools/make_missions.py``
(Abstände, Bahnenergie relativ zur Sonne je 15 Tage vor und nach dem Vorbeiflug, Summe der Manöver).
"""

_MODEL_DE = ("Modell: Anfangszustand (kurz nach dem Start, wenn die Oberstufen ausgebrannt sind) und Zielpunkte "
             "stammen aus der rekonstruierten Flugbahn von JPL Horizons. {extra}Wie die Navigation einer echten Sonde "
             "gleichen die Manöver kleine Abweichungen selbst aus; wer eines deutlich ändert, sieht, wie empfindlich "
             "die Bahn reagiert.")
_MODEL_EN = ("Model: The initial state (shortly after launch, once the upper stages have burned out) and the target "
             "points come from the reconstructed trajectory in JPL Horizons. {extra}Like the navigation of a real "
             "probe, the maneuvers correct small deviations by themselves; change one noticeably and you will see "
             "how sensitive the trajectory is.")
_MODEL_FR = ("Modèle : l’état initial (peu après le lancement, une fois les étages supérieurs éteints) et les points "
             "visés proviennent de la trajectoire reconstituée de JPL Horizons. {extra}Comme la navigation d’une vraie "
             "sonde, les manœuvres corrigent d’elles-mêmes les petits écarts ; si l’on en modifie une nettement, on "
             "voit à quel point la trajectoire est sensible.")

TEXTS = {
    "voyager1": {
        "de": {
            "name": "Voyager 1 (1977): Jupiter, Saturn und hinaus in den interstellaren Raum",
            "description": (
                "Voyager 1 startete am 5. 9. 1977 mit einer Titan-IIIE-Centaur-Rakete – 16 Tage nach ihrer "
                "Schwestersonde, aber auf einer schnelleren Bahn. Sie flog am 5. 3. 1979 in 349 000 km Abstand an "
                "Jupiter vorbei und am 12. 11. 1980 an Saturn. Dort führte die Bahn dicht am Mond Titan vorbei, was "
                "die Sonde steil nach Norden aus der Ebene der Planetenbahnen lenkte. Am 25. 8. 2012 überquerte sie "
                "bei rund 121 AE als erstes menschengemachtes Objekt die Heliopause.\n\n"
                "Beobachten: Im Reiter „Daten“ die Bahnenergie relativ zur Sonne verfolgen. Vor Jupiter ist sie negativ "
                "(−85 km²/s²: die Sonde wäre an die Sonne gebunden), danach positiv (+121 km²/s²) – Jupiter hat "
                "Voyager 1 aus dem Sonnensystem geschleudert. Saturn legt noch etwas zu (+142 km²/s²). Fokus auf "
                "Jupiter legen und den Vorbeiflug im Zeitraffer ansehen.\n\n"
                + _MODEL_DE.format(extra="Drei Kurskorrekturen (zusammen 149 m/s) fassen die echten kleinen "
                                         "Manöver und die Grenzen des Modells zusammen, vor allem den fehlenden "
                                         "Titan. ")
                + "\n\nFragen: Wie schnell ist Voyager 1 am Ende noch? Warum wird sie trotz positiver Bahnenergie "
                "immer langsamer?"),
        },
        "en": {
            "name": "Voyager 1 (1977): Jupiter, Saturn and on into interstellar space",
            "description": (
                "Voyager 1 was launched on 5 Sep 1977 on a Titan IIIE/Centaur rocket – 16 days after its twin, but on "
                "a faster trajectory. It flew past Jupiter on 5 Mar 1979 at a distance of 349,000 km and past Saturn "
                "on 12 Nov 1980. There its path led close to the moon Titan, which bent the probe steeply northward "
                "out of the plane of the planetary orbits. On 25 Aug 2012, at about 121 AU, it became the first "
                "human-made object to cross the heliopause.\n\n"
                "Observe: Follow the orbital energy relative to the Sun in the “Data” tab. Before Jupiter it is "
                "negative (−85 km²/s²: the probe would be bound to the Sun), afterward positive (+121 km²/s²) – "
                "Jupiter flung Voyager 1 out of the solar system. Saturn adds a little more (+142 km²/s²). Set the "
                "focus on Jupiter and watch the flyby at high speed.\n\n"
                + _MODEL_EN.format(extra="Three course corrections (149 m/s in total) stand for the real small "
                                         "maneuvers and the limits of the model, above all the missing Titan. ")
                + "\n\nQuestions: How fast is Voyager 1 at the end? Why does it keep slowing down even though its "
                "orbital energy is positive?"),
        },
        "fr": {
            "name": "Voyager 1 (1977) : Jupiter, Saturne et au-delà, vers l’espace interstellaire",
            "description": (
                "Voyager 1 a été lancée le 5 septembre 1977 par une fusée Titan IIIE-Centaur – 16 jours après sa "
                "jumelle, mais sur une trajectoire plus rapide. Elle a survolé Jupiter le 5 mars 1979 à 349 000 km "
                "et Saturne le 12 novembre 1980. Là, sa route passait près de la lune Titan, qui l’a déviée fortement "
                "vers le nord, hors du plan des orbites planétaires. Le 25 août 2012, à environ 121 UA, elle a été le "
                "premier objet fabriqué par l’homme à franchir l’héliopause.\n\n"
                "À observer : suivre dans l’onglet « Données » l’énergie orbitale par rapport au Soleil. Avant Jupiter, elle "
                "est négative (−85 km²/s² : la sonde serait liée au Soleil), ensuite positive (+121 km²/s²) – Jupiter "
                "a éjecté Voyager 1 du système solaire. Saturne ajoute encore un peu (+142 km²/s²). Centrer sur "
                "Jupiter et suivre le survol en accéléré.\n\n"
                + _MODEL_FR.format(extra="Trois corrections de trajectoire (149 m/s au total) représentent les "
                                         "petites manœuvres réelles et les limites du modèle, surtout l’absence de "
                                         "Titan. ")
                + "\n\nQuestions : quelle est encore la vitesse de Voyager 1 à la fin ? Pourquoi ralentit-elle "
                "toujours, alors que son énergie orbitale est positive ?"),
        },
    },
    "voyager2": {
        "de": {
            "name": "Voyager 2 (1977): die große Tour zu Jupiter, Saturn, Uranus und Neptun",
            "description": (
                "Voyager 2 startete am 20. 8. 1977. Eine seltene Stellung der äußeren Planeten (nur etwa alle 175 "
                "Jahre) erlaubte eine Kette von Swing-bys: Jupiter (9. 7. 1979), Saturn (26. 8. 1981), Uranus "
                "(24. 1. 1986) und Neptun (25. 8. 1989). Bis heute ist sie die einzige Sonde, die Uranus und Neptun "
                "besucht hat. Am 5. 11. 2018 überquerte sie bei rund 119 AE die Heliopause.\n\n"
                "Beobachten: Bahnenergie relativ zur Sonne im Reiter „Daten“ – vor Jupiter −120 km²/s², danach +47, nach "
                "Saturn +118, nach Uranus +148 km²/s²: Jeder Planet gibt Schwung für den nächsten. Bei Neptun sinkt "
                "sie dagegen auf +111 km²/s². Die Sonde flog 4 700 km über Neptuns Nordpol (real knapp 5 000 km), um "
                "danach den Mond Triton zu beobachten, und wurde dabei steil nach Süden abgelenkt.\n\n"
                + _MODEL_DE.format(extra="Fünf Kurskorrekturen (zusammen 173 m/s) fassen die echten kleinen "
                                         "Manöver und die Grenzen des Modells zusammen (Monde, Abplattung der "
                                         "Planeten …). ")
                + "\n\nFragen: Wie lange hätte der Flug zu Neptun auf einer Hohmann-Bahn gedauert (rund 30 Jahre statt "
                "12)? Wie verändert sich die Bahn, wenn eine der Korrekturen vor Saturn etwas größer ist?"),
        },
        "en": {
            "name": "Voyager 2 (1977): the Grand Tour to Jupiter, Saturn, Uranus and Neptune",
            "description": (
                "Voyager 2 was launched on 20 Aug 1977. A rare alignment of the outer planets (only about once every "
                "175 years) allowed a chain of swing-bys: Jupiter (9 Jul 1979), Saturn (26 Aug 1981), Uranus "
                "(24 Jan 1986) and Neptune (25 Aug 1989). To this day it is the only probe to have visited Uranus and "
                "Neptune. On 5 Nov 2018, at about 119 AU, it crossed the heliopause.\n\n"
                "Observe: Orbital energy relative to the Sun in the “Data” tab – before Jupiter −120 km²/s², afterward "
                "+47, after Saturn +118, after Uranus +148 km²/s²: each planet gives momentum for the next. At "
                "Neptune, by contrast, it drops to +111 km²/s². The probe passed 4,700 km above Neptune's north pole "
                "(in reality just under 5,000 km) in order to observe the moon Triton afterward, and was bent steeply "
                "southward.\n\n"
                + _MODEL_EN.format(extra="Five course corrections (173 m/s in total) stand for the real small "
                                         "maneuvers and the limits of the model (moons, oblateness of the "
                                         "planets …). ")
                + "\n\nQuestions: How long would the flight to Neptune have taken on a Hohmann transfer (about 30 "
                "years instead of 12)? How does the trajectory change if one of the corrections before Saturn is "
                "slightly larger?"),
        },
        "fr": {
            "name": "Voyager 2 (1977) : le grand tour vers Jupiter, Saturne, Uranus et Neptune",
            "description": (
                "Voyager 2 a été lancée le 20 août 1977. Une configuration rare des planètes extérieures (environ une "
                "fois tous les 175 ans) a permis une série d’assistances gravitationnelles : Jupiter (9 juillet 1979), "
                "Saturne (26 août 1981), Uranus (24 janvier 1986) et Neptune (25 août 1989). C’est aujourd’hui encore "
                "la seule sonde à avoir visité Uranus et Neptune. Le 5 novembre 2018, à environ 119 UA, elle a franchi "
                "l’héliopause.\n\n"
                "À observer : l’énergie orbitale par rapport au Soleil dans l’onglet « Données » – avant Jupiter −120 km²/s², "
                "ensuite +47, après Saturne +118, après Uranus +148 km²/s² : chaque planète donne de l’élan pour la "
                "suivante. À Neptune, elle baisse au contraire à +111 km²/s². La sonde est passée à 4 700 km "
                "au-dessus du pôle nord de Neptune (en réalité un peu moins de 5 000 km) pour observer ensuite la lune "
                "Triton, et a été fortement déviée vers le sud.\n\n"
                + _MODEL_FR.format(extra="Cinq corrections de trajectoire (173 m/s au total) représentent les "
                                         "petites manœuvres réelles et les limites du modèle (lunes, aplatissement "
                                         "des planètes …). ")
                + "\n\nQuestions : combien de temps aurait duré le voyage vers Neptune sur une orbite de Hohmann "
                "(environ 30 ans au lieu de 12) ? Comment la trajectoire change-t-elle si l’une des corrections avant "
                "Saturne est un peu plus grande ?"),
        },
    },
    "galileo": {
        "de": {
            "name": "Galileo (1989–1996): über Venus und zweimal die Erde zum Jupiter",
            "description": (
                "Galileo startete am 18. 10. 1989 mit dem Space Shuttle Atlantis und einer Oberstufe (IUS). Für den "
                "direkten Weg zum Jupiter reichte sie nicht; deshalb holte sich die Sonde Schwung bei der Venus "
                "(10. 2. 1990) und zweimal bei der Erde (8. 12. 1990 und 8. 12. 1992). Unterwegs flog sie als erste "
                "Raumsonde an Asteroiden vorbei: Gaspra (29. 10. 1991) und Ida (28. 8. 1993), bei dem sie den kleinen "
                "Mond Dactyl entdeckte. Im Juli 1994 beobachtete sie die Einschläge des Kometen Shoemaker-Levy 9 auf "
                "Jupiter, am 7. 12. 1995 schwenkte sie in eine Umlaufbahn um ihn ein.\n\n"
                "Beobachten: Die Bahnenergie relativ zur Sonne steigt bei jedem Vorbeiflug: −533 → −447 (Venus) → "
                "−280 (Erde) → −141 km²/s² (Erde). Erst danach reicht der sonnenfernste Punkt bis zur Jupiterbahn. "
                "Am Jupiter mit Fokus auf Jupiter: das Bremsmanöver im jupiternächsten Punkt (in der Simulation "
                "753 m/s) und am 14. 3. 1996 das Anheben des jupiternächsten Punkts (378 m/s; laut Horizons-Bahn "
                "real 377 m/s).\n\n"
                + _MODEL_DE.format(extra="Die Manöver im Zeitstrahl sind echte große Bahnmanöver und Kurskorrekturen, "
                                         "die die vielen kleinen echten Korrekturen und die Grenzen des Modells "
                                         "zusammenfassen. Die Asteroiden fliegen etwas weiter vorbei (Gaspra 1 900 km "
                                         "statt 1 600 km, Ida 2 700 km statt 2 400 km), weil ihre Bahnen nur ungefähr "
                                         "bekannt sind. Beim Einschwenken fehlt der Mond Io, an dem Galileo kurz "
                                         "vorher vorbeiflog und der mitbremste. Das Szenario reicht bis zum ersten "
                                         "Ganymed-Vorbeiflug am 27. 6. 1996; danach bestimmen die Monde den Kurs. ")
                + "\n\nFragen: Wie viel Treibstoff hätte die Energie aus den drei Vorbeiflügen gekostet? Warum bremst "
                "die Sonde im jupiternächsten Punkt und nicht weiter draußen?"),
        },
        "en": {
            "name": "Galileo (1989–1996): via Venus and Earth twice to Jupiter",
            "description": (
                "Galileo was launched on 18 Oct 1989 aboard the Space Shuttle Atlantis with an upper stage (IUS). "
                "That stage was too weak for the direct route to Jupiter, so the probe gained momentum at Venus "
                "(10 Feb 1990) and twice at Earth (8 Dec 1990 and 8 Dec 1992). On the way it became the first "
                "spacecraft to fly past asteroids: Gaspra (29 Oct 1991) and Ida (28 Aug 1993), where it discovered "
                "the small moon Dactyl. In July 1994 it observed the impacts of comet Shoemaker–Levy 9 on Jupiter, "
                "and on 7 Dec 1995 it entered orbit around the planet.\n\n"
                "Observe: The orbital energy relative to the Sun rises with every flyby: −533 → −447 (Venus) → −280 "
                "(Earth) → −141 km²/s² (Earth). Only then does the point farthest from the Sun reach Jupiter's orbit. "
                "At Jupiter, with the focus on Jupiter: the braking maneuver at the point closest to Jupiter "
                "(753 m/s in the simulation) and, on 14 Mar 1996, the raising of the point closest to Jupiter "
                "(378 m/s; according to the Horizons trajectory 377 m/s in reality).\n\n"
                + _MODEL_EN.format(extra="The maneuvers on the timeline are real major orbital maneuvers plus "
                                         "course corrections that stand for the many small real corrections and "
                                         "the limits of the model. The asteroids pass a little farther away "
                                         "(Gaspra 1,900 km instead of 1,600 km, Ida 2,700 km instead of 2,400 km) "
                                         "because their orbits are known only approximately. The orbit insertion "
                                         "lacks the moon Io, which Galileo passed shortly before and which helped "
                                         "to brake it. The scenario runs until the first Ganymede flyby on "
                                         "27 Jun 1996; after that the moons determine the course. ")
                + "\n\nQuestions: How much propellant would the energy from the three flybys have cost? Why does "
                "the probe brake at the point closest to Jupiter rather than farther out?"),
        },
        "fr": {
            "name": "Galileo (1989–1996) : par Vénus et deux fois la Terre jusqu’à Jupiter",
            "description": (
                "Galileo a été lancée le 18 octobre 1989 à bord de la navette spatiale Atlantis avec un étage "
                "supérieur (IUS). Celui-ci ne suffisait pas pour la route directe vers Jupiter ; la sonde a donc pris "
                "de l’élan auprès de Vénus (10 février 1990) et deux fois auprès de la Terre (8 décembre 1990 et "
                "8 décembre 1992). En chemin, elle a été la première sonde à survoler des astéroïdes : Gaspra "
                "(29 octobre 1991) et Ida (28 août 1993), autour duquel elle a découvert la petite lune Dactyle. En "
                "juillet 1994, elle a observé les impacts de la comète Shoemaker-Levy 9 sur Jupiter, puis s’est "
                "placée en orbite autour de la planète le 7 décembre 1995.\n\n"
                "À observer : l’énergie orbitale par rapport au Soleil augmente à chaque survol : −533 → −447 "
                "(Vénus) → −280 (Terre) → −141 km²/s² (Terre). Ce n’est qu’ensuite que le point le plus éloigné du "
                "Soleil atteint l’orbite de Jupiter. À Jupiter, centré sur la planète : la manœuvre de freinage au "
                "point le plus proche de Jupiter (753 m/s dans la simulation) et, le 14 mars 1996, le relèvement de "
                "ce point (378 m/s ; d’après la trajectoire Horizons, 377 m/s en réalité).\n\n"
                + _MODEL_FR.format(extra="Les manœuvres de la frise chronologique sont de vraies grandes manœuvres "
                                         "orbitales et des corrections de trajectoire qui représentent les "
                                         "nombreuses petites corrections réelles et les limites du modèle. Les "
                                         "astéroïdes passent un peu plus loin (Gaspra à 1 900 km au lieu de "
                                         "1 600 km, Ida à 2 700 km au lieu de 2 400 km), car leurs orbites ne sont "
                                         "connues qu’approximativement. Lors de la mise en orbite, il manque la lune "
                                         "Io, que Galileo venait de survoler et qui a contribué au freinage. Le "
                                         "scénario s’étend jusqu’au premier survol de Ganymède le 27 juin 1996 ; "
                                         "ensuite, ce sont les lunes qui déterminent la trajectoire. ")
                + "\n\nQuestions : combien de carburant aurait coûté l’énergie gagnée lors des trois survols ? "
                "Pourquoi la sonde freine-t-elle au point le plus proche de Jupiter et non plus loin ?"),
        },
    },
    "cassini": {
        "de": {
            "name": "Cassini (1997–2004): über Venus, Venus, Erde und Jupiter zum Saturn",
            "description": (
                "Cassini startete am 15. 10. 1997 mit einer Titan-IVB-Centaur-Rakete – mit 5,7 t eine der schwersten "
                "Planetensonden, an Bord die europäische Landesonde Huygens für den Mond Titan. Der Weg führte zweimal "
                "an der Venus vorbei (26. 4. 1998 und 24. 6. 1999), dann an der Erde (18. 8. 1999) und an Jupiter "
                "(30. 12. 2000). Am 1. 7. 2004 schwenkte Cassini in eine Umlaufbahn um Saturn ein.\n\n"
                "Beobachten: Zwischen den beiden Venus-Vorbeiflügen zündet am 3. 12. 1998 das Haupttriebwerk "
                "(452 m/s; laut Horizons-Bahn real 450 m/s) – erst dieses Manöver im tiefen Raum ermöglicht den "
                "zweiten Venus-Vorbeiflug. Venus und Erde passiert die Sonde in wenigen Hundert Kilometern Höhe "
                "(Simulation: 283 km, 595 km, 1 132 km; real 284 km, 623 km, 1 171 km). Am Saturn mit Fokus auf "
                "Saturn: das Bremsmanöver beim Einschwenken (684 m/s; real wurden in 96 Minuten 626 m/s abgebaut) und "
                "am 23. 8. 2004 das Anheben des saturnnächsten Punkts (395 m/s; real 393 m/s).\n\n"
                + _MODEL_DE.format(extra="Die Manöver im Zeitstrahl sind echte große Bahnmanöver und Kurskorrekturen, "
                                         "die die vielen kleinen echten Korrekturen und die Grenzen des Modells "
                                         "zusammenfassen. Das Szenario reicht bis zum ersten Titan-Vorbeiflug am "
                                         "26. 10. 2004; Titan ist nicht im Modell, danach weicht die Bahn ab. "
                                         "Huygens landete am 14. 1. 2005 auf Titan, Cassini umkreiste Saturn bis "
                                         "2017. ")
                + "\n\nFragen: Warum flog Cassini nicht direkt zum Saturn? Warum gewinnt die Sonde beim "
                "Erdvorbeiflug Bahnenergie (−266 → −111 km²/s²), obwohl sie danach langsamer ist?"),
        },
        "en": {
            "name": "Cassini (1997–2004): via Venus, Venus, Earth and Jupiter to Saturn",
            "description": (
                "Cassini was launched on 15 Oct 1997 on a Titan IVB/Centaur rocket – at 5.7 t one of the heaviest "
                "planetary probes, carrying the European lander Huygens for the moon Titan. Its route led past Venus "
                "twice (26 Apr 1998 and 24 Jun 1999), then past Earth (18 Aug 1999) and Jupiter (30 Dec 2000). On "
                "1 Jul 2004 Cassini entered orbit around Saturn.\n\n"
                "Observe: Between the two Venus flybys, the main engine fires on 3 Dec 1998 (452 m/s; according to "
                "the Horizons trajectory 450 m/s in reality) – only this deep-space maneuver makes the second Venus "
                "flyby possible. The probe passes Venus and Earth at altitudes of a few hundred kilometers "
                "(simulation: 283 km, 595 km, 1,132 km; in reality 284 km, 623 km, 1,171 km). At Saturn, with the "
                "focus on Saturn: the braking maneuver for orbit insertion (684 m/s; in reality 626 m/s were shed "
                "in 96 minutes) and, on 23 Aug 2004, the raising of the point closest to Saturn (395 m/s; in reality "
                "393 m/s).\n\n"
                + _MODEL_EN.format(extra="The maneuvers on the timeline are real major orbital maneuvers plus "
                                         "course corrections that stand for the many small real corrections and "
                                         "the limits of the model. The scenario runs until the first Titan flyby "
                                         "on 26 Oct 2004; Titan is not part of the model, so the trajectory "
                                         "diverges afterward. Huygens landed on Titan on 14 Jan 2005, and Cassini "
                                         "orbited Saturn until 2017. ")
                + "\n\nQuestions: Why didn't Cassini fly directly to Saturn? Why does the probe gain orbital energy "
                "at the Earth flyby (−266 → −111 km²/s²) even though it is slower afterward?"),
        },
        "fr": {
            "name": "Cassini (1997–2004) : par Vénus, Vénus, la Terre et Jupiter jusqu’à Saturne",
            "description": (
                "Cassini a été lancée le 15 octobre 1997 par une fusée Titan IVB-Centaur – avec 5,7 t, l’une des "
                "sondes planétaires les plus lourdes, emportant l’atterrisseur européen Huygens destiné à la lune "
                "Titan. Sa route l’a menée deux fois près de Vénus (26 avril 1998 et 24 juin 1999), puis près de la "
                "Terre (18 août 1999) et de Jupiter (30 décembre 2000). Le 1er juillet 2004, Cassini s’est placée en "
                "orbite autour de Saturne.\n\n"
                "À observer : entre les deux survols de Vénus, le moteur principal s’allume le 3 décembre 1998 "
                "(452 m/s ; d’après la trajectoire Horizons, 450 m/s en réalité) – seule cette manœuvre en espace "
                "lointain rend possible le second survol de Vénus. La sonde passe Vénus et la Terre à quelques "
                "centaines de kilomètres d’altitude (simulation : 283 km, 595 km, 1 132 km ; en réalité 284 km, "
                "623 km, 1 171 km). À Saturne, centré sur la planète : la manœuvre de freinage pour la mise en orbite "
                "(684 m/s ; en réalité, 626 m/s ont été perdus en 96 minutes) et, le 23 août 2004, le relèvement du "
                "point le plus proche de Saturne (395 m/s ; en réalité 393 m/s).\n\n"
                + _MODEL_FR.format(extra="Les manœuvres de la frise chronologique sont de vraies grandes manœuvres "
                                         "orbitales et des corrections de trajectoire qui représentent les "
                                         "nombreuses petites corrections réelles et les limites du modèle. Le "
                                         "scénario s’étend jusqu’au premier survol de Titan le 26 octobre 2004 ; "
                                         "Titan ne fait pas partie du modèle, la trajectoire diverge ensuite. "
                                         "Huygens s’est posé sur Titan le 14 janvier 2005, et Cassini a tourné "
                                         "autour de Saturne jusqu’en 2017. ")
                + "\n\nQuestions : pourquoi Cassini n’a-t-elle pas volé directement vers Saturne ? Pourquoi la sonde "
                "gagne-t-elle de l’énergie orbitale lors du survol de la Terre (−266 → −111 km²/s²), alors qu’elle "
                "est plus lente ensuite ?"),
        },
    },
    "new_horizons": {
        "de": {
            "name": "New Horizons (2006–2019): Jupiter, Pluto und Arrokoth",
            "description": (
                "New Horizons startete am 19. 1. 2006 mit einer Atlas-V-Rakete und einer zusätzlichen Feststoffstufe "
                "– mit gut 16 km/s relativ zur Erde schneller als jede Sonde zuvor; die Mondbahn kreuzte sie nach "
                "neun Stunden. Ein Swing-by an Jupiter am 28. 2. 2007 in 2,3 Mio. km Abstand verkürzte die Reise um "
                "rund drei Jahre. Am 14. 7. 2015 flog sie an Pluto vorbei, am 1. 1. 2019 am Kuipergürtel-Objekt "
                "Arrokoth.\n\n"
                "Beobachten: Die Bahnenergie relativ zur Sonne ist schon vom Start an positiv (+19 km²/s²) – New "
                "Horizons war nie an die Sonne gebunden. Jupiter erhöht sie auf +83 km²/s². Fokus auf Pluto legen und "
                "den Vorbeiflug ansehen: Pluto ist so leicht, dass er die Bahn kaum ablenkt.\n\n"
                + _MODEL_DE.format(extra="Vier Kurskorrekturen (zusammen 80 m/s) fassen die echten kleinen Manöver "
                                         "zusammen; die nach dem Pluto-Vorbeiflug steht für die Manöver vom Herbst "
                                         "2015, die die Sonde zu Arrokoth lenkten. Pluto steht in der App für den "
                                         "Schwerpunkt von Pluto und Charon; die Sonde passiert ihn in 15 100 km "
                                         "(real 12 500 km über Plutos Oberfläche). Arrokoth fliegt in 5 500 km "
                                         "vorbei statt in 3 500 km, weil seine Bahn nur ungefähr bekannt ist. ")
                + "\n\nFragen: Wie lange bräuchte New Horizons mit ihrer heutigen Geschwindigkeit bis zum nächsten "
                "Stern (4,2 Lichtjahre)? Warum lohnte sich der Umweg über Jupiter?"),
        },
        "en": {
            "name": "New Horizons (2006–2019): Jupiter, Pluto and Arrokoth",
            "description": (
                "New Horizons was launched on 19 Jan 2006 on an Atlas V rocket with an additional solid-fuel stage – "
                "at just over 16 km/s relative to Earth, faster than any probe before; it crossed the Moon's orbit "
                "after nine hours. A swing-by of Jupiter on 28 Feb 2007 at a distance of 2.3 million km shortened the "
                "journey by about three years. It flew past Pluto on 14 Jul 2015 and past the Kuiper belt object "
                "Arrokoth on 1 Jan 2019.\n\n"
                "Observe: The orbital energy relative to the Sun is positive right from launch (+19 km²/s²) – New "
                "Horizons was never bound to the Sun. Jupiter raises it to +83 km²/s². Set the focus on Pluto and "
                "watch the flyby: Pluto is so light that it hardly deflects the trajectory.\n\n"
                + _MODEL_EN.format(extra="Four course corrections (80 m/s in total) stand for the real small "
                                         "maneuvers; the one after the Pluto flyby represents the maneuvers of fall "
                                         "2015 that steered the probe toward Arrokoth. In the app, Pluto stands for "
                                         "the barycenter of Pluto and Charon; the probe passes it at 15,100 km (in "
                                         "reality 12,500 km above Pluto's surface). Arrokoth is passed at 5,500 km "
                                         "instead of 3,500 km because its orbit is known only approximately. ")
                + "\n\nQuestions: How long would New Horizons take at its present speed to reach the nearest star "
                "(4.2 light-years)? Why was the detour via Jupiter worth it?"),
        },
        "fr": {
            "name": "New Horizons (2006–2019) : Jupiter, Pluton et Arrokoth",
            "description": (
                "New Horizons a été lancée le 19 janvier 2006 par une fusée Atlas V dotée d’un étage supplémentaire à "
                "poudre – avec un peu plus de 16 km/s par rapport à la Terre, plus vite que toute sonde avant elle ; "
                "elle a croisé l’orbite de la Lune au bout de neuf heures. Une assistance gravitationnelle de Jupiter "
                "le 28 février 2007, à 2,3 millions de km, a raccourci le voyage d’environ trois ans. Elle a survolé "
                "Pluton le 14 juillet 2015, puis l’objet de la ceinture de Kuiper Arrokoth le 1er janvier 2019.\n\n"
                "À observer : l’énergie orbitale par rapport au Soleil est positive dès le lancement (+19 km²/s²) – "
                "New Horizons n’a jamais été liée au Soleil. Jupiter la porte à +83 km²/s². Centrer sur Pluton et "
                "suivre le survol : Pluton est si léger qu’il dévie à peine la trajectoire.\n\n"
                + _MODEL_FR.format(extra="Quatre corrections de trajectoire (80 m/s au total) représentent les "
                                         "petites manœuvres réelles ; celle qui suit le survol de Pluton tient lieu "
                                         "des manœuvres de l’automne 2015 qui ont dirigé la sonde vers Arrokoth. "
                                         "Dans l’application, Pluton représente le barycentre de Pluton et Charon ; "
                                         "la sonde le passe à 15 100 km (en réalité à 12 500 km au-dessus de la "
                                         "surface de Pluton). Arrokoth est survolé à 5 500 km au lieu de 3 500 km, "
                                         "car son orbite n’est connue qu’approximativement. ")
                + "\n\nQuestions : combien de temps faudrait-il à New Horizons, à sa vitesse actuelle, pour atteindre "
                "l’étoile la plus proche (4,2 années-lumière) ? Pourquoi le détour par Jupiter valait-il la peine ?"),
        },
    },
}
