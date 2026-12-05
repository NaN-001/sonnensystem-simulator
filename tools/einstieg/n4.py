"""Notebook 4: Erde, Mond und ein Raumschiff – N-Körper in 2D, Hohmann, Schießverfahren, Mondumlaufbahn."""
from make_einstieg import code, md, solution_code, solution_md

from .common import STYLE, words

FILES = {"de": "4_erde_mond_raumschiff.ipynb", "en": "4_earth_moon_spacecraft.ipynb"}

WORDS = words(
    de={"c_nb": "aus Notebook 1 und 3",
        "c_units": "Einheiten: km und s; GM in km³/s²",
        "c_stub_acc": "a_i = Σ_{j≠i} gm_j (r_j − r_i) / |r_j − r_i|³ für alle i zugleich",
        "c_rk4nb": "ein RK4-Schritt für das N-Körper-Problem – dieselbe Form wie in der App (Notebook 5)",
        "c_bary": "Erde und Mond auf Kreisbahnen um den gemeinsamen Schwerpunkt",
        "c_stub_hoh": "dv_H (km/s), t_H (s) und phi (rad) berechnen",
        "c_state": "Zustand für rk4_adaptive: alle Orte, dann alle Geschwindigkeiten (flach)",
        "c_start": "Raumschiff auf der Kreisbahn um die Erde beim Winkel phi, Schub dv in Flugrichtung",
        "c_peri": "kleinster Abstand zum Mond, mit Vorzeichen: + gegen den Uhrzeigersinn um den Mond, − im Uhrzeigersinn",
        "c_stub_shoot": "Bisektion zwischen dv_H − 0,02 und dv_H, Ziel: perilune = R_MOON + 100",
        "c_stub_brake": "Geschwindigkeit relativ zum Mond durch die Kreisbahngeschwindigkeit senkrecht zum Radius ersetzen",
        "c_dir": "Umlaufsinn beibehalten",
        "days": "Tage", "hours": "Stunden", "dist_moon": "Abstand Erde–Mond (km)",
        "ok_acc": "✓ acc rechnet richtig (Wert und actio = reactio).",
        "ok_em": "✓ Erde–Mond: Abstand konstant, Umlaufzeit", "earth": "Erde", "moon": "Mond",
        "ship": "Raumschiff", "bary_title": "ruhendes System (Schwerpunkt)",
        "rot_title": "mitrotierendes System (Mond fest)", "ok_hoh": "✓ Hohmann-Werte stimmen.",
        "hoh_res": "Hohmann: Perilun in {d:.0f} km Abstand vom Mondmittelpunkt – Absturz!",
        "ok_shoot": "✓ Treffer: Perilun in 100 km Höhe.", "height": "Höhe über dem Mond (km)",
        "lunar_title": "zwei Tage in der Mondumlaufbahn", "ok_brake": "✓ Kreisbahn in 100 km Höhe.",
        "method": "Verfahren", "evals": "Auswertungen", "peri_h": "Perilunhöhe (km)",
        "rk4_fixed": "RK4, h = {h} s", "rk4_ad": "RK4 adaptiv", "crash": "Absturz",
        "zoom": "am Mond (mitrotierend)", "c_D": "Abstand Erde–Mond (km)", "c_impact": "beim Aufschlag abbrechen", "c_kkm": "Achsen in 1000 km", "c_rel": "Raumschiff relativ zum Mond"},
    en={"c_nb": "from notebooks 1 and 3",
        "c_units": "units: km and s; GM in km³/s²",
        "c_stub_acc": "a_i = Σ_{j≠i} gm_j (r_j − r_i) / |r_j − r_i|³ for all i at once",
        "c_rk4nb": "one RK4 step for the N-body problem – the same form as in the app (notebook 5)",
        "c_bary": "Earth and Moon on circular orbits around their common centre of mass",
        "c_stub_hoh": "compute dv_H (km/s), t_H (s) and phi (rad)",
        "c_state": "state for rk4_adaptive: all positions, then all velocities (flat)",
        "c_start": "spacecraft on the circular orbit around Earth at angle phi, burn dv along the direction of flight",
        "c_peri": "closest distance to the Moon, signed: + counter-clockwise around the Moon, − clockwise",
        "c_stub_shoot": "bisection between dv_H − 0.02 and dv_H, target: perilune = R_MOON + 100",
        "c_stub_brake": "replace the velocity relative to the Moon by the circular speed perpendicular to the radius",
        "c_dir": "keep the direction of motion",
        "days": "days", "hours": "hours", "dist_moon": "Earth–Moon distance (km)",
        "ok_acc": "✓ acc computes correctly (value and action = reaction).",
        "ok_em": "✓ Earth–Moon: constant distance, period", "earth": "Earth", "moon": "Moon",
        "ship": "spacecraft", "bary_title": "inertial frame (centre of mass)",
        "rot_title": "co-rotating frame (Moon fixed)", "ok_hoh": "✓ Hohmann values are correct.",
        "hoh_res": "Hohmann: perilune {d:.0f} km from the centre of the Moon – crash!",
        "ok_shoot": "✓ Hit: perilune at 100 km altitude.", "height": "altitude above the Moon (km)",
        "lunar_title": "two days in lunar orbit", "ok_brake": "✓ Circular orbit at 100 km altitude.",
        "method": "method", "evals": "evaluations", "peri_h": "perilune altitude (km)",
        "rk4_fixed": "RK4, h = {h} s", "rk4_ad": "adaptive RK4", "crash": "crash",
        "zoom": "at the Moon (co-rotating)", "c_D": "Earth–Moon distance (km)", "c_impact": "stop at impact", "c_kkm": "axes in 1000 km", "c_rel": "spacecraft relative to the Moon"},
)

CELLS = [
    md(r"""
# 4 · Erde, Mond und ein Raumschiff

**Frage:** Mit welchem Schub muss ein Raumschiff aus einer niedrigen Erdumlaufbahn starten, um 100 km über
dem Mond vorbeizufliegen – und wie viel muss es dort bremsen, um in einer Mondumlaufbahn zu bleiben?

**Lernziele**

- Die Beschleunigungen von $N$ Körpern **vektorisiert** berechnen.
- Erde und Mond als Zweikörperproblem um ihren Schwerpunkt rechnen.
- Einen Hohmann-Transfer abschätzen und sehen, warum die Abschätzung nicht genügt.
- Ein **Schießverfahren** (Randwertproblem durch wiederholtes Lösen von Anfangswertproblemen) programmieren.
- Ein Bremsmanöver berechnen und die Mondumlaufbahn prüfen.
- Feste und gesteuerte Schrittweiten an einer echten Aufgabe vergleichen.

Alles bleibt **zweidimensional** (in der Bahnebene des Mondes) – die App *Sonnensystem* rechnet dasselbe in
drei Dimensionen mit allen Planeten.
""", r"""
# 4 · Earth, Moon and a spacecraft

**Question:** With which burn must a spacecraft leave a low Earth orbit to pass 100 km above the Moon – and
how much must it brake there to stay in lunar orbit?

**Learning goals**

- Compute the accelerations of $N$ bodies in **vectorised** form.
- Compute Earth and Moon as a two-body problem around their centre of mass.
- Estimate a Hohmann transfer and see why the estimate is not enough.
- Program a **shooting method** (a boundary value problem solved by repeatedly solving initial value
  problems).
- Compute a braking manoeuvre and check the lunar orbit.
- Compare fixed and controlled step sizes on a real task.

Everything stays **two-dimensional** (in the orbital plane of the Moon) – the *Sonnensystem* app computes the
same in three dimensions with all planets.
"""),
    code(STYLE),
    code('''
# {{c_nb}}
def rk4_step(f, t, y, h):
    k1 = f(t, y)
    k2 = f(t + h / 2, y + h / 2 * k1)
    k3 = f(t + h / 2, y + h / 2 * k2)
    k4 = f(t + h, y + h * k3)
    return y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)

def rk4_adaptive(f, t0, y0, t_end, h0, tol):
    t, y, h = t0, np.asarray(y0, dtype=float), h0
    ts, ys = [t], [y]
    while t < t_end:
        h = min(h, t_end - t)
        y1 = rk4_step(f, t, y, h)
        y2 = rk4_step(f, t + h / 2, rk4_step(f, t, y, h / 2), h / 2)
        err = np.max(np.abs(y2 - y1)) / 15
        if err <= tol:
            t, y = t + h, y2 + (y2 - y1) / 15
            ts.append(t)
            ys.append(y)
        h *= 4.0 if err == 0 else min(4.0, max(0.1, 0.9 * (tol / err) ** 0.2))
    return np.array(ts), np.array(ys)


# {{c_units}}
GM_EARTH, GM_MOON = 398600.4, 4902.8
R_EARTH, R_MOON = 6378.0, 1737.0
D = 384400.0                          # {{c_D}}
'''),
    md(r"""
## Aufgabe 1: Beschleunigungen von N Körpern

Für $N$ Körper mit Orten $\mathbf r_i$ und Gravitationsparametern $\text{gm}_i = G m_i$ ist

$$\mathbf a_i = \sum_{j \ne i} \text{gm}_j\, \frac{\mathbf r_j - \mathbf r_i}{|\mathbf r_j - \mathbf r_i|^3}.$$

Schreiben Sie `acc(pos, gm)` für ein Array `pos` der Form $(N, 2)$ und `gm` der Form $(N,)$. Versuchen Sie
es **ohne Python-Schleife**: Mit `pos[None, :, :] - pos[:, None, :]` entsteht ein $(N, N, 2)$-Array aller
Differenzen $\mathbf r_j - \mathbf r_i$. Die Diagonale ($j = i$) muss herausfallen.

Ein Körper mit $\text{gm} = 0$ (unser Raumschiff) wird angezogen, zieht aber selbst nicht.
""", r"""
## Exercise 1: accelerations of N bodies

For $N$ bodies with positions $\mathbf r_i$ and gravitational parameters $\text{gm}_i = G m_i$,

$$\mathbf a_i = \sum_{j \ne i} \text{gm}_j\, \frac{\mathbf r_j - \mathbf r_i}{|\mathbf r_j - \mathbf r_i|^3}.$$

Write `acc(pos, gm)` for an array `pos` of shape $(N, 2)$ and `gm` of shape $(N,)$. Try it **without a
Python loop**: `pos[None, :, :] - pos[:, None, :]` gives an $(N, N, 2)$ array of all differences
$\mathbf r_j - \mathbf r_i$. The diagonal ($j = i$) must drop out.

A body with $\text{gm} = 0$ (our spacecraft) is attracted but does not attract anything itself.
"""),
    code('''
def acc(pos, gm):
    # {{todo}}: {{c_stub_acc}}
    raise NotImplementedError
'''),
    solution_code('''
def acc(pos, gm):
    d = pos[None, :, :] - pos[:, None, :]             # d[i, j] = r_j − r_i
    r2 = np.sum(d**2, axis=-1)
    np.fill_diagonal(r2, np.inf)                      # j = i
    return np.sum(gm[None, :, None] * d / r2[..., None] ** 1.5, axis=1)
'''),
    code('''
p = np.array([[0.0, 0.0], [D, 0.0], [D / 2, 1000.0]])
g = np.array([GM_EARTH, GM_MOON, 0.0])
a = acc(p, g)
assert np.allclose(a[0], [GM_MOON / D**2, 0]) and np.allclose(a[1], [-GM_EARTH / D**2, 0])
assert np.allclose(g[0] * a[0] + g[1] * a[1], 0)
print("{{ok_acc}}")
'''),
    md(r"""
## Erde und Mond

Erde und Mond kreisen um ihren gemeinsamen Schwerpunkt, der 4671 km vom Erdmittelpunkt entfernt liegt
(noch im Erdinneren). Für Kreisbahnen gilt $\omega = \sqrt{(\text{gm}_E + \text{gm}_M)/D^3}$. Wir legen den
Schwerpunkt in den Ursprung und den Mond zur Zeit $0$ auf die positive x-Achse.

Für feste Schrittweiten schreiben wir RK4 jetzt direkt mit Orten und Geschwindigkeiten:
`rk4_nbody_step(pos, vel, gm, h, acc)`. Genau diese Form hat ein eigener Integrator in der App (Notebook 5).
""", r"""
## Earth and Moon

Earth and Moon orbit their common centre of mass, which lies 4671 km from the centre of the Earth (still
inside the Earth). For circular orbits $\omega = \sqrt{(\text{gm}_E + \text{gm}_M)/D^3}$. We put the centre
of mass at the origin and the Moon on the positive x axis at time $0$.

For fixed step sizes we now write RK4 directly with positions and velocities:
`rk4_nbody_step(pos, vel, gm, h, acc)`. This is exactly the form of a custom integrator in the app
(notebook 5).
"""),
    code('''
def rk4_nbody_step(pos, vel, gm, h, acc):
    # {{c_rk4nb}}
    k1x, k1v = vel, acc(pos, gm)
    k2x, k2v = vel + h / 2 * k1v, acc(pos + h / 2 * k1x, gm)
    k3x, k3v = vel + h / 2 * k2v, acc(pos + h / 2 * k2x, gm)
    k4x, k4v = vel + h * k3v, acc(pos + h * k3x, gm)
    return (pos + h / 6 * (k1x + 2 * k2x + 2 * k3x + k4x),
            vel + h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v))


# {{c_bary}}
OMEGA = np.sqrt((GM_EARTH + GM_MOON) / D**3)
X_EARTH = -GM_MOON / (GM_EARTH + GM_MOON) * D
X_MOON = GM_EARTH / (GM_EARTH + GM_MOON) * D
pos = np.array([[X_EARTH, 0.0], [X_MOON, 0.0]])
vel = np.array([[0.0, OMEGA * X_EARTH], [0.0, OMEGA * X_MOON]])
gm2 = np.array([GM_EARTH, GM_MOON])

h, n = 600.0, int(30 * 86400 / 600)
traj = [pos]
for k in range(n):
    pos, vel = rk4_nbody_step(pos, vel, gm2, h, acc)
    traj.append(pos)
traj = np.array(traj)
t = h * np.arange(n + 1)

dist = np.linalg.norm(traj[:, 1] - traj[:, 0], axis=1)
angle = np.unwrap(np.arctan2(traj[:, 1, 1] - traj[:, 0, 1], traj[:, 1, 0] - traj[:, 0, 0]))
T_moon = 2 * np.pi / np.polyfit(t, angle, 1)[0] / 86400
assert np.ptp(dist) < 1.0 and abs(T_moon - 2 * np.pi / OMEGA / 86400) < 1e-3
print("{{ok_em}}", f"{T_moon:.2f} {{days}}")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
ax1.plot(traj[:, 1, 0] / 1000, traj[:, 1, 1] / 1000, color=COLOR["exact"], label="{{moon}}")
ax1.plot(traj[:, 0, 0] / 1000, traj[:, 0, 1] / 1000, color=COLOR["euler"], linewidth=3, label="{{earth}}")
ax1.set_xlabel("x (1000 km)")
ax1.set_ylabel("y (1000 km)")
ax1.set_aspect("equal")
ax1.legend(frameon=False)
ax2.plot(t / 86400, dist - D, color=COLOR["rk4"])
ax2.set_xlabel("{{days}}")
ax2.set_ylabel("{{dist_moon}} − D")
plt.tight_layout()
plt.show()
'''),
    md(r"""
## Das Raumschiff und der Hohmann-Transfer

Das Raumschiff kreist zunächst in 200 km Höhe um die Erde ($r_0 = 6578$ km, $v_0 = \sqrt{\text{gm}_E/r_0}
\approx 7{,}78$ km/s). Ein kurzer Schub $\Delta v$ in Flugrichtung bringt es auf eine Ellipse, deren
erdfernster Punkt beim Mond liegt – der **Hohmann-Transfer**. Für Kepler-Ellipsen gilt die
*Vis-viva-Gleichung*

$$v^2 = \text{gm}_E \left(\frac 2r - \frac 1a\right).$$

## Aufgabe 2: Hohmann-Abschätzung

Berechnen Sie (nur mit der Erdanziehung, Mond und Schwerpunktbewegung vernachlässigt)

1. den Schub `dv_H` für die Ellipse mit Perigäum $r_0$ und Apogäum $D$,
2. die Flugzeit `t_H` (halbe Umlaufzeit der Ellipse),
3. den Startwinkel `phi`: Das Raumschiff kommt dem Startpunkt gegenüber an, also beim Winkel $\varphi + \pi$.
   Der Mond (zur Zeit 0 beim Winkel 0) soll dann genau dort sein.
""", r"""
## The spacecraft and the Hohmann transfer

The spacecraft first orbits the Earth at 200 km altitude ($r_0 = 6578$ km, $v_0 = \sqrt{\text{gm}_E/r_0}
\approx 7.78$ km/s). A short burn $\Delta v$ along the direction of flight puts it on an ellipse whose
farthest point from Earth is at the Moon – the **Hohmann transfer**. For Kepler ellipses, the *vis-viva
equation* holds:

$$v^2 = \text{gm}_E \left(\frac 2r - \frac 1a\right).$$

## Exercise 2: Hohmann estimate

Compute (with Earth's gravity only, neglecting the Moon and the motion of the centre of mass)

1. the burn `dv_H` for the ellipse with perigee $r_0$ and apogee $D$,
2. the flight time `t_H` (half the period of the ellipse),
3. the starting angle `phi`: the spacecraft arrives opposite the starting point, i.e. at angle
   $\varphi + \pi$. The Moon (at angle 0 at time 0) should be exactly there at that moment.
"""),
    code('''
r0 = R_EARTH + 200.0
v0 = np.sqrt(GM_EARTH / r0)
# {{todo}}: {{c_stub_hoh}}
dv_H = t_H = phi = None
'''),
    solution_code('''
a_H = (r0 + D) / 2
dv_H = np.sqrt(GM_EARTH * (2 / r0 - 1 / a_H)) - v0
t_H = np.pi * np.sqrt(a_H**3 / GM_EARTH)
phi = OMEGA * t_H - np.pi
'''),
    code('''
print(f"dv_H = {dv_H:.4f} km/s,  t_H = {t_H / 3600:.1f} h,  phi = {np.degrees(phi):.1f}°")
assert abs(dv_H - 3.1314) < 1e-3 and abs(t_H / 3600 - 119.5) < 0.1 and abs(np.degrees(phi) + 114.3) < 0.1
print("{{ok_hoh}}")
'''),
    md(r"""
## Der Flug

Jetzt rechnen wir mit allen drei Körpern: Erde, Mond und Raumschiff ($\text{gm} = 0$). Für die
Schrittweitensteuerung aus Notebook 3 schreiben wir alle Orte und Geschwindigkeiten in einen flachen
Vektor. Die Toleranz von $10^{-3}$ km bedeutet: höchstens etwa ein Meter Fehler pro Schritt.

`perilune` sucht den kleinsten Abstand zum Mond. Das Vorzeichen sagt, auf welcher Seite das Raumschiff
vorbeifliegt – wichtig für das Schießverfahren gleich.
""", r"""
## The flight

Now we compute with all three bodies: Earth, Moon and spacecraft ($\text{gm} = 0$). For the step size
control from notebook 3 we write all positions and velocities into one flat vector. The tolerance of
$10^{-3}$ km means: at most about one metre of error per step.

`perilune` finds the closest distance to the Moon. The sign tells on which side the spacecraft passes –
important for the shooting method in a moment.
"""),
    code('''
GM3 = np.array([GM_EARTH, GM_MOON, 0.0])

def nbody_rhs(t, y):
    # {{c_state}}
    pos, vel = y[:6].reshape(3, 2), y[6:].reshape(3, 2)
    return np.concatenate([vel.ravel(), acc(pos, GM3).ravel()])

def start_state(dv, phi):
    # {{c_start}}
    pos = np.array([[X_EARTH, 0.0], [X_MOON, 0.0], [X_EARTH + r0 * np.cos(phi), r0 * np.sin(phi)]])
    vel = np.array([[0.0, OMEGA * X_EARTH], [0.0, OMEGA * X_MOON],
                    [-(v0 + dv) * np.sin(phi), OMEGA * X_EARTH + (v0 + dv) * np.cos(phi)]])
    return np.concatenate([pos.ravel(), vel.ravel()])

def fly(dv, phi, days=5.5, tol=1e-3):
    return rk4_adaptive(nbody_rhs, 0.0, start_state(dv, phi), days * 86400, 10.0, tol)

def perilune(ts, ys):
    # {{c_peri}}
    rel = ys[:, 4:6] - ys[:, 2:4]
    d = np.hypot(rel[:, 0], rel[:, 1])
    k = int(np.argmin(d))
    u = ys[k, 10:12] - ys[k, 8:10]
    return np.sign(rel[k, 0] * u[1] - rel[k, 1] * u[0]) * d[k], k


def rotating(ys, body):
    """{{rot_title}}"""
    e, m, b = ys[:, 0:2], ys[:, 2:4], ys[:, 2 * body:2 * body + 2]
    th = np.arctan2(m[:, 1] - e[:, 1], m[:, 0] - e[:, 0])
    c, s = np.cos(th), np.sin(th)
    return np.stack([c * b[:, 0] + s * b[:, 1], -s * b[:, 0] + c * b[:, 1]], axis=1)

def show_flight(ts, ys):
    d = np.hypot(*(ys[:, 4:6] - ys[:, 2:4]).T)
    if np.any(d < R_MOON):                            # {{c_impact}}
        ys = ys[:int(np.argmax(d < R_MOON)) + 1]
    K = 1000.0                                        # {{c_kkm}}
    fig, axs = plt.subplots(1, 3, figsize=(14, 4.6), gridspec_kw={"width_ratios": [1, 1, 0.8]})
    phi_c = np.linspace(0, 2 * np.pi, 200)
    ax = axs[0]
    ax.plot(X_MOON * np.cos(phi_c) / K, X_MOON * np.sin(phi_c) / K, color="#e6e6e6", linewidth=1)
    ax.plot(ys[:, 4] / K, ys[:, 5] / K, color=COLOR["adaptive"], label="{{ship}}")
    ax.plot(ys[:, 2] / K, ys[:, 3] / K, color=COLOR["exact"], linewidth=3, label="{{moon}}")
    ax.plot(ys[-1, 2] / K, ys[-1, 3] / K, "o", color=COLOR["exact"])
    ax.plot(ys[0, 0] / K, ys[0, 1] / K, "o", color=COLOR["euler"], markersize=8, label="{{earth}}")
    ax.set_title("{{bary_title}}", fontsize=10)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    ax = axs[1]
    rs, rm = rotating(ys, 2), rotating(ys, 1)
    ax.plot(rs[:, 0] / K, rs[:, 1] / K, color=COLOR["adaptive"])
    ax.plot(rm[0, 0] / K, rm[0, 1] / K, "o", color=COLOR["exact"], markersize=6)
    ax.plot(0, 0, "o", color=COLOR["euler"], markersize=8)
    ax.set_title("{{rot_title}}", fontsize=10)
    for ax in axs[:2]:
        ax.set_xlabel("x (1000 km)")
        ax.set_ylabel("y (1000 km)")
    ax = axs[2]
    rel = rs - rm
    ax.add_patch(plt.Circle((0, 0), R_MOON, color=COLOR["exact"], alpha=0.5))
    ax.plot(rel[:, 0], rel[:, 1], ".-", color=COLOR["adaptive"], markersize=3)
    ax.set_xlim(-8000, 8000)
    ax.set_ylim(-8000, 8000)
    ax.set_xlabel("km")
    ax.set_title("{{zoom}}", fontsize=10)
    for ax in axs:
        ax.set_aspect("equal")
    plt.tight_layout()
    plt.show()


ts, ys = fly(dv_H, phi)
d_min, k = perilune(ts, ys)
print("{{hoh_res}}".format(d=abs(d_min)))
show_flight(ts, ys)
'''),
    md(r"""
Die Abschätzung ist erstaunlich gut – zu gut: Das Raumschiff trifft den Mond fast mittig. (Die Anziehung des
Mondes lenkt es auf den letzten Tausenden Kilometern zusätzlich zu ihm hin.) Rechts sieht man, wie die Schrittweite
nahe am Mond klein wird.

## Aufgabe 3: das Schießverfahren

Wir wollen 100 km über dem Mond vorbeifliegen, also mit `perilune(...)[0] == R_MOON + 100`. Das ist ein
**Randwertproblem**: Gesucht ist ein Anfangswert ($\Delta v$), für den die Lösung später eine Bedingung erfüllt.
Das Schießverfahren löst es mit vielen Anfangswertproblemen: Man „schießt“ mit verschiedenen $\Delta v$ und
korrigiert, bis man trifft.

Der Winkel bleibt bei `phi`. Etwas weniger Schub lässt das Raumschiff später ankommen, der Mond ist dann
schon weiter, und es fliegt vor ihm vorbei (positives Vorzeichen, gegen den Uhrzeigersinn um den Mond). Mehr
Schub führt hinter dem Mond vorbei (negativ). Das vorzeichenbehaftete Perilun hängt monoton von $\Delta v$ ab.

Schreiben Sie `shoot(target)`, das mit **Bisektion** (30 Halbierungen) zwischen $\Delta v_H - 0{,}02$ und
$\Delta v_H$ das passende $\Delta v$ sucht. Warum ist die Bisektion hier dem Newton-Verfahren vorzuziehen?
""", r"""
The estimate is surprisingly good – too good: the spacecraft hits the Moon almost centrally. (The Moon's
gravity additionally pulls it in over the last few thousand kilometres.) On the right you can see the step size
becoming small near the Moon.

## Exercise 3: the shooting method

We want to pass 100 km above the Moon, i.e. with `perilune(...)[0] == R_MOON + 100`. This is a **boundary
value problem**: we seek an initial value ($\Delta v$) for which the solution later satisfies a condition.
The shooting method solves it with many initial value problems: you "shoot" with different $\Delta v$ and
correct until you hit.

The angle stays at `phi`. Slightly less thrust makes the spacecraft arrive later, the Moon has moved on, and
it passes in front of it (positive sign, counter-clockwise around the Moon). More thrust leads behind the
Moon (negative). The signed perilune depends monotonically on $\Delta v$.

Write `shoot(target)` that finds the right $\Delta v$ by **bisection** (30 halvings) between
$\Delta v_H - 0.02$ and $\Delta v_H$. Why is bisection preferable to Newton's method here?
"""),
    code('''
def shoot(target):
    # {{todo}}: {{c_stub_shoot}}
    raise NotImplementedError
'''),
    solution_code('''
def shoot(target):
    lo, hi = dv_H - 0.02, dv_H                 # perilune(lo) > target > perilune(hi)
    for _ in range(30):
        mid = (lo + hi) / 2
        if perilune(*fly(mid, phi))[0] > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
'''),
    solution_md(r"""
Die Bisektion braucht nur das Vorzeichen von $\text{perilune}(\Delta v) - \text{Ziel}$ und konvergiert
garantiert, sobald das Startintervall den Treffer einschließt – nach 30 Halbierungen ist das Intervall
$0{,}02 / 2^{30} \approx 2 \cdot 10^{-11}$ km/s breit. Newton braucht die Ableitung (hier nur numerisch, mit
weiteren Flügen) und kann bei der sehr steilen Abhängigkeit (einige zehntausend Kilometer pro 0,01 km/s)
leicht über das Ziel hinausschießen. Ein guter Kompromiss ist das Sekantenverfahren oder
`scipy.optimize.brentq`, das Bisektion und Interpolation kombiniert.
""", r"""
Bisection only needs the sign of $\text{perilune}(\Delta v) - \text{target}$ and is guaranteed to converge
once the starting interval brackets the hit – after 30 halvings the interval is
$0.02 / 2^{30} \approx 2 \cdot 10^{-11}$ km/s wide. Newton needs the derivative (here only numerically, with
more flights) and can easily overshoot given the very steep dependence (tens of thousands of kilometres per
0.01 km/s). A good compromise is the secant method or `scipy.optimize.brentq`, which combines bisection and
interpolation.
"""),
    code('''
dv = shoot(R_MOON + 100.0)
ts, ys = fly(dv, phi)
d_min, k = perilune(ts, ys)
print(f"dv = {dv:.5f} km/s  (dv_H − {1000 * (dv_H - dv):.2f} m/s),  "
      f"{{height}}: {d_min - R_MOON:.2f},  t = {ts[k] / 3600:.1f} {{hours}}")
assert abs(d_min - R_MOON - 100) < 0.5
print("{{ok_shoot}}")
show_flight(ts[:k + 1], ys[:k + 1])
'''),
    md(r"""
Rund einen Meter pro Sekunde weniger Schub – und statt des Aufschlags ein Vorbeiflug in 100 km Höhe.
So empfindlich hängt das Ergebnis vom Anfangswert ab. Echte Missionen korrigieren deshalb unterwegs.

## Aufgabe 4: Einschwenken in die Mondumlaufbahn

Am Perilun (Schritt `k`) fliegt das Raumschiff relativ zum Mond viel zu schnell für eine Kreisbahn. Ein
Bremsmanöver ersetzt die Geschwindigkeit **relativ zum Mond** durch die Kreisbahngeschwindigkeit
$v_c = \sqrt{\text{gm}_M / r}$, senkrecht zum Radiusvektor und im gleichen Umlaufsinn.

Schreiben Sie `brake(y)`, das aus dem Zustand `ys[k]` den neuen Zustand und den Betrag des Bremsschubs
$\Delta v$ berechnet. Die nächste Zelle rechnet damit zwei Tage weiter.
""", r"""
About one metre per second less thrust – and instead of an impact a flyby at 100 km altitude. That is
how sensitively the result depends on the initial value. Real missions therefore correct on the way.

## Exercise 4: entering lunar orbit

At perilune (step `k`) the spacecraft is far too fast relative to the Moon for a circular orbit. A braking
manoeuvre replaces the velocity **relative to the Moon** by the circular speed $v_c = \sqrt{\text{gm}_M / r}$,
perpendicular to the radius vector and in the same direction of motion.

Write `brake(y)` which computes the new state and the magnitude of the braking burn $\Delta v$ from the state
`ys[k]`. The next cell then continues for two days.
"""),
    code('''
def brake(y):
    # {{todo}}: {{c_stub_brake}}
    raise NotImplementedError
'''),
    solution_code('''
def brake(y):
    y = y.copy()
    rel = y[4:6] - y[2:4]                       # {{c_rel}}
    u = y[10:12] - y[8:10]
    r = np.linalg.norm(rel)
    sense = np.sign(rel[0] * u[1] - rel[1] * u[0])       # {{c_dir}}
    v_new = y[8:10] + sense * np.array([-rel[1], rel[0]]) / r * np.sqrt(GM_MOON / r)
    dv_brake = np.linalg.norm(v_new - y[10:12])
    y[10:12] = v_new
    return y, dv_brake
'''),
    code('''
y_orbit, dv_brake = brake(ys[k])
t2, y2 = rk4_adaptive(nbody_rhs, ts[k], y_orbit, ts[k] + 2 * 86400, 10.0, 1e-4)
alt = np.hypot(*(y2[:, 4:6] - y2[:, 2:4]).T) - R_MOON
print(f"Δv = {dv_brake:.3f} km/s, {{height}}: {alt.min():.2f} … {alt.max():.2f}")
assert 0.7 < dv_brake < 0.9 and 99 < alt.min() and alt.max() < 101
print("{{ok_brake}}")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [0.8, 1.2]})
rel = y2[:, 4:6] - y2[:, 2:4]
ax1.add_patch(plt.Circle((0, 0), R_MOON, color=COLOR["exact"], alpha=0.5))
ax1.plot(rel[:, 0], rel[:, 1], color=COLOR["adaptive"], linewidth=1)
ax1.set_aspect("equal")
ax1.set_title("{{lunar_title}}", fontsize=10)
ax2.plot((t2 - t2[0]) / 3600, alt, color=COLOR["adaptive"])
ax2.set_xlabel("{{hours}}")
ax2.set_ylabel("{{height}}")
plt.tight_layout()
plt.show()
'''),
    md(r"""
Die Höhe schwankt nur um etwa ±0,05 km – die Erde stört die enge Mondumlaufbahn kaum.

### Die Bilanz – und ein Vergleich mit Apollo

| Manöver | hier | Apollo (ca.) |
|---|---|---|
| Einschuss zum Mond (TLI) | 3,13 km/s | 3,1–3,2 km/s |
| Einschwenken in die Mondumlaufbahn (LOI) | 0,81 km/s | 0,9 km/s |
| Flugzeit | 4,8 Tage | ca. 3 Tage |

Apollo flog schneller (mehr Schub, kürzere Flugzeit, keine Hohmann-Bahn) und schwenkte zunächst in eine
elliptische Bahn ein. Die Größenordnungen stimmen aber – mit 20 Zeilen Physik.

## Feste gegen gesteuerte Schrittweite

Zum Schluss rechnen wir denselben Flug mit festen RK4-Schritten und vergleichen die Perilunhöhe mit dem
Ergebnis der Schrittweitensteuerung.
""", r"""
The altitude varies by only about ±0.05 km – Earth hardly perturbs the tight lunar orbit.

### The budget – and a comparison with Apollo

| Manoeuvre | here | Apollo (approx.) |
|---|---|---|
| Trans-lunar injection (TLI) | 3.13 km/s | 3.1–3.2 km/s |
| Lunar orbit insertion (LOI) | 0.81 km/s | 0.9 km/s |
| Flight time | 4.8 days | about 3 days |

Apollo flew faster (more thrust, shorter flight time, no Hohmann orbit) and first entered an elliptical
orbit. But the orders of magnitude agree – with 20 lines of physics.

## Fixed versus controlled step size

Finally we compute the same flight with fixed RK4 steps and compare the perilune altitude with the result of
step size control.
"""),
    code('''
calls = 0
def counted(t, y):
    global calls
    calls += 1
    return nbody_rhs(t, y)

print(f"{'{{method}}':16s} {'{{evals}}':>12s}   {{peri_h}}")
for h in (1800.0, 600.0, 60.0):
    calls = 0
    n = int(5.5 * 86400 / h)
    y = start_state(dv, phi)
    Y = [y]
    for i in range(n):
        y = rk4_step(counted, i * h, y, h)
        Y.append(y)
    d_min, _ = perilune(h * np.arange(n + 1), np.array(Y))
    alt_txt = f"{abs(d_min) - R_MOON:10.1f}" if abs(d_min) > R_MOON else "  {{crash}}"
    print(f"{'{{rk4_fixed}}'.format(h=int(h)):16s} {calls:12d}   {alt_txt}")
calls = 0
d_min, _ = perilune(*rk4_adaptive(counted, 0.0, start_state(dv, phi), 5.5 * 86400, 10.0, 1e-3))
print(f"{'{{rk4_ad}}':16s} {calls:12d}   {abs(d_min) - R_MOON:10.1f}")
'''),
    md(r"""
**Beobachtung:** Mit festen Schritten muss man die Schrittweite nach der schwierigsten Stelle richten – dem
Start nahe der Erde (eine Erdumrundung dauert dort 88 Minuten) und dem Vorbeiflug am Mond. Selbst
$h = 60$ s verfehlt die Höhe noch um einige Kilometer, mit fast zwanzigmal so vielen Auswertungen wie die
Schrittweitensteuerung. Bei $h = 600$ s verfehlt das Raumschiff den Mond um mehr als 170 000 km, bei
$h = 1800$ s stürzt das Raumschiff sogar ab – nicht in Wirklichkeit, sondern
im Rechner.

## Zusammenfassung und Ausblick

- Mit Vektorisierung rechnet `acc` beliebig viele Körper ohne Schleife.
- Ein Hohmann-Transfer liefert eine gute Schätzung, aber erst das Schießverfahren mit vollständiger Physik
  trifft genau.
- Das Ergebnis hängt extrem empfindlich vom Anfangswert ab; Schrittweitensteuerung ist hier keine Kür,
  sondern notwendig.

**Weiter mit Notebook 5:** Ihre eigenen Verfahren in der App *Sonnensystem* – im Vergleich mit den
eingebauten Integratoren, mit allen Planeten in drei Dimensionen.
""", r"""
**Observation:** With fixed steps the step size must be chosen for the hardest part – the start near Earth
(one orbit there takes 88 minutes) and the flyby at the Moon. Even $h = 60$ s still misses the altitude by a
few kilometres, with almost twenty times as many evaluations as step size control. With $h = 600$ s the spacecraft misses the Moon by more than 170,000 km, with
$h = 1800$ s the
spacecraft even crashes – not in reality, but in the computer.

## Summary and outlook

- With vectorisation, `acc` handles any number of bodies without a loop.
- A Hohmann transfer gives a good estimate, but only the shooting method with the full physics hits
  precisely.
- The result depends extremely sensitively on the initial value; step size control is not an extra here but
  a necessity.

**Continue with notebook 5:** your own methods in the *Sonnensystem* app – compared with the built-in
integrators, with all planets in three dimensions.
"""),
]
