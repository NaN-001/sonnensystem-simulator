# Sonnensystem – interaktiver N-Körper-Simulator

Simuliert das Sonnensystem (Sonne, 8 Planeten, Mond, Pluto) als N-Körper-Problem,
erlaubt bis zu 5 eigene Körper – etwa ein Raumschiff, das aus einer
Erdumlaufbahn startet – und ist für die Lehre gedacht.

Handbuch (Physik, Integratoren, Bedienung, Quellen):
[deutsch](docs/handbuch/handbuch-de.pdf), [English](docs/handbuch/handbuch-en.pdf).

**Download** (macOS, Linux, Raspberry Pi, Python-Paket, Handbuch): <https://github.com/NaN-001/sonnensystem-simulator/releases/latest>

## Einrichten (macOS)

```bash
cd Sonnensystem
/opt/miniconda3/bin/python -m venv .venv
.venv/bin/python -m pip install -e ".[test,notebook]"
.venv/bin/python -m pytest -q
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
und im Inspektor), „Speichern unter …“ legt eigene als JSON ab – mit Fokus, Abstandsmodus,
Zeitraffer und Vorhersagedauer. „Aktuellen Zustand als Szenario speichern …“ macht den
jetzigen Moment zum Startpunkt eines neuen Szenarios (z. B. ein Raumschiff mitten im Flug).
Name und Lehrtext: „Datei → Szenario-Eigenschaften …“.

Echte Missionen: `mission_voyager1`, `mission_voyager2`, `mission_galileo`, `mission_cassini`,
`mission_new_horizons` – Start und Flug nach den rekonstruierten Bahnen von JPL Horizons, mit den
großen echten Manövern und Kurskorrekturen mit Kurshaltung (erzeugt mit `tools/make_missions.py`).

Bedienung: Klick wählt einen Körper aus, Doppelklick setzt den Fokus, Ziehen dreht, Scrollen
zoomt. Tasten: Leertaste Start/Pause, T Draufsicht, S Seitenansicht, F Fokus auf Auswahl,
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
Verfahren (IAS15, WHFast, Leapfrog, Bulirsch-Stoer, RK4, Euler) und eigener Schrittweite starten
mit „Vergleich starten“ beim jetzigen Zustand – gleiche Anfangsdaten – und laufen mit der
Simulation mit. Oben der relative Energiefehler |ΔE/E₀|, unten der Abstand eines wählbaren
Körpers zu seinem Ort in einer IAS15-Referenzrechnung, beides logarithmisch. In der 3D-Ansicht
stehen die Körper der Läufe als blaue (A) und orange (B) Punkte, verbunden mit ihrem echten Ort.
Nach einem Sprung, Richtungswechsel oder geänderten Manövern beginnt der Vergleich neu.

### Texturen, Sternhimmel, Kleinkörper, Monde

Liegen im Projekt unter `data/` (offline nutzbar). Neu herunterladen:

```bash
.venv/bin/python -m pip install -e ".[assets]"
.venv/bin/python tools/fetch_assets.py            # oder --only textures|moontextures|stars|smallbodies|satellites
```

Die großen Monde (`data/satellites.json`) stammen aus den mittleren Bahnelementen von JPL SSD
und werden beim Herunterladen an die JPL-Horizons-Ephemeriden 1950–2100 angepasst.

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
.venv/bin/python -m pip install -e ".[gui,bundle]"     # einmalig: PyInstaller
tools/build_macos.sh          # → dist/Sonnensystem.app (≈ 570 MB), danach Selbsttest
tools/build_macos.sh --dmg    # zusätzlich dist/Sonnensystem-<Version>.dmg (≈ 190 MB)
```

Die App bringt Python, Ephemeriden, Texturen und Beispielszenarien mit und läuft ohne
Installation (Apple Silicon, ab macOS 13). Szenario-Dateien lassen sich per „Öffnen mit“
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
| `data/ephemerides.json` | DE440-Zustandsvektoren 1950–2100 von JPL Horizons |
| `scenarios/` | Beispielszenarien im JSON-Format |
| `tests/` | pytest-Tests (Physik, Raumschiff, Szenarien, Lehr-Integratoren) |
| `tools/fetch_ephemerides.py` | lädt die Ephemeriden neu von JPL Horizons |
| `tools/make_missions.py` | erzeugt die Missionsszenarien aus Horizons-Bahnen (Texte in `tools/mission_texts.py`) |
| `tools/build_macos.sh`, `packaging/` | macOS-App: PyInstaller-Spezifikation, Symbol (`tools/make_icon.py`) |
| `tools/build_linux.sh`, `packaging/linux/`, `.github/workflows/linux.yml` | Linux-Paket (tar.gz, AppImage), gebaut in GitHub Actions |
| `docs/JUPYTERHUB.md` | Anleitung: Kern und Notebooks auf einem JupyterHub |
| `docs/handbuch/handbuch-de.pdf`, `handbuch-en.pdf` | Handbuch deutsch/englisch: Physik, Integratoren, Bedienung, Quellen |
| `notebooks/` | Jupyter-Notebooks für die Lehre: `01_energiedrift_euler_leapfrog`, `02_genauigkeit_gegen_aufwand`, `03_hohmann_erde_mars`; englische Fassungen in `notebooks/en/` |
