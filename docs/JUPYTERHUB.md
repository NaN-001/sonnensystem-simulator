# Sonnensystem auf dem JupyterHub

Diese Anleitung beschreibt, wie der Physik-Kern `nbody_core` und die Übungsnotebooks auf einem
JupyterHub (z. B. dem der Hochschule) eingerichtet werden. Die Studierenden brauchen dann nur einen
Browser – auch auf dem iPad. Die 3D-App selbst läuft nicht auf dem Hub; sie bleibt eine
Desktop-Anwendung. Beide tauschen Szenarien als JSON-Dateien aus (siehe unten).

| Wer | Was | Abschnitt |
|---|---|---|
| Lehrende | Paket bauen und dem Hub-Betrieb übergeben | 1 |
| Hub-Betrieb (Admin) | Paket für alle Nutzer installieren | 2 a |
| Lehrende ohne Admin-Rechte | Paket selbst ins eigene Konto installieren | 2 b |
| Lehrende | Notebooks an die Übungsgruppen verteilen | 3 |
| Studierende | Installation prüfen, Szenarien austauschen | 4, 5 |

## Voraussetzungen

- **Python 3.11 bis 3.13** im Hub-Kernel. Mit 3.11 und 3.14 wurde getestet (alle drei Notebooks laufen
  durch).
- **Linux x86_64 mit glibc ≥ 2.28** (z. B. Ubuntu 20.04 oder neuer, das übliche Jupyter-Docker-Image).
  Für diese Plattform gibt es REBOUND als fertiges Wheel, daher ist kein C-Compiler nötig.
- Abhängigkeiten, die `pip` automatisch mitinstalliert: `rebound ≥ 5`, `numpy ≥ 1.26`, `scipy ≥ 1.11`.
  Die Notebooks brauchen zusätzlich `matplotlib`, das auf den meisten Hubs schon vorhanden ist.
- Etwa 160 MB Platz (davon 18 MB das Paket selbst, der Rest vor allem NumPy und SciPy).

Das Paket bringt alles mit, was die Notebooks lesen: die Ephemeriden (Startwerte für 1950–2100) und
die Beispielszenarien. Es braucht **keinen Internetzugang zur Laufzeit**.

## 1  Paket besorgen (Lehrende)

Am einfachsten gibt man dem Hub eine einzelne Paketdatei („Wheel“). Sie liegt fertig bei jedem Release:
<https://github.com/NaN-001/sonnensystem-simulator/releases/latest> → `nbody_core-0.14.3-py3-none-any.whl`. Oder selbst bauen:

```bash
cd Sonnensystem
git checkout v0.14.3                     # oder main für den neuesten Stand
.venv/bin/python -m pip wheel . --no-deps -w dist
# → dist/nbody_core-0.14.3-py3-none-any.whl  (reines Python, läuft auf jeder Plattform)
```

Diese Datei geht an den Hub-Betrieb (Abschnitt 2 a) oder wird selbst hochgeladen (Abschnitt 2 b).

## 2 a  Installation für alle (Hub-Betrieb)

In die Python-Umgebung, die der Hub für die Notebook-Kernel verwendet, z. B. im Dockerfile des
Nutzer-Images oder in der zentralen Conda-Umgebung:

```bash
pip install nbody_core-0.14.3-py3-none-any.whl matplotlib
```

Für ein Dockerfile auf Basis der Jupyter-Docker-Stacks:

```dockerfile
COPY nbody_core-0.14.3-py3-none-any.whl /tmp/
RUN pip install --no-cache-dir /tmp/nbody_core-0.14.3-py3-none-any.whl && rm /tmp/*.whl
```

Ohne Datei direkt aus dem öffentlichen Repository (braucht beim Bauen Internetzugang):

```bash
pip install "nbody-core @ git+https://github.com/NaN-001/sonnensystem-simulator@v0.14.3"
pip install https://github.com/NaN-001/sonnensystem-simulator/releases/download/v0.14.3/nbody_core-0.14.3-py3-none-any.whl
```

## 2 b  Installation ins eigene Konto (ohne Admin-Rechte)

Geht auf jedem Hub, auf dem man Dateien hochladen und ein Terminal öffnen kann. Die Installation
landet im Home-Verzeichnis und bleibt über Sitzungen hinweg erhalten, muss aber **von jeder Person
einmal** gemacht werden. Für eine ganze Übungsgruppe ist daher 2 a besser.

1. Die Wheel-Datei im Dateibrowser von JupyterLab hochladen (Pfeil-nach-oben-Symbol).
2. In einer Notebook-Zelle ausführen:

   ```python
   %pip install --user nbody_core-0.14.3-py3-none-any.whl
   ```

3. Den Kernel neu starten (*Kernel → Restart Kernel*).

Erlaubt der Hub kein `--user` (Fehlermeldung „Can not perform a '--user' install“), stattdessen
einen eigenen Kernel anlegen. Im Terminal:

```bash
python -m venv ~/sonnensystem-venv
~/sonnensystem-venv/bin/pip install nbody_core-0.14.3-py3-none-any.whl matplotlib ipykernel
~/sonnensystem-venv/bin/python -m ipykernel install --user --name sonnensystem --display-name "Sonnensystem"
```

Danach im Notebook oben rechts den Kernel „Sonnensystem“ auswählen.

## 3  Notebooks verteilen (Lehrende)

Die Übungsnotebooks liegen im Repository unter `notebooks/`:

| Notebook | Thema | Laufzeit* |
|---|---|---|
| `01_energiedrift_euler_leapfrog.ipynb` | Energiefehler von Euler und Leapfrog, Symplektizität | ≈ 3 s |
| `02_genauigkeit_gegen_aufwand.ipynb` | Fehler gegen Rechenaufwand: Euler, RK4, Leapfrog, WHFast, IAS15, SciPy | ≈ 15 s |
| `03_hohmann_erde_mars.ipynb` | Hohmann-Transfer, Startfenster, Schießverfahren zum Mars | ≈ 30 s |

Englische Fassungen (Texte, Kommentare und Variablennamen englisch) liegen unter `notebooks/en/`:
`01_energy_drift_euler_leapfrog.ipynb`, `02_accuracy_vs_cost.ipynb`, `03_hohmann_earth_mars.ipynb`.

\* „Restart & Run All“ auf einem aktuellen Laptop; auf einem ausgelasteten Hub eher das Doppelte.

**Einstiegsserie** (für Studierende, die aus der Numerik-Vorlesung Euler, Adams und Runge-Kutta für
eindimensionale Gleichungen erster Ordnung kennen) in `notebooks/einstieg/`:

| Notebook | Thema | Laufzeit* |
|---|---|---|
| `1_erste_ordnung_1d.ipynb` | Euler, Heun, RK4, Adams-Bashforth 2; Konvergenzordnung, Aufwand, Stabilität | ≈ 2 s |
| `2_zweite_ordnung.ipynb` | Systeme, Phasenraum, Energie; symplektischer Euler, Leapfrog; Pendel | ≈ 2 s |
| `3_kepler_2d.ipynb` | Kepler-Problem, Energie und Drehimpuls, Schrittweitensteuerung, drittes Keplergesetz | ≈ 2 s |
| `4_erde_mond_raumschiff.ipynb` | N-Körper vektorisiert, Erde–Mond, Hohmann, Schießverfahren zum Mond, Mondumlaufbahn | ≈ 3 s |
| `5_eigene_integratoren_app.ipynb` | eigene Integratoren für die App, Integratorvergleich, Datei für die App | ≈ 3 s |

Notebooks 1–4 brauchen nur NumPy, Matplotlib und SciPy, Notebook 5 zusätzlich das Paket `nbody_core`.
Die Lösungen sind eingeklappt enthalten (Lösungstexte als aufklappbare Abschnitte, Lösungscode in
eingeklappten Zellen). Fassungen **ohne Lösungen** zum Austeilen liegen in
`notebooks/ohne_loesungen/einstieg/`; englisch: `notebooks/en/getting_started/` und
`notebooks/en/no_solutions/getting_started/`. Eigene Notebooks lassen sich ebenso bearbeiten: Zellen mit dem
Tag `solution` markieren und `python tools/strip_solutions.py NOTEBOOK.ipynb` aufrufen.

Die Notebooks sind mit Ausgaben eingecheckt, d. h. sie lassen sich lesen, bevor man sie ausführt.
Sie brauchen **nur das installierte Paket**, keine weiteren Dateien aus dem Repository. Wege zur
Verteilung:

- **Lernplattform:** die `.ipynb`-Dateien (ggf. als ZIP) bereitstellen. Die Studierenden laden
  sie im Hub über den Dateibrowser hoch.
- **Gemeinsamer Ordner:** viele Hubs haben einen schreibgeschützten Kursordner (z. B. `~/shared`).
  Von dort öffnen die Studierenden ein Notebook und speichern es mit *File → Save Notebook As …* ins
  eigene Home.
- **nbgitpuller-Link:** funktioniert mit dem öffentlichen Repository <https://github.com/NaN-001/sonnensystem-simulator> (Zweig `main`,
  Ordner `notebooks/`). Den Link erzeugt der nbgitpuller-Linkgenerator; die Studierenden bekommen beim
  Klick eine eigene Kopie der Notebooks im Hub.

## 4  Installation prüfen (alle)

In einer neuen Notebook-Zelle:

```python
import nbody_core, rebound
from nbody_core import Ephemeris, examples

print("nbody_core", nbody_core.__version__, "· REBOUND", rebound.__version__)
eph = Ephemeris.load()                 # mitgelieferte Ephemeriden
print(len(eph.names), "Körper:", ", ".join(eph.names))
print("Beispiele:", ", ".join(examples()))
```

Erwartet: Version 0.4.1 oder neuer, 21 Körper (Sonne, acht Planeten, Mond, Pluto, zehn Kleinplaneten) und fünf Beispiele. Häufige
Fehler:

| Meldung | Ursache | Abhilfe |
|---|---|---|
| `ModuleNotFoundError: nbody_core` | Paket nicht im Kernel installiert | richtigen Kernel wählen (2 b) oder Kernel nach `%pip install` neu starten |
| `FileNotFoundError: …ephemerides.npz (früher .json)` | Version 0.4.0 oder älter: Daten fehlten im Paket | Wheel ab 0.4.1 installieren (`pip install --upgrade …`) |
| `pip` baut REBOUND aus dem Quelltext und scheitert | sehr alter Linux-Hub (glibc < 2.28) oder Python ≥ 3.14 | Hub-Betrieb: neueres Image bzw. Python 3.11–3.13 im Kernel |

## 5  Szenarien zwischen Notebook und App austauschen

Ein Szenario ist eine JSON-Datei. Sie enthält Startzeit, zusätzliche Körper und Raumschiffe,
Manöver, Integrator sowie eine Beschreibung. App und Notebook lesen und schreiben dasselbe Format.

**Vom Notebook in die App:** Notebook 03 speichert die gefundene Mission als
`mars_vorbeiflug_<Jahr>.json` neben dem Notebook. Im Hub-Dateibrowser: Rechtsklick → *Download*.
In der App: *Datei → Öffnen …*, oder die Datei aufs Programmsymbol ziehen.

Eigene Szenarien im Notebook:

```python
from nbody_core import Scenario, SolarSystemSimulation, save_scenario

s = Scenario(epoch="2030-01-01T00:00:00Z", name="Mein Versuch")
# … Körper, Schiffe, Manöver ergänzen (siehe Notebook 03) …
save_scenario(s, "mein_versuch.json")
```

**Von der App ins Notebook:** in der App *Datei → Speichern unter …* (Szenario mit den geplanten
Manövern) oder *Datei → Aktuellen Zustand als Szenario speichern …* (augenblicklicher Zustand als neuer Anfang). Die Datei
in den Hub hochladen, dann:

```python
from nbody_core import SolarSystemSimulation, load_scenario

szenario = load_scenario("aus_der_app.json")
sim = SolarSystemSimulation(szenario)
sim.integrate_to(sim.t + 365.25)               # ein Jahr weiter (Zeit in Tagen)
print(dict(zip(sim.names, sim.positions())))   # Orte in AE
```

Die Beispielszenarien der App sind auch im Notebook erreichbar, ohne dass man Dateien hochladen
muss:

```python
from nbody_core import example, examples, load_scenario

print(examples())          # ['hohmann_marsbahn', 'jupiter_swingby', 'mars_vorbeiflug_2029', …]
swingby = load_scenario(example("jupiter_swingby"))
print(swingby.description)
```

Ein Übungsablauf, der beide Seiten nutzt:

1. In der App das Beispiel öffnen und beobachten.
2. Im Notebook dasselbe Szenario laden und eine Größe genau auswerten, z. B. Abstand, Energie oder
   Bahnelemente über der Zeit.
3. Im Notebook einen Parameter ändern (Startzeit, Δv) und als neue Datei speichern.
4. Die geänderte Datei in der App öffnen und mit dem Original vergleichen.

## Neue Version einspielen

1. Neues Wheel bauen (Abschnitt 1).
2. Installieren mit `pip install --upgrade nbody_core-<version>-py3-none-any.whl`, ggf. im eigenen
   Kernel.
3. Danach den Kernel neu starten.

Szenariodateien bleiben gültig: Das Format hat eine Versionsnummer (`"version": 1`), und ältere
Dateien werden weiter gelesen.
