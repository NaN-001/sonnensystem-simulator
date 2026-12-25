# Sonnensystem – interaktiver N-Körper-Simulator

> **English:** *Sonnensystem* (German for “solar system”) is an interactive N-body simulator of the
> Solar System for teaching – planets, moons, minor planets, comets, spacecraft with manoeuvres and a
> comparison of numerical integrators. The app starts in the language of your operating system
> (English, German or French). **Download** for macOS, Windows, Linux and Raspberry Pi:
> <https://github.com/NaN-001/sonnensystem-simulator/releases/latest> (instructions in English at the
> top of the page). Start with the two-page [quick start guide](docs/handbuch/quick-start-en.pdf);
> everything else is in the [handbook](docs/handbuch/handbook-en.pdf). Jupyter notebooks: download
> `Sonnensystem-Notebooks.zip` and follow the [notebook quick start guide](docs/handbuch/notebooks-quick-start-en.pdf)
> (English notebooks also in [`notebooks/en/`](notebooks/en/)). **Try the notebooks in the browser without installing anything**
> (also on an iPad or Chromebook): [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks/en)
> The rest of this page is in German and mainly for developers.

Simuliert das Sonnensystem (Sonne, 8 Planeten, Mond, Pluto, 10 Kleinplaneten) als N-Körper-Problem,
erlaubt bis zu 12 eigene Körper – etwa ein Raumschiff, das aus einer
Erdumlaufbahn startet – und ist für die Lehre gedacht.

Handbuch (Physik, Integratoren, Bedienung, Quellen):
[deutsch](docs/handbuch/handbuch-de.pdf), [English](docs/handbuch/handbook-en.pdf).
Zum Einstieg (Installation, erster Start, wichtigste Handgriffe auf zwei Seiten): Kurzanleitung
[deutsch](docs/handbuch/kurzanleitung-de.pdf), [English](docs/handbuch/quick-start-en.pdf).
Jupyter-Notebooks selbst starten (`Sonnensystem-Notebooks.zip` von der Download-Seite): Anleitung
[deutsch](docs/handbuch/notebooks-kurzanleitung-de.pdf), [English](docs/handbuch/notebooks-quick-start-en.pdf).
Ohne Installation im Browser, auch auf iPad oder Chromebook:
[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks) (Konfiguration in `binder/`).

**Download** (macOS, Windows, Linux, Raspberry Pi, Python-Paket, Handbuch): <https://github.com/NaN-001/sonnensystem-simulator/releases/latest>

## Einrichten (macOS)

```bash
cd Sonnensystem
/opt/miniconda3/bin/python -m venv .venv
.venv/bin/python -m pip install -e ".[test,notebook]"
.venv/bin/python tools/build_forces.py      # Zusatzkräfte in C (optional, ~50× schneller als NumPy)
.venv/bin/python -m pytest -q
.venv/bin/ruff check . && .venv/bin/mypy       # Code-Prüfung (Regeln in pyproject.toml, läuft auch in der CI)
```

Notebooks öffnen:

```bash
.venv/bin/jupyter lab notebooks/
```

## Desktop-App starten

```bash
.venv/bin/sonnensystem                                  # Sonnensystem heute
.venv/bin/sonnensystem scenarios/hohmann_marsbahn.json  # mit Raumschiff
.venv/bin/sonnensystem scenarios/oumuamua_2017.json     # interstellarer Besucher 2017
.venv/bin/sonnensystem scenarios/jupiter_swingby.json   # Swing-by am Jupiter 2031
.venv/bin/sonnensystem scenarios/mission_voyager2.json  # Voyager 2: Jupiter bis Neptun
```

Szenarien: „Datei → Beispiele“ öffnet die mitgelieferten Szenarien (Beschreibung im Tooltip
und im Steckbrief), „Speichern unter …“ legt eigene als JSON ab – mit Fokus, Abstandsmodus,
Zeitraffer und Vorhersagedauer. „Aktuellen Zustand als Szenario speichern …“ macht den
jetzigen Moment zum Startpunkt eines neuen Szenarios (z. B. ein Raumschiff mitten im Flug).
Name und Lehrtext: „Datei → Szenario-Eigenschaften …“.

Echte Missionen: `mission_voyager1`, `mission_voyager2`, `mission_galileo`, `mission_cassini`,
`mission_new_horizons` – Start und Flug nach den rekonstruierten Bahnen von JPL Horizons, mit den
großen echten Manövern und Kurskorrekturen mit Kurshaltung (erzeugt mit `tools/make_missions.py`).

Bedienung: Klick wählt einen Körper aus, Doppelklick setzt den Fokus, Ziehen dreht, Scrollen
zoomt. Tasten: Leertaste Start/Pause, T Draufsicht, O Schrägansicht, S Seitenansicht, F Fokus auf Auswahl,
H zurück zur Sonne, ⌘R Neustart.

### Raumschiff und Manöver

„Raumschiff starten …“ (Körperliste) öffnet den Startassistenten: Parkbahn um die Erde,
Abflugmanöver und für ein Ziel die Lehrbuch-Hohmann-Werte mit Startfenster und Zündpunkt;
„Feinabstimmung …“ justiert Startdatum, Zündpunkt und Δv im vollen N-Körper-Modell nach
(Schießverfahren wie in Notebook 03). Im Dock „Manöver und Vorhersage“ lassen sich weitere
Manöver planen; die Vorhersage (gestrichelt, mit Manöver- und Vorbeiflugmarken) rechnet
immer mit IAS15 und listet die nächsten Annäherungen. Manöver auf der Zeitleiste ziehen
verschiebt den Zeitpunkt, die Vorhersage folgt live (Alt: ganze Tage, Mausrad: Zoom).

### Sprache

Menü *Sprache*: Deutsch, English, Français. Die Wahl wird gespeichert; beim ersten Start gilt die
Sprache des Systems. Beim Umschalten wird das Fenster neu aufgebaut, die Simulation läuft weiter.
Zahlen erscheinen im Format der Sprache (1,5 / 1.5), Körpernamen übersetzt; Beispielszenarien haben
Beschreibungen in allen drei Sprachen (Feld `translations` im Szenario).

Neue Oberflächentexte: im Quelltext deutsch mit `tr("…")` schreiben, dann
`.venv/bin/python tools/i18n_update.py` und die leeren Einträge in `src/sonnensystem_app/locale/en.json`
und `fr.json` übersetzen; `tests/test_i18n.py` prüft Vollständigkeit und Platzhalter.

### Vollbild

*Ansicht → Vollbild* (F11, auf dem Mac ⌃⌘F) zeigt nur die 3D-Ansicht, etwa für den Beamer. Oben
links stehen Datum und Zeitraffer. Bedienung: Leertaste Start/Pause, + und − ändern das Tempo, Maus
dreht und zoomt wie gewohnt, Esc kehrt zurück.

### Integratorvergleich (Lehrmodus)

Reiter „Integratorvergleich“ (neben „Manöver und Vorhersage“): Lauf A und Lauf B mit eigenem
Verfahren (IAS15, WHFast, Leapfrog, Bulirsch-Stoer, RK4, Adams-Bashforth 2/4, Euler oder ein eigenes) und eigener
Schrittweite starten mit „Vergleich starten“ beim jetzigen Zustand – gleiche Anfangsdaten – und laufen
mit der Simulation mit. Oben der relative Energiefehler |ΔE/E₀|, unten der Abstand eines wählbaren
Körpers zu seinem Ort in einer IAS15-Referenzrechnung, beides logarithmisch; oben wahlweise der
Drehimpulsfehler, als x-Achse wahlweise der Aufwand (Kraftauswertungen). „B = A, halber Schritt“ und die
angezeigte gemessene Ordnung machen die Konvergenzordnung sichtbar. In der 3D-Ansicht steht
die Referenz hellgrau (beschriftet), Lauf A in Orange-, Lauf B in Blautönen; Abstandslinien auf Wunsch.
Nach einem Sprung, Richtungswechsel oder geänderten Manövern beginnt der Vergleich neu.

### Eigene Integratoren

Eine Schrittfunktion `step(pos, vel, gm, h, acc) -> (pos, vel)` mit `nbody_core.register_integrator`
anmelden; sie ist dann im Szenario, mit `set_integrator` und im Vergleich nutzbar. Mehrschrittverfahren
melden sich mit `multistep=True` an und bekommen ein Gedächtnis `memory` (sechstes Argument). Die App lädt
`*.py` aus `Dokumente/Sonnensystem/Integratoren` (Menü „Integratoren“). Beispiele und Vorlage:
`data/integrators/` (Adams-Bashforth 3, Heun, symplektischer Euler, Yoshida 4. Ordnung). Beschreibung:
`src/nbody_core/integrators.py` und Handbuch, Abschnitt „Eigene Integratoren“.

### Zusätzliche Physik

Unter „Integrator“ schalten drei Häkchen „Physik“ zu (im Szenario: `"physics": {"moons": true,
"relativity": true, "oblateness": true}`; ohne das Feld ist das Modell rein Newtonsch):

- **Große Monde als eigene Körper:** Io, Europa, Ganymed, Kallisto, Rhea, Titan, Iapetus, Ariel,
  Umbriel, Titania, Oberon, Triton und Charon werden echte N-Körper (Startwerte aus den
  JPL-Satellitenephemeriden), die Planeten dann mit Mittelpunkt und eigener Masse.
- **Relativität (Sonne):** erste post-Newtonsche Näherung (Anderson u. a. 1975). Merkurs Perihel
  rückt zusätzlich um 43″ je Jahrhundert vor; Merkur und Erde bleiben über 50 Jahre auf ~20 km an DE440.
- **Abplattung (J2, J4):** Sonne, Erde, Mond, Mars und Riesenplaneten (Koeffizienten aus DE440, IERS,
  GRAIL und den JPL-Satellitenephemeriden). Bahnebenen von Monden und Satelliten präzedieren;
  sonnensynchrone Bahnen funktionieren.

Die Kräfte rechnet `src/nbody_core/_forces.c` (übersetzt von `tools/build_forces.py`, in den
App-Paketen enthalten); ohne die Bibliothek springt eine NumPy-Fassung ein. Im Körperdialog lassen
sich Inklination und Knoten wahlweise gegen den Äquator des Zentralkörpers angeben.

### Texturen, Sternhimmel, Kleinkörper, Monde, Kometen

Liegen im Projekt unter `data/` (offline nutzbar). Neu herunterladen:

```bash
.venv/bin/python -m pip install -e ".[assets]"
.venv/bin/python tools/fetch_assets.py            # oder --only textures|moontextures|stars|smallbodies|satellites|comets
```

Die großen Monde (`data/satellites.json`) stammen aus den mittleren Bahnelementen von JPL SSD
und werden beim Herunterladen an die JPL-Horizons-Ephemeriden 1950–2100 angepasst. Die 15 periodischen
Kometen (`data/comets.npz`, „Darstellung → Periodische Kometen“) laufen auf Horizons-Bahnelementen alle
60 Tage (mit Störungen gerechnet); in Sonnennähe zeigen sie Ionen- und Staubschweif.

**HD-Paket (optional):** Sonne (aus vier SDO-Aufnahmen, mit Sonnenflecken und Protuberanzen, ganz nah eine
berechnete Granulation), Erde mit Stadtlichtern, Mond, Merkur, Mars, Io, Europa, Ganymed, Kallisto und Titan in
bis zu 8192 px (Kartenwerke von NASA, NASA/SDO und USGS Astrogeology) sowie Höhenreliefs von Erde, Mond und Mars
(Normal-Maps aus ETOPO 2022, LRO LOLA und MGS MOLA) liegen nicht in den App-Paketen, sondern als
`Sonnensystem-HD-Texturen.zip` (84 MB) im Release. In der App: *Darstellung → HD-Oberflächen beim Heranzoomen →
Herunterladen …*; die Karten werden erst geladen, wenn ein Körper groß im Bild ist, das Relief, sobald er etwa
ein Fünftel des Fensters bedeckt. Schwächere Grafik (z. B. Raspberry Pi, Texturen bis 4096 px) bekommt die
Karten verkleinert. Selbst bauen: `tools/fetch_assets.py --only hd`, `--only relief` und `--only sun` (lädt
einmalig rund 3 GB Rohkarten nach `~/.cache/sonnensystem-assets/`) (nach
`data/textures/hd/`, dort nutzt die App sie direkt) und `tools/make_hd_package.py`
(→ `dist/Sonnensystem-HD-Texturen.zip`).

Quellen und Lizenzen: `data/textures/SOURCES.json` bzw. in der App „Darstellung → Bildquellen“.
Inhalte von Solar System Scope stehen unter CC BY 4.0 (Quellenangabe bei Weitergabe).

## Kurzbeispiel

```python
from nbody_core import load_scenario, SolarSystemSimulation

sim = SolarSystemSimulation(load_scenario("scenarios/hohmann_marsbahn.json"))
sim.integrate_to(260)                       # Tage ab Epoche, Manöver laufen automatisch
print(sim.date, sim.distance("ship1", "Sun"), "AE")
```

Mitgelieferte Beispiele ohne Pfadangabe (auch nach `pip install`, z. B. auf dem JupyterHub):
`load_scenario(nbody_core.example("jupiter_swingby"))`; Liste mit `nbody_core.examples()`.

## JupyterHub

Kern und Notebooks laufen auch auf einem JupyterHub im Browser: `pip wheel . --no-deps -w dist`
erzeugt eine Paketdatei mit Ephemeriden und Beispielen, die der Hub installiert. Schritt für Schritt
in [`docs/JUPYTERHUB.md`](docs/JUPYTERHUB.md).

## macOS-App bauen

```bash
tools/build_macos.sh          # → dist/Sonnensystem.app (≈ 620 MB), danach Selbsttest
tools/build_macos.sh --dmg    # zusätzlich dist/Sonnensystem-<Version>.dmg (≈ 250 MB)
tools/build_macos.sh --dmg --intel   # Intel-Fassung: dist/Sonnensystem-<Version>-macos-intel.dmg (unter Rosetta)
```

Die App bringt Python, Ephemeriden, Texturen und Beispielszenarien mit und läuft ohne
Installation (ab macOS 14; Apple Silicon oder Intel).
Gebaut wird in eigenen Umgebungen `.venv-mac` (arm64) und `.venv-intel` (x86_64) mit Python 3.13 und
PySide6 6.9.3 (`packaging/macos-constraints.txt`) – neuere PySide6 sind für macOS 15 bzw. 26 übersetzt.
Anlegen: Kommentar in `tools/build_macos.sh`; REBOUND für Intel: `tools/build_rebound_intel.sh`. Szenario-Dateien lassen sich per „Öffnen mit“
oder durch Ziehen aufs Dock-Symbol öffnen. Selbsttest eines fertigen Bundles:
`dist/Sonnensystem.app/Contents/MacOS/Sonnensystem --selftest bild.png`.

**Weitergeben:** Die App ist nur ad hoc signiert (kein Apple-Developer-Konto). Auf dem
eigenen Mac startet sie direkt. Auf einem anderen Mac blockiert Gatekeeper die heruntergeladene
Kopie beim ersten Start; dann einmal „Systemeinstellungen → Datenschutz & Sicherheit →
Dennoch öffnen“ wählen oder im Terminal
`xattr -dr com.apple.quarantine /Applications/Sonnensystem.app` ausführen.

## Linux-Paket bauen

PyInstaller baut nur für das System, auf dem es läuft. Das Linux-Paket entsteht deshalb in
GitHub Actions (`.github/workflows/linux.yml`, Ubuntu 22.04, x86_64):

```bash
gh workflow run linux.yml                      # von Hand starten
gh run download --name sonnensystem-linux-x86_64 --dir dist/linux   # Ergebnis holen (oder …-aarch64)
```

Bei jeder Versionsmarkierung `v*` läuft der Bau automatisch und hängt die Dateien an ein
GitHub-Release. Auf einem Linux-Rechner geht es auch direkt: `tools/build_linux.sh`.

Ergebnis für x86_64 und aarch64 (Raspberry Pi 4/5/500 mit 64-Bit-Raspberry-Pi-OS), lauffähig ab
glibc 2.35 (Ubuntu 22.04, Debian 12, Raspberry Pi OS Bookworm, Fedora 36 und neuer):

- `Sonnensystem-<Version>-linux-x86_64.tar.gz`: entpacken, `./Sonnensystem` starten oder mit
  `./install.sh` für den eigenen Benutzer installieren (Startmenü-Eintrag, ohne root;
  entfernen mit `~/.local/opt/sonnensystem/install.sh --entfernen`).
- `Sonnensystem-<Version>-x86_64.AppImage`: eine Datei; `chmod +x` und starten.

## Windows-Paket bauen

Ebenfalls in GitHub Actions (`.github/workflows/windows.yml`, Windows Server 2022; bei `v*` automatisch):

```bash
gh workflow run windows.yml
gh run download --name sonnensystem-windows-x64 --dir dist/windows
```

Ergebnis für Windows 10/11 (64 Bit): `Sonnensystem-<Version>-windows-x64-setup.exe` (Inno-Setup-Installer,
ohne Administratorrechte, Startmenü-Eintrag, Deinstallation über „Apps“) und
`Sonnensystem-<Version>-windows-x64.zip` (erst entpacken – „Alle extrahieren“ –, dann `Sonnensystem.exe` starten; direkt aus der ZIP-Ansicht gestartet fehlt ihm der Ordner `_internal`). Lokal unter Windows:
`tools/build_windows.sh` in der Git-Bash (braucht 7-Zip und Inno Setup 6). Der Runner hat keine
Grafikkarte; Mesa (llvmpipe, über `pyvista/setup-headless-display-action`) liefert OpenGL für Tests und
Selbsttest.

## Lizenz

Freie Software unter der **GNU General Public License, Version 3 oder neuer** (GPL-3.0-or-later),
siehe [LICENSE](LICENSE) und [COPYRIGHT](COPYRIGHT). Grund: Die Pakete enthalten REBOUND (GPL-3.0).
Wer die App weitergibt, muss den Quelltext mit anbieten. Bilder und Daten behalten ihre eigenen
Lizenzen (NASA gemeinfrei, Solar System Scope CC BY 4.0, Gaia CC BY-SA 3.0 IGO) – Einzelheiten im
Handbuch, Kapitel 7.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `src/nbody_core/` | Physik-Kern ohne GUI (REBOUND, Szenarien, Lehr-Integratoren) |
| `data/ephemerides.npz` | Monatliche Zustandsvektoren 1950–2100 von JPL Horizons (DE440; Planetenzentren und 13 große Monde aus den JPL-Satellitenephemeriden) |
| `scenarios/` | Beispielszenarien im JSON-Format |
| `tests/` | pytest-Tests (Physik, Raumschiff, Szenarien, Lehr-Integratoren) |
| `tools/fetch_ephemerides.py` | lädt die Ephemeriden neu von JPL Horizons |
| `tools/make_mondflug.py`, `tools/make_swingby.py` | erzeugen die Beispiele Mondflug und Jupiter-Swing-by (Schießverfahren) |
| `tools/make_bahntausch.py` | erzeugt das Beispiel zum Bahntausch von Janus und Epimetheus |
| `tools/make_kepler.py` | erzeugt das Beispiel zu den Keplerschen Gesetzen (Flächensegmente) |
| `tools/make_missions.py` | erzeugt die Missionsszenarien aus Horizons-Bahnen (Texte in `tools/mission_texts.py`) |
| `tools/build_macos.sh`, `packaging/` | macOS-App: PyInstaller-Spezifikation, Symbol (`tools/make_icon.py`) |
| `tools/build_linux.sh`, `packaging/linux/`, `.github/workflows/linux.yml` | Linux-Paket (tar.gz, AppImage), gebaut in GitHub Actions |
| `tools/build_windows.sh`, `packaging/windows/`, `.github/workflows/windows.yml` | Windows-Paket (Installer, zip), gebaut in GitHub Actions |
| `docs/JUPYTERHUB.md` | Anleitung: Kern und Notebooks auf einem JupyterHub |
| `binder/` | Umgebung für mybinder.org (Notebooks im Browser ohne Installation, auch iPad/Chromebook) |
| `docs/handbuch/handbuch-de.pdf`, `handbook-en.pdf`, `kurzanleitung-de.pdf`, `quick-start-en.pdf`, `notebooks-kurzanleitung-de.pdf`, `notebooks-quick-start-en.pdf` | Handbuch, Kurzanleitung und Notebook-Anleitung deutsch/englisch: Physik, Integratoren, Bedienung, Quellen; Installation und erster Start |
| `notebooks/` | Jupyter-Notebooks für die Lehre: `01_energiedrift_euler_leapfrog`, `02_genauigkeit_gegen_aufwand`, `03_hohmann_erde_mars`; englische Fassungen in `notebooks/en/` |
| `notebooks/einstieg/` | Einstiegsserie in fünf Notebooks: von Gleichungen erster Ordnung in 1D über Schwingungen und Kepler-Bahnen zum Mondflug und zu eigenen Integratoren in der App; Lösungen eingeklappt, Fassung ohne Lösungen in `notebooks/ohne_loesungen/`, englisch in `notebooks/en/getting_started/` |
| `tools/make_einstieg.py` | erzeugt die Einstiegsserie aus `tools/einstieg/*.py` (de und en, ausgeführt); `tools/strip_solutions.py` entfernt Lösungszellen |
