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
    ("EULER", "Euler (Lehrverfahren)",
     "Explizites Euler-Verfahren, 1. Ordnung. Bewusst schlecht: Bahnen spiralen nach außen, "
     "der Mond wird bei 1 Tag Schrittweite aus der Erdbahn geschleudert. Ohne Kollisionserkennung."),
]
STEP_CHOICES = [("1 Stunde", 1 / 24), ("6 Stunden", 0.25), ("1 Tag", 1.0), ("2 Tage", 2.0),
                ("5 Tage", 5.0), ("10 Tage", 10.0), ("30 Tage", 30.0)]
