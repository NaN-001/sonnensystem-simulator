"""Adams-Bashforth 3 – Beispiel für ein Mehrschrittverfahren als eigener Integrator.

Mehrschrittverfahren verwenden die Steigungen zurückliegender Schritte wieder: hier

    y(n+1) = y(n) + h · (23 f(n) − 16 f(n−1) + 5 f(n−2)) / 12,   y = (pos, vel),  f = (vel, acc)

– nur eine Kraftauswertung je Schritt, Ordnung 3. Mit ``multistep=True`` bekommt die Schrittfunktion
ein Wörterbuch ``memory``, das von Schritt zu Schritt erhalten bleibt. Nach Start, Manöver, Sprung oder
geänderter Schrittweite ist es leer; dann läuft das Verfahren mit Heun-Schritten neu an (deren Fehler
h³ je Schritt stört die Ordnung 3 nicht, weil es nur zwei Schritte sind).
Erklärung der Schnittstelle: Handbuch, Abschnitt „Eigene Integratoren“.
"""
from nbody_core import register_integrator


@register_integrator(
    "AB3", order=3, multistep=True,
    label={"de": "Adams-Bashforth 3", "en": "Adams-Bashforth 3", "fr": "Adams-Bashforth 3"},
    description={
        "de": "Mehrschrittverfahren 3. Ordnung: eine Kraftauswertung je Schritt, Anlauf mit Heun "
              "(Beispiel aus data/integrators/adams_bashforth3.py).",
        "en": "Third-order multistep method: one force evaluation per step, started with Heun "
              "(example from data/integrators/adams_bashforth3.py).",
        "fr": "Méthode multipas d’ordre 3 : une évaluation des forces par pas, démarrage avec Heun "
              "(exemple de data/integrators/adams_bashforth3.py).",
    })
def adams_bashforth3(pos, vel, gm, h, acc, memory):
    a = acc(pos, gm, vel)
    f = memory.setdefault("f", [])       # Steigungen (vel, a), die jüngste zuletzt
    f.append((vel, a))
    del f[:-3]                           # nur die letzten drei behalten
    if len(f) < 3:                       # Anlauf: Heun-Schritt
        pos2, vel2 = pos + h * vel, vel + h * a
        a2 = acc(pos2, gm, vel2)
        return pos + h / 2 * (vel + vel2), vel + h / 2 * (a + a2)
    (v2, a2), (v1, a1), (v0, a0) = f[-3], f[-2], f[-1]          # n−2, n−1, n
    return (pos + h / 12 * (23 * v0 - 16 * v1 + 5 * v2),
            vel + h / 12 * (23 * a0 - 16 * a1 + 5 * a2))
