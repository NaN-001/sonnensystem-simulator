"""Notebook 3: Kepler-Problem in 2D – Erhaltungsgrößen, exzentrische Bahnen, Schrittweitensteuerung."""
from make_einstieg import code, md, solution_code, solution_md

from .common import STYLE, words

FILES = {"de": "3_kepler_2d.ipynb", "en": "3_kepler_2d.ipynb"}

WORDS = words(
    de={"c_nb": "Verfahren aus Notebook 1 und 2 (unverändert, jetzt mit Vektoren)",
        "c_units": "Einheiten: AE und Tage; GM der Sonne in AE³/Tag²",
        "c_flat": "Zustand y = (x, y, vx, vy) für Euler und RK4",
        "c_stub_inv": "y hat die Spalten x, y, vx, vy (eine Zeile je Zeitpunkt)",
        "c_stub_ad": "Schritt h und zwei Schritte h/2 vergleichen, Fehler/15, annehmen oder verwerfen, h anpassen",
        "c_stub_period": "rk4_adaptive in Stücken von 20 Tagen, bis y von unten nach oben durch 0 geht",
        "c_accept": "angenommen: Richardson-Extrapolation (Ordnung 5)",
        "c_factor": "neue Schrittweite (Sicherheitsfaktor 0,9, höchstens ×4, mindestens ×0,1)",
        "c_count": "zählt die Auswertungen von f",
        "c_cross": "Durchgang durch die x-Achse von unten nach oben",
        "years": "Jahre", "rel_e": "relativer Energiefehler", "rel_l": "relativer Drehimpulsfehler",
        "circ_title": "Kreisbahn, h = 10 Tage, 10 Jahre", "ecc_title": "e = 0,9, h = 1 Tag, 5 Umläufe",
        "sun": "Sonne", "step": "Schrittweite h (Tage)", "dist": "Abstand zur Sonne (AE)",
        "method": "Verfahren", "evals": "Auswertungen", "pos_err": "Ortsfehler nach 5 Umläufen (AE)",
        "rk4_fixed": "RK4, h = {h} Tag(e)", "rk4_ad": "RK4 adaptiv, tol = {tol:g}",
        "ok_ad": "✓ Adaptives RK4: genau und sparsam.", "a_au": "große Halbachse a (AE)",
        "t_days": "Umlaufzeit T (Tage)", "measured": "gemessen", "planet": "Planet",
        "ok_kepler": "✓ Drittes Keplergesetz: T ∝ a^1,5", "slope": "Steigung",
        "names": '["Merkur", "Venus", "Erde", "Mars", "Jupiter", "Saturn"]'},
    en={"c_nb": "methods from notebooks 1 and 2 (unchanged, now with vectors)",
        "c_units": "units: AU and days; GM of the Sun in AU³/day²",
        "c_flat": "state y = (x, y, vx, vy) for Euler and RK4",
        "c_stub_inv": "y has the columns x, y, vx, vy (one row per time)",
        "c_stub_ad": "compare one step h with two steps h/2, error/15, accept or reject, adapt h",
        "c_stub_period": "rk4_adaptive in pieces of 20 days until y crosses 0 from below",
        "c_accept": "accepted: Richardson extrapolation (order 5)",
        "c_factor": "new step size (safety factor 0.9, at most ×4, at least ×0.1)",
        "c_count": "counts the evaluations of f",
        "c_cross": "crossing of the x axis from below",
        "years": "years", "rel_e": "relative energy error", "rel_l": "relative angular momentum error",
        "circ_title": "circular orbit, h = 10 days, 10 years", "ecc_title": "e = 0.9, h = 1 day, 5 orbits",
        "sun": "Sun", "step": "step size h (days)", "dist": "distance from the Sun (AU)",
        "method": "method", "evals": "evaluations", "pos_err": "position error after 5 orbits (AU)",
        "rk4_fixed": "RK4, h = {h} day(s)", "rk4_ad": "adaptive RK4, tol = {tol:g}",
        "ok_ad": "✓ Adaptive RK4: accurate and economical.", "a_au": "semi-major axis a (AU)",
        "t_days": "orbital period T (days)", "measured": "measured", "planet": "planet",
        "ok_kepler": "✓ Kepler's third law: T ∝ a^1.5", "slope": "slope",
        "names": '["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn"]'},
)

CELLS = [
    md(r"""
# 3 · Das Kepler-Problem in zwei Dimensionen

**Frage:** Die Erde braucht ein Jahr für einen Umlauf, ein Komet auf einer langgestreckten Bahn rast in
wenigen Tagen um die Sonne. Wie wählt man die Schrittweite?

**Lernziele**

- Die Bewegung eines Planeten um die Sonne als System $\mathbf r'' = -\mu\, \mathbf r / |\mathbf r|^3$ lösen.
- **Energie und Drehimpuls** als Prüfgrößen einsetzen und verstehen, warum Leapfrog den Drehimpuls
  exakt erhält.
- Sehen, warum feste Schrittweiten bei exzentrischen Bahnen versagen.
- Eine **Schrittweitensteuerung** für RK4 programmieren.
- Das dritte Keplergesetz numerisch bestätigen.
""", r"""
# 3 · The Kepler problem in two dimensions

**Question:** Earth needs a year for one orbit; a comet on an elongated orbit races around the Sun in a
few days. How do you choose the step size?

**Learning goals**

- Solve the motion of a planet around the Sun as the system $\mathbf r'' = -\mu\, \mathbf r / |\mathbf r|^3$.
- Use **energy and angular momentum** as checks and understand why leapfrog conserves angular momentum
  exactly.
- See why fixed step sizes fail for eccentric orbits.
- Program **step size control** for RK4.
- Confirm Kepler's third law numerically.
"""),
    code(STYLE),
    md(r"""
## Gleichungen und Einheiten

Die Sonne ruht im Ursprung (ihre Masse ist viel größer als die des Planeten). Für den Ort
$\mathbf r = (x, y)$ des Planeten gilt

$$\mathbf r'' = \mathbf a(\mathbf r) = -\mu\,\frac{\mathbf r}{|\mathbf r|^3}, \qquad \mu = G M_\odot .$$

In **Astronomischen Einheiten (AE) und Tagen** ist $\mu = 2{,}959 \cdot 10^{-4}\ \text{AE}^3/\text{Tag}^2$
– dieselben Einheiten wie in der App *Sonnensystem* und in REBOUND. Eine Kreisbahn mit Radius 1 AE hat die
Geschwindigkeit $\sqrt{\mu} \approx 0{,}0172$ AE/Tag und die Umlaufzeit $2\pi/\sqrt\mu \approx 365{,}26$ Tage.

Die Verfahren aus den Notebooks 1 und 2 übernehmen wir unverändert: Euler und RK4 mit dem flachen Zustand
$y = (x, y, v_x, v_y)$, Leapfrog mit Ort und Geschwindigkeit als 2D-Vektoren.
""", r"""
## Equations and units

The Sun is at rest at the origin (its mass is much larger than the planet's). For the position
$\mathbf r = (x, y)$ of the planet,

$$\mathbf r'' = \mathbf a(\mathbf r) = -\mu\,\frac{\mathbf r}{|\mathbf r|^3}, \qquad \mu = G M_\odot .$$

In **astronomical units (AU) and days**, $\mu = 2.959 \cdot 10^{-4}\ \text{AU}^3/\text{day}^2$ – the same
units as in the *Sonnensystem* app and in REBOUND. A circular orbit of radius 1 AU has speed
$\sqrt{\mu} \approx 0.0172$ AU/day and period $2\pi/\sqrt\mu \approx 365.26$ days.

We take the methods from notebooks 1 and 2 unchanged: Euler and RK4 with the flat state
$y = (x, y, v_x, v_y)$, leapfrog with position and velocity as 2D vectors.
"""),
    code('''
# {{c_nb}}
def euler_step(f, t, y, h):
    return y + h * f(t, y)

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

def leapfrog_step(acc, x, v, h):
    v_half = v + h / 2 * acc(x)
    x_new = x + h * v_half
    return x_new, v_half + h / 2 * acc(x_new)

def solve2(step, acc, x0, v0, h, n):
    x = np.empty((n + 1,) + np.shape(x0))
    v = np.empty_like(x)
    x[0], v[0] = x0, v0
    for k in range(n):
        x[k + 1], v[k + 1] = step(acc, x[k], v[k], h)
    return h * np.arange(n + 1), x, v


MU = 2.9591220828559115e-4          # {{c_units}}

def acc_kepler(r):
    return -MU * r / np.linalg.norm(r) ** 3

def kepler_rhs(t, y):
    # {{c_flat}}
    return np.concatenate([y[2:], acc_kepler(y[:2])])

def period(a):
    return 2 * np.pi * np.sqrt(a**3 / MU)
'''),
    md(r"""
## Aufgabe 1: Energie und Drehimpuls

Für das Kepler-Problem sind (pro Masse des Planeten) die Energie und der Drehimpuls erhalten:

$$E = \tfrac12 |\mathbf v|^2 - \frac{\mu}{|\mathbf r|}, \qquad L = x\, v_y - y\, v_x .$$

Schreiben Sie `energy(y)` und `ang_mom(y)` für ein Array `y` mit den Spalten $x, y, v_x, v_y$ (eine Zeile
pro Zeitpunkt). Die nächste Zelle rechnet damit eine Kreisbahn mit $h = 10$ Tagen über 10 Jahre.
""", r"""
## Exercise 1: energy and angular momentum

For the Kepler problem the energy and the angular momentum (per mass of the planet) are conserved:

$$E = \tfrac12 |\mathbf v|^2 - \frac{\mu}{|\mathbf r|}, \qquad L = x\, v_y - y\, v_x .$$

Write `energy(y)` and `ang_mom(y)` for an array `y` with the columns $x, y, v_x, v_y$ (one row per time).
The next cell uses them for a circular orbit with $h = 10$ days over 10 years.
"""),
    code('''
def energy(y):
    # {{todo}}: {{c_stub_inv}}
    raise NotImplementedError

def ang_mom(y):
    # {{todo}}: {{c_stub_inv}}
    raise NotImplementedError
'''),
    solution_code('''
def energy(y):
    return 0.5 * (y[:, 2]**2 + y[:, 3]**2) - MU / np.hypot(y[:, 0], y[:, 1])

def ang_mom(y):
    return y[:, 0] * y[:, 3] - y[:, 1] * y[:, 2]
'''),
    code('''
y0 = np.array([1.0, 0.0, 0.0, np.sqrt(MU)])
h, n = 10.0, int(round(10 * 365.25 / 10.0))
orbits = {}
for name, step in (("euler", euler_step), ("rk4", rk4_step)):
    orbits[name] = solve(step, kepler_rhs, 0.0, y0, h, n)
t, x, v = solve2(leapfrog_step, acc_kepler, y0[:2], y0[2:], h, n)
orbits["leapfrog"] = (t, np.hstack([x, v]))
labels = {"euler": "Euler", "rk4": "RK4", "leapfrog": "Leapfrog"}

fig, axs = plt.subplots(1, 3, figsize=(13, 4))
for name, (t, y) in orbits.items():
    axs[0].plot(y[:, 0], y[:, 1], color=COLOR[name], linewidth=1, label=labels[name])
    for ax, g in ((axs[1], energy), (axs[2], ang_mom)):
        q = g(y)
        ax.semilogy(t[1:] / 365.25, np.abs(q[1:] - q[0]) / abs(q[0]) + 1e-17, color=COLOR[name], label=labels[name])
axs[0].plot(0, 0, "o", color="#f2a600", markersize=8)
axs[0].set_aspect("equal")
axs[0].set_title("{{circ_title}}", fontsize=10)
axs[0].legend(frameon=False, fontsize=8, loc="upper right")
axs[1].set_ylabel("{{rel_e}}")
axs[2].set_ylabel("{{rel_l}}")
for ax in axs[1:]:
    ax.set_xlabel("{{years}}")
    ax.set_ylim(1e-17, 10)
plt.tight_layout()
plt.show()
'''),
    md(r"""
**Frage:** Der Drehimpuls bei Leapfrog bleibt bis auf Rundungsfehler ($10^{-16}$) erhalten. Warum?
""", r"""
**Question:** With leapfrog the angular momentum is conserved up to rounding errors ($10^{-16}$). Why?
"""),
    solution_md(r"""
$L$ ist die z-Komponente von $\mathbf r \times \mathbf v$. Leapfrog besteht aus zwei Arten von Teilschritten:

- **Kick** $\mathbf v \to \mathbf v + \tfrac h2\,\mathbf a(\mathbf r)$: Die Änderung ist parallel zu
  $\mathbf r$ (Zentralkraft), also $\mathbf r \times \Delta\mathbf v = 0$.
- **Drift** $\mathbf r \to \mathbf r + h\,\mathbf v$: Die Änderung ist parallel zu $\mathbf v$, also
  $\Delta\mathbf r \times \mathbf v = 0$.

Jeder Teilschritt erhält $\mathbf r \times \mathbf v$ exakt – also auch der ganze Schritt, für jede Schrittweite.
Bei RK4 dagegen werden Steigungen an verschiedenen Zwischenpunkten gemischt; das zerstört diese Struktur.
""", r"""
$L$ is the z component of $\mathbf r \times \mathbf v$. Leapfrog consists of two kinds of substeps:

- **Kick** $\mathbf v \to \mathbf v + \tfrac h2\,\mathbf a(\mathbf r)$: the change is parallel to $\mathbf r$
  (central force), so $\mathbf r \times \Delta\mathbf v = 0$.
- **Drift** $\mathbf r \to \mathbf r + h\,\mathbf v$: the change is parallel to $\mathbf v$, so
  $\Delta\mathbf r \times \mathbf v = 0$.

Each substep preserves $\mathbf r \times \mathbf v$ exactly – hence so does the whole step, for every step size.
RK4, by contrast, mixes slopes at different intermediate points, which destroys this structure.
"""),
    md(r"""
## Exzentrische Bahnen: wo feste Schrittweiten versagen

Ein Komet mit großer Halbachse $a = 1$ AE und Exzentrizität $e = 0{,}9$: Im sonnenfernsten Punkt
(Aphel, $1{,}9$ AE) ist er langsam, im sonnennächsten Punkt (Perihel, $0{,}1$ AE) 19-mal schneller. Wir starten
im Aphel und rechnen 5 Umläufe mit $h = 1$ Tag – bei der Erde wären das sehr kleine Schritte.
""", r"""
## Eccentric orbits: where fixed step sizes fail

A comet with semi-major axis $a = 1$ AU and eccentricity $e = 0.9$: at the farthest point (aphelion,
$1.9$ AU) it is slow, at the closest point (perihelion, $0.1$ AU) 19 times faster. We start at aphelion and
compute 5 orbits with $h = 1$ day – very small steps for Earth.
"""),
    code('''
e = 0.9
r_aph = 1.0 * (1 + e)
y0_ecc = np.array([r_aph, 0.0, 0.0, np.sqrt(MU * (1 - e) / r_aph)])
T5 = 5 * period(1.0)
n = int(round(T5 / 1.0))
t, y_rk4 = solve(rk4_step, kepler_rhs, 0.0, y0_ecc, T5 / n, n)
t, x, v = solve2(leapfrog_step, acc_kepler, y0_ecc[:2], y0_ecc[2:], T5 / n, n)
y_lf = np.hstack([x, v])

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
for name, y in (("rk4", y_rk4), ("leapfrog", y_lf)):
    ax1.plot(y[:, 0], y[:, 1], color=COLOR[name], linewidth=1, label=labels[name])
    E = energy(y)
    ax2.semilogy(t[1:] / 365.25, np.abs(E[1:] - E[0]) / abs(E[0]), color=COLOR[name], linewidth=1, label=labels[name])
ax1.plot(0, 0, "o", color="#f2a600", markersize=8, label="{{sun}}")
ax1.set_aspect("equal")
ax1.set_title("{{ecc_title}}", fontsize=10)
ax1.legend(frameon=False, fontsize=8)
ax2.set_xlabel("{{years}}")
ax2.set_ylabel("{{rel_e}}")
ax2.legend(frameon=False)
plt.tight_layout()
plt.show()
'''),
    md(r"""
**Beobachtung:** Der Fehler entsteht fast nur in den wenigen Tagen um das Perihel – dort springt die
Energie. RK4 verliert bei jedem Periheldurchgang Energie, die Bahn schrumpft. Bei Leapfrog springt die Energie
ebenfalls, der Fehler sammelt sich aber nicht an; dafür **dreht sich** die Bahn (Periheldrehung durch den
Fehler). Auf dem Großteil der Bahn
wären viel größere Schritte möglich. Lösung: die Schrittweite unterwegs anpassen.
""", r"""
**Observation:** The error arises almost entirely in the few days around perihelion – the energy jumps
there. RK4 loses energy at every perihelion passage, the orbit shrinks. With leapfrog the energy jumps as well,
but the error does not accumulate; instead the orbit **rotates** (perihelion precession caused by the
error). On most of the orbit much
larger steps would be possible. Solution: adapt the step size on the way.
"""),
    md(r"""
## Aufgabe 2: Schrittweitensteuerung durch Schrittverdopplung

Idee: Man macht von $(t, y)$ aus einmal **einen** RK4-Schritt der Länge $h$ (Ergebnis $y_1$) und einmal
**zwei** Schritte der Länge $h/2$ (Ergebnis $y_2$). Für ein Verfahren der Ordnung 4 ist der Fehler von $y_2$
ungefähr

$$\text{err} \approx \frac{\|y_2 - y_1\|_\infty}{2^4 - 1} = \frac{\|y_2 - y_1\|_\infty}{15}.$$

- Ist $\text{err} \le \text{tol}$, wird der Schritt **angenommen**. Als neuen Wert nimmt man sogar
  $y_2 + (y_2 - y_1)/15$ (Richardson-Extrapolation, Ordnung 5).
- Sonst wird er **verworfen** und mit kleinerem $h$ wiederholt.
- In beiden Fällen wird $h$ angepasst: Der Fehler wächst wie $h^5$, also
  $h_\text{neu} = h \cdot 0{,}9\,(\text{tol}/\text{err})^{1/5}$, begrenzt auf das 0,1- bis 4-Fache.
- Der letzte Schritt wird so gekürzt, dass man genau bei $t_\text{end}$ ankommt.

Schreiben Sie `rk4_adaptive(f, t0, y0, t_end, h0, tol)`, das die Arrays aller angenommenen Zeiten und
Zustände zurückgibt.
""", r"""
## Exercise 2: step size control by step doubling

Idea: from $(t, y)$, take **one** RK4 step of length $h$ (result $y_1$) and **two** steps of length $h/2$
(result $y_2$). For a method of order 4 the error of $y_2$ is approximately

$$\text{err} \approx \frac{\|y_2 - y_1\|_\infty}{2^4 - 1} = \frac{\|y_2 - y_1\|_\infty}{15}.$$

- If $\text{err} \le \text{tol}$, the step is **accepted**. As the new value one even takes
  $y_2 + (y_2 - y_1)/15$ (Richardson extrapolation, order 5).
- Otherwise it is **rejected** and repeated with a smaller $h$.
- In both cases $h$ is adapted: the error grows like $h^5$, so
  $h_\text{new} = h \cdot 0.9\,(\text{tol}/\text{err})^{1/5}$, limited to 0.1 to 4 times the old value.
- The last step is shortened so that you arrive exactly at $t_\text{end}$.

Write `rk4_adaptive(f, t0, y0, t_end, h0, tol)` returning the arrays of all accepted times and states.
"""),
    code('''
def rk4_adaptive(f, t0, y0, t_end, h0, tol):
    # {{todo}}: {{c_stub_ad}}
    raise NotImplementedError
'''),
    solution_code('''
def rk4_adaptive(f, t0, y0, t_end, h0, tol):
    t, y, h = t0, np.asarray(y0, dtype=float), h0
    ts, ys = [t], [y]
    while t < t_end:
        h = min(h, t_end - t)
        y1 = rk4_step(f, t, y, h)
        y_mid = rk4_step(f, t, y, h / 2)
        y2 = rk4_step(f, t + h / 2, y_mid, h / 2)
        err = np.max(np.abs(y2 - y1)) / 15
        if err <= tol:
            t, y = t + h, y2 + (y2 - y1) / 15          # {{c_accept}}
            ts.append(t)
            ys.append(y)
        h *= 4.0 if err == 0 else min(4.0, max(0.1, 0.9 * (tol / err) ** 0.2))   # {{c_factor}}
    return np.array(ts), np.array(ys)
'''),
    md(r"""
### Genauigkeit gegen Aufwand

Nach 5 Umläufen müsste der Komet wieder genau im Aphel stehen. Wir vergleichen den Ortsfehler mit der
Zahl der Auswertungen von $f$ (ein Versuch mit Schrittverdopplung kostet 11 Auswertungen).
""", r"""
### Accuracy versus cost

After 5 orbits the comet should be back exactly at aphelion. We compare the position error with the
number of evaluations of $f$ (one attempt with step doubling costs 11 evaluations).
"""),
    code('''
calls = 0
def counted(t, y):                       # {{c_count}}
    global calls
    calls += 1
    return kepler_rhs(t, y)

rows = []
for h_fix in (1.0, 0.5, 0.25):
    calls = 0
    n = int(round(T5 / h_fix))
    t, y = solve(rk4_step, counted, 0.0, y0_ecc, T5 / n, n)
    rows.append(("{{rk4_fixed}}".format(h=h_fix), calls, np.linalg.norm(y[-1, :2] - y0_ecc[:2])))
for tol in (1e-8, 1e-10):
    calls = 0
    t_ad, y_ad = rk4_adaptive(counted, 0.0, y0_ecc, T5, 1.0, tol)
    rows.append(("{{rk4_ad}}".format(tol=tol), calls, np.linalg.norm(y_ad[-1, :2] - y0_ecc[:2])))

print(f"{'{{method}}':26s} {'{{evals}}':>12s}   {{pos_err}}")
for name, c, err in rows:
    print(f"{name:26s} {c:12d}   {err:.1e}")
assert rows[3][1] < rows[0][1] and rows[3][2] < rows[0][2] / 100
print("{{ok_ad}}")
'''),
    code('''
t_ad, y_ad = rk4_adaptive(kepler_rhs, 0.0, y0_ecc, T5, 1.0, 1e-8)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
ax1.plot(y_ad[:, 0], y_ad[:, 1], ".", color=COLOR["adaptive"], markersize=3)
ax1.plot(0, 0, "o", color="#f2a600", markersize=8)
ax1.set_aspect("equal")
ax2.semilogy(t_ad[1:] / 365.25, np.diff(t_ad), color=COLOR["adaptive"], label="{{step}}")
ax2.semilogy(t_ad / 365.25, np.hypot(y_ad[:, 0], y_ad[:, 1]), color=COLOR["exact"], label="{{dist}}")
ax2.set_xlabel("{{years}}")
ax2.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
plt.tight_layout()
plt.show()
'''),
    md(r"""
Jeder Punkt links ist ein angenommener Schritt: dichte Punkte nahe der Sonne, große Lücken im Aphel. Die
Schrittweite folgt dem Abstand zur Sonne über zwei Größenordnungen. Genau so arbeiten die guten
Integratoren in der App: IAS15 und BS steuern ihre Schrittweite selbst.
""", r"""
Each point on the left is an accepted step: dense points near the Sun, large gaps at aphelion. The step
size follows the distance from the Sun over two orders of magnitude. This is exactly how the good
integrators in the app work: IAS15 and BS control their step size themselves.
"""),
    md(r"""
## Aufgabe 3: das dritte Keplergesetz

Kepler fand 1619: Die Quadrate der Umlaufzeiten verhalten sich wie die Kuben der großen Halbachsen,
$T \propto a^{3/2}$ – unabhängig von der Exzentrizität.

Schreiben Sie `orbital_period(a, e)`: Starten Sie im Perihel (Zustand von `perihelion_state`), rechnen Sie
mit `rk4_adaptive` in Stücken von 20 Tagen weiter, bis der Planet die x-Achse wieder von unten nach oben
kreuzt, und interpolieren Sie den Zeitpunkt linear. Die nächste Zelle vergleicht mit den echten Planeten.
""", r"""
## Exercise 3: Kepler's third law

Kepler found in 1619: the squares of the orbital periods are proportional to the cubes of the semi-major
axes, $T \propto a^{3/2}$ – independent of the eccentricity.

Write `orbital_period(a, e)`: start at perihelion (state from `perihelion_state`), continue with
`rk4_adaptive` in pieces of 20 days until the planet crosses the x axis again from below, and interpolate
the time linearly. The next cell compares with the real planets.
"""),
    code('''
def perihelion_state(a, e):
    r = a * (1 - e)
    return np.array([r, 0.0, 0.0, np.sqrt(MU * (1 + e) / r)])

def orbital_period(a, e, tol=1e-11):
    # {{todo}}: {{c_stub_period}}
    raise NotImplementedError
'''),
    solution_code('''
def orbital_period(a, e, tol=1e-11):
    t, y = 0.0, perihelion_state(a, e)
    while True:
        ts, ys = rk4_adaptive(kepler_rhs, t, y, t + 20.0, 0.1, tol)
        for k in range(len(ts) - 1):
            if ys[k, 1] < 0 <= ys[k + 1, 1]:            # {{c_cross}}
                s = -ys[k, 1] / (ys[k + 1, 1] - ys[k, 1])
                return ts[k] + s * (ts[k + 1] - ts[k])
        t, y = ts[-1], ys[-1]
'''),
    code('''
names = {{names}}
a_pl = np.array([0.38710, 0.72334, 1.00000, 1.52371, 5.20289, 9.53668])
e_pl = np.array([0.2056, 0.0068, 0.0167, 0.0934, 0.0484, 0.0539])
T_real = np.array([87.969, 224.701, 365.256, 686.980, 4332.59, 10759.22])
T_num = np.array([orbital_period(a, e) for a, e in zip(a_pl, e_pl)])

print(f"{'{{planet}}':8s} {'a':>7s} {'T ({{measured}})':>14s} {'T (real)':>10s}")
for nm, a, tn, tr in zip(names, a_pl, T_num, T_real):
    print(f"{nm:8s} {a:7.3f} {tn:14.2f} {tr:10.2f}")
slope = np.polyfit(np.log(a_pl), np.log(T_num), 1)[0]
assert abs(slope - 1.5) < 1e-3 and np.max(np.abs(T_num / T_real - 1)) < 1e-3
print("{{ok_kepler}}", f"({{slope}} {slope:.4f})")

fig, ax = plt.subplots(figsize=(6.5, 4.5))
aa = np.geomspace(0.3, 12, 50)
ax.loglog(aa, period(aa), color=COLOR["exact"], linewidth=3, label="T = 2π √(a³/μ)")
ax.loglog(a_pl, T_num, "o", color=COLOR["adaptive"], label="{{measured}}")
for nm, a, tn in zip(names, a_pl, T_num):
    ax.annotate(nm, (a, tn), textcoords="offset points", xytext=(6, -10), fontsize=8, color="#555555")
ax.set_xlabel("{{a_au}}")
ax.set_ylabel("{{t_days}}")
ax.legend(frameon=False)
plt.show()
'''),
    md(r"""
*Kleine Abweichungen zu den echten Umlaufzeiten (unter 0,1 %) kommen daher, dass die Planeten selbst eine
Masse haben und sich gegenseitig stören – genau das, was die App mit allen Körpern zugleich rechnet.*

## Zusammenfassung und Ausblick

- Das Kepler-Problem ist ein System aus vier Gleichungen erster Ordnung; alle bisherigen Verfahren
  funktionieren.
- Energie und Drehimpuls zeigen Fehler an. Leapfrog erhält den Drehimpuls exakt, RK4 nicht.
- Bei exzentrischen Bahnen entsteht der Fehler im Perihel. Eine Schrittweitensteuerung legt die Schritte
  dorthin, wo sie gebraucht werden, und spart dabei Rechenzeit.

**Weiter mit Notebook 4:** zwei Körper, die sich gegenseitig anziehen – Erde und Mond – und ein Raumschiff,
das zum Mond fliegt.
""", r"""
*Small deviations from the real periods (below 0.1 %) arise because the planets themselves have mass and
perturb each other – exactly what the app computes with all bodies at once.*

## Summary and outlook

- The Kepler problem is a system of four first-order equations; all methods so far work.
- Energy and angular momentum reveal errors. Leapfrog conserves angular momentum exactly, RK4 does not.
- For eccentric orbits the error arises at perihelion. Step size control puts the steps where they are
  needed, and saves computing time doing so.

**Continue with notebook 4:** two bodies attracting each other – Earth and Moon – and a spacecraft flying to
the Moon.
"""),
]
