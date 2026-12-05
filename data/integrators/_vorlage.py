"""Vorlage für einen eigenen Integrator.

So geht's:
1. Diese Datei kopieren und umbenennen, z. B. in „mein_verfahren.py“ (Dateien, deren Name mit _ beginnt,
   lädt die App nicht – diese Vorlage also auch nicht).
2. Namen, Beschriftung und die Schrittfunktion unten anpassen.
3. In der App „Integratoren → Eigene Integratoren neu laden“. Das Verfahren erscheint dann unter
   „Integrator“ und im Integratorvergleich.

Die Schrittfunktion rechnet EINEN Schritt der Länge h (Tage; negativ beim Rückwärtslauf):

    pos  Orte, NumPy-Array (N, 3) in AE
    vel  Geschwindigkeiten (N, 3) in AE/Tag
    gm   Gravitationsparameter (N,) in AE³/Tag² (G = 1)
    h    Schrittweite in Tagen
    acc  acc(pos, gm, vel) -> Beschleunigungen (N, 3) in AE/Tag², alle Kräfte des Szenarios
         (Newton, ggf. Relativität und Abplattung)

und gibt (neue Orte, neue Geschwindigkeiten) zurück, beide (N, 3). Mehrschrittverfahren (die frühere
Schritte brauchen) melden sich mit multistep=True an und bekommen ein sechstes Argument memory – siehe
adams_bashforth3.py. Mehr im Handbuch, Abschnitt „Eigene Integratoren“.
"""
from nbody_core import register_integrator


@register_integrator(
    "MEIN_VERFAHREN",                       # Name im Szenario: Großbuchstaben, Ziffern, _
    label="Mein Verfahren",                 # oder {"de": "…", "en": "…", "fr": "…"}
    description="Was das Verfahren macht (erscheint als Tooltip).",
    order=1,                                # Konvergenzordnung, falls bekannt (sonst weglassen)
    symplectic=False,
)
def mein_verfahren(pos, vel, gm, h, acc):
    a = acc(pos, gm, vel)
    # Hier das eigene Verfahren – als Platzhalter ein expliziter Euler-Schritt:
    return pos + h * vel, vel + h * a
