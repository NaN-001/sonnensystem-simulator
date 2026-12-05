"""Gemeinsame Bausteine der Einstiegs-Notebooks."""

STYLE = '''import numpy as np
import matplotlib.pyplot as plt

# {{c_style}}
plt.rcParams.update({
    "figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8,
    "axes.edgecolor": "#9c9c9c", "axes.labelcolor": "#333333",
    "xtick.color": "#555555", "ytick.color": "#555555", "lines.linewidth": 2,
})
# {{c_colors}}
COLOR = {"exact": "#9c9c9c", "euler": "#257de0", "heun": "#f2a600", "rk4": "#00b894",
         "ab2": "#ee7fac", "leapfrog": "#f47230", "sympl": "#6a4ce2", "adaptive": "#ec4647"}'''

COMMON_WORDS = {
    "de": {"c_style": "Einheitliches, zurückhaltendes Diagramm-Layout (wie in den übrigen Notebooks)",
           "c_colors": "feste Farben je Verfahren (in allen Notebooks gleich)",
           "todo": "TODO", "exact": "exakt", "t": "Zeit t"},
    "en": {"c_style": "Uniform, unobtrusive plot style (as in the other notebooks)",
           "c_colors": "fixed colour per method (the same in all notebooks)",
           "todo": "TODO", "exact": "exact", "t": "time t"},
}


def words(**per_lang):
    """COMMON_WORDS um die Texte eines Notebooks ergänzen: words(de={...}, en={...})."""
    return {lang: {**COMMON_WORDS[lang], **per_lang.get(lang, {})} for lang in ("de", "en")}
