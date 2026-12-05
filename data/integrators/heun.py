"""Heun-Verfahren (verbessertes Euler-Verfahren), 2. Ordnung – Beispiel für einen eigenen Integrator.

Eine Euler-Probe liefert eine zweite Steigung am Ende des Schritts; der eigentliche Schritt nimmt den
Mittelwert beider Steigungen. Doppelte Schrittweite → etwa vierfacher Fehler (Ordnung 2).
Erklärung der Schnittstelle: Handbuch, Abschnitt „Eigene Integratoren“.
"""
from nbody_core import register_integrator


@register_integrator(
    "HEUN", order=2,
    label={"de": "Heun (2. Ordnung)", "en": "Heun (2nd order)", "fr": "Heun (ordre 2)"},
    description={
        "de": "Verbessertes Euler-Verfahren: Mittelwert der Steigungen am Anfang und am Ende des "
              "Schritts. Ordnung 2, nicht symplektisch (Beispiel aus data/integrators/heun.py).",
        "en": "Improved Euler method: average of the slopes at the start and end of the step. "
              "Order 2, not symplectic (example from data/integrators/heun.py).",
        "fr": "Méthode d’Euler améliorée : moyenne des pentes au début et à la fin du pas. "
              "Ordre 2, non symplectique (exemple de data/integrators/heun.py).",
    })
def heun(pos, vel, gm, h, acc):
    a1 = acc(pos, gm, vel)
    pos2 = pos + h * vel                 # Euler-Probe ans Schrittende
    vel2 = vel + h * a1
    a2 = acc(pos2, gm, vel2)
    return pos + h / 2 * (vel + vel2), vel + h / 2 * (a1 + a2)
