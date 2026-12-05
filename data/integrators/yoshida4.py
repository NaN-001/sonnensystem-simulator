"""Yoshida-Verfahren 4. Ordnung (Forest–Ruth) – Beispiel für einen eigenen Integrator.

Drei Leapfrog-Schritte mit den Längen w₁h, w₀h, w₁h hintereinander; die Gewichte heben die Fehler
2. Ordnung gegenseitig auf (Yoshida 1990). Das Ergebnis ist symplektisch und von 4. Ordnung – so genau
wie RK4, aber ohne Energiedrift. Der mittlere Teilschritt läuft rückwärts (w₀ < 0).
"""
from nbody_core import register_integrator

_CBRT2 = 2.0 ** (1.0 / 3.0)
W1 = 1.0 / (2.0 - _CBRT2)
W0 = -_CBRT2 / (2.0 - _CBRT2)


def _leapfrog(pos, vel, gm, h, acc):
    """Drift-Kick-Drift (Störmer-Verlet)."""
    pos_half = pos + 0.5 * h * vel
    vel_new = vel + h * acc(pos_half, gm, vel)
    return pos_half + 0.5 * h * vel_new, vel_new


@register_integrator(
    "YOSHIDA4", order=4, symplectic=True,
    label={"de": "Yoshida (4. Ordnung, symplektisch)", "en": "Yoshida (4th order, symplectic)",
           "fr": "Yoshida (ordre 4, symplectique)"},
    description={
        "de": "Drei Leapfrog-Teilschritte mit den Gewichten w₁, w₀, w₁ (w₀ < 0). Ordnung 4 und "
              "symplektisch (Beispiel aus data/integrators/yoshida4.py).",
        "en": "Three leapfrog substeps with the weights w₁, w₀, w₁ (w₀ < 0). Order 4 and symplectic "
              "(example from data/integrators/yoshida4.py).",
        "fr": "Trois sous-pas saute-mouton avec les poids w₁, w₀, w₁ (w₀ < 0). Ordre 4 et "
              "symplectique (exemple de data/integrators/yoshida4.py).",
    })
def yoshida4(pos, vel, gm, h, acc):
    for w in (W1, W0, W1):
        pos, vel = _leapfrog(pos, vel, gm, w * h, acc)
    return pos, vel
