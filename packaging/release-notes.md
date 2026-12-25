**[English](#english) · [Deutsch](#deutsch)**

## English

**Sonnensystem** (German for “solar system”) is an interactive N-body simulator of the Solar System for teaching: the Sun, planets, moons, Pluto, the ten largest minor planets and periodic comets with initial data from JPL DE440, your own bodies, spacecraft with a launch assistant and manoeuvres, and a comparison of integrators (Euler, RK4, Adams–Bashforth, leapfrog, WHFast, Bulirsch–Stoer, IAS15 and your own methods). The app starts in the language of your operating system (English, German or French); you can switch it in the *Language* menu.

**New in {VERSION}:**
- **Janus and Epimetheus:** two more moons at Saturn (now 22 in all) that share one orbit and swap places every four years – most recently in January 2026, next in early 2030. The new example scenario *Janus and Epimetheus: swapping orbits at Saturn* shows it from above in a view that turns with the moons: Epimetheus traces a large horseshoe, the heavier Janus only a short arc. The deviation from the mean orbit is exaggerated 300 times, the true values are shown in the picture. The motion follows the equation for horseshoe orbits, fitted to the JPL ephemerides 1950–2050 (typically within about 1°). With fact sheets and a glossary entry “Horseshoe orbit”. Scenario files can use this view (`horseshoe`) and look down on the focus body's equator from the north (`camera`: `"pole"`).

**0.18:**
- **Nearby stars in 3D (parallax):** *Display → Nearby stars in 3D (parallax)* places the 679 stars within 20 light years and the naked-eye stars within 100 light years at their true position in space instead of on the infinitely distant star map (HYG database). Between the planets nothing changes – even Proxima Centauri shifts by only a third of a pixel from the Sun to Neptune. But zoom out until the Oort cloud is in view and turn the view: Alpha Centauri, Sirius and their neighbours move against the background (up to 7° for Alpha Centauri). The stars shine a little brighter than the map, move with their proper motion and can be labelled (*Names*); with a glossary entry “Parallax”.

**0.17.1:**
- **Start screen:** right after launch the app shows a small window with its name, version and what it is loading. The first start on a new computer can take several seconds; until now nothing seemed to happen.

**0.17:**
- **Kepler's laws:** a new example scenario shows all three laws with four imaginary bodies seen from above: an elliptical orbit with the Sun at one focus; coloured segments for every half year that are all labelled with the same area (2.24 AU², computed from the simulated positions – narrow and long far out, short and wide near the Sun); and T² = a³ (1, 4 and 8 years at 1, 2.52 and 4 AU – a circle and an ellipse with the same semi-major axis take equally long). Scenario files can show such area segments for any body (`areaSectors`) and choose the viewing direction on opening (`camera`).

**0.16:**
- **3D models of the real spacecraft:** In the mission examples, Voyager 1 and 2, Galileo, Cassini (with the Huygens probe) and New Horizons appear as 3D models when you zoom in – at true size, magnified by the size slider just like the planets, with the main antenna pointing to Earth. Double-click the probe to focus it, double-click again to fly right up to it.

**0.15.1–0.15.3:**
- **Macs with an Intel processor:** new disk image `Sonnensystem-{VERSION}-macos-intel.dmg` (macOS 14 Sonoma or later). Not sure which one you need? *Apple menu → About This Mac* shows “Chip: Apple M…” (take `Sonnensystem-{VERSION}.dmg`) or “Processor: … Intel …” (take the `-macos-intel` one).
- **Runs on older macOS again:** 0.14 and 0.15.0 relied on a Qt version that is compiled for macOS 26 only, so they may not have started on macOS 14 or 15. The app now works from macOS 14 (Sonoma) on.
- Saturn (and other planets with moons) no longer “breathes” when zoomed in; scenario files can set the body magnification (`bodyScale`) and the view radius around their focus body (`viewRadiusAu`) – for very close flybys such as Apophis passing Earth in 2029.

**New in 0.15:**
- **The heliosphere:** *Display → Heliosphere (schematic)* shows the bubble the solar wind blows into the interstellar gas as translucent veils that grow denser towards the rim – in orange the termination shock (≈ 90 AU), where the solar wind drops below the speed of sound, in blue the heliopause (≈ 120 AU), the boundary that Voyager 1 and 2 crossed in 2012 and 2018. The bubble is compressed towards the interstellar wind and trails off into a long tail; with a fact sheet and a glossary entry. Best viewed zoomed out, in linear mode from the side.

**0.14.1–0.14.3:** the city lights on Earth's night side are clearly visible again, also from a distance; the notebooks start on Windows with a double-click (`start-windows.bat` installs uv by itself, also on Windows on ARM); the notebooks run in the browser on Binder, also on iPad and Chromebook ([open them](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks/en)); Saturn's rings look right on the Raspberry Pi 4/5.

**New in 0.14:**
- **Saturn's rings, computed:** Saturn casts its shadow on the rings and the rings cast a band of shadow on the planet. The brightness of the rings follows from their optical depth: from the lit side the dense rings shine, from the unlit side only thin regions such as the Cassini Division glow in the light that passes through. Zooming in reveals fine ringlets and the narrow, clumpy F ring (a model with the right character – the ring map itself only resolves about 30 km).
- **HD Saturn:** the HD package now contains a sharp Saturn map with the north-polar hexagon from a Cassini image. **If you already installed the HD package:** the app now offers *Update …* in the *Display* tab – click it to get the new edition.
- **Guided tour** with a new station “Saturn and its rings” (now nine stations, a good four minutes).
- **Help → Check for updates …** (also in the *About* window) asks GitHub for the latest version and opens the download page if there is a newer one.
- **Help → Jupyter notebooks …** explains where to get the notebooks and opens their quick start guide.

**Since 0.13:** the guided tour (*Help → Guided tour of the app*), views from +y with the centre of the Milky Way in the background, brighter day sides, individually hideable labels.

**Since 0.12:** the scenario “The Sun moves through the zodiac”, the Jupyter notebooks as a download with their own quick start guide, a beginner view (only the 3D view, time controls, body list and fact sheet; *Show all tools …* at the bottom left adds the rest), fact sheets for all major bodies, a searchable glossary (*Help → Glossary …*, F1) with tooltips for all controls, the ten largest minor planets as real bodies, and a fix for Linux systems such as Ubuntu 24.04 that crashed with “Could not initialize GLX”.

**Getting started:** download the file for your system from the table below and read the two-page *Quick start guide* (`Sonnensystem-Quick-Start-en.pdf`); the *Handbook* (`Sonnensystem-Handbook-en.pdf`) explains everything in detail.

- **macOS:** the app is not notarized by Apple. On first start click “Open Anyway” under *System Settings → Privacy & Security*, or run `xattr -dr com.apple.quarantine /Applications/Sonnensystem.app` in the Terminal.
- **Windows:** the program is not signed. If SmartScreen reports “Windows protected your PC”, click “More info” → “Run anyway”.
- **Linux / Raspberry Pi:** make the AppImage executable (`chmod +x …`); if FUSE is missing: `sudo apt install libfuse2`. Or unpack the tar.gz and run `./install.sh`.
- **Jupyter notebooks:** download `Sonnensystem-Notebooks.zip` and follow the *notebook quick start guide* (`Sonnensystem-Notebooks-Quick-Start-en.pdf`); the English notebooks are in the folder `english`. Without installing anything (also on an iPad): [open them on Binder](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks/en).

## Downloads / Herunterladen

| File / Datei | For / für |
|---|---|
| `Sonnensystem-{VERSION}.dmg` | macOS 14 or later on Apple silicon (M1 and newer) / macOS ab 14 auf Apple Silicon |
| `Sonnensystem-{VERSION}-macos-intel.dmg` | macOS 14 or later on Macs with an Intel processor / macOS ab 14 auf Intel-Macs |
| `Sonnensystem-{VERSION}-windows-x64-setup.exe` / `Sonnensystem-{VERSION}-windows-x64.zip` | Windows 10/11 (64-bit): installer or ZIP folder / Installer oder ZIP-Ordner |
| `Sonnensystem-{VERSION}-linux-x86_64.tar.gz` / `Sonnensystem-{VERSION}-x86_64.AppImage` | Linux PC (Ubuntu 22.04, Debian 12 or newer / oder neuer) |
| `Sonnensystem-{VERSION}-linux-aarch64.tar.gz` / `Sonnensystem-{VERSION}-aarch64.AppImage` | Raspberry Pi 4/5/400/500/500+ with 64-bit Raspberry Pi OS (Bookworm) / mit 64-Bit-Raspberry-Pi-OS |
| `nbody_core-{VERSION}-py3-none-any.whl` | Python package for notebooks and JupyterHub (no 3D interface) / Python-Paket für Notebooks und JupyterHub (ohne 3D-Oberfläche) |
| `Sonnensystem-Notebooks.zip` | Jupyter notebooks, English and German, with start files / Jupyter-Notebooks, englisch und deutsch, mit Startdateien |
| `Sonnensystem-Notebooks-Quick-Start-en.pdf` | How to run the notebooks (English, 2 pages) |
| `Sonnensystem-Notebooks-Kurzanleitung-de.pdf` | So startet man die Notebooks (deutsch, 2 Seiten) |
| `Sonnensystem-HD-Texturen.zip` | optional HD package (maps up to 8192 px, relief); the app downloads it itself – do not unpack by hand / optionales HD-Paket; die App lädt es selbst herunter – nicht von Hand entpacken |
| `Sonnensystem-Quick-Start-en.pdf` | Quick start guide (English, 2 pages): installation, first start, essential controls |
| `Sonnensystem-Handbook-en.pdf` | Handbook (English): physics, integrators, installation, usage, sources |
| `Sonnensystem-Kurzanleitung-de.pdf` | Kurzanleitung (deutsch, 2 Seiten): Installation, erster Start, wichtigste Handgriffe |
| `Sonnensystem-Handbuch-de.pdf` | Handbuch (deutsch): Physik, Integratoren, Installation, Bedienung, Quellen |
| Source code (zip / tar.gz) | complete source code / vollständiger Quelltext |

## Deutsch

**Sonnensystem** ist ein interaktiver N-Körper-Simulator des Sonnensystems für die Lehre: Sonne, Planeten, Monde, Pluto, die zehn größten Kleinplaneten und periodische Kometen mit Anfangsdaten aus JPL DE440, eigene Körper, Raumschiffe mit Startassistent und Manövern, Integratorvergleich (Euler, RK4, Adams-Bashforth, Leapfrog, WHFast, Bulirsch-Stoer, IAS15 und eigene Verfahren). Die App startet in der Sprache des Betriebssystems (Deutsch, Englisch oder Französisch); umschalten im Menü *Sprache*.

**Neu in {VERSION}:**
- **Janus und Epimetheus:** zwei weitere Saturnmonde (jetzt 22 Monde insgesamt), die sich eine Bahn teilen und alle vier Jahre die Plätze tauschen – zuletzt im Januar 2026, das nächste Mal Anfang 2030. Das neue Beispielszenario *Janus und Epimetheus: Bahntausch am Saturn* zeigt das von oben in einer Ansicht, die sich mit den Monden mitdreht: Epimetheus beschreibt ein großes Hufeisen, der schwerere Janus nur einen kurzen Bogen. Die Abweichung von der mittleren Bahn ist 300-fach überhöht, die wahren Werte stehen im Bild. Die Bewegung folgt der Gleichung für Hufeisenbahnen, angepasst an die JPL-Ephemeriden 1950–2050 (Abweichung meist um 1°). Dazu Steckbriefe und ein Glossareintrag „Hufeisenbahn“. Szenario-Dateien können diese Ansicht nutzen (`horseshoe`) und von Norden auf den Äquator des Fokuskörpers blicken (`camera`: `"pole"`).

**0.18:**
- **Nahe Sterne räumlich (Parallaxe):** *Darstellung → Nahe Sterne räumlich (Parallaxe)* setzt die 679 Sterne bis 20 Lichtjahre und die mit bloßem Auge sichtbaren bis 100 Lichtjahre an ihren wahren Ort im Raum statt auf die unendlich ferne Sternkarte (HYG-Datenbank). Zwischen den Planeten ändert sich nichts – selbst Proxima Centauri verschiebt sich von der Sonne bis Neptun nur um ein Drittel Bildpunkt. Zoomt man aber hinaus, bis die Oortsche Wolke im Bild ist, und dreht die Ansicht, wandern Alpha Centauri, Sirius und ihre Nachbarn vor dem Hintergrund (Alpha Centauri um bis zu 7°). Die Sterne leuchten etwas heller als die Karte, bewegen sich mit ihrer Eigenbewegung und lassen sich beschriften (*Namen*); dazu ein Glossareintrag „Parallaxe“.

**0.17.1:**
- **Startbildschirm:** Gleich nach dem Start zeigt die App ein kleines Fenster mit Name, Version und dem, was gerade geladen wird. Der erste Start auf einem neuen Rechner kann einige Sekunden dauern; bisher schien in dieser Zeit nichts zu passieren.

**0.17:**
- **Die Keplerschen Gesetze:** Ein neues Beispielszenario zeigt alle drei Gesetze an vier gedachten Körpern in der Draufsicht: eine Ellipsenbahn mit der Sonne im Brennpunkt; farbige Segmente für jedes halbe Jahr, alle mit derselben Fläche beschriftet (2,24 AE², aus den gerechneten Orten bestimmt – schmal und lang weit draußen, kurz und breit nahe der Sonne); und T² = a³ (1, 4 und 8 Jahre bei 1; 2,52 und 4 AE – Kreis und Ellipse mit gleicher großer Halbachse brauchen gleich lange). Szenario-Dateien können solche Flächensegmente für jeden Körper zeigen (`areaSectors`) und die Blickrichtung beim Öffnen wählen (`camera`).

**0.16:**
- **3D-Modelle der echten Raumsonden:** In den Missionsbeispielen erscheinen Voyager 1 und 2, Galileo, Cassini (mit der Huygens-Sonde) und New Horizons beim Heranzoomen als 3D-Modell – in wahrer Größe, mit dem Größenregler vergrößert wie die Planeten, die Hauptantenne zur Erde gerichtet. Doppelklick auf die Sonde setzt den Fokus, ein zweiter Doppelklick fliegt bis an sie heran.

**0.15.1–0.15.3:**
- **Macs mit Intel-Prozessor:** neues Disk-Image `Sonnensystem-{VERSION}-macos-intel.dmg` (ab macOS 14 Sonoma). Welches passt? *Apple-Menü → Über diesen Mac* zeigt „Chip: Apple M…“ (dann `Sonnensystem-{VERSION}.dmg`) oder „Prozessor: … Intel …“ (dann die `-macos-intel`-Datei).
- **Läuft wieder auf älterem macOS:** 0.14 und 0.15.0 nutzten eine Qt-Version, die nur für macOS 26 übersetzt ist, und starteten deshalb unter macOS 14 oder 15 womöglich nicht. Die App läuft jetzt ab macOS 14 (Sonoma).
- Saturn (und andere Planeten mit Monden) „atmet“ beim Heranzoomen nicht mehr; Szenario-Dateien können die Vergrößerung der Körper (`bodyScale`) und den Bildausschnitt um ihren Fokuskörper (`viewRadiusAu`) vorgeben – für sehr nahe Vorbeiflüge wie den von Apophis an der Erde 2029.

**Neu in 0.15:**
- **Die Heliosphäre:** *Darstellung → Heliosphäre (schematisch)* zeigt die Blase, die der Sonnenwind ins interstellare Gas bläst, als durchscheinende Schleier, die zum Rand hin dichter werden – orange die Termination Shock (≈ 90 AE), an der der Sonnenwind unter Schallgeschwindigkeit fällt, blau die Heliopause (≈ 120 AE), die Grenze, die Voyager 1 und 2 in den Jahren 2012 und 2018 durchquert haben. Zum interstellaren Wind hin ist die Blase gestaucht, nach hinten läuft sie in einen langen Schweif aus; mit Steckbrief und Glossareintrag. Am besten herausgezoomt, im linearen Modus von der Seite.

**0.14.1–0.14.3:** Die Stadtlichter auf der Nachtseite der Erde sind wieder deutlich zu sehen, auch aus der Ferne; die Notebooks starten unter Windows per Doppelklick (`start-windows.bat` installiert uv selbst, auch unter Windows auf ARM); die Notebooks laufen im Browser auf Binder, auch auf iPad und Chromebook ([öffnen](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks)); die Saturnringe sehen auf dem Raspberry Pi 4/5 richtig aus.

**Neu in 0.14:**
- **Saturnringe berechnet:** Saturn wirft seinen Schatten auf die Ringe, die Ringe werfen ein Schattenband auf den Planeten. Die Helligkeit der Ringe folgt aus ihrer optischen Dicke: Von der beleuchteten Seite leuchten die dichten Ringe, von der unbeleuchteten nur dünne Bereiche wie die Cassini-Teilung im durchscheinenden Licht. Beim Heranzoomen erscheinen feine Ringlets und der schmale, klumpige F-Ring (ein Modell mit dem richtigen Charakter – die Ringkarte selbst löst nur etwa 30 km auf).
- **HD-Saturn:** Das HD-Paket enthält jetzt eine scharfe Saturnkarte mit dem Sechseck am Nordpol aus einer Cassini-Aufnahme. **Wer das HD-Paket schon installiert hat:** Im Reiter *Darstellung* bietet die App jetzt *Aktualisieren …* an – ein Klick lädt die neue Fassung.
- **Rundgang** mit neuer Station „Saturn und seine Ringe“ (jetzt neun Stationen, gut vier Minuten).
- **Hilfe → Nach Updates suchen …** (auch im Fenster *Über Sonnensystem*) fragt bei GitHub nach der neuesten Version und öffnet bei Bedarf die Download-Seite.
- **Hilfe → Jupyter-Notebooks …** erklärt, wo es die Notebooks gibt, und öffnet ihre Kurzanleitung.

**Erste Schritte:** Datei für das eigene System aus der Tabelle oben laden, dann die Kurzanleitung (`Sonnensystem-Kurzanleitung-de.pdf`, 2 Seiten); ausführlich im Handbuch, Kapitel 4 und 5.

- **macOS:** Die App ist nicht von Apple beglaubigt. Beim ersten Start unter *Systemeinstellungen → Datenschutz & Sicherheit* auf „Trotzdem öffnen“ klicken oder im Terminal `xattr -dr com.apple.quarantine /Applications/Sonnensystem.app` ausführen.
- **Windows:** Das Programm ist nicht signiert. Meldet SmartScreen „Der Computer wurde durch Windows geschützt“, auf „Weitere Informationen“ → „Trotzdem ausführen“ klicken.
- **Linux/Raspberry Pi:** AppImage ausführbar machen (`chmod +x …`); fehlt FUSE: `sudo apt install libfuse2`. Oder das tar.gz entpacken und `./install.sh` ausführen.
- **Jupyter-Notebooks:** `Sonnensystem-Notebooks.zip` laden und der *Notebook-Kurzanleitung* (`Sonnensystem-Notebooks-Kurzanleitung-de.pdf`) folgen; die deutschen Notebooks liegen im Ordner `deutsch`. Ohne Installation (auch auf dem iPad): [auf Binder öffnen](https://mybinder.org/v2/gh/NaN-001/sonnensystem-simulator/HEAD?urlpath=lab/tree/notebooks).

<details>
<summary><b>Frühere Versionen / Earlier versions</b> (deutsch / in German)</summary>

**0.13.0:**
- **Rundgang durch die App:** *Hilfe → Rundgang durch die App* spielt eine selbstlaufende Vorführung von etwa vier Minuten in acht Stationen ab – das Sonnensystem von oben, von der Seite und schräg, der Flug zu Erde und Mond, die Sonne im Tierkreis, ein Hohmann-Transfer zum Mars, der Jupiter-Swing-by, der Durchflug des Schwarzen Lochs und der Integratorvergleich. Eine Leiste unten erklärt jeden Schritt; *Zurück*, *Weiter*, die Stationsliste und Bild auf/ab (Präsentations-Fernbedienung) steuern ihn, beim Beenden ist das Fenster wieder wie vorher.
- **Blick aus +y:** Schräg- und Seitenansicht schauen jetzt zur ekliptikalen Länge 270° – mit Sternhimmel liegt das Zentrum der Milchstraße im Schützen im Hintergrund.
- **Hellere Tagseiten** ohne ausgefressene Lichter; die Tiefsee der Erde ist heller und kontrastreicher, Mond und Saturn wirken nicht mehr überbelichtet.
- **Namen einzeln ausblenden:** Rechtsklick in der Körperliste → *Name anzeigen*. Ein ausgeblendeter Planet blendet jetzt auch seine Monde aus.
- Behoben: Jupiter schien fern vom Fokus zu „pulsieren“ (die Mond-Einpassung folgte Ios Umlauf); die Geistererde im Szenario „Schwarzes Loch“ bremst die Darstellung nicht mehr.

**0.12.2:**
- **Neues Szenario „Die Sonne wandert durch den Tierkreis“:** Blick auf die Tagseite der Erde vor dem Sternhimmel. Bei fester Kamera bleiben die Sterne stehen, die Tag-Nacht-Grenze wandert über die Erde; ein erneuter Doppelklick auf die Erde zeigt die Tagseite vor anderen Sternbildern – die Richtung zur Sonne dreht sich in einem Jahr einmal herum.
- Szenarien können beim Öffnen den Sternhimmel einschalten (`"sky": true` in der Ansicht).
- **Jupyter-Notebooks als Download:** `Sonnensystem-Notebooks.zip` enthält alle Notebooks (deutsch und englisch) mit Startdateien; die zweiseitige *Notebook-Kurzanleitung* zeigt Studierenden, wie sie sie auf dem eigenen Rechner starten.
- Die englischen Dokumente heißen jetzt auch englisch: `Sonnensystem-Handbook-en.pdf` und `Sonnensystem-Quick-Start-en.pdf`.

**0.12.1:** Alle mitgelieferten Szenarien (Missionen, Mondflug, Schwarzes Loch, Planet Neun …) enthalten jetzt auch die zehn größten Kleinplaneten – bisher fehlten sie dort in der Körperliste. Die Bahnkorrekturen der Missionen, des Mondflugs und des Jupiter-Swing-bys sind dafür neu berechnet; alle Vorbeiflüge treffen wie zuvor.

**0.12.0** (nach Rückmeldungen von Nutzern):
- **Einsteigeransicht:** Beim ersten Start zeigt die App nur die 3D-Ansicht, die Zeitsteuerung, die Körperliste mit der Darstellung und den Steckbrief. *Alle Werkzeuge zeigen …* (links unten) oder *Ansicht → Einsteigeransicht* schaltet Manöver, Raumschiffe, Integratoren und den Integratorvergleich dazu; die App merkt sich die Wahl.
- **Kurzanleitung** (deutsch und englisch, 2 Seiten): Installation auf jedem System, erster Start, die wichtigsten Handgriffe. *Hilfe → Kurzanleitung und Handbuch* öffnet die Download-Seite.
- **Steckbriefe:** Der neue Reiter *Steckbrief* beschreibt den ausgewählten Körper kurz und allgemeinverständlich und nennt seine Eckdaten (Durchmesser, Masse, Umlaufzeit, Temperatur, Monde, Raumsonden …) – für Sonne, Planeten, Zwergplaneten, große Monde, Kometen und Kleinkörpergruppen, in drei Sprachen. Die bisherigen Bahndaten stehen im Reiter *Daten*.
- **Glossar:** *Hilfe → Glossar* (F1) erklärt rund 100 Fachbegriffe der App, durchsuchbar in allen drei Sprachen; auch als letztes Kapitel im Handbuch. Dazu Hilfeblasen für alle Bedienelemente.
- **Die zehn größten Kleinplaneten** als echte, mitgerechnete Körper: Ceres, Vesta, Pallas, Hygiea und Interamnia im Asteroidengürtel, Eris, Haumea, Makemake, Gonggong und Quaoar jenseits des Neptuns (Bahnen von JPL Horizons). Ceres und Vesta tragen die Karten der Raumsonde Dawn. In der Körperliste bilden sie eine eigene Gruppe, die wie die Kometen zunächst ausgeblendet ist.
- **Geistererde im Szenario „Schwarzes Loch“:** Halb durchsichtig zeigt die App, wo die Erde ohne das Schwarze Loch wäre, mit ihrer ungestörten Bahn. Bis zum Vorbeiflug decken sich beide, danach läuft die echte Erde davon – Mitte 2034 ist sie fast 0,7 AE voraus.
- **Klarere 3D-Ansicht:** Die Nachtseiten sind heller (bei der Erde leuchten weiter die Städte), Planeten und Monde standardmäßig doppelt so groß. Die neue **Schrägansicht** (30° über der Ekliptik, Taste O) zeigt die räumliche Lage am besten und ist jetzt die Startansicht. Ein Doppelklick fliegt langsamer zum Körper, nähert sich von der Tagseite und zeigt ihn möglichst mit Nachbarn im Hintergrund.
- **Linux:** Das Programm stürzte auf neueren Systemen (z. B. Ubuntu 24.04 mit aktueller Intel-Grafik) beim Start mit „Could not initialize GLX“ ab. Ursache waren mitgelieferte ältere Systembibliotheken; das Paket nutzt jetzt die des Rechners.

**0.11.4:**
- **Porkchop-Diagramm im Startassistenten:** Für viele Abflugdaten und Flugzeiten rechnet die App die Transferbahn (Lambert-Problem) und zeigt das gesamte Δv als Farbbild mit Höhenlinien. Ein Klick wählt eine Bahn; *Übernehmen* setzt Startdatum, eine passend geneigte Parkbahn (neues Feld *Knoten Ω*), Zündpunkt und Δv.
- **Am Ziel einschwenken:** Auf Wunsch legt der Startassistent ein zweites Manöver an – Bremsen im Perizentrum auf eine Kreisbahn in der gewählten Höhe, im vollen N-Körper-Modell berechnet. Porkchop, Feinabstimmung und Treibstoffanzeige zählen es mit. Beispiel Mars: Abflug 22. 11. 2028, 301 Tage, 3,62 + 2,23 km/s, Kreisbahn in 500 km Höhe.
- **Monde als Ziel:** Rechnet das Szenario Monde, stehen auch die großen Monde (z. B. Titan, Ganymed) als Ziel zur Wahl.
- **Neues Szenario „Planet Neun und Planet Y“:** die heutigen Vermutungen über weitere Planeten im äußeren Sonnensystem (Brown & Batygin 2021; Siraj, Chyba & Tremaine 2025) zusammen mit neun extremen transneptunischen Objekten wie Sedna, deren gebündelte Bahnen die Hypothese begründen.
- **Neues Szenario „Durchflug eines kleinen Schwarzen Lochs“:** ein Schwarzes Loch mit Jupitermasse, nur etwa 3 m groß, fliegt 2030 in 0,12 AE an der Erde vorbei – das Jahr wird rund 10 Tage kürzer. Der Text erklärt auch, warum man optisch fast nichts sähe.
- **Ganze Bahn für alle Körper:** Der Rechtsklick auf einen Körper oder seinen Namen blendet jetzt bei allen Körpern (außer Monden) die ganze Bahnellipse ein und aus.
- Bis zu 12 eigene Körper (bisher 5); neue Körperart *Schwarzes Loch*.

**0.11.3:**
- **Programm beenden:** *Datei → Beenden* mit Strg+Q (macOS: wie üblich im Menü „Sonnensystem“, ⌘Q). Das Kürzel wirkt auch im Vollbild, wenn die Menüleiste ausgeblendet ist; der Hinweis oben links nennt es.
- **Normales Fenster:** *Ansicht → Normales Fenster (verkleinern)* verlässt das Vollbild und holt auch ein bildschirmfüllendes oder maximiertes Fenster auf eine handliche Größe zurück – nützlich, wenn keine Titelleiste zu sehen ist (etwa über Bildschirmfreigabe auf dem Raspberry Pi).
- **Ganze Kometenbahn:** Ein Rechtsklick auf einen Kometen oder seinen Namen blendet seine ganze Bahnellipse ein, ein zweiter wieder aus.

**0.11.2:**
- **Sonne in HD:** Das HD-Paket enthält jetzt eine Sonnenkarte aus Aufnahmen des Solar Dynamics Observatory (SDO/HMI, NASA) mit echten Sonnenflecken. Beim Heranzoomen kommen eine Modell-Granulation auf der Oberfläche und Protuberanzen am Rand (aus SDO/AIA 304 Å, statisch) hinzu; sie blenden weich ein. Auch die normale Sonne ohne HD-Paket stammt jetzt aus den SDO-Aufnahmen, mit Randverdunkelung, sodass der Übergang beim Heranzoomen kaum noch springt.
- **HD auf schwächerer Grafik:** Kann die Grafik nur kleinere Texturen (z. B. Raspberry Pi mit 4 096 px), lädt die App die HD-Karten verkleinert, statt sie wegzulassen – Mond, Merkur, Mars, Jupitermonde und Titan werden auch dort schärfer, das Mondrelief erscheint ebenfalls.
- **Mondrelief:** Überhöhung zweifach statt dreifach, natürlicherer Eindruck.
- **HD-Dialog:** nennt die Texturgrenze der eigenen Grafik und was davon zu erwarten ist.
- Wer das HD-Paket schon hat: *Darstellung → HD-Oberflächen beim Heranzoomen → Entfernen*, dann erneut *Herunterladen …* (jetzt etwa 84 MB).

**0.11.1:**
- **Jupitermonde schärfer:** Io, Europa, Ganymed und Kallisto zeigen jetzt auch ohne HD-Paket Karten aus den USGS-Mosaiken (Voyager/Galileo, gemeinfrei) – deutlich mehr Einzelheiten als bisher.
- **Ruhige Eigendrehung:** Ab einem Zeitraffer von 1 Tag/s halten die Körper ihre Drehung an; vorher flackerte etwa die Erde, weil sie sich zwischen zwei Bildern fast einmal ganz drehte.
- **Namen:** Ein Name liegt nicht mehr über der Scheibe eines näheren Körpers, und Körper hinter einer Kugel verlieren ihren Namen.
- **Seitenansicht:** In der komprimierten und der logarithmischen Darstellung zeigt die Seitenansicht jetzt das ganze System bis Pluto.
- **Nachtseite:** Das Kameralicht ist etwas schwächer, die Nachtseiten wirken dunkler.
- **HD-Paket:** Lücken in den Mosaiken werden glatter aufgefüllt. Wer das HD-Paket schon hat: *Darstellung → HD-Oberflächen beim Heranzoomen → Entfernen*, dann erneut *Herunterladen …*.

**0.11.0:**
- **Mehr HD-Oberflächen (optional, HD-Paket jetzt etwa 80 MB):** Neben Erde und Mond jetzt auch Merkur, Mars, die vier großen Jupitermonde Io, Europa, Ganymed und Kallisto sowie Titan in bis zu 8 192 Pixeln Breite – gemeinfreie Kartenwerke von NASA und USGS Astrogeology, Farben an die normalen Karten angeglichen. Bei Titan zeigt die HD-Karte die Oberfläche, die Cassini im nahen Infrarot durch den Dunst sah. Wer das HD-Paket schon hat: *Darstellung → HD-Oberflächen beim Heranzoomen → Entfernen*, dann erneut *Herunterladen …*.
- **Nachbargalaxien im Sternhimmel:** Die Andromedagalaxie (mit ihren Begleitern M32 und M110) und die Dreiecksgalaxie M33 stehen jetzt an ihrer wahren Stelle am Himmel – dezent, etwa so, wie man sie unter dunklem Himmel sieht (Fotos: Taavi Niittee, CC0; ESO, CC BY 4.0).

**0.10.0:**
- **HD-Paket mit Höhenrelief (optional):** Erde mit Stadtlichtern und Mond in 8 192 Pixeln Breite, dazu ein Höhenrelief für Erde, Mond und Mars (aus NASA LRO LOLA, NASA MGS MOLA und NOAA ETOPO 2022): Bedeckt einer dieser Körper etwa ein Fünftel des Fensters, werfen Krater, Vulkane und Gebirge Licht und Schatten (Mond und Mars dreifach, Erde sechsfach überhöht). Das Paket steckt nicht in den Programmpaketen, sondern liegt als `Sonnensystem-HD-Texturen.zip` in diesem Release; die App lädt es auf Wunsch selbst herunter (*Darstellung → HD-Oberflächen beim Heranzoomen → Herunterladen …*).
- **Tiefflug:** Die Kamera kommt jetzt auch in wahrer Größe dicht an eine Oberfläche heran, ohne dass sie abgeschnitten wird.
- **Saubere Bahnen bei hohem Zeitraffer:** Wäre eine Spur nur noch ein eckiger Linienzug (weniger als 32 Punkte je Umlauf, etwa Merkur und Venus bei 1 Jahr/s), zeigt die App stattdessen die Kepler-Bahnellipse des Körpers und weist einmal darauf hin.
- **Windows:** Das Fenster passt jetzt auch auf niedrige Bildschirme (z. B. mit 150 % Skalierung) – maximiert überlappen keine Bedienelemente mehr. Das Vollbild lässt sich zuverlässig verlassen: mit Esc, F11 oder per Klick auf „✕ Vollbild beenden“ oben rechts. Im ZIP-Paket weist eine Datei darauf hin, es vor dem Start zu entpacken.

**0.9.4:** Szenario-Dateien mit fehlerhaften Feldern (z. B. eine Liste, wo ein Objekt stehen muss, oder ein ungültiges Datum) führen jetzt zu einer verständlichen Fehlermeldung statt zu einem Programmfehler. Intern: automatische Code-Prüfung (Ruff, mypy) und zusätzliche Tests.

**0.9.3:** Schärferer Sternhimmel: Wo die Grafik es kann (die meisten Macs und PCs), zeigt die App die Sternkarte jetzt mit 16 384 × 8 192 Pixeln – vor allem im Vollbild deutlich schärfer, mit gleichen Sternfarben. Auf schwächerer Grafik (z. B. Raspberry Pi) wählt sie selbst die kleinere Karte.

**0.9.2:** Jupiters Großer Roter Fleck steht jetzt zu jedem Datum an seiner beobachteten Stelle (Messungen 1938–2025 von JUPOS, ALPO und B. Peek; danach geschätzt).

**0.9.1:** Autorenangabe im Handbuch und im Dialog „Über Sonnensystem“: J. Michael Fried, entwickelt durch Vibe Coding mit Hilfe von Claude Code (Anthropic).

**0.9.0** (alles neu seit der letzten öffentlichen Version 0.6.2):
- **Windows-Paket:** Installer (ohne Administratorrechte) oder ZIP-Ordner.
- **Zusätzliche Physik**, je Szenario wählbar: 13 große Monde als eigene Körper, Relativität (Sonne), Abplattung (J2, J4).
- **Integratorvergleich:** Mehrschrittverfahren Adams-Bashforth 2 und 4; Diagramme wahlweise über Zeit oder Rechenaufwand (Kraftauswertungen); Drehimpulsfehler neben dem Energiefehler; Knopf „B = A, halber Schritt“ mit gemessener Ordnung; Planeten und Pluto der Läufe als astronomische Symbole in der Farbe ihrer Bahn; eigene Integratoren als Python-Datei (Menü „Integratoren“).
- **15 periodische Kometen** (Halley, Encke, Tschurjumow-Gerassimenko, Swift-Tuttle u. a.), zuschaltbar, mit Ionen- und Staubschweif in Sonnennähe.
- **Beispiel „Mondflug“:** vom Erdorbit in eine 100-km-Mondumlaufbahn.
- **Notebook-Serie „Einstieg“** (5 Notebooks, deutsch/englisch) für Studierende mit Numerik-Grundvorlesung, mit aufklappbaren Lösungen; Fassung ohne Lösungen in `notebooks/ohne_loesungen/`.

</details>

## License / Lizenz

Free software under the GNU General Public License, version 3 or later. Image and data sources are listed in the handbook, chapter 7. / Freie Software unter der GNU General Public License, Version 3 oder neuer. Bilder und Höhendaten: NASA, USGS und NOAA (gemeinfrei; Ceres und Vesta: Dawn, NASA/JPL-Caltech/UCLA/MPS/DLR/IDA), Sonne: NASA/SDO und die AIA-, EVE- und HMI-Teams, Solar System Scope (CC BY 4.0), Gaia-Sterndaten (CC BY-SA 3.0 IGO); Planetensymbole: Schrift DejaVu Sans (Bitstream-Vera-Lizenz) – Einzelheiten im Handbuch, Kapitel 7; die Quellen des HD-Pakets nennt die App im Fenster „Bildquellen“.
