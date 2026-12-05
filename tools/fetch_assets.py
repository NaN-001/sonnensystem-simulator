"""Lädt Texturen, Sternkarte und Kleinkörper-Bahnelemente und bereitet sie für die App auf.

Ergebnis (im Projekt, damit die App offline läuft):
  data/textures/<körper>.jpg, saturn_ring_alpha.png, stars_8k.jpg, stars_16k.jpg, moons/<mond>.jpg
  data/textures/SOURCES.json   Herkunft, Urheber, Lizenz je Datei (für das Fenster „Bildquellen“)
  data/small_bodies.npz        Bahnelemente: Asteroiden mit H < 14 und alle Transneptunier
  data/satellites.json         mittlere Bahnelemente, GM und Radius der großen Monde

Aufruf:  .venv/bin/python tools/fetch_assets.py [--only textures|moontextures|stars|smallbodies|satellites|comets|hd|relief]
         (hd, relief: optionales HD-Paket nach data/textures/hd/ – Karten bzw. Reliefkarten, nicht im Standardlauf)
Benötigt die Extras ``assets`` (Pillow, OpenEXR, NumPy).
"""
from __future__ import annotations

import argparse
import io
import json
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
    "sun.jpg": (PYVISTA_DATA + "sun.jpg", SSS["credit"], SSS["license"], SSS["url"], 2048),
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
SBDB = "https://ssd-api.jpl.nasa.gov/sbdb_query.api"
SB_FIELDS = ["full_name", "a", "e", "i", "om", "w", "ma", "epoch", "H", "class"]
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api"
SAT_ELEM = "https://ssd.jpl.nasa.gov/sats/elem/"
SAT_PHYS = "https://ssd.jpl.nasa.gov/sats/phys_par/"
# Monde, die die App zeigt (JPL-Name -> deutscher Name)
SATELLITES = {
    "Phobos": "Phobos", "Deimos": "Deimos",
    "Io": "Io", "Europa": "Europa", "Ganymede": "Ganymed", "Callisto": "Kallisto",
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
    "moon_relief.jpg": ("https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/ldem_16.tif", _read_lola, 1737.4, 3.0,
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


def fetch_relief() -> None:
    """Reliefkarten für das HD-Paket (data/textures/hd/<körper>_relief.jpg)."""
    from PIL import Image

    HD_DIR.mkdir(parents=True, exist_ok=True)
    src = _sources(HD_DIR)
    for name, (url, reader, radius, exaggeration, credit, info) in RELIEF.items():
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
    img = Image.fromarray(enhance_colors(sky, saturation=saturation, core_sigma=core_sigma), "RGB")
    out = TEX / name
    img.save(out, quality=90, subsampling=0)                     # 4:4:4 – sonst verwischen Sternfarben
    src = _sources()
    src[name] = {"credit": STARS[1], "license": STARS[2], "info": STARS[3], "download": url,
                     "size": list(img.size), "note": f"Belichtung ×{exposure}, sRGB, Sternfarben ×{saturation}, Lichthöfe {core_sigma} px; aus der Plattkarte in ICRF/J2000 "
                                                     "ins Ekliptiksystem J2000 umgerechnet (Abbildung von vtkSkybox)"}
    _write_sources(src)
    print(f"  {img.size[0]}×{img.size[1]}, {out.stat().st_size / 1e6:.1f} MB")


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
        _fit_to_ephemeris(name, elem[name])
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["textures", "moontextures", "stars", "smallbodies", "satellites", "comets", "hd", "relief"])
    args = ap.parse_args()
    if args.only in (None, "textures"):
        fetch_textures()
    if args.only in (None, "moontextures"):
        fetch_moon_textures()
    if args.only in (None, "smallbodies"):
        fetch_small_bodies()
    if args.only in (None, "satellites"):
        fetch_satellites()
    if args.only in (None, "comets"):
        fetch_comets()
    if args.only in (None, "stars"):
        fetch_stars("8k")
        fetch_stars("16k")
    if args.only == "hd":                            # nur auf Wunsch: optionales HD-Paket
        fetch_hd()
    if args.only == "relief":
        fetch_relief()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
