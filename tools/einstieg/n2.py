"""Notebook 2: Gleichungen zweiter Ordnung – Schwingung, Energie, symplektische Verfahren, Pendel."""
from make_einstieg import code, md, solution_code, solution_md

from .common import STYLE, words

FILES = {"de": "2_zweite_ordnung.ipynb", "en": "2_second_order.ipynb"}

WORDS = words(
    de={"c_nb1": "Schrittfunktionen aus Notebook 1 – sie funktionieren unverändert für Vektoren y",
        "c_state": "Zustand y = (x, v); rechte Seite f(t, y) = (v, a(x))",
        "c_solve2": "n Schritte für x'' = acc(x); Rückgabe: Zeiten, Orte, Geschwindigkeiten",
        "c_stub_se": "erst v mit der Beschleunigung am alten Ort, dann x mit dem NEUEN v",
        "c_stub_lf": "halber Kick, voller Drift, halber Kick (Kick-Drift-Kick)",
        "c_stub_period": "θ'' = −sin θ ab (θ0, 0) mit RK4 lösen, erste Nullstelle von θ suchen (= T/4)",
        "c_interp": "lineare Interpolation zwischen den beiden Schritten",
        "periods": "Perioden", "energy_rel": "relativer Energiefehler |E − E₀| / E₀",
        "phase": "Phasenraum nach 10 Perioden, h = 0,1", "factor": "Energiefaktor nach 628 Schritten",
        "ok_se": "✓ Symplektischer Euler: Energie bleibt beschränkt, Euler wächst.",
        "ok_lf": "✓ Leapfrog: Ordnung 2, Energie beschränkt.",
        "amp": "Amplitude θ₀", "period": "Periode T", "small": "kleine Auslenkung: 2π",
        "lf_h": "h = 0,5, 1000 Perioden", "ok_pend": "✓ Pendelperiode stimmt mit dem elliptischen Integral überein."},
    en={"c_nb1": "step functions from notebook 1 – they work unchanged for vectors y",
        "c_state": "state y = (x, v); right-hand side f(t, y) = (v, a(x))",
        "c_solve2": "n steps for x'' = acc(x); returns times, positions, velocities",
        "c_stub_se": "first v with the acceleration at the old position, then x with the NEW v",
        "c_stub_lf": "half kick, full drift, half kick (kick-drift-kick)",
        "c_stub_period": "solve θ'' = −sin θ from (θ0, 0) with RK4, find the first zero of θ (= T/4)",
        "c_interp": "linear interpolation between the two steps",
        "periods": "periods", "energy_rel": "relative energy error |E − E₀| / E₀",
        "phase": "phase space after 10 periods, h = 0.1", "factor": "energy factor after 628 steps",
        "ok_se": "✓ Symplectic Euler: energy stays bounded, Euler grows.",
        "ok_lf": "✓ Leapfrog: order 2, energy bounded.",
        "amp": "amplitude θ₀", "period": "period T", "small": "small amplitude: 2π",
        "lf_h": "h = 0.5, 1000 periods", "ok_pend": "✓ Pendulum period agrees with the elliptic integral."},
)

CELLS = [
    md(r"""
# 2 · Gleichungen zweiter Ordnung: Schwingungen und Energie

**Frage:** Ein Planet umkreist die Sonne milliardenfach. Welches Verfahren hält das aus?

**Lernziele**

- Eine Gleichung zweiter Ordnung $x'' = a(x)$ als **System erster Ordnung** schreiben und mit den
  Verfahren aus Notebook 1 lösen.
- Den **Phasenraum** $(x, v)$ und die **Energie** als Prüfgröße benutzen.
- Sehen, dass Euler, Heun und RK4 die Energie einer Schwingung auf Dauer verfälschen.
- Zwei **symplektische** Verfahren programmieren: den symplektischen Euler und Leapfrog (Störmer-Verlet).
- Ein nichtlineares Beispiel lösen: das Pendel mit großer Auslenkung.
""", r"""
# 2 · Second-order equations: oscillations and energy

**Question:** A planet orbits the Sun billions of times. Which method can cope with that?

**Learning goals**

- Write a second-order equation $x'' = a(x)$ as a **first-order system** and solve it with the methods
  from notebook 1.
- Use **phase space** $(x, v)$ and the **energy** as a check.
- See that Euler, Heun and RK4 corrupt the energy of an oscillation in the long run.
- Program two **symplectic** methods: symplectic Euler and leapfrog (Störmer-Verlet).
- Solve a nonlinear example: the pendulum with large amplitude.
"""),
    code(STYLE),
    md(r"""
## Von der Gleichung zweiter Ordnung zum System erster Ordnung

Newtons Gesetz liefert Gleichungen zweiter Ordnung: $x'' = a(x)$ (Beschleunigung als Funktion des Orts).
Mit der Geschwindigkeit $v = x'$ als zweiter Unbekannter wird daraus ein System erster Ordnung:

$$\begin{pmatrix} x \\ v \end{pmatrix}' = \begin{pmatrix} v \\ a(x) \end{pmatrix}, \qquad
y = \begin{pmatrix} x \\ v \end{pmatrix}, \quad y' = f(t, y).$$

Die Schrittfunktionen aus Notebook 1 rechnen mit NumPy-Arrays – sie lösen dieses System ohne jede Änderung.

**Beispiel:** der harmonische Oszillator $x'' = -x$, $x(0) = 1$, $v(0) = 0$, exakt $x = \cos t$,
$v = -\sin t$, Periode $2\pi$. Die Energie $E = \tfrac12 (v^2 + x^2)$ ist erhalten.
""", r"""
## From second order to a first-order system

Newton's law gives second-order equations: $x'' = a(x)$ (acceleration as a function of position). With the
velocity $v = x'$ as a second unknown, this becomes a first-order system:

$$\begin{pmatrix} x \\ v \end{pmatrix}' = \begin{pmatrix} v \\ a(x) \end{pmatrix}, \qquad
y = \begin{pmatrix} x \\ v \end{pmatrix}, \quad y' = f(t, y).$$

The step functions from notebook 1 work with NumPy arrays – they solve this system without any change.

**Example:** the harmonic oscillator $x'' = -x$, $x(0) = 1$, $v(0) = 0$, exactly $x = \cos t$,
$v = -\sin t$, period $2\pi$. The energy $E = \tfrac12 (v^2 + x^2)$ is conserved.
"""),
    code('''
# {{c_nb1}}
def euler_step(f, t, y, h):
    return y + h * f(t, y)

def heun_step(f, t, y, h):
    k1 = f(t, y)
    k2 = f(t + h, y + h * k1)
    return y + h / 2 * (k1 + k2)

def rk4_step(f, t, y, h):
    k1 = f(t, y)
    k2 = f(t + h / 2, y + h / 2 * k1)
    k3 = f(t + h / 2, y + h / 2 * k2)
    k4 = f(t + h, y + h * k3)
    return y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)

def solve(step, f, t0, y0, h, n):
    t = t0 + h * np.arange(n + 1)
    y = np.empty((n + 1,) + np.shape(y0))
    y[0] = y0
    for k in range(n):
        y[k + 1] = step(f, t[k], y[k], h)
    return t, y


def f_osc(t, y):
    # {{c_state}}
    x, v = y
    return np.array([v, -x])

def energy(x, v):
    return 0.5 * (v**2 + x**2)
'''),
    md(r"""
### Phasenraum: zehn Perioden mit $h = 0{,}1$

Im Phasenraum ist die exakte Lösung ein Kreis. Euler spiralt nach außen (und verlässt bald das Bild), Heun kaum sichtbar ebenfalls,
RK4 liegt (noch) auf dem Kreis.
""", r"""
### Phase space: ten periods with $h = 0.1$

In phase space the exact solution is a circle. Euler spirals outwards (and soon leaves the plot), Heun too (barely visibly), RK4 is
(still) on the circle.
"""),
    code('''
h, n = 0.1, int(round(20 * np.pi / 0.1))          # {{c_10p}}
y0 = np.array([1.0, 0.0])
runs = {name: solve(step, f_osc, 0.0, y0, h, n)
        for name, step in (("euler", euler_step), ("heun", heun_step), ("rk4", rk4_step))}

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
phi = np.linspace(0, 2 * np.pi, 300)
ax1.plot(np.cos(phi), np.sin(phi), color=COLOR["exact"], linewidth=4, label="{{exact}}")
for name, (t, y) in runs.items():
    label = name.upper() if name == "rk4" else name.capitalize()
    ax1.plot(y[:, 0], y[:, 1], color=COLOR[name], linewidth=1, label=label)
    e = energy(y[:, 0], y[:, 1])
    ax2.semilogy(t[1:] / (2 * np.pi), np.abs(e[1:] - e[0]) / e[0], color=COLOR[name], label=label)
ax1.set_xlim(-3.2, 3.2)
ax1.set_ylim(-3.2, 3.2)
ax1.set_aspect("equal")
ax1.set_xlabel("x")
ax1.set_ylabel("v")
ax1.set_title("{{phase}}", fontsize=10)
ax1.legend(frameon=False, loc="upper right", fontsize=8)
ax2.set_xlabel("{{periods}}")
ax2.set_ylabel("{{energy_rel}}")
ax2.legend(frameon=False)
plt.tight_layout()
plt.show()
'''),
    md(r"""
## Aufgabe 1: Wie schnell wächst die Energie bei Euler?

Zeigen Sie: Ein Euler-Schritt für $x'' = -x$ multipliziert die Energie **exakt** mit $1 + h^2$.
Um welchen Faktor ist die Energie nach den 628 Schritten oben gewachsen? Prüfen Sie Ihr Ergebnis an
`runs["euler"]`.
""", r"""
## Exercise 1: How fast does the energy grow with Euler?

Show: one Euler step for $x'' = -x$ multiplies the energy **exactly** by $1 + h^2$. By what factor has the
energy grown after the 628 steps above? Check your result against `runs["euler"]`.
"""),
    solution_md(r"""
Ein Schritt ist $x_{k+1} = x_k + h v_k$, $v_{k+1} = v_k - h x_k$. Dann ist

$$x_{k+1}^2 + v_{k+1}^2 = x_k^2 + 2h x_k v_k + h^2 v_k^2 + v_k^2 - 2h x_k v_k + h^2 x_k^2 = (1 + h^2)(x_k^2 + v_k^2).$$

Nach $n = 628$ Schritten: $(1{,}01)^{628} \approx 520$. Die Amplitude wächst um $\sqrt{520} \approx 23$ –
genau die Spirale im Bild. Bei halber Schrittweite braucht man doppelt so viele Schritte:
$(1 + h^2/4)^{2n} \approx e^{n h^2 / 2}$ statt $e^{n h^2}$. Der Fehler verschwindet für $h \to 0$, aber für jede
feste Schrittweite wächst er exponentiell mit der Rechenzeit.
""", r"""
One step is $x_{k+1} = x_k + h v_k$, $v_{k+1} = v_k - h x_k$. Then

$$x_{k+1}^2 + v_{k+1}^2 = x_k^2 + 2h x_k v_k + h^2 v_k^2 + v_k^2 - 2h x_k v_k + h^2 x_k^2 = (1 + h^2)(x_k^2 + v_k^2).$$

After $n = 628$ steps: $(1.01)^{628} \approx 520$. The amplitude grows by $\sqrt{520} \approx 23$ – exactly
the spiral in the plot. With half the step size you need twice as many steps:
$(1 + h^2/4)^{2n} \approx e^{n h^2 / 2}$ instead of $e^{n h^2}$. The error vanishes as $h \to 0$, but for any
fixed step size it grows exponentially with the simulated time.
"""),
    solution_code('''
t, y = runs["euler"]
print("{{factor}}:", energy(*y[-1]) / energy(*y[0]), " (1 + h²)^n =", (1 + h**2) ** n)
'''),
    md(r"""
## Der symplektische Euler

Eine kleine Änderung rettet die Energie: Man rechnet zuerst die neue Geschwindigkeit und bewegt dann den
Ort **mit der neuen** Geschwindigkeit:

$$v_{k+1} = v_k + h\, a(x_k), \qquad x_{k+1} = x_k + h\, v_{k+1}.$$

Für den Oszillator ist ein Schritt die lineare Abbildung
$\begin{pmatrix} x \\ v \end{pmatrix} \mapsto \begin{pmatrix} 1 - h^2 & h \\ -h & 1 \end{pmatrix}\begin{pmatrix} x \\ v \end{pmatrix}$
mit Determinante $1$: Sie erhält **Flächen im Phasenraum** – das heißt *symplektisch*. Euler hat die
Determinante $1 + h^2$ und bläht jede Fläche auf.

Ab jetzt nutzen wir die Struktur $x'' = a(x)$ direkt: Ein Schritt bekommt die Beschleunigungsfunktion
`acc(x)`, Ort `x` und Geschwindigkeit `v`.

## Aufgabe 2

Schreiben Sie `sympl_euler_step(acc, x, v, h)`, der `(x_neu, v_neu)` zurückgibt.
""", r"""
## Symplectic Euler

A small change rescues the energy: first compute the new velocity, then move the position **with the new**
velocity:

$$v_{k+1} = v_k + h\, a(x_k), \qquad x_{k+1} = x_k + h\, v_{k+1}.$$

For the oscillator, one step is the linear map
$\begin{pmatrix} x \\ v \end{pmatrix} \mapsto \begin{pmatrix} 1 - h^2 & h \\ -h & 1 \end{pmatrix}\begin{pmatrix} x \\ v \end{pmatrix}$
with determinant $1$: it preserves **areas in phase space** – that is what *symplectic* means. Euler has
determinant $1 + h^2$ and inflates every area.

From now on we use the structure $x'' = a(x)$ directly: a step receives the acceleration function
`acc(x)`, position `x` and velocity `v`.

## Exercise 2

Write `sympl_euler_step(acc, x, v, h)` returning `(x_new, v_new)`.
"""),
    code('''
def solve2(step, acc, x0, v0, h, n):
    """{{c_solve2}}"""
    x = np.empty((n + 1,) + np.shape(x0))
    v = np.empty_like(x)
    x[0], v[0] = x0, v0
    for k in range(n):
        x[k + 1], v[k + 1] = step(acc, x[k], v[k], h)
    return h * np.arange(n + 1), x, v


def acc_osc(x):
    return -x


def sympl_euler_step(acc, x, v, h):
    # {{todo}}: {{c_stub_se}}
    raise NotImplementedError
'''),
    solution_code('''
def sympl_euler_step(acc, x, v, h):
    v_new = v + h * acc(x)
    x_new = x + h * v_new
    return x_new, v_new
'''),
    code('''
t, x, v = solve2(sympl_euler_step, acc_osc, 1.0, 0.0, h, n)
e_se = energy(x, v)
e_eu = energy(*runs["euler"][1].T)
assert np.max(np.abs(e_se - e_se[0])) / e_se[0] < 0.06 and e_eu[-1] / e_eu[0] > 1
print("{{ok_se}}", f"max |E − E₀|/E₀ = {np.max(np.abs(e_se - e_se[0])) / e_se[0]:.3f}")
'''),
    md(r"""
Der symplektische Euler hat nur Ordnung 1 – die Energie schwankt um etwa $h/2$, aber sie **driftet nicht**.

## Aufgabe 3: Leapfrog (Störmer-Verlet)

Symmetrisiert man den symplektischen Euler, erhält man ein Verfahren zweiter Ordnung, das ebenfalls
symplektisch ist. In der Form *Kick-Drift-Kick*:

$$v_{k+1/2} = v_k + \tfrac h2\, a(x_k), \qquad x_{k+1} = x_k + h\, v_{k+1/2}, \qquad v_{k+1} = v_{k+1/2} + \tfrac h2\, a(x_{k+1}).$$

Die Beschleunigung am Ende eines Schritts ist die am Anfang des nächsten – Leapfrog braucht also nur
**eine** Auswertung pro Schritt (wie Euler). REBOUND und die App *Sonnensystem* bieten es als `LEAPFROG` an.

Schreiben Sie `leapfrog_step(acc, x, v, h)`.
""", r"""
Symplectic Euler has order 1 only – the energy fluctuates by about $h/2$, but it does **not drift**.

## Exercise 3: leapfrog (Störmer-Verlet)

Symmetrising symplectic Euler gives a second-order method that is symplectic as well. In the
*kick-drift-kick* form:

$$v_{k+1/2} = v_k + \tfrac h2\, a(x_k), \qquad x_{k+1} = x_k + h\, v_{k+1/2}, \qquad v_{k+1} = v_{k+1/2} + \tfrac h2\, a(x_{k+1}).$$

The acceleration at the end of one step is the one at the start of the next – so leapfrog needs only
**one** evaluation per step (like Euler). REBOUND and the *Sonnensystem* app offer it as `LEAPFROG`.

Write `leapfrog_step(acc, x, v, h)`.
"""),
    code('''
def leapfrog_step(acc, x, v, h):
    # {{todo}}: {{c_stub_lf}}
    raise NotImplementedError
'''),
    solution_code('''
def leapfrog_step(acc, x, v, h):
    v_half = v + h / 2 * acc(x)
    x_new = x + h * v_half
    v_new = v_half + h / 2 * acc(x_new)
    return x_new, v_new
'''),
    code('''
errs = []
for hh in (0.2, 0.1, 0.05):
    t, x, v = solve2(leapfrog_step, acc_osc, 1.0, 0.0, hh, int(round(2 * np.pi / hh)))
    errs.append(abs(x[-1] - np.cos(t[-1])))
p = np.log2(errs[1] / errs[2])
t, x, v = solve2(leapfrog_step, acc_osc, 1.0, 0.0, 0.1, n)
assert abs(p - 2) < 0.2 and np.max(np.abs(energy(x, v) - 0.5)) < 0.01
print("{{ok_lf}}", f"(p = {p:.2f})")
'''),
    md(r"""
### Der Langzeittest: 1000 Perioden

Jetzt mit großer Schrittweite $h = 0{,}5$ (nur 12–13 Schritte pro Periode) über 1000 Perioden.
RK4 ist pro Schritt viel genauer – aber sein Fehler **sammelt sich an**: Die Energie nimmt stetig ab
(RK4 ist auf der imaginären Achse leicht gedämpft, Notebook 1, Aufgabe 4). Bei den symplektischen
Verfahren bleibt der Energiefehler beschränkt – egal, wie lange man rechnet.
""", r"""
### The long-term test: 1000 periods

Now with a large step size $h = 0.5$ (only 12–13 steps per period) over 1000 periods. RK4 is much more
accurate per step – but its error **accumulates**: the energy decreases steadily (RK4 is slightly damped on
the imaginary axis, notebook 1, exercise 4). For the symplectic methods the energy error stays bounded –
no matter how long you compute.
"""),
    code('''
H, N = 0.5, int(round(1000 * 2 * np.pi / 0.5))
per = int(round(2 * np.pi / H))                       # {{c_per}}

def worst_per_period(e):
    err = np.abs(e - e[0]) / e[0]
    m = len(err) // per * per
    return err[:m].reshape(-1, per).max(axis=1)

fig, ax = plt.subplots(figsize=(8, 4.5))
t, y = solve(rk4_step, f_osc, 0.0, y0, H, N)
curves = {"rk4": worst_per_period(energy(*y.T))}
for name, step in (("sympl", sympl_euler_step), ("leapfrog", leapfrog_step)):
    t, x, v = solve2(step, acc_osc, 1.0, 0.0, H, N)
    curves[name] = worst_per_period(energy(x, v))
labels = {"rk4": "RK4", "sympl": "{{sympl_label}}", "leapfrog": "Leapfrog"}
for name, c in curves.items():
    ax.semilogy(np.arange(1, len(c) + 1) * per * H / (2 * np.pi), c, color=COLOR[name], label=labels[name])
ax.set_xlabel("{{periods}}")
ax.set_ylabel("{{energy_max}}")
ax.set_title("{{lf_h}}", fontsize=10)
ax.legend(frameon=False, loc="lower right")
plt.show()
'''),
    md(r"""
**Beobachtung:** Nach rund 25 Perioden ist RK4 schlechter als Leapfrog, nach 1000 Perioden hat der
Oszillator mehr als 90 % seiner Energie verloren. Leapfrog kostet dabei ein Viertel. Symplektische
Verfahren sind deshalb der Standard für Planetenbahnen über lange Zeiten (z. B. `WHFAST` in der App).
Sie sind aber nicht fehlerfrei: Die *Phase* (wo auf der Bahn der Körper gerade ist) läuft auch bei
ihnen langsam davon.
""", r"""
**Observation:** After about 25 periods RK4 is worse than leapfrog; after 1000 periods the oscillator has
lost more than 90 % of its energy. Leapfrog costs a quarter of that. This is why symplectic methods are
the standard for planetary orbits over long times (e.g. `WHFAST` in the app). They are not error-free,
though: the *phase* (where on the orbit the body is) still drifts slowly.
"""),
    md(r"""
## Aufgabe 4: das Pendel mit großer Auslenkung

Für ein Pendel (Länge und $g$ so gewählt, dass $g/\ell = 1$) gilt $\theta'' = -\sin\theta$. Für kleine
Auslenkungen ist $\sin\theta \approx \theta$ und die Periode $2\pi$. Für große Auslenkungen wird sie länger;
exakt ist

$$T(\theta_0) = 4\,K\!\left(\sin^2 \tfrac{\theta_0}{2}\right)$$

mit dem vollständigen elliptischen Integral erster Art $K(m)$ (`scipy.special.ellipk`).

Schreiben Sie `pendulum_period(theta0, h=0.01)`: Lösen Sie die Gleichung ab $\theta(0) = \theta_0$,
$\theta'(0) = 0$ mit RK4 bis zur ersten Nullstelle von $\theta$ – das ist ein Viertel der Periode. Die
Nullstelle liegt zwischen zwei Schritten; interpolieren Sie linear.
""", r"""
## Exercise 4: the pendulum with large amplitude

For a pendulum (length and $g$ chosen such that $g/\ell = 1$), $\theta'' = -\sin\theta$. For small
amplitudes $\sin\theta \approx \theta$ and the period is $2\pi$. For large amplitudes it gets longer;
exactly

$$T(\theta_0) = 4\,K\!\left(\sin^2 \tfrac{\theta_0}{2}\right)$$

with the complete elliptic integral of the first kind $K(m)$ (`scipy.special.ellipk`).

Write `pendulum_period(theta0, h=0.01)`: solve the equation from $\theta(0) = \theta_0$, $\theta'(0) = 0$
with RK4 up to the first zero of $\theta$ – that is a quarter of the period. The zero lies between two
steps; interpolate linearly.
"""),
    code('''
from scipy.special import ellipk

def f_pendulum(t, y):
    theta, omega = y
    return np.array([omega, -np.sin(theta)])

def pendulum_period(theta0, h=0.01):
    # {{todo}}: {{c_stub_period}}
    raise NotImplementedError
'''),
    solution_code('''
def pendulum_period(theta0, h=0.01):
    t, y = 0.0, np.array([theta0, 0.0])
    while True:
        y_new = rk4_step(f_pendulum, t, y, h)
        if y_new[0] <= 0:
            s = y[0] / (y[0] - y_new[0])             # {{c_interp}}
            return 4 * (t + s * h)
        t, y = t + h, y_new
'''),
    code('''
amps = np.linspace(0.05, 3.1, 40)
T_num = np.array([pendulum_period(a) for a in amps])
T_exact = 4 * ellipk(np.sin(amps / 2) ** 2)
assert np.max(np.abs(T_num - T_exact) / T_exact) < 1e-3
print("{{ok_pend}}")

fig, ax = plt.subplots(figsize=(7, 4.5))
ax.plot(amps, T_exact, color=COLOR["exact"], linewidth=4, label="4 K(sin²(θ₀/2))")
ax.plot(amps, T_num, "o", color=COLOR["rk4"], markersize=4, label="RK4")
ax.axhline(2 * np.pi, color=COLOR["exact"], linestyle="--", linewidth=1, label="{{small}}")
ax.set_xlabel("{{amp}}")
ax.set_ylabel("{{period}}")
ax.legend(frameon=False)
plt.show()
'''),
    md(r"""
## Zusammenfassung und Ausblick

- $x'' = a(x)$ wird mit $v = x'$ zum System erster Ordnung; alle Verfahren aus Notebook 1 funktionieren.
- Bei Schwingungen ist die Energie die wichtigste Prüfgröße. Euler, Heun und RK4 verändern sie
  systematisch – Euler exponentiell, RK4 langsam, aber stetig.
- Symplektische Verfahren (symplektischer Euler, Leapfrog) erhalten Flächen im Phasenraum; ihr
  Energiefehler bleibt für alle Zeiten beschränkt.

**Weiter mit Notebook 3:** dieselben Verfahren in zwei Dimensionen – die Erde auf ihrer Bahn um die Sonne.
""", r"""
## Summary and outlook

- With $v = x'$, $x'' = a(x)$ becomes a first-order system; all methods from notebook 1 work.
- For oscillations the energy is the most important check. Euler, Heun and RK4 change it systematically –
  Euler exponentially, RK4 slowly but steadily.
- Symplectic methods (symplectic Euler, leapfrog) preserve areas in phase space; their energy error stays
  bounded for all times.

**Continue with notebook 3:** the same methods in two dimensions – Earth on its orbit around the Sun.
"""),
]

WORDS["de"]["sympl_label"] = "symplektischer Euler"
WORDS["en"]["sympl_label"] = "symplectic Euler"
WORDS["de"]["c_per"] = "Schritte pro Periode"
WORDS["en"]["c_per"] = "steps per period"
WORDS["de"]["energy_max"] = "größter Energiefehler je Periode"
WORDS["en"]["energy_max"] = "largest energy error per period"
WORDS["de"]["c_10p"] = "10 Perioden ≈ 628 Schritte"
WORDS["en"]["c_10p"] = "10 periods ≈ 628 steps"
