"""Auswahllisten für Integratoren und Schrittweiten (Hauptfenster und Integratorvergleich)."""

INTEGRATOR_CHOICES = [   # (Kern-Name, Anzeige, Erklärung)
    ("IAS15", "IAS15 (adaptiv, 15. Ordnung)",
     "Standard. Passt die Schrittweite selbst an, Fehler auf Maschinengenauigkeit; "
     "rechnet auch nahe Vorbeiflüge und Raumschiffe im Erdorbit korrekt."),
    ("WHFAST", "WHFast (symplektisch)",
     "Wisdom-Holman: sehr schnell für Planetenbahnen, Energiefehler bleibt beschränkt. "
     "Feste Schrittweite – versagt bei engen Begegnungen und Raumschiffen nahe Planeten."),
    ("LEAPFROG", "Leapfrog (symplektisch, 2. Ordnung)",
     "Einfaches symplektisches Verfahren mit fester Schrittweite. "
     "Gut, um die Wirkung der Schrittweite zu zeigen."),
    ("BS", "Bulirsch-Stoer (adaptiv)",
     "Extrapolationsverfahren mit Schrittweitensteuerung; genau, meist langsamer als IAS15."),
    ("RK4", "Runge-Kutta 4 (Lehrverfahren)",
     "Klassisches Runge-Kutta, 4. Ordnung, feste Schrittweite. Genau, aber nicht symplektisch: "
     "der Energiefehler wächst langsam an. Gerechnet mit NumPy, ohne Kollisionserkennung."),
    ("AB4", "Adams-Bashforth 4 (Lehrverfahren)",
     "Explizites Mehrschrittverfahren, 4. Ordnung, feste Schrittweite: nur eine Kraftauswertung je "
     "Schritt (RK4: vier), weil es die Steigungen der drei vorigen Schritte wiederverwendet. Anlauf nach "
     "Start, Manöver oder Sprung mit RK4. Kleines Stabilitätsgebiet: Der Mond braucht ≤ 0,5 Tage, sonst "
     "wird er hinausgeschleudert. Gerechnet mit NumPy, ohne Kollisionserkennung."),
    ("AB2", "Adams-Bashforth 2 (Lehrverfahren)",
     "Explizites Zweischrittverfahren, 2. Ordnung: Schritt mit 3/2·f(n) − 1/2·f(n−1) aus den Steigungen "
     "dieses und des vorigen Schritts, eine Kraftauswertung je Schritt. Nicht symplektisch: Bahnen spiralen langsam nach außen. Anlauf mit RK4. "
     "Gerechnet mit NumPy, ohne Kollisionserkennung."),
    ("EULER", "Euler (Lehrverfahren)",
     "Explizites Euler-Verfahren, 1. Ordnung. Bewusst schlecht: Bahnen spiralen nach außen, "
     "der Mond wird bei 1 Tag Schrittweite aus der Erdbahn geschleudert. Ohne Kollisionserkennung."),
]
STEP_CHOICES = [("1 Minute", 1 / 1440), ("10 Minuten", 1 / 144), ("1 Stunde", 1 / 24), ("6 Stunden", 0.25), ("1 Tag", 1.0), ("2 Tage", 2.0),
                ("5 Tage", 5.0), ("10 Tage", 10.0), ("30 Tage", 30.0)]
PHYSICS_CHOICES = [   # (Schlüssel in Scenario.physics, Anzeige, Erklärung)
    ("moons", "Große Monde als eigene Körper",
     "13 große Monde (Io, Europa, Ganymed, Kallisto, Rhea, Titan, Iapetus, Ariel, Umbriel, Titania, "
     "Oberon, Triton, Charon) werden echte Körper der N-Körper-Rechnung: Sie ziehen an Raumschiffen "
     "und aneinander. Kleine Schritte nötig – Verfahren mit fester Schrittweite brauchen ≤ 1 Stunde."),
    ("relativity", "Relativität (Sonne)",
     "Allgemein-relativistische Korrektur für das Schwerefeld der Sonne. Am deutlichsten beim Merkur: "
     "Sein Perihel wandert dadurch zusätzlich um 43″ je Jahrhundert."),
    ("oblateness", "Abplattung (J2, J4)",
     "Abgeplattete Körper (Sonne, Erde, Mond, Mars, Riesenplaneten) ziehen nicht wie Punktmassen: "
     "Die Bahnebenen naher Monde und Satelliten drehen sich um die Polachse des Planeten."),
]
