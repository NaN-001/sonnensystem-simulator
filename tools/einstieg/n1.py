"""Notebook 1: Gleichungen erster Ordnung in 1D – Euler, Heun, RK4, Adams-Bashforth, Stabilität."""
from make_einstieg import code, md, solution_code, solution_md

from .common import STYLE, words

FILES = {"de": "1_erste_ordnung_1d.ipynb", "en": "1_first_order_1d.ipynb"}

WORDS = words(
    de={"c_solve": "n Schritte der Länge h ab (t0, y0); Rückgabe: Zeiten t und Werte y.", "grows": "wächst", "c_stub_heun": "Steigung am Anfang, Euler-Probe, Steigung am Ende, Mittelwert",
        "c_stub_rk4": "vier Steigungen k1 … k4, gewichtetes Mittel (1, 2, 2, 1)/6",
        "c_stub_ab2": "Anlauf mit einem Heun-Schritt, danach y[k+1] = y[k] + h (3/2 f_k − 1/2 f_{k−1})",
        "c_start": "Anlaufschritt (Einschrittverfahren)", "c_reuse": "f_k wird im nächsten Schritt zu f_{k-1}",
        "err": "Fehler bei t = 5", "h": "Schrittweite h", "evals": "Zahl der Auswertungen von f",
        "slope": "Steigung", "ok_steps": "✓ Ein Schritt von Heun und RK4 stimmt.",
        "ok_order": "✓ Gemessene Ordnungen passen.", "ok_ab2": "✓ Adams-Bashforth 2 hat Ordnung 2.",
        "stab_title": "Euler bei λ = −20", "region": "Stabilitätsgebiete |R(z)| ≤ 1"},
    en={"c_solve": "n steps of length h from (t0, y0); returns times t and values y.", "grows": "grows", "c_stub_heun": "slope at the start, Euler trial step, slope at the end, average",
        "c_stub_rk4": "four slopes k1 … k4, weighted average (1, 2, 2, 1)/6",
        "c_stub_ab2": "start with one Heun step, then y[k+1] = y[k] + h (3/2 f_k − 1/2 f_{k−1})",
        "c_start": "starting step (one-step method)", "c_reuse": "f_k becomes f_{k-1} in the next step",
        "err": "error at t = 5", "h": "step size h", "evals": "number of evaluations of f",
        "slope": "slope", "ok_steps": "✓ One step of Heun and RK4 is correct.",
        "ok_order": "✓ Measured orders match.", "ok_ab2": "✓ Adams-Bashforth 2 has order 2.",
        "stab_title": "Euler for λ = −20", "region": "stability regions |R(z)| ≤ 1"},
)

CELLS = [
    md(r"""
# 1 · Gleichungen erster Ordnung: Euler, Heun, Runge-Kutta, Adams-Bashforth

**Frage:** Wie genau ist ein Verfahren – und warum kann ein Verfahren trotz kleiner Schrittweite
plötzlich explodieren?

**Lernziele**

- Ein Anfangswertproblem $y' = f(t, y)$, $y(t_0) = y_0$ schrittweise lösen.
- Euler, Heun und das klassische Runge-Kutta-Verfahren (RK4) selbst programmieren.
- Die **Konvergenzordnung** $p$ messen: Fehler $\sim h^p$.
- Ein **Mehrschrittverfahren** (Adams-Bashforth 2) programmieren und mit den Einschrittverfahren vergleichen.
- **Stabilität** verstehen: Warum Euler bei $y' = -20\,y$ mit $h = 0{,}11$ versagt.

Diese Serie führt in fünf Notebooks vom eindimensionalen Anfangswertproblem bis zum Raumschiff, das
von der Erde in eine Mondumlaufbahn fliegt, und zu eigenen Verfahren in der App *Sonnensystem*.
Die Aufgaben haben eingeklappte Lösungen – erst selbst versuchen!
""", r"""
# 1 · First-order equations: Euler, Heun, Runge-Kutta, Adams-Bashforth

**Question:** How accurate is a method – and why can a method suddenly blow up even with a small
step size?

**Learning goals**

- Solve an initial value problem $y' = f(t, y)$, $y(t_0) = y_0$ step by step.
- Program Euler, Heun and the classical Runge-Kutta method (RK4) yourself.
- Measure the **order of convergence** $p$: error $\sim h^p$.
- Program a **multistep method** (Adams-Bashforth 2) and compare it with the one-step methods.
- Understand **stability**: why Euler fails for $y' = -20\,y$ with $h = 0.11$.

In five notebooks, this series leads from the one-dimensional initial value problem to a spacecraft
flying from Earth into lunar orbit, and to your own methods in the *Sonnensystem* app.
The exercises have collapsed solutions – try them yourself first!
"""),
    code(STYLE),
    md(r"""
## Das explizite Euler-Verfahren

Gesucht ist $y(t)$ mit $y' = f(t, y)$ und $y(t_0) = y_0$. Mit der Schrittweite $h$ und $t_k = t_0 + k h$
ersetzt Euler die Ableitung durch den Differenzenquotienten:

$$y_{k+1} = y_k + h\, f(t_k, y_k).$$

Jedes Verfahren in dieser Serie ist eine **Schrittfunktion** `step(f, t, y, h)`, die aus $y_k$ den Wert
$y_{k+1}$ berechnet. `solve` wendet sie $n$-mal an.
""", r"""
## The explicit Euler method

We seek $y(t)$ with $y' = f(t, y)$ and $y(t_0) = y_0$. With step size $h$ and $t_k = t_0 + k h$,
Euler replaces the derivative by the difference quotient:

$$y_{k+1} = y_k + h\, f(t_k, y_k).$$

Every method in this series is a **step function** `step(f, t, y, h)` that computes $y_{k+1}$ from
$y_k$. `solve` applies it $n$ times.
"""),
    code('''
def euler_step(f, t, y, h):
    return y + h * f(t, y)


def solve(step, f, t0, y0, h, n):
    """{{c_solve}}"""
    t = t0 + h * np.arange(n + 1)
    y = np.empty((n + 1,) + np.shape(y0))
    y[0] = y0
    for k in range(n):
        y[k + 1] = step(f, t[k], y[k], h)
    return t, y
'''),
    md(r"""
### Beispiel: radioaktiver Zerfall $y' = -y$, $y(0) = 1$

Die exakte Lösung ist $y(t) = e^{-t}$. Je kleiner $h$, desto näher liegt Euler an ihr.
""", r"""
### Example: radioactive decay $y' = -y$, $y(0) = 1$

The exact solution is $y(t) = e^{-t}$. The smaller $h$, the closer Euler gets to it.
"""),
    code('''
def f_decay(t, y):
    return -y

fig, ax = plt.subplots(figsize=(8, 4))
tt = np.linspace(0, 5, 300)
ax.plot(tt, np.exp(-tt), color=COLOR["exact"], linewidth=3, label="{{exact}}")
for h, alpha in ((1.0, 0.45), (0.5, 0.7), (0.1, 1.0)):
    t, y = solve(euler_step, f_decay, 0.0, 1.0, h, int(round(5 / h)))
    ax.plot(t, y, "o-", color=COLOR["euler"], alpha=alpha, markersize=4, linewidth=1.5, label=f"Euler, h = {h}")
ax.set_xlabel("{{t}}")
ax.set_ylabel("y")
ax.legend(frameon=False)
plt.show()
'''),
    md(r"""
## Aufgabe 1: das Heun-Verfahren

Euler nimmt nur die Steigung am Anfang des Schritts. Heun macht zuerst einen Euler-Probeschritt, bestimmt
dort eine zweite Steigung und nimmt den Mittelwert:

$$k_1 = f(t_k, y_k), \qquad k_2 = f(t_k + h,\; y_k + h k_1), \qquad y_{k+1} = y_k + \tfrac{h}{2}(k_1 + k_2).$$

Schreiben Sie `heun_step`.
""", r"""
## Exercise 1: Heun's method

Euler only uses the slope at the start of the step. Heun first makes an Euler trial step, evaluates a
second slope there and takes the average:

$$k_1 = f(t_k, y_k), \qquad k_2 = f(t_k + h,\; y_k + h k_1), \qquad y_{k+1} = y_k + \tfrac{h}{2}(k_1 + k_2).$$

Write `heun_step`.
"""),
    code('''
def heun_step(f, t, y, h):
    # {{todo}}: {{c_stub_heun}}
    raise NotImplementedError
'''),
    solution_code('''
def heun_step(f, t, y, h):
    k1 = f(t, y)
    k2 = f(t + h, y + h * k1)
    return y + h / 2 * (k1 + k2)
'''),
    md(r"""
## Aufgabe 2: das klassische Runge-Kutta-Verfahren (RK4)

$$\begin{aligned}
k_1 &= f(t_k, y_k), & k_2 &= f\bigl(t_k + \tfrac h2,\; y_k + \tfrac h2 k_1\bigr),\\
k_3 &= f\bigl(t_k + \tfrac h2,\; y_k + \tfrac h2 k_2\bigr), & k_4 &= f(t_k + h,\; y_k + h k_3),
\end{aligned}
\qquad y_{k+1} = y_k + \tfrac h6 (k_1 + 2k_2 + 2k_3 + k_4).$$

Schreiben Sie `rk4_step`.
""", r"""
## Exercise 2: the classical Runge-Kutta method (RK4)

$$\begin{aligned}
k_1 &= f(t_k, y_k), & k_2 &= f\bigl(t_k + \tfrac h2,\; y_k + \tfrac h2 k_1\bigr),\\
k_3 &= f\bigl(t_k + \tfrac h2,\; y_k + \tfrac h2 k_2\bigr), & k_4 &= f(t_k + h,\; y_k + h k_3),
\end{aligned}
\qquad y_{k+1} = y_k + \tfrac h6 (k_1 + 2k_2 + 2k_3 + k_4).$$

Write `rk4_step`.
"""),
    code('''
def rk4_step(f, t, y, h):
    # {{todo}}: {{c_stub_rk4}}
    raise NotImplementedError
'''),
    solution_code('''
def rk4_step(f, t, y, h):
    k1 = f(t, y)
    k2 = f(t + h / 2, y + h / 2 * k1)
    k3 = f(t + h / 2, y + h / 2 * k2)
    k4 = f(t + h, y + h * k3)
    return y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
'''),
    md(r"""
**Prüfzelle:** Für $y' = -y$ ist ein Schritt eines Runge-Kutta-Verfahrens eine Multiplikation mit einem
Polynom in $z = -h$: Heun $1 + z + z^2/2$, RK4 $1 + z + z^2/2 + z^3/6 + z^4/24$ – die Taylorreihe von
$e^z$, abgeschnitten nach der Ordnung des Verfahrens.
""", r"""
**Check cell:** For $y' = -y$, one step of a Runge-Kutta method is a multiplication by a polynomial
in $z = -h$: Heun $1 + z + z^2/2$, RK4 $1 + z + z^2/2 + z^3/6 + z^4/24$ – the Taylor series of $e^z$,
truncated after the order of the method.
"""),
    code('''
z = -0.1
assert np.isclose(heun_step(f_decay, 0.0, 1.0, 0.1), 1 + z + z**2 / 2)
assert np.isclose(rk4_step(f_decay, 0.0, 1.0, 0.1), 1 + z + z**2 / 2 + z**3 / 6 + z**4 / 24)
print("{{ok_steps}}")
'''),
    md(r"""
## Konvergenzordnung messen

Testproblem mit bekannter Lösung:

$$y' = -y + \sin t,\quad y(0) = 1 \qquad\Longrightarrow\qquad y(t) = \tfrac12(\sin t - \cos t) + \tfrac32 e^{-t}.$$

Wir rechnen bis $t = 5$ mit immer kleineren Schrittweiten und tragen den Fehler doppellogarithmisch auf.
Aus $\text{Fehler} \approx C h^p$ wird $\log \text{Fehler} \approx \log C + p \log h$ – eine Gerade mit
Steigung $p$.
""", r"""
## Measuring the order of convergence

Test problem with known solution:

$$y' = -y + \sin t,\quad y(0) = 1 \qquad\Longrightarrow\qquad y(t) = \tfrac12(\sin t - \cos t) + \tfrac32 e^{-t}.$$

We integrate up to $t = 5$ with ever smaller step sizes and plot the error on log-log axes.
$\text{error} \approx C h^p$ becomes $\log \text{error} \approx \log C + p \log h$ – a straight line with
slope $p$.
"""),
    code('''
def f_test(t, y):
    return -y + np.sin(t)

def exact_test(t):
    return 0.5 * (np.sin(t) - np.cos(t)) + 1.5 * np.exp(-t)

T = 5.0
hs = 0.5 / 2.0 ** np.arange(7)
errors = {}
for name, step in (("euler", euler_step), ("heun", heun_step), ("rk4", rk4_step)):
    errors[name] = np.array([abs(solve(step, f_test, 0.0, 1.0, h, int(round(T / h)))[1][-1] - exact_test(T))
                             for h in hs])

order = {name: np.polyfit(np.log(hs[2:]), np.log(e[2:]), 1)[0] for name, e in errors.items()}
fig, ax = plt.subplots(figsize=(7, 4.5))
for name, e in errors.items():
    ax.loglog(hs, e, "o-", color=COLOR[name], label=f"{name.upper() if name == 'rk4' else name.capitalize()}: {{slope}} {order[name]:.2f}")
ax.set_xlabel("{{h}}")
ax.set_ylabel("{{err}}")
ax.legend(frameon=False)
plt.show()
'''),
    code('''
assert abs(order["euler"] - 1) < 0.2 and abs(order["heun"] - 2) < 0.2 and abs(order["rk4"] - 4) < 0.3
print("{{ok_order}}")
'''),
    md(r"""
## Aufgabe 3: ein Mehrschrittverfahren – Adams-Bashforth 2

Runge-Kutta-Verfahren werten $f$ mehrmals pro Schritt aus und vergessen danach alles. **Mehrschrittverfahren**
merken sich frühere Steigungen. Adams-Bashforth 2 (AB2) legt durch $f_{k-1}$ und $f_k$ eine Gerade und
integriert sie über $[t_k, t_{k+1}]$:

$$y_{k+1} = y_k + h\left(\tfrac32 f_k - \tfrac12 f_{k-1}\right), \qquad f_k = f(t_k, y_k).$$

Pro Schritt braucht AB2 nur **eine** neue Auswertung von $f$. Für den ersten Schritt fehlt $f_{-1}$; dort
hilft ein Einschrittverfahren (Anlauf).

Schreiben Sie `ab2_solve(f, t0, y0, h, n)` (gleiche Rückgabe wie `solve`).
""", r"""
## Exercise 3: a multistep method – Adams-Bashforth 2

Runge-Kutta methods evaluate $f$ several times per step and then forget everything. **Multistep methods**
remember earlier slopes. Adams-Bashforth 2 (AB2) fits a straight line through $f_{k-1}$ and $f_k$ and
integrates it over $[t_k, t_{k+1}]$:

$$y_{k+1} = y_k + h\left(\tfrac32 f_k - \tfrac12 f_{k-1}\right), \qquad f_k = f(t_k, y_k).$$

Per step, AB2 needs only **one** new evaluation of $f$. For the first step $f_{-1}$ is missing; a one-step
method helps there (starting step).

Write `ab2_solve(f, t0, y0, h, n)` (same return value as `solve`).
"""),
    code('''
def ab2_solve(f, t0, y0, h, n):
    # {{todo}}: {{c_stub_ab2}}
    raise NotImplementedError
'''),
    solution_code('''
def ab2_solve(f, t0, y0, h, n):
    t = t0 + h * np.arange(n + 1)
    y = np.empty((n + 1,) + np.shape(y0))
    y[0] = y0
    y[1] = heun_step(f, t[0], y[0], h)          # {{c_start}}
    f_old = f(t[0], y[0])
    for k in range(1, n):
        f_new = f(t[k], y[k])
        y[k + 1] = y[k] + h * (1.5 * f_new - 0.5 * f_old)
        f_old = f_new                           # {{c_reuse}}
    return t, y
'''),
    code('''
errors["ab2"] = np.array([abs(ab2_solve(f_test, 0.0, 1.0, h, int(round(T / h)))[1][-1] - exact_test(T)) for h in hs])
order["ab2"] = np.polyfit(np.log(hs[2:]), np.log(errors["ab2"][2:]), 1)[0]
assert abs(order["ab2"] - 2) < 0.2
print("{{ok_ab2}}", f"({{slope}} {order['ab2']:.2f})")
'''),
    md(r"""
### Genauigkeit gegen Aufwand

Fairer als „Fehler gegen $h$“ ist „Fehler gegen Rechenaufwand“: Bei teuren rechten Seiten (z. B. vielen
Körpern) zählt die Zahl der Auswertungen von $f$. Euler und AB2 brauchen eine pro Schritt, Heun zwei,
RK4 vier.
""", r"""
### Accuracy versus cost

Fairer than "error versus $h$" is "error versus computational cost": for expensive right-hand sides
(e.g. many bodies) what counts is the number of evaluations of $f$. Euler and AB2 need one per step,
Heun two, RK4 four.
"""),
    code('''
evals_per_step = {"euler": 1, "heun": 2, "rk4": 4, "ab2": 1}
fig, ax = plt.subplots(figsize=(7, 4.5))
for name, e in errors.items():
    n_eval = evals_per_step[name] * np.round(T / hs)
    ax.loglog(n_eval, e, "o-", color=COLOR[name], label=name.upper() if name in ("rk4", "ab2") else name.capitalize())
ax.set_xlabel("{{evals}}")
ax.set_ylabel("{{err}}")
ax.legend(frameon=False)
plt.show()
'''),
    md(r"""
**Beobachtung:** Bei gleichem Aufwand ist AB2 genauer als Heun (gleiche Ordnung, halber Aufwand), und
RK4 schlägt alle, sobald man mehr als eine grobe Genauigkeit will.
""", r"""
**Observation:** At equal cost AB2 is more accurate than Heun (same order, half the cost), and RK4
beats them all as soon as you want more than rough accuracy.
"""),
    md(r"""
## Stabilität: wenn kleine Schritte nicht klein genug sind

Für $y' = \lambda y$ mit $\lambda < 0$ zerfällt die exakte Lösung. Ein Euler-Schritt multipliziert mit
$R(z) = 1 + z$, $z = h\lambda$. Ist $|1 + h\lambda| > 1$, wächst die numerische Lösung – obwohl die
exakte gegen null geht. Für $\lambda = -20$ heißt das: Euler braucht $h < 0{,}1$.
""", r"""
## Stability: when small steps are not small enough

For $y' = \lambda y$ with $\lambda < 0$ the exact solution decays. One Euler step multiplies by
$R(z) = 1 + z$, $z = h\lambda$. If $|1 + h\lambda| > 1$, the numerical solution grows – although the exact
one tends to zero. For $\lambda = -20$ this means: Euler needs $h < 0.1$.
"""),
    code('''
lam = -20.0
fig, ax = plt.subplots(figsize=(8, 4))
tt = np.linspace(0, 1.5, 300)
ax.plot(tt, np.exp(lam * tt), color=COLOR["exact"], linewidth=3, label="{{exact}}")
for h, alpha in ((0.04, 0.45), (0.09, 0.7), (0.11, 1.0)):
    t, y = solve(euler_step, lambda t, y: lam * y, 0.0, 1.0, h, int(round(1.5 / h)))
    ax.plot(t, y, "o-", color=COLOR["euler"], alpha=alpha, markersize=4, linewidth=1.5,
            label=f"h = {h}:  |1 + hλ| = {abs(1 + h * lam):.2f}")
ax.set_ylim(-3, 3)
ax.set_xlabel("{{t}}")
ax.set_title("{{stab_title}}", fontsize=10)
ax.legend(frameon=False)
plt.show()
'''),
    md(r"""
Für jedes Runge-Kutta-Verfahren ist ein Schritt bei $y' = \lambda y$ eine Multiplikation mit einer
**Stabilitätsfunktion** $R(z)$ (siehe Prüfzelle oben). Das **Stabilitätsgebiet** ist die Menge der
komplexen $z = h\lambda$ mit $|R(z)| \le 1$ – komplex, weil Schwingungen (wie Planetenbahnen in den
nächsten Notebooks) zu imaginären $\lambda$ führen.
""", r"""
For every Runge-Kutta method, one step for $y' = \lambda y$ is a multiplication by a **stability
function** $R(z)$ (see the check cell above). The **stability region** is the set of complex
$z = h\lambda$ with $|R(z)| \le 1$ – complex because oscillations (such as planetary orbits in the next
notebooks) lead to imaginary $\lambda$.
"""),
    code('''
x, y = np.meshgrid(np.linspace(-4, 1, 400), np.linspace(-3.2, 3.2, 400))
z = x + 1j * y
R = {"euler": 1 + z, "heun": 1 + z + z**2 / 2, "rk4": 1 + z + z**2 / 2 + z**3 / 6 + z**4 / 24}
fig, ax = plt.subplots(figsize=(6, 5))
for name, r in R.items():
    ax.contour(x, y, abs(r), levels=[1], colors=COLOR[name], linewidths=2)
    ax.plot([], [], color=COLOR[name], label=name.upper() if name == "rk4" else name.capitalize())
ax.axhline(0, color="#9c9c9c", linewidth=0.8)
ax.axvline(0, color="#9c9c9c", linewidth=0.8)
ax.set_aspect("equal")
ax.set_xlabel("Re z")
ax.set_ylabel("Im z")
ax.set_title("{{region}}", fontsize=10)
ax.legend(frameon=False, loc="upper left")
plt.show()
'''),
    md(r"""
## Aufgabe 4: Fragen zur Stabilität

1. Wie groß darf $h$ für $\lambda = -20$ bei Heun und bei RK4 höchstens sein? (Lesen Sie die Schnittpunkte
   der Kurven mit der reellen Achse ab.)
2. Für eine reine Schwingung ist $\lambda = i\omega$ imaginär. Welches der drei Verfahren ist für kleine
   $h\omega$ (fast) stabil, welche sind es nicht? Was bedeutet das für Planetenbahnen?
3. *(Zusatz)* Adams-Bashforth 2 ist für reelle $z$ nur auf $[-1, 0]$ stabil. Probieren Sie `ab2_solve` mit
   $\lambda = -20$ und $h = 0{,}06$ aus. Was passiert, und warum hilft der genauere Anlaufschritt nicht?
""", r"""
## Exercise 4: questions on stability

1. How large may $h$ be at most for $\lambda = -20$ with Heun and with RK4? (Read off where the curves
   cross the real axis.)
2. For a pure oscillation $\lambda = i\omega$ is imaginary. Which of the three methods is (almost) stable
   for small $h\omega$, which are not? What does that mean for planetary orbits?
3. *(Extra)* Adams-Bashforth 2 is stable for real $z$ only on $[-1, 0]$. Try `ab2_solve` with
   $\lambda = -20$ and $h = 0.06$. What happens, and why does the more accurate starting step not help?
"""),
    solution_md(r"""
1. Euler und Heun schneiden die reelle Achse bei $z = -2$, RK4 bei $z \approx -2{,}785$. Also
   $h \le 0{,}1$ für Euler und Heun, $h \le 0{,}139$ für RK4.
2. Auf der imaginären Achse gilt für Euler $|1 + i h\omega| = \sqrt{1 + (h\omega)^2} > 1$ – die Amplitude
   wächst in jedem Schritt (die Erde spiralt nach außen, Notebook 2 und 3). Heun ist dort ebenfalls knapp
   instabil, $|R| = \sqrt{1 + (h\omega)^4/4}$. RK4 enthält ein Stück der imaginären Achse bis
   $|h\omega| \approx 2{,}83$ und ist dort minimal *gedämpft* ($|R| < 1$): Die Bahn schrumpft sehr langsam.
   Keines der drei erhält die Amplitude exakt – das leisten erst die symplektischen Verfahren in Notebook 2.
3. $h|\lambda| = 1{,}2 > 1$: AB2 ist instabil, die Lösung wächst oszillierend. Der Anlaufschritt bestimmt
   nur den Startwert; ob Störungen von Schritt zu Schritt wachsen, entscheidet allein die Rekursion
   $y_{k+1} = y_k + h(\tfrac32 f_k - \tfrac12 f_{k-1})$. Ihre charakteristische Gleichung
   $\zeta^2 - (1 + \tfrac32 z)\zeta + \tfrac12 z = 0$ hat für $z = -1{,}2$ eine Wurzel mit $|\zeta| > 1$.
""", r"""
1. Euler and Heun cross the real axis at $z = -2$, RK4 at $z \approx -2.785$. So $h \le 0.1$ for Euler and
   Heun, $h \le 0.139$ for RK4.
2. On the imaginary axis Euler has $|1 + i h\omega| = \sqrt{1 + (h\omega)^2} > 1$ – the amplitude grows in
   every step (Earth spirals outwards, notebooks 2 and 3). Heun is also slightly unstable there,
   $|R| = \sqrt{1 + (h\omega)^4/4}$. RK4 contains a piece of the imaginary axis up to
   $|h\omega| \approx 2.83$ and is minimally *damped* there ($|R| < 1$): the orbit shrinks very slowly.
   None of the three preserves the amplitude exactly – only the symplectic methods in notebook 2 do.
3. $h|\lambda| = 1.2 > 1$: AB2 is unstable, the solution grows while oscillating. The starting step only
   sets the initial value; whether perturbations grow from step to step is decided by the recursion
   $y_{k+1} = y_k + h(\tfrac32 f_k - \tfrac12 f_{k-1})$ alone. Its characteristic equation
   $\zeta^2 - (1 + \tfrac32 z)\zeta + \tfrac12 z = 0$ has a root with $|\zeta| > 1$ for $z = -1.2$.
"""),
    solution_code('''
t, y = ab2_solve(lambda t, y: -20.0 * y, 0.0, 1.0, 0.06, 40)
print(np.abs(y[::5]))          # {{grows}}
'''),
    md(r"""
## Zusammenfassung und Ausblick

- Ein Verfahren der Ordnung $p$ hat einen globalen Fehler $\sim h^p$: Euler 1, Heun 2, RK4 4, AB2 2.
- Mehrschrittverfahren sparen Auswertungen, haben aber kleinere Stabilitätsgebiete und brauchen einen Anlauf.
- Stabilität ist eine eigene Bedingung neben der Genauigkeit.

**Weiter mit Notebook 2:** Gleichungen zweiter Ordnung – Schwingungen, Energie und die Frage, warum
keines der bisherigen Verfahren eine Schwingung auf Dauer richtig wiedergibt.
""", r"""
## Summary and outlook

- A method of order $p$ has a global error $\sim h^p$: Euler 1, Heun 2, RK4 4, AB2 2.
- Multistep methods save evaluations but have smaller stability regions and need a starting step.
- Stability is a separate condition besides accuracy.

**Continue with notebook 2:** second-order equations – oscillations, energy, and why none of the methods
so far reproduces an oscillation correctly in the long run.
"""),
]
