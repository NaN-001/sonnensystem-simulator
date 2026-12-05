"""Symplektisches Euler-Verfahren, 1. Ordnung – Beispiel für einen eigenen Integrator.

Gegenüber dem expliziten Euler-Verfahren ist nur die Reihenfolge vertauscht: erst die Geschwindigkeit
mit der Beschleunigung am alten Ort erneuern, dann den Ort mit der *neuen* Geschwindigkeit. Der Fehler
bleibt von 1. Ordnung, aber die Energie driftet nicht mehr weg, sondern schwankt nur – der Unterschied
symplektisch/nicht symplektisch in zwei Zeilen. Gut im Integratorvergleich gegen „Euler“.
"""
from nbody_core import register_integrator


@register_integrator(
    "SYMPL_EULER", order=1, symplectic=True,
    label={"de": "Symplektischer Euler", "en": "Symplectic Euler", "fr": "Euler symplectique"},
    description={
        "de": "Erst die Geschwindigkeit, dann den Ort mit der neuen Geschwindigkeit erneuern. "
              "Ordnung 1 wie Euler, aber symplektisch: Die Energie schwankt, statt wegzulaufen "
              "(Beispiel aus data/integrators/symplektischer_euler.py).",
        "en": "Update the velocity first, then the position with the new velocity. Order 1 like "
              "Euler, but symplectic: the energy oscillates instead of drifting "
              "(example from data/integrators/symplektischer_euler.py).",
        "fr": "Mettre à jour d’abord la vitesse, puis la position avec la nouvelle vitesse. Ordre 1 "
              "comme Euler, mais symplectique : l’énergie oscille au lieu de dériver "
              "(exemple de data/integrators/symplektischer_euler.py).",
    })
def symplectic_euler(pos, vel, gm, h, acc):
    vel_new = vel + h * acc(pos, gm, vel)
    return pos + h * vel_new, vel_new
