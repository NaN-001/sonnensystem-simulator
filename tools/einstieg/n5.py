"""Notebook 5: Eigene Integratoren in der App *Sonnensystem* – Schnittstelle, Vergleich, Datei für die App."""
from make_einstieg import code, md, solution_code, solution_md

from .common import STYLE, words

FILES = {"de": "5_eigene_integratoren_app.ipynb", "en": "5_custom_integrators_app.ipynb"}

WORDS = words(
    de={"c_api": "Physik-Kern der App (ohne Oberfläche)",
        "c_sim": "Sonnensystem am 1. 1. 2020 mit dem Integrator cfg (alle Planeten, Mond, Pluto; 3D)",
        "c_trial": "Euler-Probe ans Schrittende",
        "c_stub_rk4": "wie rk4_nbody_step in Notebook 4, aber acc(pos, gm, vel)",
        "c_stub_se": "erst vel mit acc am alten Ort, dann pos mit der neuen Geschwindigkeit",
        "c_order": "Fehler gegen IAS15 nach 20 Tagen für zwei Schrittweiten",
        "c_copy": "zum Kopieren die nächste Zeile einkommentieren",
        "heun_label": "Mein Heun (2. Ordnung)", "rk4_label": "Mein RK4", "se_label": "Mein symplektischer Euler",
        "heun_desc": "Heun-Verfahren aus Notebook 5 der Einstiegsserie.",
        "ok_rk4": "✓ Ihr RK4 rechnet wie das eingebaute RK4.", "order": "gemessene Ordnung",
        "days": "Tage", "rel_e": "relativer Energiefehler", "dev": "Abweichung zu IAS15 (km)",
        "earth": "Erde", "moon": "Mond", "registered": "angemeldet:",
        "found": "Ordner der App gefunden:", "not_found": "Ordner der App (noch) nicht vorhanden:",
        "hint": "In der App: Menü „Integratoren“ → „Ordner für eigene Integratoren öffnen“ legt ihn an.",
        "loaded": "aus der Datei geladen:", "ok_se": "✓ Symplektischer Euler: Energie schwankt nur.",
        "ab2_label": "Mein Adams-Bashforth 2", "c_stub_ab2": "Steigung (vel, a) merken; ohne Vorgänger: RK4-Schritt",
        "ok_ab2": "✓ Ihr AB2 rechnet wie das eingebaute AB2.", "evals": "Kraftauswertungen",
        "c_cost": "ein Jahr, 0,5 Tage: Aufwand und Abweichung des Mondes"},
    en={"c_api": "physics core of the app (without user interface)",
        "c_sim": "solar system on 1 Jan 2020 with integrator cfg (all planets, Moon, Pluto; 3D)",
        "c_trial": "Euler trial step to the end of the step",
        "c_stub_rk4": "like rk4_nbody_step in notebook 4, but acc(pos, gm, vel)",
        "c_stub_se": "first vel with acc at the old position, then pos with the new velocity",
        "c_order": "error against IAS15 after 20 days for two step sizes",
        "c_copy": "uncomment the next line to copy",
        "heun_label": "My Heun (2nd order)", "rk4_label": "My RK4", "se_label": "My symplectic Euler",
        "heun_desc": "Heun's method from notebook 5 of the getting-started series.",
        "ok_rk4": "✓ Your RK4 computes like the built-in RK4.", "order": "measured order",
        "days": "days", "rel_e": "relative energy error", "dev": "deviation from IAS15 (km)",
        "earth": "Earth", "moon": "Moon", "registered": "registered:",
        "found": "App folder found:", "not_found": "App folder does not exist (yet):",
        "hint": "In the app: menu “Integrators” → “Open folder for custom integrators” creates it.",
        "loaded": "loaded from the file:", "ok_se": "✓ Symplectic Euler: the energy only oscillates.",
        "ab2_label": "My Adams-Bashforth 2", "c_stub_ab2": "remember the slope (vel, a); no predecessor: RK4 step",
        "ok_ab2": "✓ Your AB2 computes like the built-in AB2.", "evals": "force evaluations",
        "c_cost": "one year, 0.5 days: cost and deviation of the Moon"},
)

CELLS = [
    md(r"""
# 5 · Eigene Integratoren in der App *Sonnensystem*

**Frage:** Wie schlägt sich Ihr eigenes Verfahren im echten Sonnensystem – gegen die Verfahren, mit denen
Astronomen rechnen?

**Lernziele**

- Die Schnittstelle der App für eigene Integratoren kennen: eine **Schrittfunktion**
  `step(pos, vel, gm, h, acc)`.
- Heun, RK4 und den symplektischen Euler in dieser Form schreiben und anmelden, dazu Adams-Bashforth 2 als
  Mehrschrittverfahren.
- Eigene Verfahren mit dem **Integratorvergleich** der App gegen die eingebauten Verfahren antreten lassen.
- Eine Datei schreiben, die die App beim Start lädt.

Dieses Notebook braucht das Paket `nbody_core` (Physik-Kern der App). In der App-Installation und auf dem
JupyterHub ist es vorhanden.
""", r"""
# 5 · Custom integrators in the *Sonnensystem* app

**Question:** How does your own method do in the real solar system – against the methods astronomers use?

**Learning goals**

- Know the app's interface for custom integrators: a **step function** `step(pos, vel, gm, h, acc)`.
- Write Heun, RK4 and symplectic Euler in this form and register them, plus Adams-Bashforth 2 as a
  multistep method.
- Pit your own methods against the built-in ones with the app's **integrator comparison**.
- Write a file that the app loads at start-up.

This notebook needs the package `nbody_core` (the app's physics core). It is available in the app
installation and on the JupyterHub.
"""),
    code(STYLE),
    code('''
# {{c_api}}
from nbody_core import Scenario, register_integrator, custom_integrators
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import SolarSystemSimulation
from nbody_core.comparison import IntegratorComparison, RunConfig
from nbody_core.integrators import load_integrator_file
from nbody_core.constants import AU_KM

EPH = Ephemeris.load()

def solar_system(cfg):
    # {{c_sim}}
    return SolarSystemSimulation(Scenario(epoch="2020-01-01T00:00:00Z", integrator=cfg), EPH)

print(solar_system({"type": "IAS15"}).names)
'''),
    md(r"""
## Die Schnittstelle

In Notebook 4 hatte RK4 schon fast die richtige Form. Die App ruft für jeden Schritt

```python
pos_neu, vel_neu = step(pos, vel, gm, h, acc)
```

auf. Dabei ist

| Name | Bedeutung |
|---|---|
| `pos`, `vel` | Orte (AE) und Geschwindigkeiten (AE/Tag) aller Körper, Arrays der Form $(N, 3)$ |
| `gm` | Gravitationsparameter, Form $(N,)$, in AE³/Tag² (Raumschiffe: 0) |
| `h` | Schrittweite in Tagen (negativ beim Rückwärtslauf) |
| `acc` | Funktion `acc(pos, gm, vel)` → Beschleunigungen $(N, 3)$ |

`acc` enthält alle Kräfte, die im Szenario eingeschaltet sind – Newton, auf Wunsch auch Relativität und
Abplattung. Weil die relativistische Korrektur von der Geschwindigkeit abhängt, bekommt `acc` auch `vel`;
übergeben Sie immer die Geschwindigkeit, die zu den Orten gehört. Die Funktion darf `pos` und `vel` nicht
verändern, sondern gibt neue Arrays zurück.

Angemeldet wird mit `register_integrator` – hier als Dekorator:
""", r"""
## The interface

In notebook 4, RK4 already had almost the right form. For every step the app calls

```python
pos_new, vel_new = step(pos, vel, gm, h, acc)
```

where

| Name | Meaning |
|---|---|
| `pos`, `vel` | positions (AU) and velocities (AU/day) of all bodies, arrays of shape $(N, 3)$ |
| `gm` | gravitational parameters, shape $(N,)$, in AU³/day² (spacecraft: 0) |
| `h` | step size in days (negative when running backwards) |
| `acc` | function `acc(pos, gm, vel)` → accelerations $(N, 3)$ |

`acc` contains all forces switched on in the scenario – Newton and, if desired, relativity and oblateness.
Because the relativistic correction depends on the velocity, `acc` also receives `vel`; always pass the
velocity that belongs to the positions. The function must not modify `pos` and `vel` but returns new arrays.

Registration is done with `register_integrator` – here as a decorator:
"""),
    code('''
@register_integrator("MEIN_HEUN", order=2, label="{{heun_label}}", description="{{heun_desc}}")
def mein_heun(pos, vel, gm, h, acc):
    a1 = acc(pos, gm, vel)
    pos2, vel2 = pos + h * vel, vel + h * a1          # {{c_trial}}
    a2 = acc(pos2, gm, vel2)
    return pos + h / 2 * (vel + vel2), vel + h / 2 * (a1 + a2)

print("{{registered}}", [i.key for i in custom_integrators()])
'''),
    md(r"""
Ab jetzt ist `"MEIN_HEUN"` ein Integrator wie jeder andere: im Szenario (`{"type": "MEIN_HEUN", "dtDays": 1}`),
mit `set_integrator` und im Integratorvergleich.

### Die Ordnung im echten Sonnensystem messen

Wie in Notebook 1: Wir rechnen 20 Tage mit zwei Schrittweiten und vergleichen mit IAS15 (dem genauesten
Verfahren der App, praktisch exakt). Halbe Schrittweite → Fehler durch $2^p$.
""", r"""
From now on `"MEIN_HEUN"` is an integrator like any other: in the scenario (`{"type": "MEIN_HEUN",
"dtDays": 1}`), with `set_integrator` and in the integrator comparison.

### Measuring the order in the real solar system

As in notebook 1: we compute 20 days with two step sizes and compare with IAS15 (the most accurate method of
the app, practically exact). Half the step size → error divided by $2^p$.
"""),
    code('''
reference = solar_system({"type": "IAS15"})
reference.integrate_to(20.0)

def measured_order(key):
    # {{c_order}}
    err = []
    for dt in (0.5, 0.25):
        sim = solar_system({"type": key, "dtDays": dt})
        sim.integrate_to(20.0)
        err.append(np.abs(sim.positions() - reference.positions()).max())
    return np.log2(err[0] / err[1])

print("MEIN_HEUN: {{order}}", round(measured_order("MEIN_HEUN"), 2))
'''),
    md(r"""
## Aufgabe 1: Ihr RK4 in der App

Schreiben Sie `mein_rk4(pos, vel, gm, h, acc)` und melden Sie es als `"MEIN_RK4"` an (Ordnung 4). Die
Prüfzelle vergleicht es mit dem eingebauten RK4 der App.
""", r"""
## Exercise 1: your RK4 in the app

Write `mein_rk4(pos, vel, gm, h, acc)` and register it as `"MEIN_RK4"` (order 4). The check cell compares
it with the app's built-in RK4.
"""),
    code('''
@register_integrator("MEIN_RK4", order=4, label="{{rk4_label}}")
def mein_rk4(pos, vel, gm, h, acc):
    # {{todo}}: {{c_stub_rk4}}
    raise NotImplementedError
'''),
    solution_code('''
@register_integrator("MEIN_RK4", order=4, label="{{rk4_label}}")
def mein_rk4(pos, vel, gm, h, acc):
    k1x, k1v = vel, acc(pos, gm, vel)
    k2x, k2v = vel + h / 2 * k1v, acc(pos + h / 2 * k1x, gm, vel + h / 2 * k1v)
    k3x, k3v = vel + h / 2 * k2v, acc(pos + h / 2 * k2x, gm, vel + h / 2 * k2v)
    k4x, k4v = vel + h * k3v, acc(pos + h * k3x, gm, vel + h * k3v)
    return (pos + h / 6 * (k1x + 2 * k2x + 2 * k3x + k4x),
            vel + h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v))
'''),
    code('''
mine, builtin = solar_system({"type": "MEIN_RK4", "dtDays": 1.0}), solar_system({"type": "RK4", "dtDays": 1.0})
mine.integrate_to(30.0)
builtin.integrate_to(30.0)
assert np.allclose(mine.positions(), builtin.positions(), rtol=0, atol=1e-12)
print("{{ok_rk4}}", "{{order}}", round(measured_order("MEIN_RK4"), 2))
'''),
    md(r"""
## Der Integratorvergleich

Der Vergleich der App startet zwei Läufe mit denselben Anfangsdaten und rechnet zu jedem Lauf eine
IAS15-Referenz mit. Gemessen werden der relative Energiefehler und die Abweichung jedes Körpers zur Referenz
in km – dieselben Kurven, die die App im Vergleichsfenster zeigt.

Hier: Ihr Heun gegen das eingebaute `LEAPFROG`, beide mit einem halben Tag Schrittweite, ein Jahr lang.
Schauen Sie besonders auf den Mond: Er umrundet die Erde in 27 Tagen – mit 0,5 Tagen Schrittweite sind das
nur gut 50 Schritte pro Umlauf.
""", r"""
## The integrator comparison

The app's comparison starts two runs with the same initial data and computes an IAS15 reference alongside
each run. It measures the relative energy error and the deviation of each body from the reference in km –
the same curves the app shows in its comparison window.

Here: your Heun against the built-in `LEAPFROG`, both with a step size of half a day, for one year. Look at
the Moon in particular: it orbits the Earth in 27 days – with 0.5 days per step that is only just over 50
steps per orbit.
"""),
    code('''
def compare(configs, days=365.0, every=5.0):
    cmp = IntegratorComparison.start(solar_system({"type": "IAS15"}), configs)
    for t in np.arange(every, days + every / 2, every):
        cmp.advance(t)
    return cmp

def show(cmp, bodies=("Earth", "Moon")):
    fig, axs = plt.subplots(1, 1 + len(bodies), figsize=(13, 4))
    colors = {"MEIN_HEUN": COLOR["heun"], "LEAPFROG": COLOR["leapfrog"], "MEIN_RK4": COLOR["rk4"],
              "MEIN_SYMPL": COLOR["sympl"], "EULER": COLOR["euler"], "MEIN_AB2": COLOR["ab2"]}
    names = {"Earth": "{{earth}}", "Moon": "{{moon}}"}
    for run in cmp.runs:
        hist = run.history()
        c = colors.get(run.config.integrator, "#333333")
        label = f"{run.config.integrator}, h = {run.config.dt_days:g} d"
        axs[0].semilogy(hist.t[1:], hist.energy_error[1:], color=c, label=label)
        for ax, body in zip(axs[1:], bodies):
            ax.semilogy(hist.t[1:], hist.deviation_km[1:, cmp.names.index(body)], color=c, label=label)
            ax.set_title(names.get(body, body), fontsize=10)
    axs[0].set_ylabel("{{rel_e}}")
    axs[1].set_ylabel("{{dev}}")
    for ax in axs:
        ax.set_xlabel("{{days}}")
    axs[0].legend(frameon=False, fontsize=8)
    plt.tight_layout()
    plt.show()

show(compare([RunConfig("MEIN_HEUN", 0.5), RunConfig("LEAPFROG", 0.5)]))
'''),
    md(r"""
Heun und Leapfrog haben beide Ordnung 2. Leapfrog braucht nur eine Kraftauswertung pro Schritt, Heun zwei –
und trotzdem ist Leapfrog hier genauer: Der Energiefehler ist fast zehnmal kleiner, der Mond liegt etwa
fünfmal näher an der Referenz. Die Abweichungen wachsen vor allem, weil die Körper auf ihren Bahnen
vorauseilen oder zurückbleiben (Phasenfehler). *(Probieren Sie längere Zeiten, z. B.
`compare(..., days=3650, every=20)`, und andere Schrittweiten.)*

## Aufgabe 2: der symplektische Euler in der App

Schreiben Sie den symplektischen Euler aus Notebook 2 als Schrittfunktion, melden Sie ihn als
`"MEIN_SYMPL"` an (`order=1, symplectic=True`) und vergleichen Sie ihn mit `"EULER"`, beide mit
0,5 Tagen.
""", r"""
Heun and leapfrog both have order 2. Leapfrog needs only one force evaluation per step, Heun two – and yet
leapfrog is more accurate here: the energy error is almost ten times smaller, and the Moon stays about five
times closer to the reference. The deviations grow mainly because the bodies run ahead of or fall behind
their positions on the orbit (phase error). *(Try longer times, e.g. `compare(..., days=3650, every=20)`,
and other step sizes.)*

## Exercise 2: symplectic Euler in the app

Write symplectic Euler from notebook 2 as a step function, register it as `"MEIN_SYMPL"`
(`order=1, symplectic=True`) and compare it with `"EULER"`, both with 0.5 days.
"""),
    code('''
@register_integrator("MEIN_SYMPL", order=1, symplectic=True, label="{{se_label}}")
def mein_sympl(pos, vel, gm, h, acc):
    # {{todo}}: {{c_stub_se}}
    raise NotImplementedError
'''),
    solution_code('''
@register_integrator("MEIN_SYMPL", order=1, symplectic=True, label="{{se_label}}")
def mein_sympl(pos, vel, gm, h, acc):
    vel_new = vel + h * acc(pos, gm, vel)
    return pos + h * vel_new, vel_new
'''),
    code('''
cmp = compare([RunConfig("MEIN_SYMPL", 0.5), RunConfig("EULER", 0.5)])
e_sympl, e_euler = cmp.runs[0].history().energy_error, cmp.runs[1].history().energy_error
assert e_sympl[-1] < 1e-3 < e_euler[-1]
print("{{ok_se}}")
show(cmp)
'''),
    md(r"""
## Aufgabe 3: Adams-Bashforth 2 – ein Mehrschrittverfahren

Adams-Bashforth 2 aus Notebook 1 braucht die Steigung des **vorigen** Schritts:

$$y_{n+1} = y_n + h\left(\tfrac32 f_n - \tfrac12 f_{n-1}\right), \qquad y = (\text{pos}, \text{vel}),\;
f = (\text{vel}, a).$$

Dafür gibt es `multistep=True`: Die Schrittfunktion bekommt dann ein sechstes Argument `memory`, ein
Wörterbuch, das von Schritt zu Schritt erhalten bleibt. Die App leert es, sobald die alten Schritte nicht
mehr passen – beim Start, nach einem Manöver oder Sprung, bei geänderter Schrittweite. Dann muss das
Verfahren neu anlaufen.

Schreiben Sie `mein_ab2(pos, vel, gm, h, acc, memory)`: Steigung `(vel, a)` des jetzigen Schritts berechnen
und in `memory` ablegen; gibt es noch keine vorige Steigung, einen Schritt mit `mein_rk4` aus Aufgabe 1
rechnen (so läuft auch das eingebaute `AB2` an), sonst die Formel oben.
""", r"""
## Exercise 3: Adams-Bashforth 2 – a multistep method

Adams-Bashforth 2 from notebook 1 needs the slope of the **previous** step:

$$y_{n+1} = y_n + h\left(\tfrac32 f_n - \tfrac12 f_{n-1}\right), \qquad y = (\text{pos}, \text{vel}),\;
f = (\text{vel}, a).$$

This is what `multistep=True` is for: the step function then receives a sixth argument `memory`, a
dictionary that is kept from step to step. The app empties it as soon as the old steps no longer fit – at the
start, after a manoeuvre or jump, when the step size changes. The method then has to start up again.

Write `mein_ab2(pos, vel, gm, h, acc, memory)`: compute the slope `(vel, a)` of the current step and store it
in `memory`; if there is no previous slope yet, take one step with `mein_rk4` from exercise 1 (the built-in
`AB2` starts up the same way), otherwise use the formula above.
"""),
    code('''
@register_integrator("MEIN_AB2", order=2, multistep=True, label="{{ab2_label}}")
def mein_ab2(pos, vel, gm, h, acc, memory):
    # {{todo}}: {{c_stub_ab2}}
    raise NotImplementedError
'''),
    solution_code('''
@register_integrator("MEIN_AB2", order=2, multistep=True, label="{{ab2_label}}")
def mein_ab2(pos, vel, gm, h, acc, memory):
    a = acc(pos, gm, vel)
    prev = memory.get("f")
    memory["f"] = (vel, a)
    if prev is None:
        return mein_rk4(pos, vel, gm, h, acc)
    return pos + h * (1.5 * vel - 0.5 * prev[0]), vel + h * (1.5 * a - 0.5 * prev[1])
'''),
    code('''
mine, builtin = solar_system({"type": "MEIN_AB2", "dtDays": 0.5}), solar_system({"type": "AB2", "dtDays": 0.5})
mine.integrate_to(30.0)
builtin.integrate_to(30.0)
assert np.allclose(mine.positions(), builtin.positions(), rtol=0, atol=1e-10)
print("{{ok_ab2}}", "{{order}}", round(measured_order("MEIN_AB2"), 2))
'''),
    md(r"""
Was bringt das? Ein Adams-Bashforth-Schritt braucht nur **eine** Kraftauswertung, Heun zwei, RK4 vier. Der
Vergleich zählt die Auswertungen mit (`run.evaluations`; in der App: x-Achse „Aufwand“):
""", r"""
What does it buy us? An Adams-Bashforth step needs only **one** force evaluation, Heun two, RK4 four. The
comparison counts the evaluations (`run.evaluations`; in the app: x axis “Cost”):
"""),
    code('''
# {{c_cost}}
cmp = compare([RunConfig(k, 0.5) for k in ("MEIN_AB2", "MEIN_HEUN", "LEAPFROG", "MEIN_RK4")])
moon = cmp.names.index("Moon")
for run in cmp.runs:
    print(f"{run.config.integrator:10s} {run.evaluations:6d} {{evals}}   {{moon}}: {run.deviation_km[moon]:9.3g} km")
'''),
    md(r"""
Adams-Bashforth 2 kostet nur halb so viel wie Heun und liegt beim Mond trotzdem rund viermal näher an der
Referenz – etwa so gut wie Leapfrog mit demselben Aufwand. RK4 braucht viermal so viele Auswertungen und ist
dafür gut hundertmal genauer: Bei Verfahren höherer Ordnung lohnt sich der Aufwand. Über lange Zeiten
verliert AB2 aber gegen Leapfrog, weil sein Stabilitätsgebiet die imaginäre Achse kaum berührt – Umläufe
schaukeln sich langsam auf (Notebook 1; probieren Sie `days=3650, every=20`). In der App gibt es `AB2` und
`AB4` eingebaut; probieren Sie im Vergleichsfenster AB4 mit 1 Tag und mit 0,5 Tagen.
""", r"""
Adams-Bashforth 2 costs only half as much as Heun and still stays about four times closer to the reference
for the Moon – about as good as leapfrog for the same cost. RK4 needs four times as many evaluations and is
more than a hundred times more accurate: for higher-order methods the extra cost pays off. Over long times,
however, AB2 loses against leapfrog, because its stability region barely touches the imaginary axis – orbits
slowly build up (notebook 1; try `days=3650, every=20`). The app has `AB2` and `AB4` built in; in the
comparison window, try AB4 with 1 day and with 0.5 days.
"""),
    md(r"""
## Eine Datei für die App

Die App lädt beim Start alle `*.py`-Dateien aus ihrem Ordner für eigene Integratoren:
`Dokumente/Sonnensystem/Integratoren` (Menü „Integratoren“ → „Ordner für eigene Integratoren öffnen“; Dateien, die mit `_` beginnen,
werden übersprungen). Eine solche Datei enthält nur, was Sie oben geschrieben haben. `%%writefile` schreibt
den Inhalt einer Zelle in eine Datei:
""", r"""
## A file for the app

At start-up the app loads all `*.py` files from its folder for custom integrators:
`Documents/Sonnensystem/Integratoren` (menu “Integrators” → “Open folder for custom integrators”; files starting with `_` are
skipped). Such a file contains only what you wrote above. `%%writefile` writes the contents of a cell to a
file:
"""),
    code('''
%%writefile mein_heun.py
"""Heun-Verfahren (2. Ordnung) / Heun's method (2nd order)."""
from nbody_core import register_integrator


@register_integrator("MEIN_HEUN", order=2,
                     label={"de": "Mein Heun (2. Ordnung)", "en": "My Heun (2nd order)"},
                     description={"de": "Heun-Verfahren aus der Notebook-Serie.",
                                  "en": "Heun's method from the notebook series."})
def mein_heun(pos, vel, gm, h, acc):
    a1 = acc(pos, gm, vel)
    pos2, vel2 = pos + h * vel, vel + h * a1
    a2 = acc(pos2, gm, vel2)
    return pos + h / 2 * (vel + vel2), vel + h / 2 * (a1 + a2)
'''),
    md(r"""
Vor dem Kopieren testen: `load_integrator_file` lädt die Datei genau so, wie es die App tut, und meldet
Fehler mit Zeilennummer.
""", r"""
Test before copying: `load_integrator_file` loads the file exactly as the app does and reports errors with
the line number.
"""),
    code('''
from pathlib import Path
import shutil

print("{{loaded}}", load_integrator_file("mein_heun.py"))
print("MEIN_HEUN: {{order}}", round(measured_order("MEIN_HEUN"), 2))

app_folder = Path.home() / "Documents" / "Sonnensystem" / "Integratoren"
shown = "~" / app_folder.relative_to(Path.home())
if app_folder.is_dir():
    print("{{found}}", shown)
    # {{c_copy}}
    # shutil.copy("mein_heun.py", app_folder)
else:
    print("{{not_found}}", shown)
    print("{{hint}}")
'''),
    md(r"""
Nach dem Kopieren: in der App Menü „Integratoren“ → „Eigene Integratoren neu laden“. „Mein Heun (2. Ordnung)“ steht dann in der
Integratorauswahl und im Vergleichsfenster. Im Ordner liegen auch Beispiele (Adams-Bashforth 3, Heun,
symplektischer Euler, Yoshida 4. Ordnung) und eine Vorlage `_vorlage.py`. Die vollständige Beschreibung steht im Handbuch,
Abschnitt „Eigene Integratoren“.

### Grenzen der Schnittstelle

- **Nur feste Schrittweite.** Ein- und Mehrschrittverfahren sind möglich, eine eigene Schrittweitensteuerung
  (Notebook 3) aber nicht: Die App gibt die Schrittweite vor. In der App übernehmen IAS15 und BS die
  Schrittweitensteuerung.
- Die Kräfte werden direkt über alle Paare summiert; es gibt keine Kollisionserkennung.
- Die Datei wird wie jedes Python-Programm ausgeführt – laden Sie nur eigene oder geprüfte Dateien.
""", r"""
After copying: in the app, menu “Integrators” → “Reload custom integrators”. “My Heun (2nd order)” then appears in the
integrator selection and in the comparison window. The folder also contains examples (Adams-Bashforth 3,
Heun, symplectic Euler, Yoshida 4th order) and a template `_vorlage.py`. The full description is in the handbook, section
“Custom integrators”.

### Limits of the interface

- **Fixed step size only.** One-step and multistep methods are possible, but custom step size control
  (notebook 3) is not: the app sets the step size. In the app, IAS15 and BS take care of step size control.
- Forces are summed directly over all pairs; there is no collision detection.
- The file is executed like any Python program – only load your own or checked files.
"""),
    md(r"""
## Rückblick auf die Serie

| Notebook | Inhalt | in der App |
|---|---|---|
| 1 | Euler, Heun, RK4, Adams-Bashforth; Ordnung und Stabilität | `EULER`, `RK4`, `AB2`, `AB4` |
| 2 | zweite Ordnung, Energie, symplektischer Euler, Leapfrog | `LEAPFROG`, `WHFAST` |
| 3 | Kepler-Problem, Drehimpuls, Schrittweitensteuerung | `IAS15`, `BS` |
| 4 | N Körper, Hohmann, Schießverfahren, Mondumlaufbahn | Manöver, Missionen |
| 5 | eigene Verfahren in der App, Mehrschrittverfahren, Aufwand | Menü „Integratoren“, Vergleich |

**Weiter:** Die Notebooks `01_energiedrift_euler_leapfrog`, `02_genauigkeit_gegen_aufwand` und
`03_hohmann_erde_mars` im übergeordneten Ordner vertiefen die Themen mit dem vollständigen Sonnensystem.
""", r"""
## Looking back on the series

| Notebook | Contents | in the app |
|---|---|---|
| 1 | Euler, Heun, RK4, Adams-Bashforth; order and stability | `EULER`, `RK4`, `AB2`, `AB4` |
| 2 | second order, energy, symplectic Euler, leapfrog | `LEAPFROG`, `WHFAST` |
| 3 | Kepler problem, angular momentum, step size control | `IAS15`, `BS` |
| 4 | N bodies, Hohmann, shooting method, lunar orbit | manoeuvres, missions |
| 5 | your own methods in the app, multistep methods, cost | menu “Integrators”, comparison |

**Next:** the notebooks `01_energy_drift_euler_leapfrog`, `02_accuracy_vs_cost` and
`03_hohmann_earth_mars` in the parent folder go deeper with the full solar system.
"""),
]
