"""Lädt Texturen, Sternkarte und Kleinkörper-Bahnelemente und bereitet sie für die App auf.

Ergebnis (im Projekt, damit die App offline läuft):
  data/textures/<körper>.jpg, saturn_ring_alpha.png, stars_8k.jpg, stars_16k.jpg, moons/<mond>.jpg
  data/textures/SOURCES.json   Herkunft, Urheber, Lizenz je Datei (für das Fenster „Bildquellen“)
  data/small_bodies.npz        Bahnelemente: Asteroiden mit H < 14 und alle Transneptunier
  data/satellites.json         mittlere Bahnelemente, GM und Radius der großen Monde
  data/nearby_stars.json       nahe Sterne (HYG) für die Parallaxe vor der Sternkarte

Aufruf:  .venv/bin/python tools/fetch_assets.py [--only textures|moontextures|minortextures|stars|nearstars|smallbodies|satellites|comets|hd|relief|sun|saturn]
         (hd, relief, sun, saturn: optionales HD-Paket nach data/textures/hd/ – Karten bzw. Reliefkarten, nicht im Standardlauf)
Benötigt die Extras ``assets`` (Pillow, OpenEXR, NumPy).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / "data" / "textures"
UA = {"User-Agent": "sonnensystem-lehre/0.3 (python urllib)"}

BMNG = "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-topography-bathymetry/"
BMNG_INFO = "https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry/"
BLACK_MARBLE = ("https://assets.science.nasa.gov/content/dam/science/esd/eo/images/imagerecords/144000/144898/"
                "BlackMarble_2016_3km.jpg")
BLACK_MARBLE_INFO = "https://science.nasa.gov/earth/earth-observatory/earth-at-night/maps/"
EARTH_GAMMA = 0.85            # Tageskarte etwas aufhellen (Exponent < 1)
PYVISTA_DATA = "https://github.com/pyvista/data/raw/master/Data/solar_textures/"
SSS = {"credit": "Solar System Scope (INOVE), auf Grundlage von NASA-Missionsdaten",
       "license": "CC BY 4.0", "url": "https://www.solarsystemscope.com/textures/"}

# Datei -> (Download-URL, Quelle/Urheber, Lizenz, Info-URL, maximale Breite)
TEXTURES = {
    # sun.jpg: aus der HD-Sonne verkleinert (fetch_sun → normal_sun_from_hd), damit beim Heranzoomen
    # nur die Schärfe wechselt, nicht das Aussehen
    "mercury.jpg": (PYVISTA_DATA + "mercury.jpg", SSS["credit"] + " (MESSENGER)", SSS["license"], SSS["url"], 2048),
    "venus.jpg": (PYVISTA_DATA + "venus_atmosphere.jpg", SSS["credit"] + " (Wolkendecke)", SSS["license"], SSS["url"], 2048),
    "earth.jpg": (BMNG + "july/world.topo.bathy.200407.3x5400x2700.jpg",
                  "NASA Earth Observatory – Blue Marble: Next Generation, Juli 2004, mit Relief und "
                  "Meeresboden (R. Stöckli, NASA GSFC)", "gemeinfrei (NASA)", BMNG_INFO, 4096),
    "moon.jpg": ("https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_2k.tif",
                 "NASA Goddard SVS – CGI Moon Kit, Lunar Reconnaissance Orbiter (LROC WAC)",
                 "gemeinfrei (NASA)", "https://svs.gsfc.nasa.gov/4720", 2048),
    "mars.jpg": (PYVISTA_DATA + "mars.jpg", SSS["credit"] + " (Viking, MOLA)", SSS["license"], SSS["url"], 2048),
    "jupiter.jpg": ("https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia07/pia07782/PIA07782.jpg",
                    "NASA/JPL/Space Science Institute – Cassini, PIA07782", "gemeinfrei (NASA)",
                    "https://photojournal.jpl.nasa.gov/catalog/PIA07782", 4096),
    "saturn.jpg": (PYVISTA_DATA + "saturn.jpg", SSS["credit"] + " (Cassini)", SSS["license"], SSS["url"], 2048),
    "saturn_ring_alpha.png": (PYVISTA_DATA + "saturn_ring_alpha.png", SSS["credit"] + " (Cassini)",
                              SSS["license"], SSS["url"], 2048),
    "uranus.jpg": (PYVISTA_DATA + "uranus.jpg", SSS["credit"] + " (Voyager 2)", SSS["license"], SSS["url"], 2048),
    "neptune.jpg": (PYVISTA_DATA + "neptune.jpg", SSS["credit"] + " (Voyager 2)", SSS["license"], SSS["url"], 2048),
    "pluto.jpg": (PYVISTA_DATA + "pluto.jpg", SSS["credit"] + " (New Horizons)", SSS["license"], SSS["url"], 2048),
}
# HD-Paket (optional, nicht in den App-Paketen): data/textures/hd/, als Release-Datei verteilt
# (tools/make_hd_package.py); die App lädt es bei Bedarf herunter und nimmt die Karten, wenn ein Körper groß
# im Bild ist. Nur Körper, für die es gemeinfreie Karten in Naturfarben in 8k gibt.
HD_DIR = TEX / "hd"
HD_WIDTH = 8192
HD_TEXTURES = {
    "earth.jpg": (BMNG + "july/world.topo.bathy.200407.3x21600x10800.jpg", TEXTURES["earth.jpg"][1],
                  "gemeinfrei (NASA)", BMNG_INFO),
    "moon.jpg": ("https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/lroc_color_poles_8k.tif",
                 TEXTURES["moon.jpg"][1], "gemeinfrei (NASA)", "https://svs.gsfc.nasa.gov/4720"),
}
# Weitere HD-Karten aus Kartenwerken (USGS Astrogeology, PDS): große GeoTIFF/FITS-Dateien, einmal geladen
# und zwischengespeichert (ASSET_CACHE). Datei -> (URL, normale Karte, Art, Urheber, Infoseite).
# Art "color": Helligkeit, Farbe und Sättigung an die normale Karte angeglichen (beim Umschalten kein
# Farbsprung; die Galileo-Farben sind sonst stark überhöht). "gray": Graustufenkarte, die Farbe kommt aus
# der normalen Karte. Nicht dabei: Saturn (Cassini-Karte mit großen Lücken unter dem Ringschatten). Alle Karten: 0° Länge in der Mitte, 180° am Rand, Norden oben, Osten
# rechts – geprüft gegen die normale Karte (_check_orientation), sonst Abbruch.
USGS = "https://planetarymaps.usgs.gov/mosaic/"
USGS_INFO = "https://astrogeology.usgs.gov/search/map/"
USGS_LIC = "gemeinfrei (NASA/USGS)"
HD_SURVEY = {
    "mercury.jpg": (USGS + "Mercury_MESSENGER_mosaic_global_250m_2013.tif", "mercury.jpg", "gray",
                    "NASA/JHUAPL/Carnegie Institution of Washington, USGS Astrogeology – MESSENGER MDIS "
                    "Global Mosaic 250 m", USGS_INFO + "mercury_messenger_global_mosaic_250m"),
    "mars.jpg": (USGS + "Mars_Viking_ClrMosaic_global_925m.tif", "mars.jpg", "color",
                 "NASA/JPL, USGS Astrogeology – Viking Colorized Global Mosaic",
                 USGS_INFO + "mars_viking_colorized_global_mosaic_925m"),
    "io.jpg": (USGS + "Io_GalileoSSI-Voyager_Global_Mosaic_ClrMerge_1km.tif", "moons/io.jpg", "color",
               "NASA/JPL, USGS Astrogeology – Io Galileo SSI/Voyager Global Color Merge Mosaic",
               USGS_INFO + "io_galileo_ssi_global_color_merge_mosaic_1km"),
    "europa.jpg": (USGS + "Europa_Voyager_GalileoSSI_global_mosaic_500m.tif", "moons/europa.jpg", "gray",
                   "NASA/JPL, USGS Astrogeology – Europa Voyager/Galileo SSI Global Mosaic",
                   USGS_INFO + "europa_voyager_galileo_ssi_global_mosaic_500m"),
    "ganymede.jpg": (USGS + "Ganymede_Voyager_GalileoSSI_Global_ClrMosaic_1435m.tif", "moons/ganymede.jpg", "color",
                     "NASA/JPL, USGS Astrogeology – Ganymede Voyager/Galileo SSI Color Global Mosaic",
                     USGS_INFO + "ganymede_voyager_galileo_ssi_color_global_mosaic_1_4km"),
    "callisto.jpg": (USGS + "Callisto_Voyager_GalileoSSI_global_mosaic_1km.tif", "moons/callisto.jpg", "gray",
                     "NASA/JPL, USGS Astrogeology – Callisto Voyager/Galileo SSI Global Mosaic",
                     USGS_INFO + "callisto_voyager_galileossi_global_mosaic_1km"),
    "titan.jpg": (USGS + "Titan_ISS_P19658_Mosaic_Global_4km.tif", "moons/titan.jpg", "gray",
                  "NASA/JPL/Space Science Institute, USGS Astrogeology – Titan Cassini ISS Global Mosaic "
                  "(Oberfläche bei 938 nm durch den Dunst)", USGS_INFO + "titan_cassini_iss_global_mosaic_4005m"),
}
# Karten, die trotz GeoTIFF-Angabe (−180…180°) bei 0…360° liegen: um 180° drehen. Nachgeprüft an Merkmalen:
# Europa – Krater Pwyll (271° W, 25° S) und die dunkle Rückseite; Kallisto – Valhalla (56° W, 15° N);
# Ganymed – wie die beiden (gleiches Kartenwerk); Titan – Xanadu (70–140° W), Ontario Lacus (72° S, 183° W),
# Kraken Mare (300–340° W). Io passt ohne Drehung (Pele bei 255° W).
HD_SURVEY_ROLL = {"europa.jpg": 180, "ganymede.jpg": 180, "callisto.jpg": 180, "titan.jpg": 180}
# Normale Karte ohne Merkmale (Titan: Dunsthülle) – Lage nur von Hand geprüft, siehe oben
HD_SURVEY_UNCHECKED = {"titan.jpg"}
# Titan: Oberfläche im nahen Infrarot; im sichtbaren Licht dämpft der Dunst die Kontraste
HD_SURVEY_CONTRAST = {"titan.jpg": 0.5}
# Normale Karten (im App-Paket), verkleinert aus der HD-Aufbereitung: ersetzen die NASA-3D-Karten der
# Jupitermonde (helle Füllflächen, Kallisto ohne Süden). Farbbezug bleibt die NASA-3D-Karte (_reference).
SURVEY_NORMAL = {"io.jpg": "Io", "europa.jpg": "Europa", "ganymede.jpg": "Ganymede", "callisto.jpg": "Callisto"}
SURVEY_NORMAL_WIDTH = 2048
HD_SURVEY_NOTE = {"color": "Farben an die normale Karte angeglichen",
                  "gray": "Graustufenkarte, Farbe aus der normalen Karte"}
ASSET_CACHE = Path.home() / ".cache" / "sonnensystem-assets"
NASA3D = "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master/Images%20and%20Textures/"
NASA3D_INFO = "https://github.com/nasa/NASA-3D-Resources"
# Mond (JPL-Name) -> Ordner in NASA-3D-Resources, Kartengrundlage
MOON_TEXTURES = {
    "Phobos": ("Mars - Phobos", "Viking, Mars Global Surveyor"), "Deimos": ("Mars - Deimos", "Viking"),
    "Io": ("Jupiter - Io (A)", "Voyager, Galileo"), "Europa": ("Jupiter - Europa", "Voyager, Galileo"),
    "Ganymede": ("Jupiter - Ganymede", "Voyager, Galileo"), "Callisto": ("Jupiter - Callisto", "Voyager, Galileo"),
    "Mimas": ("Saturn - Mimas", "Voyager, Cassini"), "Enceladus": ("Saturn - Enceladus", "Voyager, Cassini"),
    "Tethys": ("Saturn - Tethys", "Voyager, Cassini"), "Dione": ("Saturn - Dione", "Voyager, Cassini"),
    "Rhea": ("Saturn - Rhea", "Voyager, Cassini"), "Titan": ("Saturn - Titan", "Cassini (Dunsthülle)"),
    "Iapetus": ("Saturn - Iapetus", "Voyager, Cassini"),
    "Miranda": ("Uranus - Miranda", "Voyager 2"), "Ariel": ("Uranus - Ariel", "Voyager 2"),
    "Umbriel": ("Uranus - Umbriel", "Voyager 2"), "Titania": ("Uranus - Titania", "Voyager 2"),
    "Oberon": ("Uranus - Oberon", "Voyager 2"), "Triton": ("Neptune - Triton", "Voyager 2"),
    "Charon": ("Pluto - Charon", "New Horizons"),
}
# Voyager 2 sah bei Uranus und Neptun nur die Südhalbkugeln: schwarze, nie fotografierte Flächen
MOON_GAPS = {"Miranda", "Ariel", "Umbriel", "Titania", "Oberon", "Triton"}
# Sternkarte in zwei Größen: 16k für Grafik mit Texturen bis 16384 px (Mac, PC), 8k als Rückfall (scene.set_sky)
STARS_URL = "https://svs.gsfc.nasa.gov/vis/a000000/a004800/a004851/starmap_2020_{size}.exr"
STARS = ("stars_{size}.jpg", "NASA/Goddard Space Flight Center Scientific Visualization Studio – Deep Star Maps 2020 "
         "(Gaia DR2: ESA/Gaia/DPAC; Hipparcos-2, Tycho-2)", "gemeinfrei (NASA), Gaia-Daten: CC BY-SA 3.0 IGO",
         "https://svs.gsfc.nasa.gov/4851")
# Nachbargalaxien: fehlen in der Sternkarte (aus Sternkatalogen gebaut, nur Magellansche Wolken als
# Sterngewimmel). Fotos, Sterne darin entfernt, an die wahre Stelle gesetzt (gnomonisch, Lage aus Bezugspunkten:
# (RA h, m, s, Dec °, ′, ″) ↔ Bildpunkt (x, y) im heruntergeladenen Bild; der erste ist die Mitte) und in
# linearem Licht addiert. ``peak``: hellster Wert (linear, 0…1) auf der Karte – zum Vergleich Große
# Magellansche Wolke im Mittel 0,07, Milchstraße im Schwan 0,016; ``saturation``: Farbsättigung (1 = Foto).
GALAXIES = {
    "galaxy_m31": {
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/1/10/Andromeda_galaxy_2023.jpg/"
               "1920px-Andromeda_galaxy_2023.jpg",
        "credit": "Taavi Niittee (Wikimedia Commons)", "license": "CC0 (gemeinfrei)",
        "info": "https://commons.wikimedia.org/wiki/File:Andromeda_galaxy_2023.jpg",
        # Kern von M31, M32, M110 (Lage passt ohne Spiegelung auf 0,2 px; 8,88″/px wie im Plate-Solve)
        "points": [((0, 42, 44.3, 41, 16, 9), (958.7, 641.8)), ((0, 42, 41.8, 40, 51, 55), (874.2, 501.7)),
                   ((0, 40, 22.1, 41, 41, 7), (887.4, 878.2))],
        "radius_deg": 2.2, "peak": 0.30,
        "note": "Andromedagalaxie M31 mit M32 und M110",
    },
    "galaxy_m33": {
        "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/6/64/"
               "VST_snaps_a_very_detailed_view_of_the_Triangulum_Galaxy.jpg/"
               "1280px-VST_snaps_a_very_detailed_view_of_the_Triangulum_Galaxy.jpg",
        "credit": "ESO (VLT Survey Telescope)", "license": "CC BY 4.0",
        "info": "https://www.eso.org/public/images/eso1424a/",
        # Kern und NGC 604 (genordet, Osten links; ergibt 2,56″/px, ESO gibt etwa 68′ auf 1526 px = 2,67″/px an)
        "points": [((1, 33, 50.9, 30, 39, 36), (644.0, 782.0)), ((1, 34, 32.9, 30, 47, 0), (442.0, 598.0))],
        "radius_deg": 0.75, "peak": 0.08, "saturation": 0.35,   # H-alpha-Gebiete sonst überbetont
        "note": "Dreiecksgalaxie M33",
    },
}
SBDB = "https://ssd-api.jpl.nasa.gov/sbdb_query.api"
SB_FIELDS = ["full_name", "a", "e", "i", "om", "w", "ma", "epoch", "H", "class"]
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api"
SAT_ELEM = "https://ssd.jpl.nasa.gov/sats/elem/"
SAT_PHYS = "https://ssd.jpl.nasa.gov/sats/phys_par/"
# Monde, die die App zeigt (JPL-Name -> deutscher Name)
SATELLITES = {
    "Phobos": "Phobos", "Deimos": "Deimos",
    "Io": "Io", "Europa": "Europa", "Ganymede": "Ganymed", "Callisto": "Kallisto",
    "Janus": "Janus", "Epimetheus": "Epimetheus",          # koorbital, siehe _fit_coorbital
    "Mimas": "Mimas", "Enceladus": "Enceladus", "Tethys": "Tethys", "Dione": "Dione",
    "Rhea": "Rhea", "Titan": "Titan", "Iapetus": "Iapetus",
    "Miranda": "Miranda", "Ariel": "Ariel", "Umbriel": "Umbriel", "Titania": "Titania", "Oberon": "Oberon",
    "Triton": "Triton", "Charon": "Charon",
}


def _get(url: str, timeout: float = 300) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if data[:15].lower().startswith((b"<!doctype", b"<html")):
                raise RuntimeError(f"{url} lieferte eine HTML-Seite statt einer Datei")
            return data
        except Exception as e:                      # noqa: BLE001 – Netzwerkfehler wiederholen
            if attempt == 2:
                raise
            print(f"  Fehler ({e}), neuer Versuch …", file=sys.stderr)
            time.sleep(3)
    raise AssertionError


def _sources(folder: Path = TEX) -> dict:
    p = folder / "SOURCES.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _write_sources(src: dict, folder: Path = TEX) -> None:
    (folder / "SOURCES.json").write_text(json.dumps(src, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch_textures() -> None:
    from PIL import Image

    TEX.mkdir(parents=True, exist_ok=True)
    src = _sources()
    for name, (url, credit, lic, info, max_w) in TEXTURES.items():
        print(f"{name:24s} ← {url}")
        im = Image.open(io.BytesIO(_get(url)))
        im.load()
        if im.width > max_w:
            im = im.resize((max_w, max_w * im.height // im.width), Image.LANCZOS)
        out = TEX / name
        if name == "earth.jpg":
            lin = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
            im = Image.fromarray((np.power(lin, EARTH_GAMMA) * 255 + 0.5).astype(np.uint8))
        if name.endswith(".png"):
            im.save(out, optimize=True)
        else:
            im.convert("RGB").save(out, quality=90)
        src[name] = {"credit": credit, "license": lic, "info": info, "download": url,
                     "size": list(im.size)}
        print(f"  {im.size[0]}×{im.size[1]}, {out.stat().st_size / 1e6:.1f} MB")
    _write_sources(src)
    fetch_earth_night()


def fetch_hd() -> None:
    """HD-Karten (8192 px breit) nach data/textures/hd/ – Aufbereitung wie bei den normalen Karten."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 3e8                     # 21 600 × 10 800, bekannte NASA-Datei
    HD_DIR.mkdir(parents=True, exist_ok=True)
    src = _sources(HD_DIR)
    for name, (url, credit, lic, info) in HD_TEXTURES.items():
        print(f"hd/{name:21s} ← {url}")
        im = Image.open(io.BytesIO(_get(url, timeout=900)))
        im.load()
        im = im.convert("RGB")
        if im.width > HD_WIDTH:
            im = im.resize((HD_WIDTH, HD_WIDTH * im.height // im.width), Image.LANCZOS)
        if name == "earth.jpg":
            lin = np.asarray(im, dtype=np.float32) / 255.0
            im = Image.fromarray((np.power(lin, EARTH_GAMMA) * 255 + 0.5).astype(np.uint8))
        out = HD_DIR / name
        im.save(out, quality=90)
        src[name] = {"credit": credit, "license": lic, "info": info, "download": url, "size": list(im.size)}
        print(f"  {im.size[0]}×{im.size[1]}, {out.stat().st_size / 1e6:.1f} MB")
    _write_sources(src, HD_DIR)
    fetch_earth_night(HD_WIDTH, HD_DIR)
    fetch_hd_survey()
    fetch_saturn_hd()


def _cached(url: str) -> Path:
    """Große Rohdatei einmal laden und in ASSET_CACHE aufheben (mehrere hundert MB je Karte)."""
    import shutil

    ASSET_CACHE.mkdir(parents=True, exist_ok=True)
    path = ASSET_CACHE / urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]
    if not path.is_file():
        print(f"  lade {url}")
        part = path.with_suffix(path.suffix + ".part")
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=900) as r, \
                open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 22)
        part.rename(path)
    return path


def _highpass(gray: np.ndarray) -> np.ndarray:
    """Kanten einer Graustufenkarte (512 × 256), Pole ausgeblendet – für den Lagevergleich."""
    from PIL import Image

    small = Image.fromarray(np.nan_to_num(gray).astype(np.float32), "F").resize((512, 256), Image.BOX)
    a = np.asarray(small, dtype=np.float64)
    blur = np.asarray(small.resize((64, 32), Image.BOX).resize((512, 256), Image.BILINEAR), dtype=np.float64)
    a = (a - blur)[40:216]
    return (a - a.mean()) / (a.std() + 1e-12)


def _check_orientation(name: str, gray: np.ndarray, ref_gray: np.ndarray) -> None:
    """Liegt die HD-Karte wie die normale Karte (nicht gespiegelt, nicht verschoben)? Kreuzkorrelation der
    Kanten für alle Spiegelungen und Verschiebungen in Länge; Abbruch, wenn eine andere Lage besser passt."""
    ref = _highpass(ref_gray)
    fr = np.fft.rfft(ref, axis=1)
    scores = {}
    for label, img in (("richtig", gray), ("oben/unten", gray[::-1]), ("links/rechts", gray[:, ::-1]),
                       ("gedreht", gray[::-1, ::-1])):
        a = _highpass(np.ascontiguousarray(img))
        corr = np.fft.irfft(np.fft.rfft(a, axis=1) * np.conj(fr), n=a.shape[1], axis=1).sum(axis=0) / a.size
        shift = int(np.argmax(corr))
        scores[label] = (float(corr[shift]), shift if shift <= 256 else shift - 512)
    text = ", ".join(f"{k} {v[0]:.2f} ({v[1] * 360 / 512:+.0f}°)" for k, v in scores.items())
    print(f"  Lage: {text}")
    best = max(scores, key=lambda k: scores[k][0])
    score, shift = scores["richtig"]
    others = max(v[0] for k, v in scores.items() if k != "richtig")
    if best != "richtig" or score < 1.5 * others or abs(shift) > 3 or score < 0.05:
        raise RuntimeError(f"hd/{name}: Lage passt nicht zur normalen Karte ({text}) – Abbruch")


def fill_nodata(a: np.ndarray, nodata: np.ndarray) -> np.ndarray:
    """Lücken eines Mosaiks weich aus der Umgebung füllen (Pull-Push über eine Bildpyramide, in Länge
    periodisch). Besser als die normale Karte, deren Füllflächen (Kallisto: weiß) sonst sichtbar würden."""
    from PIL import Image

    chans = a[..., None] if a.ndim == 2 else a
    w = (~nodata).astype(np.float32)
    levels = [(chans * w[..., None], w)]
    while min(levels[-1][1].shape) > 4:                 # Pull: gewichtet verkleinern
        c, ww = levels[-1]
        h2, w2 = c.shape[0] // 2, c.shape[1] // 2
        c = c[: 2 * h2, : 2 * w2].reshape(h2, 2, w2, 2, -1).sum(axis=(1, 3))
        ww = ww[: 2 * h2, : 2 * w2].reshape(h2, 2, w2, 2).sum(axis=(1, 3))
        levels.append((c, ww))
    c, ww = levels[-1]
    est = c / np.maximum(ww, 1e-6)[..., None]
    est[ww <= 0] = (c.sum(axis=(0, 1)) / max(ww.sum(), 1e-6))
    for c, ww in reversed(levels[:-1]):                 # Push: gröbere Schätzung einsetzen, wo Daten fehlen
        up = np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(est[..., k], dtype=np.float32), "F")
                                  .resize((c.shape[1], c.shape[0]), Image.BILINEAR)) for k in range(c.shape[-1])], -1)
        own = c / np.maximum(ww, 1e-6)[..., None]
        t = np.clip(ww, 0, 1)[..., None]
        est = own * t + up * (1 - t)
    out = np.where(nodata[..., None], est, chans)
    return out[..., 0] if a.ndim == 2 else out


def _reference(ref_name: str):
    """Farb- und Lagebezug: die normale Karte – bei den Jupitermonden die ursprüngliche NASA-3D-Karte (die
    normale Karte wird dort selbst aus der HD-Aufbereitung verkleinert, SURVEY_NORMAL)."""
    from PIL import Image

    moon = next((n for f, n in SURVEY_NORMAL.items() if ref_name == f"moons/{f}"), None)
    if moon is None:
        return Image.open(TEX / ref_name).convert("RGB")
    folder = MOON_TEXTURES[moon][0]
    return Image.open(_cached(NASA3D + urllib.parse.quote(f"{folder}/{folder}.jpg"))).convert("RGB")


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def fetch_hd_survey(names: list[str] | None = None) -> None:
    """HD-Karten aus HD_SURVEY: laden, auf höchstens 8192 px verkleinern, Lage prüfen, Farbe angleichen."""
    from PIL import Image, ImageFilter

    Image.MAX_IMAGE_PIXELS = None                    # bekannte Kartenwerke bis 23 059 × 11 530
    src = _sources(HD_DIR)
    for name, (url, ref_name, kind, credit, info) in HD_SURVEY.items():
        if names and name not in names:
            continue
        print(f"hd/{name:21s} ← {url}")
        path = _cached(url)
        im = Image.open(path)
        if im.mode not in ("L", "RGB"):
            raise RuntimeError(f"{path.name}: Bildart {im.mode} nicht vorgesehen")
        w = min(HD_WIDTH, im.width)
        im = im.resize((w, w // 2), Image.LANCZOS, reducing_gap=3.0)
        a = np.roll(np.asarray(im, dtype=np.float32), HD_SURVEY_ROLL.get(name, 0) * w // 360, axis=1)
        nodata = ~np.isfinite(a) | (a <= 0) if a.ndim == 2 else (~np.isfinite(a) | (a <= 0)).all(axis=-1)
        a = np.nan_to_num(a)
        if nodata.any():                             # Saum großer Lücken: beim Verkleinern mit den Nullwerten
            from scipy.ndimage import binary_dilation, binary_opening   # verschmiert (Schatten nicht)
            big = binary_opening(nodata, iterations=4)
            nodata |= binary_dilation(big, iterations=max(3, w // 1024))
        ref_im = _reference(ref_name)
        ref = np.asarray(ref_im, dtype=np.float32)
        gray = a if a.ndim == 2 else _luma(a)
        if name not in HD_SURVEY_UNCHECKED:
            _check_orientation(name, np.where(nodata, np.nan, gray), _luma(ref))
        ref_up = np.asarray(ref_im.filter(ImageFilter.GaussianBlur(1)).resize(gray.shape[::-1], Image.BICUBIC),
                            dtype=np.float32)
        ok = ~nodata
        if kind == "gray":
            # Helligkeit aus der HD-Karte (Kontrast der Karte, mittlere Helligkeit der normalen), Farbton
            # aus der normalen Karte
            y_ref = np.maximum(_luma(ref_up), 1.0)
            y = gray * (float(np.median(y_ref[ok])) / float(np.median(gray[ok])))   # Median: Lücken der
            # normalen Karte (Kallisto: weiß) zählen kaum
            m = float(np.median(y[ok]))
            y = m + (y - m) * HD_SURVEY_CONTRAST.get(name, 1.0)
            out = ref_up * (y / y_ref)[..., None]
        else:
            out = np.empty_like(ref_up)
            for k in range(3):
                c, r = a[..., k], ref_up[..., k]
                out[..., k] = (c - c[ok].mean()) / (c[ok].std() + 1e-6) * r[ok].std() + r[ok].mean()
            # Farbton (Abstand der Kanäle von der Helligkeit): mittlerer Ton und Streuung wie in der normalen
            # Karte, Streuung höchstens gleich
            y, y_ref = _luma(out)[..., None], _luma(ref_up)[..., None]
            ch, ch_ref = (out - y)[ok], (ref_up - y_ref)[ok]
            k = min(1.0, float(np.sqrt(ch_ref.var(axis=0).sum() / (ch.var(axis=0).sum() + 1e-6))))
            out = y + ch_ref.mean(axis=0) + (out - y - ch.mean(axis=0)) * k
        if nodata.any():                             # Lücken der Mosaike: aus der Umgebung
            out = fill_nodata(out, nodata)
        img = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))
        target = HD_DIR / name
        img.save(target, quality=90)
        src[name] = {"credit": credit, "license": USGS_LIC,
                     "info": info, "download": url, "size": list(img.size), "note": HD_SURVEY_NOTE[kind]}
        print(f"  {img.size[0]}×{img.size[1]}, {target.stat().st_size / 1e6:.1f} MB, Lücken {nodata.mean():.1%}")
        _write_sources(src, HD_DIR)
        if name in SURVEY_NORMAL:                    # normale Karte im App-Paket
            small = img.resize((SURVEY_NORMAL_WIDTH, SURVEY_NORMAL_WIDTH // 2), Image.LANCZOS)
            key = f"moons/{name}"
            small.save(TEX / key, quality=90)
            main = _sources()
            main[key] = {**src[name], "size": list(small.size),
                         "note": HD_SURVEY_NOTE[kind] + " (NASA 3D Resources); verkleinert"}
            _write_sources(main)
            print(f"  {key}: {small.size[0]}×{small.size[1]}")


# Saturn-HD: Grundlage ist die normale Karte (Solar System Scope; deren Quelle sperrt automatische Downloads,
# eine größere Fassung gibt es so nicht), auf 8192 px vergrößert. Am Nordpol setzen wir die Cassini-Aufnahme
# PIA21611 ein (linke Hälfte: Juni 2013, Weitwinkelkamera RGB, polarstereografisch, ≈ 25 km/Bildpunkt) – das
# Sechseck dort etwa siebenmal schärfer. Lage am Sechseck der normalen Karte ausgerichtet (Form der blauen
# Fläche, SATURN_POLE_MIN_CORR), damit es beim Umschalten nicht springt; die Wolken der normalen Karte sind
# nachgezeichnet und passen nicht Punkt für Punkt. Die Drehung ist nur bis auf 60° bestimmt (Sechseck); die
# Spiegelung folgt der Geometrie: von Norden gesehen wächst die Ostlänge gegen den Uhrzeigersinn.
# Abbildung: Punkt mit Polabstand c und Länge λ liegt im Bild bei Mitte + s·2·tan(c/2)·(cos(λ+θ), −sin(λ+θ)).
SATURN_POLE = {
    "url": "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia21/pia21611/PIA21611.tif",
    "info": "https://photojournal.jpl.nasa.gov/catalog/PIA21611",
    "credit": "NASA/JPL-Caltech/Space Science Institute/Hampton University – Cassini ISS, PIA21611 (Juni 2013)",
    "panel": (0, 0, 1022, 1024),          # linke Hälfte ohne den schwarzen Trennstrich
    "center": (513.5, 511.5), "scale": 1960.0, "rotation": 143.75,
    "blend": (13.5, 15.0),                 # Polabstand [°]: bis hier Cassini, dann weich in die normale Karte
}
SATURN_POLE_MIN_CORR = 0.6


def _bilinear(img: np.ndarray, yy: np.ndarray, xx: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    x0 = np.clip(np.floor(xx).astype(int), 0, w - 2)
    y0 = np.clip(np.floor(yy).astype(int), 0, h - 2)
    fx = np.clip(xx - x0, 0.0, 1.0)
    fy = np.clip(yy - y0, 0.0, 1.0)
    if img.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    top = img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx
    bottom = img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + bottom * fy


def _blur(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gauß-Weichzeichner je Kanal (nur NumPy, Rand fortgesetzt)."""
    k = np.exp(-0.5 * (np.arange(-int(3 * sigma), int(3 * sigma) + 1) / sigma) ** 2)
    k /= k.sum()
    pad = len(k) // 2
    out = np.pad(img, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    out = sum(w * out[i:i + img.shape[0]] for i, w in enumerate(k))
    return sum(w * out[:, i:i + img.shape[1]] for i, w in enumerate(k))


def _sqrtm(c: np.ndarray) -> np.ndarray:
    w, v = np.linalg.eigh(c)
    return (v * np.sqrt(np.clip(w, 1e-12, None))) @ v.T


def color_transfer(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Matrix T (3 × 3) mit T·Cov(src)·Tᵀ = Cov(dst), der kleinsten Farbverschiebung (Monge-Kantorovich)."""
    cs, cd = np.cov(src.T), np.cov(dst.T)
    rs = _sqrtm(cs)
    irs = np.linalg.inv(rs)
    return irs @ _sqrtm(rs @ cd @ rs) @ irs


def polar_to_panel(colat_deg: np.ndarray, lon_deg: np.ndarray, pole: dict = SATURN_POLE) -> tuple[np.ndarray, np.ndarray]:
    """Bildpunkt (Zeile, Spalte) im Cassini-Teilbild zu Polabstand und Ostlänge (Grad)."""
    rs = pole["scale"] * 2.0 * np.tan(np.radians(colat_deg) / 2.0)
    a = np.radians(lon_deg + pole["rotation"])
    return pole["center"][1] - rs * np.sin(a), pole["center"][0] + rs * np.cos(a)


def _map_pole(base: np.ndarray, colat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Normale Karte (H × W × 3, 0° Länge in der Mitte) an Polabstand/Länge abtasten."""
    h, w = base.shape[:2]
    return _bilinear(base, colat / 180.0 * h - 0.5, ((lon + 180.0) / 360.0 % 1.0) * w - 0.5)


def saturn_pole_corr(base: np.ndarray, panel: np.ndarray, pole: dict = SATURN_POLE, n: int = 240) -> float:
    """Wie gut passt die blaue Sechseckfläche des Cassini-Bilds auf die der normalen Karte (Korrelation)?"""
    cmax = pole["blend"][1]
    g = np.linspace(-1.0, 1.0, n)
    x, y = np.meshgrid(g, g)
    colat, lon = np.hypot(x, y) * cmax, np.degrees(np.arctan2(y, x))
    inside = colat < cmax
    def blue(rgb):
        b = (rgb[..., 2] - rgb[..., 0])[inside]
        return (b - b.mean()) / (b.std() + 1e-12)
    from PIL import Image, ImageFilter
    soft = np.asarray(Image.fromarray(panel.astype(np.uint8)).filter(ImageFilter.GaussianBlur(4)), dtype=np.float64)
    return float((blue(_map_pole(base, colat, lon)) * blue(_bilinear(soft, *polar_to_panel(colat, lon, pole)))).mean())


def saturn_hd_map(base: np.ndarray, panel: np.ndarray, width: int = HD_WIDTH, pole: dict = SATURN_POLE) -> np.ndarray:
    """HD-Karte: normale Karte vergrößert, Nordpolkappe aus dem Cassini-Bild (Farben an die Karte angeglichen)."""
    from PIL import Image
    big = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((width, width // 2), Image.LANCZOS),
                     dtype=np.float64)
    c0, c1 = pole["blend"]
    rows = int(math.ceil(c1 / 180.0 * (width // 2))) + 1
    colat = (np.arange(rows) + 0.5) / (width // 2) * 180.0
    lon = (np.arange(width) + 0.5) / width * 360.0 - 180.0
    cc, ll = np.meshgrid(colat, lon, indexing="ij")
    cap = _bilinear(panel.astype(np.float64), *polar_to_panel(cc, ll, pole))
    under = big[:rows]
    # Farben angleichen: lineare Farbübertragung, die Mittelwert und Kovarianz der Farben (geglättetes
    # Cassini-Bild) auf die der normalen Karte abbildet (Monge-Kantorovich). Cassini zeigt das Sechseck türkis
    # und die Umgebung gelbgrün, die Karte blau und beige; je Kanal getrennt angeglichen wurde die Umgebung
    # violett, eine Regression auf die unscharfe Karte nahm den Kontrast.
    ref = cc < c0
    soft = _bilinear(_blur(panel.astype(np.float64), 6.0), *polar_to_panel(cc, ll, pole))[ref]
    t = color_transfer(soft, under[ref])
    mean = soft.mean(axis=0)
    cap = (cap - mean) @ t.T + under[ref].mean(axis=0)
    t = np.clip((cc - c0) / (c1 - c0), 0.0, 1.0)[..., None]
    w = 1.0 - t * t * (3.0 - 2.0 * t)
    big[:rows] = w * cap + (1.0 - w) * under
    return np.clip(big + 0.5, 0, 255).astype(np.uint8)


def fetch_saturn_hd() -> None:
    from PIL import Image

    HD_DIR.mkdir(parents=True, exist_ok=True)
    base = np.asarray(Image.open(TEX / "saturn.jpg").convert("RGB"), dtype=np.float64)
    panel = np.asarray(Image.open(_cached(SATURN_POLE["url"])).convert("RGB").crop(SATURN_POLE["panel"]),
                       dtype=np.float64)
    corr = saturn_pole_corr(base, panel)
    print(f"hd/saturn.jpg: Sechseck-Korrelation {corr:.3f}")
    if corr < SATURN_POLE_MIN_CORR:
        raise RuntimeError("Cassini-Polbild passt nicht zur normalen Saturnkarte (Datei geändert?)")
    img = Image.fromarray(saturn_hd_map(base, panel))
    out = HD_DIR / "saturn.jpg"
    img.save(out, quality=90)
    src = _sources(HD_DIR)
    normal = _sources()["saturn.jpg"]
    src["saturn.jpg"] = {"credit": f"{normal['credit']}; Nordpol: {SATURN_POLE['credit']}",
                         "license": f"{normal['license']}; Nordpol gemeinfrei (NASA)", "info": SATURN_POLE["info"],
                         "download": SATURN_POLE["url"], "size": list(img.size),
                         "note": "normale Karte vergrößert, Nordpolkappe (bis 15°) aus der Cassini-Aufnahme, "
                                 "Farben angeglichen"}
    _write_sources(src, HD_DIR)
    print(f"  {img.size[0]}×{img.size[1]}, {out.stat().st_size / 1e6:.1f} MB")


def _read_lola(data: bytes) -> np.ndarray:
    """LOLA-Höhen (Float-TIFF, km über 1737,4 km), Zeile 0 = Norden, Spalte 0 = 180° W."""
    from PIL import Image

    return np.asarray(Image.open(io.BytesIO(data)), dtype=np.float64)[::-1]


def _read_mola(data: bytes) -> np.ndarray:
    """MOLA-MEGDR (PDS, 16 bit MSB, m über 3396 km), Zeile 0 = Norden, Spalte 0 = 0° O."""
    h = np.frombuffer(data, dtype=">i2").reshape(2880, 5760).astype(np.float64) / 1000.0
    return np.roll(h[::-1], 2880, axis=1)


def _read_etopo(data: bytes) -> np.ndarray:
    """ETOPO 2022 über OpenDAP (XDR: Länge zweimal, dann Float32 MSB), Zeile 0 = Süden, Spalte 0 = 180° W.
    Meere glatt (Wasseroberfläche), Land in km."""
    raw = data[data.index(b"Data:\n") + 6:]
    n = int(np.frombuffer(raw[:4], dtype=">u4")[0])
    h = np.frombuffer(raw[8:8 + 4 * n], dtype=">f4").astype(np.float64).reshape(RELIEF_EARTH_SHAPE) / 1000.0
    return np.maximum(h, 0.0)


ETOPO = ("https://www.ngdc.noaa.gov/thredds/dodsC/global/ETOPO2022/60s/60s_surface_elev_netcdf/"
         "ETOPO_2022_v1_60s_N90W180_surface.nc")
RELIEF_EARTH_SHAPE = (2700, 5400)                    # jeder 4. Wert des 1′-Gitters (Server dünnt aus)
# Höhendaten -> Reliefkarte (Normal-Map) für das HD-Paket. Datei -> (URL, Leser, Radius km, Überhöhung,
# Quelle, Info). Die Überhöhung macht das Relief aus der Ferne sichtbar; sie steht im Fenster „Bildquellen“.
RELIEF = {
    "moon_relief.jpg": ("https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/ldem_16.tif", _read_lola, 1737.4, 2.0,
                        "NASA Goddard SVS – CGI Moon Kit, Höhenmodell LRO LOLA (16 Punkte/Grad)",
                        "https://svs.gsfc.nasa.gov/4720"),
    "mars_relief.jpg": ("https://pds-geosciences.wustl.edu/mgs/mgs-m-mola-5-megdr-l3-v1/mgsl_300x/meg016/"
                        "megt90n000eb.img", _read_mola, 3396.0, 3.0,
                        "NASA PDS – Mars Global Surveyor MOLA, Höhenmodell MEGDR (16 Punkte/Grad)",
                        "https://pds-geosciences.wustl.edu/missions/mgs/megdr.html"),
    "earth_relief.jpg": (ETOPO + ".dods?z.z[0:4:10799][0:4:21599]", _read_etopo, 6371.0, 6.0,
                         "NOAA NCEI – ETOPO 2022 (60″, jeder 4. Wert), Landrelief; Meere glatt",
                         "https://www.ncei.noaa.gov/products/etopo-global-relief-model"),
}


def relief_normals(h: np.ndarray, radius_km: float, exaggeration: float) -> np.ndarray:
    """Normal-Map aus einer Höhenkarte (km; Zeile 0 = Süden, Spalte 0 = 180° W, gleichabständig).

    Ergebnis RGB (uint8): Kartennormale im lokalen System (Osten, Norden, oben), (n + 1)/2 · 255 –
    dieselbe Abbildung wie die Farbkarten, die App dreht sie im Shader auf die Kugel (scene.py)."""
    ny, nx = h.shape
    lat = np.deg2rad(-90 + (np.arange(ny) + 0.5) * 180 / ny)[:, None]
    dh_dlon = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) / (2 * 2 * np.pi / nx)
    dh_dlat = np.gradient(h, np.pi / ny, axis=0)
    gx = exaggeration * dh_dlon / (radius_km * np.maximum(np.cos(lat), 0.02))
    gy = exaggeration * dh_dlat / radius_km
    n = np.dstack([-gx, -gy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.round((n + 1.0) * 127.5).astype(np.uint8)


# ------------------------------------------------------------------ HD-Sonne (SDO)
# Vier Kontinuumsbilder von SDO/HMI im Abstand einer Viertelrotation (je 6,8 Tage): Jede Länge ist einmal
# fast von vorn gesehen. Daraus eine Karte im körperfesten IAU-System der App (orientation.py), die
# Randverdunkelung je Bild herausgerechnet (die App setzt sie im Shader wieder dazu). Protuberanzen: Rand
# einer Aufnahme in der Helium-Linie 304 Å (SDO/AIA), Momentaufnahme. Granulation: berechnetes Modell
# (in SDO-Bildern nur 1–2 Bildpunkte groß), als nahtlose Kachel.
SDO = "https://sdo.gsfc.nasa.gov/assets/img/browse/"
SDO_CREDIT = "Courtesy of NASA/SDO and the AIA, EVE, and HMI science teams"
SDO_INFO = "https://sdo.gsfc.nasa.gov/data/rules.php"
SUN_HMI = ["2026/11/14/20261114_130000_4096_HMIIC.jpg", "2026/11/21/20261121_084500_4096_HMIIC.jpg",
           "2026/11/28/20261128_040000_4096_HMIIC.jpg", "2026/12/05/20261205_000000_4096_HMIIC.jpg"]
SUN_AIA = "2026/12/05/20261205_000830_4096_0304.jpg"
SUN_COLOR = np.array([250.0, 150.0, 48.0])        # Scheibenmitte, wie die normale Karte (Mittel 241/136/40)
SUN_SPOT_GAMMA = np.array([0.8, 1.1, 1.4])         # Flecken kühler: Blau/Grün fallen schneller ab als Rot
SUN_PROM_EXTENT = 1.25                             # Saum bis 1,25 Sonnenradien (Bildrand der AIA-Aufnahme)


def _sdo_jd(name: str) -> float:
    """Julianisches Datum (TT, genähert) aus dem SDO-Dateinamen JJJJMMTT_hhmmss_…"""
    from datetime import datetime, timezone
    t = datetime.strptime(name.rsplit("/", 1)[-1][:15], "%Y%m%d_%H%M%S").replace(tzinfo=timezone.utc)
    return 2440587.5 + (t.timestamp() + 69.2) / 86400.0


def _earth_from_sun(jd: float) -> np.ndarray:
    """Richtung Sonne → Erde (≈ SDO) in der Ekliptik J2000; Sonnenlänge nach Meeus (genau auf 0,01°)."""
    n = jd - 2451545.0
    g = math.radians(357.528 + 0.9856003 * n)
    lam = 280.460 + 0.9856474 * n + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)
    lam = math.radians(lam - 0.013969 * n / 365.25 + 180.0)          # Ekliptik des Datums → J2000
    return np.array([math.cos(lam), math.sin(lam), 0.0])


def sdo_disc(lum: np.ndarray) -> tuple[float, float, float]:
    """Mittelpunkt und Radius (Bildpunkte) der Sonnenscheibe; die Beschriftung unten links zählt nicht."""
    m = lum > 0.25 * np.percentile(lum, 99)
    m[int(0.93 * m.shape[0]):, :int(0.2 * m.shape[1])] = False
    ys, xs = np.nonzero(m)
    return float(xs.mean()), float(ys.mean()), math.sqrt(m.sum() / math.pi)


def sun_view(jd: float, width: int):
    """Für eine Karte (Zeile 0 = Norden, Spalte 0 = 180° W): Lage jedes Kartenpunkts auf dem Bild der
    Sonne, wie SDO sie zur Zeit ``jd`` sieht – (rechts, oben) in Sonnenradien, dazu μ = cos(Blickwinkel).
    Bildachsen: Sonnennorden oben (SDO-Vorschaubilder sind so gedreht), Westen rechts."""
    from sonnensystem_app.orientation import body_rotation
    rot = body_rotation("Sun", jd)
    o = _earth_from_sun(jd)
    up = rot[:, 2] - rot[:, 2].dot(o) * o
    up /= np.linalg.norm(up)
    right = np.cross(up, o)
    h = width // 2
    lon = np.deg2rad(-180 + (np.arange(width) + 0.5) * 360 / width)
    lat = np.deg2rad(90 - (np.arange(h) + 0.5) * 180 / h)
    v = np.stack(np.broadcast_arrays(np.cos(lat)[:, None] * np.cos(lon), np.cos(lat)[:, None] * np.sin(lon),
                                     np.sin(lat)[:, None]), -1) @ rot.T
    return v @ right, v @ up, v @ o


def sun_flat_map(images: list[tuple[np.ndarray, float]], width: int) -> np.ndarray:
    """Helligkeitskarte ohne Randverdunkelung (ruhige Photosphäre = 1) aus (Bild, jd)-Paaren."""
    from scipy.ndimage import map_coordinates
    acc = np.zeros((width // 2, width))
    wsum = np.zeros_like(acc)
    mu_max = np.zeros_like(acc)
    for img, jd in images:
        lum = img.astype(np.float64).mean(axis=2) if img.ndim == 3 else img.astype(np.float64)
        cx, cy, r = sdo_disc(lum)
        x, y, mu = sun_view(jd, width)
        val = map_coordinates(lum, [cy - r * y, cx + r * x], order=1, mode="constant")
        ok = mu > 0.05
        edges = np.linspace(0.05, 1.0, 121)
        k = np.digitize(mu, edges)
        mids = 0.5 * (edges[:-1] + edges[1:])
        prof = np.array([np.median(val[ok & (k == i + 1)]) if (ok & (k == i + 1)).any() else np.nan
                         for i in range(len(mids))])
        good = ~np.isnan(prof)
        flat = val / np.interp(np.clip(mu, 0.05, 1.0), mids[good], prof[good])   # Randverdunkelung heraus
        w = np.where(ok, np.clip(mu, 0, 1) ** 8, 0.0)                            # je Stelle das beste Bild
        acc += w * flat
        wsum += w
        mu_max = np.maximum(mu_max, mu)
    flat = np.where(wsum > 1e-9, acc / np.maximum(wsum, 1e-12), 1.0)
    conf = np.clip((mu_max - 0.2) / 0.4, 0, 1) ** 2          # nur streifend gesehen (Pole): ruhig lassen
    return 1.0 + conf * (flat - 1.0)


def sun_colorize(flat: np.ndarray) -> np.ndarray:
    """Helligkeit → Farbe der App-Sonne; Flecken rötlich-dunkel."""
    f = np.clip(flat, 0.0, 1.3)[..., None]
    return np.clip(SUN_COLOR * f ** SUN_SPOT_GAMMA, 0, 255).astype(np.uint8)


def granulation_tile(n: int = 2048, cells: int = 3600, seed: int = 7) -> np.ndarray:
    """Nahtlose Granulationskachel (Modell): helle, unregelmäßig runde Zellen (gerütteltes Gitter,
    Koordinaten leicht verbogen), zum Rand weich dunkler, schmale dunkle Zwischenräume; Zellen
    verschieden hell. Mittelwert 128 (die App rechnet Kachel/128 − 1)."""
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(seed)
    k = int(round(math.sqrt(cells)))
    spacing = n / k
    gy, gx = np.mgrid[0:k, 0:k]
    pts = (np.c_[gx.ravel(), gy.ravel()] + 0.5 + rng.uniform(-0.42, 0.42, (k * k, 2))) * spacing % n
    tree = cKDTree(pts, boxsize=n)
    yy, xx = np.mgrid[0:n, 0:n] + 0.5
    warp = [gaussian_filter(rng.normal(0, 1, (n, n)), 0.35 * spacing, mode="wrap") for _ in range(2)]
    warp = [w / w.std() * 0.22 * spacing for w in warp]
    q = np.c_[((xx + warp[0]) % n).ravel(), ((yy + warp[1]) % n).ravel()]
    d, idx = tree.query(q, k=2)
    f1, f2 = d[:, 0].reshape(n, n), d[:, 1].reshape(n, n)
    edge = np.clip(1.0 - f1 / np.maximum(f2, 1e-9), 0, 1)        # 1 in der Zellmitte, 0 am Zwischenraum
    g = edge ** 0.5 * (1.0 + 0.2 * rng.normal(0, 1, k * k)[idx[:, 0]].reshape(n, n))
    g = gaussian_filter(g, 2.5, mode="wrap")
    g = (g - g.mean()) / g.std()
    return np.clip(128 + 40 * g, 0, 255).astype(np.uint8)


def prominence_ring(img: np.ndarray, extent: float = SUN_PROM_EXTENT, size: int = 2048) -> np.ndarray:
    """RGBA-Bild des Saums um die Sonne aus einer AIA-304-Aufnahme: Bildmitte = Sonnenmitte, Kante =
    ``extent`` Radien; innerhalb der Scheibe durchsichtig, außerhalb Deckkraft nach Helligkeit."""
    from scipy.ndimage import map_coordinates
    a = img.astype(np.float64)
    lum = a.mean(axis=2)
    lum[int(0.95 * lum.shape[0]):, :] = 0.0                       # Beschriftung am unteren Rand
    cy0, cx0 = (np.array(lum.shape) - 1) / 2
    yy, xx = np.indices(lum.shape)
    rr = np.hypot(xx - cx0, yy - cy0).astype(int)
    prof = np.bincount(rr.ravel(), lum.ravel()) / np.maximum(np.bincount(rr.ravel()), 1)
    lo = int(0.3 * len(prof))
    r_sun = lo + int(np.argmin(np.diff(prof[lo:int(0.7 * min(lum.shape))])))   # steilster Abfall = Rand
    t = (np.arange(size) + 0.5) / size * 2 - 1
    gx, gy = np.meshgrid(t, t)
    rad = np.hypot(gx, gy) * extent
    sx, sy = cx0 + gx * extent * r_sun, cy0 + gy * extent * r_sun
    rgb = np.stack([map_coordinates(a[..., c], [sy, sx], order=1, mode="constant") for c in range(3)], -1)
    l = np.clip(rgb.max(axis=2) / 255.0, 0, 1)
    alpha = np.clip((l - 0.04) / 0.5, 0, 1) ** 0.8
    alpha *= np.clip((rad - 1.0) / 0.01, 0, 1)                      # Scheibe selbst frei lassen
    alpha *= np.clip((extent - rad) / 0.05, 0, 1)                   # zum Rand hin ausblenden
    alpha[(sy >= int(0.95 * lum.shape[0]))] = 0.0
    rgb[alpha <= 0] = 0                                            # klein im PNG
    return np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)


def normal_sun_from_hd(width: int = 2048) -> None:
    """Normale Sonnenkarte (data/textures/sun.jpg) = HD-Sonne verkleinert, Quellenangabe übernommen."""
    from PIL import Image
    im = Image.open(HD_DIR / "sun.jpg").convert("RGB")
    im = im.resize((width, width * im.height // im.width), Image.LANCZOS)
    im.save(TEX / "sun.jpg", quality=90)
    src = _sources()
    src["sun.jpg"] = dict(_sources(HD_DIR)["sun.jpg"], size=list(im.size))
    _write_sources(src)


def fetch_sun(width: int = HD_WIDTH) -> None:
    """HD-Sonne: sun.jpg (Karte), sun_granulation.png (Modellkachel), sun_prominences.png (Saum)."""
    from PIL import Image

    HD_DIR.mkdir(parents=True, exist_ok=True)
    src = _sources(HD_DIR)
    images = []
    for path in SUN_HMI:
        print(f"hd/sun.jpg ← {SDO + path}")
        images.append((np.asarray(Image.open(io.BytesIO(_get(SDO + path))).convert("RGB")), _sdo_jd(path)))
    flat = sun_flat_map(images, width)
    Image.fromarray(sun_colorize(flat)).save(HD_DIR / "sun.jpg", quality=92)
    dates = ", ".join(f"{p[11:15]}-{p[15:17]}-{p[17:19]}" for p in SUN_HMI)
    src["sun.jpg"] = {"credit": "NASA/SDO, HMI-Kontinuum (" + SDO_CREDIT + ")", "license": "frei (NASA/SDO)",
                      "info": SDO_INFO, "download": SDO + SUN_HMI[-1], "size": [width, width // 2],
                      "note": f"aus vier Aufnahmen ({dates}) zusammengesetzt, Randverdunkelung herausgerechnet, "
                              "eingefärbt wie die normale Karte"}
    Image.fromarray(granulation_tile(), "L").save(HD_DIR / "sun_granulation.png", optimize=True)
    src["sun_granulation.png"] = {"credit": "berechnet (Modell, kein Foto)", "license": "GPL-3.0-or-later",
                                  "info": "tools/fetch_assets.py: granulation_tile", "download": "",
                                  "size": [2048, 2048],
                                  "note": "Granulation als Modell: Zellen von etwa 1300 km, nahtlose Kachel"}
    print(f"hd/sun_prominences.png ← {SDO + SUN_AIA}")
    aia = np.asarray(Image.open(io.BytesIO(_get(SDO + SUN_AIA))).convert("RGB"))
    Image.fromarray(prominence_ring(aia), "RGBA").save(HD_DIR / "sun_prominences.png", optimize=True)
    src["sun_prominences.png"] = {"credit": "NASA/SDO, AIA 304 Å (" + SDO_CREDIT + ")", "license": "frei (NASA/SDO)",
                                  "info": SDO_INFO, "download": SDO + SUN_AIA, "size": [2048, 2048],
                                  "note": "Protuberanzen am Sonnenrand, Momentaufnahme vom 2026-12-05"}
    _write_sources(src, HD_DIR)
    normal_sun_from_hd()
    for f in ("sun.jpg", "sun_granulation.png", "sun_prominences.png"):
        print(f"  {f}: {(HD_DIR / f).stat().st_size / 1e6:.1f} MB")


def fetch_relief(files: list[str] | None = None) -> None:
    """Reliefkarten für das HD-Paket (data/textures/hd/<körper>_relief.jpg); ``files``: nur diese."""
    from PIL import Image

    HD_DIR.mkdir(parents=True, exist_ok=True)
    src = _sources(HD_DIR)
    for name, (url, reader, radius, exaggeration, credit, info) in RELIEF.items():
        if files and name not in files:
            continue
        print(f"hd/{name:21s} ← {url}")
        h = reader(_get(url, timeout=900))
        out = HD_DIR / name
        # JPEG ohne Farbunterabtastung: ein Drittel der PNG-Größe, Richtungsfehler im Mittel unter 2°
        Image.fromarray(relief_normals(h, radius, exaggeration)[::-1], "RGB").save(out, quality=92, subsampling=0)
        src[name] = {"credit": credit, "license": "gemeinfrei (NASA)" if "NASA" in credit else "gemeinfrei (NOAA)",
                     "info": info, "download": url, "size": [h.shape[1], h.shape[0]],
                     "note": f"Reliefkarte (Normal-Map) aus Höhendaten, {exaggeration:g}-fach überhöht"}
        print(f"  {h.shape[1]}×{h.shape[0]}, Höhen {h.min():.1f} … {h.max():.1f} km, {out.stat().st_size / 1e6:.1f} MB")
    _write_sources(src, HD_DIR)


def fetch_earth_night(width: int = 4096, folder: Path = TEX) -> None:
    """Stadtlichter aus der Black Marble 2016: Die Karte zeigt auch mondbeschienenes Land
    (bläulich, B > R); übrig bleiben nur die gelblichen Lichter (R deutlich über B).
    Ergebnis: RGBA-PNG, warmes Licht, Alpha = Helligkeit."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 2e8                     # 13 500 × 6 750, bekannte NASA-Datei
    print(f"earth_night.png          ← {BLACK_MARBLE}")
    im = Image.open(io.BytesIO(_get(BLACK_MARBLE, timeout=900))).convert("RGB")
    im = im.resize((width, width // 2), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32)
    light = np.clip((a[..., 0] - 0.75 * a[..., 2] - 5.0) / 120.0, 0.0, 1.0) ** 0.7
    warm = np.array([255, 214, 150], dtype=np.float32)
    rgba = np.dstack([np.broadcast_to(warm, a.shape), light * 255]).astype(np.uint8)
    out = folder / "earth_night.png"
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)
    src = _sources(folder)
    src["earth_night.png"] = {"credit": "NASA Earth Observatory – Black Marble 2016 (Suomi NPP VIIRS, M. Román u. a.)",
                              "license": "gemeinfrei (NASA)", "info": BLACK_MARBLE_INFO, "download": BLACK_MARBLE,
                              "size": [width, width // 2],
                              "note": "nur die Lichter (mondbeschienene Flächen entfernt), warm eingefärbt"}
    _write_sources(src, folder)
    print(f"  {out.stat().st_size / 1e6:.1f} MB")


def _fill_gaps(rgb: np.ndarray) -> np.ndarray:
    """Nie fotografierte (schwarze) Gebiete mit einem gedämpften Mittelton der Karte füllen,
    weich überblendet – so bleibt sichtbar, dass dort keine Bilder existieren."""
    from PIL import Image, ImageFilter

    a = rgb.astype(np.float32)
    gap = a.max(axis=2) < 8
    if not gap.any() or gap.all():
        return rgb
    fill = a[~gap].mean(axis=0) * 0.6
    mask = Image.fromarray((gap * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))
    w = np.asarray(mask, dtype=np.float32)[..., None] / 255.0
    return (a * (1 - w) + fill * w).clip(0, 255).astype(np.uint8)


def fetch_moon_textures() -> None:
    from PIL import Image

    out_dir = TEX / "moons"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = _sources()
    for name, (folder, basis) in MOON_TEXTURES.items():
        if f"{name.lower()}.jpg" in SURVEY_NORMAL:      # Jupitermonde: aus USGS-Mosaiken (fetch_hd_survey)
            continue
        url = NASA3D + urllib.parse.quote(f"{folder}/{folder}.jpg")
        print(f"moons/{name.lower()}.jpg ← {folder}")
        im = Image.open(io.BytesIO(_get(url))).convert("RGB")
        rgb = np.asarray(im)
        note = None
        if name in MOON_GAPS:
            rgb = _fill_gaps(rgb)
            note = "Nicht fotografierte Gebiete (Voyager 2 sah nur die Südhalbkugel) einheitlich gefüllt"
        out = out_dir / f"{name.lower()}.jpg"
        Image.fromarray(rgb).save(out, quality=90)
        key = f"moons/{name.lower()}.jpg"
        src[key] = {"credit": f"NASA 3D Resources – Kartengrundlage {basis} (NASA/JPL, USGS)",
                    "license": "gemeinfrei (NASA)", "info": NASA3D_INFO, "download": url,
                    "size": [im.width, im.height], **({"note": note} if note else {})}
    _write_sources(src)


# Aufbereitung je Kartengröße: (Belichtung, Farbverstärkung, Weichzeichnung der Lichthöfe in Pixeln).
# 16k abgestimmt auf das Aussehen der 8k-Karte (gemessen auf 8k gemittelt): Die 16k-EXR hat linear
# 0,43-mal so viel Licht je Fläche → Belichtung ×2,3; ihre Sterne sind schärfer, die farbigen Lichthöfe
# verwischen bei der Umrechnung weniger mit dem weißen Kern → Farbverstärkung 1,5 statt 3 (mittlere
# Farbabweichung heller Sterne dann 8 von 255, Helligkeitsperzentile 90/99 % gleich).
STAR_SETTINGS = {"8k": (2.5, 3.0, 2.5), "16k": (5.75, 1.5, 5.0)}


def fetch_stars(size: str = "8k", exr: Path | None = None) -> None:
    """Sternkarte ``size`` (8k/16k; OpenEXR, linear, Halbgenauigkeit) → sRGB-JPG mit Belichtung und
    verstärkten Sternfarben nach ``STAR_SETTINGS`` (siehe ``skymap.enhance_colors``).
    ``exr``: schon heruntergeladene Datei statt Download."""
    url, name = STARS_URL.format(size=size), STARS[0].format(size=size)
    exposure, saturation, core_sigma = STAR_SETTINGS[size]
    import OpenEXR
    from PIL import Image

    TEX.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(exr) if exr else Path(tmp) / "stars.exr"
        if not exr:
            print(f"Sternkarte ← {url} (8k ≈ 125 MB, 16k ≈ 445 MB)")
            path.write_bytes(_get(url, timeout=3600))
        with OpenEXR.File(str(path)) as f:
            ch = f.channels()
            if "RGB" in ch:
                rgb = np.asarray(ch["RGB"].pixels, dtype=np.float32)
            else:
                rgb = np.stack([np.asarray(ch[c].pixels, dtype=np.float32) for c in ("R", "G", "B")], axis=-1)
    lin = np.clip(rgb * exposure, 0.0, None)
    lin /= np.maximum(lin.max(axis=-1, keepdims=True), 1.0)       # übersteuert: Farbton erhalten, nicht weiß
    srgb = np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(lin, 1 / 2.4) - 0.055)
    sys.path.insert(0, str(ROOT / "src"))
    from sonnensystem_app.skymap import enhance_colors, to_skybox

    print("  Umrechnung RA/Dec → Ekliptik (vtkSkybox) …")
    sky = to_skybox((srgb * 255 + 0.5).astype(np.uint8))
    sky = enhance_colors(sky, saturation=saturation, core_sigma=core_sigma)
    gal_src = add_galaxies(sky)
    img = Image.fromarray(sky, "RGB")
    out = TEX / name
    img.save(out, quality=90, subsampling=0)                     # 4:4:4 – sonst verwischen Sternfarben
    src = _sources()
    src[name] = {"credit": STARS[1], "license": STARS[2], "info": STARS[3], "download": url,
                     "size": list(img.size), "note": f"Belichtung ×{exposure}, sRGB, Sternfarben ×{saturation}, Lichthöfe {core_sigma} px; aus der Plattkarte in ICRF/J2000 "
                                                     "ins Ekliptiksystem J2000 umgerechnet (Abbildung von vtkSkybox)" + GALAXY_NOTE}
    src.update(gal_src)
    _write_sources(src)
    print(f"  {img.size[0]}×{img.size[1]}, {out.stat().st_size / 1e6:.1f} MB")


def _radec_vec(ra_h: float, ra_m: float, ra_s: float, de_d: float, de_m: float, de_s: float) -> np.ndarray:
    ra = np.radians((ra_h + ra_m / 60 + ra_s / 3600) * 15.0)
    de = np.radians(math.copysign(abs(de_d) + de_m / 60 + de_s / 3600, de_d))
    return np.array([np.cos(de) * np.cos(ra), np.cos(de) * np.sin(ra), np.sin(de)])


def _tangent(d: np.ndarray, center: np.ndarray) -> np.ndarray:
    """Gnomonische Koordinaten (Grad) von Richtungen ``d`` (Äquator) um ``center``: ξ + iη, ξ nach Osten."""
    east = np.array([-center[1], center[0], 0.0]) / np.hypot(center[0], center[1])
    north = np.cross(center, east)
    c = d @ center
    return np.degrees((d @ east) / c) + 1j * np.degrees((d @ north) / c)


def galaxy_fit(points: list) -> tuple[complex, complex]:
    """Bildpunkt z = x + i·y (y nach unten) = a·w + b aus Bezugspunkten, w = ξ + iη um den ersten Punkt.
    Ohne Spiegelung (Himmelsfotos mit Osten links sind nicht gespiegelt); bei drei und mehr Punkten wird geprüft,
    dass die Lage passt."""
    center = _radec_vec(*points[0][0])
    w = np.array([_tangent(_radec_vec(*q), center) for q, _ in points])
    z = np.array([complex(*xy) for _, xy in points])
    m = np.c_[w, np.ones(len(w))]
    (a, b), *_ = np.linalg.lstsq(m, z, rcond=None)
    resid = np.abs(m @ np.array([a, b]) - z)
    if resid.max() > 3.0:
        raise RuntimeError(f"Bezugspunkte passen nicht zusammen (Abweichung {resid.max():.1f} px)")
    return complex(a), complex(b)


def _srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)


def galaxy_layer(photo: np.ndarray, px_per_map: float) -> np.ndarray:
    """Foto (sRGB uint8) → Licht der Galaxie (linear, Hintergrund 0, Sterne entfernt, auf Kartenauflösung
    geglättet, hellster Wert 1). ``px_per_map``: Fotopunkte je Kartenpunkt."""
    from scipy.ndimage import gaussian_filter, grey_opening, median_filter

    lin = _srgb_to_linear(photo.astype(np.float32) / 255.0)
    size = max(5, int(1.5 * px_per_map) | 1)
    out = np.empty_like(lin)
    for k in range(3):                               # Sterne (kleiner als ``size``) weg, Galaxie bleibt
        c = median_filter(grey_opening(lin[..., k], size=(size, size)), size=3)
        out[..., k] = gaussian_filter(c, 0.5 * px_per_map)
    edge = np.concatenate([out[:20].reshape(-1, 3), out[-20:].reshape(-1, 3),
                           out[:, :20].reshape(-1, 3), out[:, -20:].reshape(-1, 3)])
    out = np.clip(out - np.median(edge, axis=0) - 2.0 * edge.std(axis=0), 0.0, None)
    return out / out.max()


def add_galaxies(sky: np.ndarray, log=print) -> dict:
    """Andromeda- und Dreiecksgalaxie in die Sternkarte (vtkSkybox-Abbildung, sRGB uint8) eintragen;
    gibt die Quellenangaben zurück."""
    from PIL import Image
    from scipy.ndimage import map_coordinates

    sys.path.insert(0, str(ROOT / "src"))
    from sonnensystem_app.orientation import _EQ_TO_ECL
    from sonnensystem_app.skymap import skybox_direction, skybox_uv

    h, w = sky.shape[:2]
    deg_per_px = 180.0 / h
    src = {}
    for key, g in GALAXIES.items():
        photo = np.asarray(Image.open(io.BytesIO(_get(g["url"]))).convert("RGB"))
        a, b = galaxy_fit(g["points"])
        center = _radec_vec(*g["points"][0][0])
        layer = galaxy_layer(photo, deg_per_px * abs(a))           # abs(a): Fotopunkte je Grad
        # Kartenausschnitt um die Galaxie
        ring = np.radians(g["radius_deg"])
        east = np.array([-center[1], center[0], 0.0]) / np.hypot(center[0], center[1])
        north = np.cross(center, east)
        t = np.linspace(0, 2 * np.pi, 72)
        edge = (np.cos(ring) * center[None] + np.sin(ring) * (np.cos(t)[:, None] * east + np.sin(t)[:, None] * north))
        u, row = skybox_uv(edge @ _EQ_TO_ECL.T)
        c0, c1 = int(u.min() * w) - 2, int(u.max() * w) + 3
        r0, r1 = int(row.min() * h) - 2, int(row.max() * h) + 3
        uu, rr = np.meshgrid((np.arange(c0, c1) + 0.5) / w, (np.arange(r0, r1) + 0.5) / h)
        d = skybox_direction(uu, rr) @ _EQ_TO_ECL                # Ekliptik → Äquator
        wz = _tangent(d, center)
        z = a * wz + b
        xs, ys = z.real, z.imag
        light = np.stack([map_coordinates(layer[..., k], [ys, xs], order=1, mode="constant", cval=0.0)
                          for k in range(3)], axis=-1)
        # weich ausblenden: am Rand des Ausschnitts und des Fotos
        r = np.abs(wz) / g["radius_deg"]
        fade = np.clip((1.0 - r) / 0.25, 0, 1)
        margin = np.minimum.reduce([xs, ys, photo.shape[1] - 1 - xs, photo.shape[0] - 1 - ys])
        fade *= np.clip(margin / (0.1 * min(photo.shape[:2])), 0, 1)
        light *= (fade ** 2)[..., None]
        grey = light.mean(axis=-1, keepdims=True)
        light = grey + (light - grey) * g.get("saturation", 1.0)
        light *= g["peak"] / max(float(light.max()), 1e-6)
        part = _srgb_to_linear(sky[r0:r1, c0:c1].astype(np.float32) / 255.0)
        part = np.clip(part + light, 0.0, 1.0)
        sky[r0:r1, c0:c1] = (_linear_to_srgb(part) * 255.0 + 0.5).astype(np.uint8)
        log(f"  {g['note']}: {c1 - c0}×{r1 - r0} Kartenpunkte bei x={c0}, y={r0}")
        src[key] = {"credit": g["credit"], "license": g["license"], "info": g["info"], "download": g["url"],
                    "size": [photo.shape[1], photo.shape[0]],
                    "note": f"{g['note']}, in die Sternkarten eingeblendet (Sterne des Fotos entfernt)"}
    return src


def fetch_galaxies() -> None:
    """Galaxien in die vorhandenen Sternkarten eintragen (einmal; SOURCES.json merkt es sich)."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    src = _sources()
    for size in ("8k", "16k"):
        name = STARS[0].format(size=size)
        if "Galaxien" in src.get(name, {}).get("note", ""):
            print(f"{name}: Galaxien schon eingetragen")
            continue
        print(f"{name}: Galaxien eintragen")
        sky = np.array(Image.open(TEX / name).convert("RGB"))
        src.update(add_galaxies(sky))
        Image.fromarray(sky).save(TEX / name, quality=90, subsampling=0)
        src[name]["note"] += GALAXY_NOTE
    _write_sources(src)


GALAXY_NOTE = "; Galaxien M31 und M33 aus Fotos eingeblendet"


def _sbdb(params: dict) -> list[list[str]]:
    q = {"fields": ",".join(SB_FIELDS), **params}
    data = json.loads(_get(SBDB + "?" + urllib.parse.urlencode(q), timeout=600))
    print(f"  {data['count']} Objekte")
    return data["data"]


def fetch_small_bodies() -> None:
    print("Asteroiden mit H < 14 (JPL SBDB) …")
    rows = _sbdb({"sb-kind": "a", "sb-cdata": json.dumps({"AND": ["H|LT|14"]})})
    print("Transneptunische Objekte (alle) …")
    rows += _sbdb({"sb-class": "TNO"})
    seen, keep = set(), []
    for r in rows:
        if r[0] in seen or any(v is None for v in r[1:8]):
            continue
        seen.add(r[0])
        keep.append(r)
    num = np.array([[float(v) for v in r[1:8]] for r in keep])
    classes = np.array([r[9] or "" for r in keep])
    out = ROOT / "data" / "small_bodies.npz"
    np.savez_compressed(out, a=num[:, 0], e=num[:, 1], inc=num[:, 2], Omega=num[:, 3], omega=num[:, 4],
                        M=num[:, 5], epoch_jd=num[:, 6],
                        H=np.array([float(r[8]) if r[8] else np.nan for r in keep]),
                        cls=classes, names=np.array([r[0].strip() for r in keep]),
                        retrieved=np.array(time.strftime("%Y-%m-%d")))
    print(f"→ {out} ({len(keep)} Objekte, {out.stat().st_size / 1e6:.1f} MB)")
    src = _sources()
    src["small_bodies.npz"] = {"credit": "NASA/JPL Small-Body Database (SBDB Query API): oskulierende "
                                         "heliozentrische Bahnelemente, Ekliptik J2000",
                               "license": "gemeinfrei (NASA/JPL)", "info": "https://ssd.jpl.nasa.gov/tools/sbdb_query.html",
                               "download": SBDB, "note": "Asteroiden mit absoluter Helligkeit H < 14 und alle TNOs"}
    TEX.mkdir(parents=True, exist_ok=True)
    _write_sources(src)


# Periodische Kometen: Horizons-Bezeichnung -> (Anzeigename, Kernradius km falls Horizons keinen nennt)
COMETS = {
    "1P": ("1P/Halley", 5.5), "2P": ("2P/Encke", 2.4), "9P": ("9P/Tempel 1", 2.8),
    "10P": ("10P/Tempel 2", 5.3), "12P": ("12P/Pons-Brooks", 10.0), "19P": ("19P/Borrelly", 2.4),
    "21P": ("21P/Giacobini-Zinner", 1.0), "28P": ("28P/Neujmin 1", 10.7),
    "29P": ("29P/Schwassmann-Wachmann 1", 30.0), "55P": ("55P/Tempel-Tuttle", 1.8),
    "67P": ("67P/Churyumov-Gerasimenko", 1.7), "81P": ("81P/Wild 2", 2.0), "103P": ("103P/Hartley 2", 0.6),
    "109P": ("109P/Swift-Tuttle", 13.0), "162P": ("162P/Siding Spring", 7.0),
}
COMET_STEP_DAYS = 60


def fetch_comets(start: str = "1949-07-01", stop: str = "2100-07-01") -> None:
    """Oskulierende heliozentrische Bahnelemente (Ekliptik J2000) der periodischen Kometen alle
    COMET_STEP_DAYS Tage von JPL Horizons – mit Planetenstörungen und nicht-gravitativen Kräften
    gerechnet. Die App rechnet vom nächstgelegenen Zeitpunkt aus mit einer Keplerbahn weiter."""
    import re
    keys, names, radii, elements, epochs = [], [], [], [], None
    for des, (name, r_default) in COMETS.items():
        print(f"{name} (Horizons) …")
        q = {"format": "text", "COMMAND": f"'DES={des};CAP;NOFRAG;'", "OBJ_DATA": "'YES'",
             "MAKE_EPHEM": "'YES'", "EPHEM_TYPE": "'ELEMENTS'", "CENTER": "'500@10'",
             "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'", "STEP_SIZE": f"'{COMET_STEP_DAYS} d'",
             "REF_PLANE": "'ECLIPTIC'", "OUT_UNITS": "'AU-D'"}
        text = _get(HORIZONS + "?" + urllib.parse.urlencode(q), timeout=600).decode()
        if "$$SOE" not in text:
            raise RuntimeError(f"{des}: keine Elemente\n{text[:2000]}")
        rad = re.search(r"RAD=\s*([0-9.]+)", text)
        body = text.split("$$SOE")[1].split("$$EOE")[0]
        rows = []
        for block in re.split(r"\n(?=\d{7}\.\d+ = )", body.strip()):
            jd = float(block.split()[0])
            val = {k: float(v) for k, v in re.findall(r"([A-Z][A-Za-z]?)\s*=\s*([-+0-9.E]+)", block)}
            rows.append((jd, val["A"], val["EC"], val["IN"], val["OM"], val["W"], val["MA"]))
        arr = np.array(rows)
        if epochs is None:
            epochs = arr[:, 0]
        elif len(arr) != len(epochs) or np.any(arr[:, 0] != epochs):
            raise RuntimeError(f"{des}: andere Zeitpunkte als beim ersten Kometen")
        keys.append(des)
        names.append(name)
        radii.append(float(rad.group(1)) if rad else r_default)
        elements.append(arr[:, 1:])
        print(f"  {len(arr)} Zeitpunkte, Radius {radii[-1]} km, a = {arr[len(arr) // 2, 1]:.2f} AE")
    out = ROOT / "data" / "comets.npz"
    np.savez_compressed(out, keys=np.array(keys), names=np.array(names), radius_km=np.array(radii),
                        epoch_jd=epochs, elements=np.array(elements),
                        retrieved=np.array(time.strftime("%Y-%m-%d")))
    print(f"→ {out} ({out.stat().st_size / 1e3:.0f} kB)")
    src = _sources()
    src["comets.npz"] = {"credit": "NASA/JPL Horizons: oskulierende heliozentrische Bahnelemente periodischer "
                                   "Kometen (Ekliptik J2000) mit Planetenstörungen und nicht-gravitativen Kräften",
                         "license": "gemeinfrei (NASA/JPL)", "info": "https://ssd.jpl.nasa.gov/horizons/",
                         "download": HORIZONS,
                         "note": f"alle {COMET_STEP_DAYS} Tage 1949–2100; Kernradien aus Horizons bzw. Literatur"}
    TEX.mkdir(parents=True, exist_ok=True)
    _write_sources(src)


HYG_URL = "https://raw.githubusercontent.com/astronexus/HYG-Database/main/hyg/CURRENT/hygdata_v41.csv"
HYG_INFO = "https://github.com/astronexus/HYG-Database"
NEAR_LY = 20.0                 # alle Sterne bis hierhin (mit Gliese-Nummer) …
BRIGHT_LY, BRIGHT_V = 100.0, 6.5   # … und die mit bloßem Auge sichtbaren bis hierhin
LABEL_V = 1.5                  # weiter entfernte Sterne bekommen nur so hell einen Namen
LY_PER_PC = 3.261564
AU_PER_PC = 206264.806
GREEK = {"Alp": "α", "Bet": "β", "Gam": "γ", "Del": "δ", "Eps": "ε", "Zet": "ζ", "Eta": "η", "The": "θ",
         "Iot": "ι", "Kap": "κ", "Lam": "λ", "Mu": "μ", "Nu": "ν", "Xi": "ξ", "Omi": "ο", "Pi": "π",
         "Rho": "ρ", "Sig": "σ", "Tau": "τ", "Ups": "υ", "Phi": "φ", "Chi": "χ", "Psi": "ψ", "Ome": "ω"}
STAR_NAME_OVERRIDES = {"Rigil Kentaurus": "Alpha Centauri A", "Toliman": "Alpha Centauri B"}


def _star_name(r: dict) -> str:
    """Anzeigename: bekannte Eigennamen der hellen Sterne, sonst Bayer/Flamsteed (ε Eri, 61 Cyg),
    sonst Eigenname (Barnard's Star, Wolf 359), sonst Gliese- bzw. Hipparcos-Nummer."""
    proper = STAR_NAME_OVERRIDES.get(r["proper"], r["proper"])
    if proper and float(r["mag"]) < 2.0:
        return proper
    bayer, flam, con, comp = r["bayer"], r["flam"], r["con"], r["gl"][-1:] if r["gl"][-1:] in "ABC" else ""
    if bayer:
        letter = GREEK.get(bayer.rstrip("0123456789").split("-")[0], bayer)
        sup = bayer[len(bayer.rstrip("0123456789")):].translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
        return f"{letter}{sup} {con}" + (f" {comp}" if comp else "")
    if flam:
        return f"{flam} {con}" + (f" {comp}" if comp else "")
    if proper:
        return proper
    if r["gl"]:
        return r["gl"].replace("Gl ", "Gl ").strip()
    return f"HIP {r['hip']}"


def fetch_nearby_stars() -> None:
    """Nahe Sterne für die Parallaxe (P6.23) aus der HYG-Datenbank 4.1 (Hipparcos, Yale BSC, Gliese):
    alle Sterne bis NEAR_LY mit Gliese-Nummer (ohne sie stehen in HYG einige Sterne mit falscher
    Hipparcos-Parallaxe, z. B. ein Überriese „in 18 Lj“) und alle Sterne mit V < BRIGHT_V bis BRIGHT_LY.
    Gespeichert in Ekliptik J2000: Ort (AE) zur Epoche 2000.0 und Geschwindigkeit (AE/Jahr), damit die
    App die Sterne mit ihrer Eigenbewegung zum Datum der Simulation versetzen kann."""
    import csv
    sys.path.insert(0, str(ROOT / "src"))
    from sonnensystem_app.orientation import _EQ_TO_ECL

    print("HYG-Datenbank 4.1 …")
    text = _get(HYG_URL, timeout=600).decode("utf-8")
    stars = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["id"] == "0":                                   # die Sonne
            continue
        dist_ly = float(r["dist"]) * LY_PER_PC
        mag = float(r["mag"])
        near = dist_ly <= NEAR_LY and r["gl"]
        bright = dist_ly <= BRIGHT_LY and mag < BRIGHT_V
        if not (near or bright):
            continue
        pos = _EQ_TO_ECL @ np.array([float(r[k]) for k in "xyz"]) * AU_PER_PC
        vel = _EQ_TO_ECL @ np.array([float(r[k]) for k in ("vx", "vy", "vz")]) * AU_PER_PC
        name = _star_name(r)
        stars.append({
            "name": name,
            "label": bool(near and (r["proper"] or r["bayer"] or r["flam"])) or mag < LABEL_V,
            "pos": [round(float(c), 1) for c in pos],
            "vel": [round(float(c), 4) for c in vel],
            "v": round(mag, 2),
            "bv": round(float(r["ci"]), 3) if r["ci"] else None,
            "ly": round(dist_ly, 2),
            "spect": r["spect"].strip(),
            "hip": int(r["hip"]) if r["hip"] else None,
            "gl": r["gl"].strip() or None,
        })
    # Begleiter (Gl 244B) heißen nach ihrem Hauptstern (Sirius B) und tragen keinen eigenen Namen am
    # Himmel, wenn der Hauptstern einen hat – sonst stünden zwei Namen übereinander
    primary = {s["gl"][:-1]: s for s in stars if s["gl"] and s["gl"].endswith("A")}
    for s in stars:
        gl = s["gl"] or ""
        if gl[-1:] in ("B", "C") and gl[:-1] in primary:
            a = primary[gl[:-1]]
            base = a["name"][:-2] if a["name"].endswith(" A") else a["name"]
            if s["name"].startswith(("Gl ", "GJ ", "HIP ")) and not base.startswith(("Gl ", "GJ ", "HIP ")):
                s["name"] = f"{base} {gl[-1]}"
            if a["label"]:
                s["label"] = False
    stars.sort(key=lambda s: s["ly"])
    out = ROOT / "data" / "nearby_stars.json"
    out.write_text(json.dumps({
        "source": "HYG-Datenbank 4.1 (D. Nash, astronexus), CC BY-SA 4.0",
        "frame": "Ekliptik und Äquinoktium J2000, heliozentrisch; pos in AE zur Epoche 2000.0, vel in AE/Jahr",
        "epoch_jd": 2451545.0,
        "retrieved": time.strftime("%Y-%m-%d"),
        "stars": stars}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    n_near = sum(s["ly"] <= NEAR_LY for s in stars)
    print(f"→ {out}: {len(stars)} Sterne ({n_near} bis {NEAR_LY:.0f} Lj, {out.stat().st_size / 1e3:.0f} kB)")
    src = _sources()
    src["nearby_stars.json"] = {
        "credit": "HYG-Datenbank 4.1 (David Nash, astronexus) aus Hipparcos (ESA), Yale Bright Star Catalog "
                  "und Gliese-Katalog naher Sterne",
        "license": "CC BY-SA 4.0", "info": HYG_INFO, "download": HYG_URL,
        "note": f"alle Sterne bis {NEAR_LY:.0f} Lj mit Gliese-Nummer und alle mit V < {BRIGHT_V} bis "
                f"{BRIGHT_LY:.0f} Lj; Orte und Geschwindigkeiten ins Ekliptiksystem J2000 umgerechnet"}
    TEX.mkdir(parents=True, exist_ok=True)
    _write_sources(src)


def _html_rows(url: str) -> list[list[str]]:
    import html
    import re

    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        text = r.read().decode("utf-8", "replace")
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)
        rows.append([" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in cells])
    return rows


def _num(text: str) -> float | None:
    try:
        return float(text.split()[0])
    except (ValueError, IndexError):
        return None


PLANET_CODES = {"Mars": 499, "Jupiter": 599, "Saturn": 699, "Uranus": 799, "Neptune": 899, "Pluto": 999}


def _horizons_vectors(code: int, center: int, start: str, stop: str, step: str) -> np.ndarray:
    """Zeilen (JD, x, y, z, vx, vy, vz) in km und km/s, planetenzentrisch, Ekliptik J2000."""
    q = {"format": "json", "COMMAND": f"'{code}'", "CENTER": f"'500@{center}'", "EPHEM_TYPE": "VECTORS",
         "REF_PLANE": "ECLIPTIC", "START_TIME": f"'{start}'", "STOP_TIME": f"'{stop}'", "STEP_SIZE": f"'{step}'",
         "OUT_UNITS": "KM-S", "VEC_TABLE": "2", "CSV_FORMAT": "YES", "OBJ_DATA": "NO"}
    res = json.loads(_get(HORIZONS + "?" + urllib.parse.urlencode(q), timeout=300))["result"]
    if "$$SOE" not in res:
        raise RuntimeError(res[-400:])
    rows = res.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()
    return np.array([[float(x) for i, x in enumerate(r.split(",")) if i != 1 and x.strip()] for r in rows])


def _fit_to_ephemeris(name: str, el: dict) -> None:
    """Passt mittlere Anomalie und Umlaufperiode (bei geneigten Bahnen auch Knoten und
    Neigung) an die JPL-Ephemeride an: Ausgleichsgeraden über 1950–2100.

    Hintergrund: Die Tabellenwerte sind „mittlere“ Elemente eines älteren Fits; über
    Jahrzehnte läuft die Bahnlänge damit um viele Grad davon (bei Saturn schon zur Epoche)."""
    import dataclasses

    sys.path.insert(0, str(ROOT / "src"))
    from nbody_core.constants import AU_KM
    from sonnensystem_app.satellites import Satellite

    for start, stop in (("1950-01-01", "2100-01-01"), ("1980-01-01", "2050-01-01")):
        try:
            hz = _horizons_vectors(el["code"], PLANET_CODES[el["planet"]], start, stop, "4d")
            break
        except RuntimeError as e:
            print(f"  {name}: {start}–{stop} nicht abgedeckt ({str(e).strip()[-80:]})", file=sys.stderr)
    else:
        raise RuntimeError(f"Keine Horizons-Daten für {name}")
    jd, r, v = hz[:, 0], hz[:, 1:4], hz[:, 4:7]
    sat = Satellite.from_json(name, {**el, "gm_km3_s2": 1.0, "radius_km": 1.0})
    t = jd - sat.epoch_jd
    h = np.cross(r, v)

    def plane_angles(s):
        """Knoten und Neigung der Ephemeridenbahn in der Bezugsebene des Modells."""
        hl = np.einsum("nij,nj->ni", np.array([s.reference_frame(x).T for x in jd]), h)
        return np.unwrap(np.arctan2(hl[:, 0], -hl[:, 1])), np.arccos(hl[:, 2] / np.linalg.norm(hl, axis=1))

    fitted = []
    node, inc = plane_angles(sat)
    if np.sin(np.median(inc)) > 0.1:                           # Knoten nur bei geneigten Bahnen definiert
        c1, c0 = np.polyfit(t, node, 1)
        sat = dataclasses.replace(sat, node0=c0, node_rate=c1, inc=float(np.mean(inc)))
        fitted += ["node", "i"]
    hn = h / np.linalg.norm(h, axis=1, keepdims=True)

    def along_track(s):                                        # Abweichung längs der Bahn [rad]
        m = np.array([s.state(x)[:3] for x in jd]) * AU_KM
        return np.unwrap(np.arctan2(np.einsum("ij,ij->i", np.cross(m, r), hn), np.einsum("ij,ij->i", m, r)))

    for _ in range(3):                                         # Bahnlänge: Ausgleichsgerade
        c1, c0 = np.polyfit(t, along_track(sat), 1)
        sat = dataclasses.replace(sat, M0=sat.M0 + c0, n=sat.n + c1)
    d = along_track(sat)
    rms = float(np.sqrt(np.mean(d ** 2)))
    # Resonanz-Libration (Mimas–Tethys 4:2), nur wenn sie die Abweichung mindestens halbiert
    if rms > np.radians(5):
        best = None
        for per_yr in np.arange(20.0, 150.0, 0.1):
            w = 2 * np.pi / (per_yr * 365.25)
            A = np.column_stack([np.ones_like(t), t, np.sin(w * t), np.cos(w * t)])
            coef, *_ = np.linalg.lstsq(A, d, rcond=None)
            res = float(np.sqrt(np.mean((d - A @ coef) ** 2)))
            if best is None or res < best[0]:
                best = (res, w, coef)
        res, w, (k0, k1, ks, kc) = best
        if res < rms / 2:
            sat = dataclasses.replace(sat, M0=sat.M0 + k0, n=sat.n + k1, lib_amp=float(np.hypot(ks, kc)),
                                      lib_freq=w, lib_phase=float(np.arctan2(kc, ks)))
            fitted.append("libration")
    m = np.array([sat.state(x) for x in jd]) * AU_KM
    ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", m[:, :3], r)
                                       / np.linalg.norm(m[:, :3], axis=1) / np.linalg.norm(r, axis=1), -1, 1)))
    el.update({"M_deg_table": el["M_deg"], "P_days_table": el["P_days"],
               "M_deg": round(float(np.degrees(sat.M0)) % 360, 6), "P_days": float(2 * np.pi / sat.n)})
    if "node" in fitted:
        el.update({"node_deg_table": el["node_deg"], "i_deg_table": el["i_deg"], "P_node_yr_table": el["P_node_yr"],
                   "node_deg": round(float(np.degrees(sat.node0)) % 360, 6), "i_deg": round(float(np.degrees(sat.inc)), 6),
                   "P_node_yr": float(-2 * np.pi / sat.node_rate / 365.25) if sat.node_rate else 0.0})
    if "libration" in fitted:
        el["libration"] = {"amp_deg": round(float(np.degrees(sat.lib_amp)), 4),
                           "period_yr": round(float(2 * np.pi / sat.lib_freq / 365.25), 3),
                           "phase_deg": round(float(np.degrees(sat.lib_phase)), 4)}
    el["fit"] = {"range": [hz[0, 0], hz[-1, 0]], "samples": len(jd), "fitted": ["M", "P"] + fitted,
                 "rms_deg": round(float(np.sqrt(np.mean(ang ** 2))), 3), "max_deg": round(float(ang.max()), 3)}
    print(f"  {name:10s} Abweichung zur Ephemeride: rms {el['fit']['rms_deg']:6.2f}°, max {el['fit']['max_deg']:6.2f}°"
          f"  (P {el['P_days_table']} → {el['P_days']:.6f} d)")


COORBITAL = ("Janus", "Epimetheus")          # teilen sich eine Bahn, tauschen alle vier Jahre die Plätze


def _fit_coorbital(elem: dict, hz: dict | None = None) -> None:
    """Bahntausch von Janus und Epimetheus an die JPL-Ephemeride anpassen (Modell: ``sonnensystem_app.coorbital``).

    Reihenfolge: relativer Winkel φ (Periode, kleinster Winkel, Zeitpunkt), gemeinsamer gleichmäßiger Umlauf,
    dann je Mond Exzentrizität mit Periapsisdrehung, Neigung mit Knotendrehung und mittlere Halbachse. Die
    Ephemeride SAT415 reicht nur bis 2050-01-09. ``hz``: schon geladene Vektoren je Mond (JD, r, v)."""
    from scipy.optimize import least_squares

    sys.path.insert(0, str(ROOT / "src"))
    from nbody_core.constants import AU_KM
    from sonnensystem_app.coorbital import CoOrbital
    from sonnensystem_app.satellites import YEAR, Satellite

    tau = 2 * np.pi
    if hz is None:
        hz = {n: np.vstack([_horizons_vectors(elem[n]["code"], PLANET_CODES["Saturn"], a, b, "1d") for a, b in
                            (("1950-01-02", "1980-01-01"), ("1980-01-02", "2010-01-01"), ("2010-01-02", "2050-01-08"))])
              for n in COORBITAL}
    jd = hz[COORBITAL[0]][:, 0]
    epoch = elem[COORBITAL[0]]["epoch_jd"]
    t = jd - epoch
    lon, rad, normal = {}, {}, {}
    for n in COORBITAL:
        frame = Satellite.from_json(n, elem[n]).reference_frame(epoch)
        r = hz[n][:, 1:4] @ frame
        h = np.cross(hz[n][:, 1:4], hz[n][:, 4:7]) @ frame
        lon[n], rad[n] = np.arctan2(r[:, 1], r[:, 0]), np.linalg.norm(r, axis=1)
        normal[n] = h / np.linalg.norm(h, axis=1, keepdims=True)

    def wrap(x):
        return (x + np.pi) % tau - np.pi

    def co(q):
        return CoOrbital("", 1.0, q[0] * YEAR, q[1], q[2])

    first, second = COORBITAL
    q = least_squares(lambda q: wrap(lon[first] - lon[second] - co(q).phi(jd)), [8.0, 0.1, 2453752.0],
                      x_scale=[0.003, 1e-3, 1.0], loss="soft_l1", f_scale=0.02).x
    gm = np.array([elem[n]["gm_km3_s2"] for n in COORBITAL])
    share = {first: gm[1] / gm.sum(), second: -gm[0] / gm.sum()}
    phi = co(q).phi(jd)
    # gemeinsamer mittlerer Umlauf: nach Abzug der Hufeisenbewegung laufen beide gleich schnell, 180° versetzt
    n_mean, l0 = tau / 0.69459, 0.0
    smooth = {n: lon[n] - share[n] * (phi - np.pi) - (0.0 if n == first else np.pi) for n in COORBITAL}
    for _ in range(4):
        both = [np.polyfit(t, np.unwrap(wrap(smooth[n] - n_mean * t)), 1) for n in COORBITAL]
        n_mean += float(np.average([c[0] for c in both], weights=gm))
    l0 = float(np.angle(np.average([np.exp(1j * c[1]) for c in both], weights=gm)))

    def turning(signal, sign, guess_yr):
        """Drehung (Rate, Startwinkel, Amplitude) eines Vektors mit fester Länge: Maximum von |Σ z e^(−iwt)|."""
        def amp(w):
            return np.mean(signal * np.exp(-1j * w * t))
        w0 = sign * tau / (guess_yr * YEAR)
        for width in (2e-3, 2e-5, 2e-7):
            ws = w0 + np.linspace(-width, width, 401)
            w0 = ws[int(np.argmax([abs(amp(w)) for w in ws]))]
        z = amp(w0)
        return float(w0), float(np.angle(z)), float(abs(z))

    for n in COORBITAL:
        el = elem[n]
        lam = n_mean * t + l0 + share[n] * (phi - np.pi) + (0.0 if n == first else np.pi)
        # Mittelpunktsgleichung: d = wahre − mittlere Länge ≈ 2e sin(λ − ϖ); −i d e^(iλ) enthält langsam e·e^(iϖ)
        w_peri, peri, ecc = turning(-1j * wrap(lon[n] - lam) * np.exp(1j * lam), 1, elem[n]["P_node_yr"])
        w_node, node, sini = turning(-normal[n][:, 1] + 1j * normal[n][:, 0], -1, elem[n]["P_node_yr"])
        a_km = float(rad[n].mean() / (1 + ecc ** 2 / 2))
        el.update({"a_km_table": el["a_km"], "e_table": el["e"], "M_deg_table": el["M_deg"], "P_days_table": el["P_days"],
                   "a_km": round(a_km, 1), "e": round(ecc, 6),
                   "omega_deg": round(np.degrees(peri - node) % 360, 4), "node_deg": round(np.degrees(node) % 360, 4),
                   "i_deg": round(float(np.degrees(np.arcsin(sini))), 4),
                   "M_deg": round(np.degrees(l0 + (0.0 if n == first else np.pi) - peri) % 360, 6),
                   "P_days": tau / (n_mean - w_peri),
                   "P_apsis_yr": tau / (w_peri - w_node) / YEAR, "P_node_yr": -tau / w_node / YEAR})
        el["coorbital"] = {"partner": second if n == first else first, "share": round(float(share[n]), 6),
                           "period_yr": round(float(q[0]), 5), "phi_min_deg": round(float(np.degrees(q[1])), 3),
                           "t_min_jd": round(float(q[2]), 2)}
        sat = Satellite.from_json(n, el)
        k = np.arange(0, len(jd), 4)
        m = np.array([sat.state(x)[:3] for x in jd[k]]) * AU_KM
        ref = hz[n][k, 1:4]
        ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", m, ref) / np.linalg.norm(m, axis=1)
                                           / np.linalg.norm(ref, axis=1), -1, 1)))
        el["fit"] = {"range": [float(jd[0]), float(jd[-1])], "samples": len(jd),
                     "fitted": ["a", "e", "omega", "M", "i", "node", "P", "coorbital"],
                     "rms_deg": round(float(np.sqrt(np.mean(ang ** 2))), 3), "max_deg": round(float(ang.max()), 3)}
        print(f"  {n:10s} Abweichung zur Ephemeride: rms {el['fit']['rms_deg']:6.2f}°, max {el['fit']['max_deg']:6.2f}°"
              f"  (Tausch alle {q[0] / 2:.3f} Jahre, kleinster Winkel {np.degrees(q[1]):.2f}°)")


def fetch_satellites() -> None:
    """Mittlere Bahnelemente (Laplace- bzw. Äquatorebene) und physikalische Daten von JPL SSD."""
    from datetime import datetime

    print(f"Bahnelemente ← {SAT_ELEM}")
    elem = {}
    for c in _html_rows(SAT_ELEM):
        # ID Planet Satellit Code Ephemeride Bezugssystem Epoche a e ω M i Knoten P Papsis Pknoten RA Dec Tilt Ref
        if len(c) < 19 or c[2] not in SATELLITES or c[5] not in ("Laplace", "equatorial") or c[2] in elem:
            continue
        epoch = datetime.strptime(c[6].split(".")[0], "%Y-%m-%d")
        frac = float("0." + c[6].split(".")[1]) if "." in c[6] else 0.0
        jd = (epoch - datetime(2000, 1, 1)).days + 2451544.5 + frac
        elem[c[2]] = {"planet": c[1], "code": int(c[3]), "ephemeris": c[4], "frame": c[5], "epoch_jd": jd,
                      "a_km": _num(c[7]), "e": _num(c[8]), "omega_deg": _num(c[9]), "M_deg": _num(c[10]),
                      "i_deg": _num(c[11]), "node_deg": _num(c[12]), "P_days": _num(c[13]),
                      "P_apsis_yr": _num(c[14]), "P_node_yr": _num(c[15]),
                      "pole_ra_deg": _num(c[16]), "pole_dec_deg": _num(c[17])}
    print(f"Physikalische Daten ← {SAT_PHYS}")
    for c in _html_rows(SAT_PHYS):
        if len(c) >= 5 and c[1] in elem:
            elem[c[1]].update(gm_km3_s2=_num(c[3]), radius_km=_num(c[4]))
    missing = [n for n in SATELLITES if n not in elem or "gm_km3_s2" not in elem[n]]
    if missing:
        raise RuntimeError(f"Keine Daten für {missing} – hat sich das Tabellenformat geändert?")
    for name in SATELLITES:
        if name not in COORBITAL:
            _fit_to_ephemeris(name, elem[name])
    _fit_coorbital(elem)
    out = ROOT / "data" / "satellites.json"
    data = {"meta": {"source": "JPL Solar System Dynamics: Planetary Satellite Mean Elements / Physical Parameters",
                     "elements": SAT_ELEM, "physical": SAT_PHYS, "retrieved": time.strftime("%Y-%m-%d")},
            "satellites": {n: {"name_de": SATELLITES[n], **elem[n]} for n in SATELLITES}}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"→ {out} ({len(SATELLITES)} Monde)")
    src = _sources()
    src["satellites.json"] = {"credit": "NASA/JPL Solar System Dynamics: mittlere Bahnelemente und physikalische "
                                        "Parameter der Planetenmonde (R. A. Jacobson u. a.)",
                              "license": "gemeinfrei (NASA/JPL)", "info": SAT_ELEM, "download": SAT_ELEM,
                              "note": "Monde laufen in der App auf präzedierenden Keplerbahnen um ihren Planeten"}
    TEX.mkdir(parents=True, exist_ok=True)
    _write_sources(src)


# Kleinplaneten mit Dawn-Karten (USGS Astrogeology, gemeinfrei): Graustufenmosaik, eingefärbt mit der
# mittleren Farbe des Körpers. Die übrigen acht Kleinplaneten sind nie aus der Nähe fotografiert worden
# und erscheinen einfarbig. Breitengrenzen: jenseits davon lag die Oberfläche bei den Aufnahmen im
# Schatten (Vesta: Nordwinter) – dort wird aus der Umgebung gefüllt.
USGS_INFO = "https://astrogeology.usgs.gov/search/map/{0}"
MINOR_TEXTURES = {
    "ceres.jpg": ("https://planetarymaps.usgs.gov/mosaic/Ceres_Dawn_FC_DLR_global_20ppd_Oct2015.tif",
                  "ceres_dawn_fc_global_mosaic_400m", (0.80, 0.77, 0.72), (86.0, -72.0),
                  "NASA/JPL-Caltech/UCLA/MPS/DLR/IDA – Dawn Framing Camera, globales Mosaik (DLR, USGS Astrogeology)"),
    "vesta.jpg": ("https://astrogeology.usgs.gov/ckan/dataset/ec63e420-a8bd-4a90-9341-a5754b551574/resource/"
                  "9306febf-0c7a-49ee-b7b0-a1f043297bf7/download/vesta_dawn_fc_hamo_mosaic_global_1024.jpg",
                  "vesta_dawn_fc_hamo_global_mosaic_60m", (0.86, 0.80, 0.71), (55.0, -89.0),
                  "NASA/JPL-Caltech/UCLA/MPS/DLR/IDA – Dawn Framing Camera, HAMO-Mosaik (DLR, USGS Astrogeology)"),
}


# Karten von 0° bis 360° Ost (Ceres: Krater Occator bei 239° Ost liegt bei 2/3 der Bildbreite); Vesta
# läuft laut PDS-Label von −180° bis 180°.
MINOR_LON_0_360 = {"ceres.jpg"}


def fetch_minor_textures() -> None:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    out_dir = TEX / "minor"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = _sources()
    for name, (url, page, tint, (lat_n, lat_s), credit) in MINOR_TEXTURES.items():
        print(f"minor/{name} ← {url}")
        im = Image.open(_cached(url))
        gray = np.asarray(im.convert("F") if im.mode not in ("L", "I;16") else im, dtype=np.float32)
        if gray.ndim == 3:
            gray = gray.mean(axis=2)
        lat = 90.0 - (np.arange(gray.shape[0]) + 0.5) * 180.0 / gray.shape[0]
        nodata = ~np.isfinite(gray) | (gray <= 3) | ((lat > lat_n) | (lat < lat_s))[:, None]
        gray = np.where(nodata, 0.0, gray)
        if nodata.any():
            gray = fill_nodata(gray, nodata)
        lo, hi = np.percentile(gray[~nodata], (0.5, 99.7))
        g = np.clip((gray - lo) / max(hi - lo, 1e-6), 0.0, 1.0) * 0.8 + 0.2
        width = min(2048, gray.shape[1])
        g = np.asarray(Image.fromarray(g.astype(np.float32), "F").resize((width, width // 2), Image.LANCZOS))
        rgb = np.clip(g[..., None] * np.array(tint)[None, None, :] * 255.0, 0, 255).astype(np.uint8)
        if name in MINOR_LON_0_360:                     # 0° in die Bildmitte (wie alle Karten der App)
            rgb = np.roll(rgb, width // 2, axis=1)
        Image.fromarray(rgb).save(out_dir / name, quality=90)
        src[f"minor/{name}"] = {"credit": credit, "license": "gemeinfrei (NASA)", "info": USGS_INFO.format(page),
                                "download": url, "size": [width, width // 2],
                                "note": "Graustufenmosaik, gleichmäßig eingefärbt; im Schatten gelegene Polgebiete "
                                        "aus der Umgebung gefüllt"}
    _write_sources(src)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["textures", "moontextures", "stars", "smallbodies", "satellites", "comets", "hd",
                                       "hdsurvey", "relief", "galaxies", "sun", "minortextures", "saturn",
                                       "nearstars"])
    ap.add_argument("--files", nargs="*", help="mit --only hdsurvey/relief: nur diese Dateien, z. B. mars.jpg")
    args = ap.parse_args()
    if args.only in (None, "textures"):
        fetch_textures()
    if args.only in (None, "moontextures"):
        fetch_moon_textures()
    if args.only in (None, "minortextures"):
        fetch_minor_textures()
    if args.only in (None, "smallbodies"):
        fetch_small_bodies()
    if args.only in (None, "satellites"):
        fetch_satellites()
    if args.only in (None, "comets"):
        fetch_comets()
    if args.only in (None, "nearstars"):
        fetch_nearby_stars()
    if args.only in (None, "stars"):
        fetch_stars("8k")
        fetch_stars("16k")
    if args.only == "hd":                            # nur auf Wunsch: optionales HD-Paket
        fetch_hd()
    if args.only == "hdsurvey":
        fetch_hd_survey(args.files)
    if args.only == "galaxies":                      # nur nötig, wenn die Sternkarten älter sind
        fetch_galaxies()
    if args.only == "relief":
        fetch_relief(args.files)
    if args.only == "sun":                           # HD-Sonne aus SDO-Aufnahmen
        fetch_sun()
    if args.only == "saturn":                        # HD-Saturn mit Cassini-Nordpol
        fetch_saturn_hd()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
