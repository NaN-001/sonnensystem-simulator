"""3D-Szene mit PyVista/VTK: Körper, Spuren, Beschriftungen, Skalierung, Floating Origin."""
from __future__ import annotations

import colorsys
import math
import os
import sys
import time
import weakref
from pathlib import Path

import numpy as np
import pyvista as pv
from vtkmodules.vtkCommonCore import VTK_FONT_FILE, vtkCommand, vtkOutputWindow
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkRenderingCore import vtkSkybox, vtkTextActor
from PySide6.QtCore import QEvent, Qt, Signal
from pyvistaqt import QtInteractor


from .geometry import (COMPRESS_EXPONENT, TrailHistory, dash_polyline, display_radius, hill_radii, natural_center, neighbourhood_radius, orbital_period,
                       scale_distances, smooth_polyline, smoothstep)
from .orientation import display_rotation, spin_axis, synchronous_rotation
from . import comets as cometmod
from . import coorbital as comod
from . import satellites as satmod
from .custom_bodies import conic_points
from .smallbodies import GROUPS, load_groups, oort_cloud
from . import heliosphere as helio
from . import spacecraft_models as craftmod
from . import sectors as sectormod
from . import nearstars
from nbody_core.constants import jd_to_iso
from nbody_core.ephemeris import TRANS_NEPTUNIAN
from nbody_core.resources import DATA_DIR

from . import hd_textures as hd
from .i18n import num, thousands, tr

BACKGROUND = "#0b0d12"
BODY_COLORS = {
    "Sun": "#ffcc33", "Mercury": "#a8a29e", "Venus": "#e8d3a2", "Earth": "#3b82f6",
    "Moon": "#cbd5e1", "Mars": "#e2603a", "Jupiter": "#d6b48c", "Saturn": "#e9cf8a",
    "Uranus": "#7dd3fc", "Neptune": "#4f6ff0", "Pluto": "#bfa58a",
    # Kleinplaneten: Gürtel grau bis bräunlich, Eris und Haumea eishell, Makemake bis Quaoar rötlich
    "Ceres": "#a39d94", "Vesta": "#b8ab98", "Pallas": "#8f8b86", "Hygiea": "#77726c", "Interamnia": "#857e75",
    "Eris": "#ece8e2", "Haumea": "#dfe2e6", "Makemake": "#d9a27c", "Gonggong": "#c0705a", "Quaoar": "#b07a62",
}
# Große Planetenmonde (kinematisch, satellites.py): ungefähre Farbe der Oberfläche
BODY_COLORS.update({
    "Phobos": "#8c8178", "Deimos": "#a39585",
    "Io": "#e3cf63", "Europa": "#d8cbb2", "Ganymede": "#a1978a", "Callisto": "#6f665c",
    "Janus": "#bab6af", "Epimetheus": "#a8a49d",
    "Mimas": "#c9c6c1", "Enceladus": "#f1f5f9", "Tethys": "#dedbd5", "Dione": "#cfccc6",
    "Rhea": "#bdb8b0", "Titan": "#d9a441", "Iapetus": "#8f8578",
    "Miranda": "#bfbcb8", "Ariel": "#c7c4be", "Umbriel": "#7c7873", "Titania": "#b5ada3", "Oberon": "#9c9085",
    "Triton": "#d8c7c0", "Charon": "#9c948c",
})
HORSESHOE_COLORS = ("#f0b35a", "#6fb7e8")   # Ansicht „horseshoe“: zwei graue Monde und ihre Bahnen unterscheiden
CUSTOM_COLORS = ["#ee7fac", "#00b894", "#f2a600", "#9887ef", "#eb6263"]
GERMAN = {"Sun": "Sonne", "Mercury": "Merkur", "Venus": "Venus", "Earth": "Erde", "Moon": "Mond",
          "Mars": "Mars", "Jupiter": "Jupiter", "Saturn": "Saturn", "Uranus": "Uranus",
          "Neptune": "Neptun", "Pluto": "Pluto", **satmod.GERMAN_NAMES, **cometmod.GERMAN_NAMES}
MOON_MIN_RATIO = 4.0          # innerster Mond mindestens so viele Planetenradien entfernt (sofern echt mehr)
MOON_MIN_FRACTION = 0.06      # Monde mindestens so groß (Anteil ihres Bildabstands zum Planeten)
MOON_RESOLVE_PX = (8.0, 32.0)  # ab diesem Bildabstand Mond–Planet werden Planeten verkleinert / Bahnen gezeigt
TRAIL_PERIOD_S = 0.5          # so oft werden die Umlaufzeiten (= Spurlängen) neu bestimmt
LABEL_PX = 13                 # Schriftgröße in logischen Pixeln
LABEL_PRIORITY = {"star": 0, "blackhole": 1, "spacecraft": 1, "planet": 2, "dwarf": 3, "asteroid": 4, "comet": 4, "moon": 5}
MIN_PIXELS = 3.0
TRANSITION_S = 0.9            # Dauer von Kamerafahrten
FLY_S = 2.6                   # Anflug auf einen Körper (Doppelklick): langsamer, zur Tagseite
BODY_AMBIENT = 0.24           # Grundhelligkeit der Nachtseiten (Erde: Stadtlichter, daher dunkler)
EARTH_AMBIENT = 0.06
# Belichtung der beleuchteten Körper (Fragment-Shader nach der VTK-Beleuchtung): Helligkeit × Faktor, darüber
# eine weiche Schulter ab TONE_KNEE – helle Stellen laufen nicht mehr ins reine Weiß (Mondhochland, Saturnbänder,
# Wolken), die Tagseiten werden trotzdem heller. Erde heller (ihre Karte ist dunkel), Mond und Saturn dunkler.
TONE_KNEE = 0.62
BODY_EXPOSURE = {"Earth": 1.6, "Moon": 0.9, "Saturn": 0.92}
# Die Erde nur auf der Tagseite heller belichten: Auf der Nachtseite (nur Kopflicht, Licht der Lampen < 0,12)
# bleibt Faktor 1, sonst überstrahlt der Boden die Stadtlichter (seit 0.13 so). Übergang über das Sonnenlicht.
DAY_EXPOSURE_ONLY = {"Earth": (0.12, 0.4)}
DEFAULT_EXPOSURE = 1.2
RING_EXPOSURE = 0.9
POLE_VIEW_JD = 2461000.5       # Datum für die Polrichtung der Ansicht „pole“ (ändert sich kaum)
FILL = 0.7                    # Anteil der halben Bildhöhe, den die Fokus-Umgebung füllt
PICK_PX = 18                  # Fangradius für Mausklicks (logische Pixel)
PICK_PENALTY_PX = {"moon": 6, "spacecraft": 10}   # bei Überlappung gewinnen Sonne/Planeten
TOP_DIR = np.array([0.0, -0.35, 3.2]) / np.linalg.norm([0.0, -0.35, 3.2])
# Seiten- und Schrägansicht blicken aus +y, also in Richtung ekliptikale Länge 270°: Dort liegt das Zentrum
# der Milchstraße (Schütze, Länge 266°, Breite −5,6°) – mit Sternhimmel steht ihr hellster Teil im Hintergrund.
SIDE_DIR = np.array([0.0, 1.0, 0.06]) / np.linalg.norm([0.0, 1.0, 0.06])
OBLIQUE_DIR = np.array([0.0, math.cos(math.radians(30.0)), math.sin(math.radians(30.0))])   # 30° über der Ekliptik
GHOST_LABEL_APART_PX = 80     # Name des Geisterkörpers erst, wenn er so weit neben dem echten Körper steht
FAR_DWARFS = set(TRANS_NEPTUNIAN)   # bestimmen den Bildausschnitt nicht (Eris bis 98 AE, Bahnneigung 44°)
SYSTEM_DISTANCE = {"komprimiert": 7.1, "logarithmisch": 10.3, "linear": 6.4}   # Sonne im Fokus


def display_name(name: str, custom_names: dict[str, str] | None = None) -> str:
    if custom_names and name in custom_names:
        return custom_names[name]
    return tr(GERMAN.get(name, name))


TEXTURE_DIR = DATA_DIR / "textures"
TEXTURE_FILES = {"Sun": "sun.jpg", "Mercury": "mercury.jpg", "Venus": "venus.jpg", "Earth": "earth.jpg",
                 "Moon": "moon.jpg", "Mars": "mars.jpg", "Jupiter": "jupiter.jpg", "Saturn": "saturn.jpg",
                 "Uranus": "uranus.jpg", "Neptune": "neptune.jpg", "Pluto": "pluto.jpg",
                 # große Monde (NASA 3D Resources, tools/fetch_assets.py --only moontextures)
                 **{n: f"moons/{n.lower()}.jpg" for n in (
                     "Phobos", "Deimos", "Io", "Europa", "Ganymede", "Callisto", "Mimas", "Enceladus",
                     "Tethys", "Dione", "Rhea", "Titan", "Iapetus", "Miranda", "Ariel", "Umbriel",
                     "Titania", "Oberon", "Triton", "Charon")},
                 # Dawn-Karten (tools/fetch_assets.py --only minortextures); die übrigen Kleinplaneten einfarbig
                 "Ceres": "minor/ceres.jpg", "Vesta": "minor/vesta.jpg"}
FORECAST_COLOR = "#67e8f9"     # Vorhersagebahn eines Raumschiffs (gestrichelt)
BURN_COLOR = "#fb923c"         # geplante Manöver auf der Vorhersagebahn
FORECAST_DASH_PX = 14          # Strichlänge + Lücke in Bildpunkten
APPROACH_MARK_AU = 0.05        # nächste Annäherungen unter diesem Abstand markieren
# Integratorvergleich: Lauf A orange, Lauf B blau (je Körper eine eigene Schattierung), die Referenz
# (IAS15) hellgrau. Orange/Blau bleibt auch bei Rot-Grün-Schwäche gut unterscheidbar (geprüft:
# Farbabstand ΔE ≈ 25 bei Protanopie, auf dunklem und hellem Grund).
RUN_COLORS = ("#e86a2a", "#4597e4")
RUN_HUES = (0.056, 0.581)              # Farbton (HLS) für die Schattierungen
RUN_LIGHTNESS = ((0.42, 0.70), (0.45, 0.74))
REFERENCE_GRAY = "#c4c8cf"
# Sternkarten, größte zuerst: 16k (Vollbild auf Retina noch scharf) braucht Texturen bis 16384 px
SKY_MAPS = (("stars_16k.jpg", 16384), ("stars_8k.jpg", 8192))
# Astronomische Symbole (Erde ♁, Uranus ⛢ – die astronomischen Varianten) für die Planeten und Pluto der Vergleichsläufe, in der
# Farbe ihrer Bahn. Schrift: Teilmenge von DejaVu Sans (fonts/LICENSE_DEJAVU.txt) – die
# Systemschriften von VTK enthalten diese Zeichen nicht.
PLANET_SYMBOLS = {"Mercury": "\u263f", "Venus": "\u2640", "Earth": "\u2641", "Mars": "\u2642",
                  "Jupiter": "\u2643", "Saturn": "\u2644", "Uranus": "\u26e2", "Neptune": "\u2646",
                  "Pluto": "\u2647"}
SYMBOL_FONT = Path(__file__).resolve().parent / "fonts" / "DejaVuSans-Planeten.ttf"
SYMBOL_PX = 20
COMET_COLOR = "#bfe3f2"        # Kometenkern und -bahn (eisig hellblau)
COMET_ORBIT_OPACITY = 0.55
BLACK_HOLE_COLOR = "#b197fc"          # Spur und Name eines Schwarzen Lochs (Kugel schwarz)
NIGHT_SHELL = 1.004           # Stadtlichter-Schale knapp über der Erdoberfläche (Radius-Faktor)
NIGHT_TWILIGHT = (0.10, -0.12)  # cos(Sonnenhöhe): Lichter blenden zwischen diesen Werten ein
# Deckkraft der Lichter im Shader anheben (nach der Texturfilterung): Aus der Ferne mittelt die Grafikkarte jede
# Stadt mit ihrer dunklen Umgebung, die Lichter würden blass. Exponent < 1 hebt schwache Werte stärker an.
NIGHT_ALPHA_GAMMA = 0.55
NIGHT_GAIN = 1.25
NIGHT_SHADER = f"""//VTK::TCoord::Impl
    fragOutput0.a = pow(clamp(fragOutput0.a, 0.0, 1.0), {NIGHT_ALPHA_GAMMA:.3f});
    fragOutput0.rgb = min(fragOutput0.rgb * {NIGHT_GAIN:.3f}, vec3(1.0));
"""
SATURN_RING_KM = (74_658.0, 136_775.0)        # Innenrand C-Ring bis Außenrand A-Ring
SATURN_RADIUS_KM = 60_268.0
F_RING_KM = 140_180.0          # F-Ring: schmaler Staubring außerhalb des A-Rings (Mitte)
F_RING_HALF_KM = 800.0         # halbe Breite seines Netzes (Raum für die Verbreiterung aus der Ferne)
RING_SEGMENTS = 720            # Ringscheibe: Segmente je Umlauf (180 wirkten beim Heranzoomen eckig)
RING_ANISOTROPY = 16.0         # anisotrope Filterung der Ringtextur: Lücken bleiben bei flachem Blick scharf
KEPLER_ON, KEPLER_OFF = 32, 48   # Spurpunkte je Umlauf: darunter Bahnellipse statt Spur, darüber wieder Spur
SPIN_FREEZE_RATE = 1.0         # Tage/s: ab diesem Zeitraffer steht die Eigendrehung still (sonst Stroboskop)
CRAFT_MIN_PX = 6.0             # Sondenmodell erst ab diesem Bildradius (Pixel), darunter der Punkt
CRAFT_FILL = 0.35              # Doppelklick auf die fokussierte Sonde: Modell füllt so viel der halben Bildhöhe
AU_M = 149_597_870_700.0
NEAR_MIN_RATIO = 1e-8          # vordere/hintere Schnittebene höchstens so weit gespreizt (scene._near_to_surface)


def textured_sphere(n_lat: int = 64, n_lon: int = 128) -> pv.PolyData:
    """Einheitskugel im körperfesten System mit Kartenkoordinaten.

    x zeigt zum Nullmeridian, z zum Nordpol. Texturkoordinate u = (λ + 180°)/360°
    (Karte mit 0° in der Mitte, Osten rechts), v = (φ + 90°)/180° (Süden unten).
    Die Naht bei λ = ±180° hat doppelte Punkte, damit die Textur nicht verschmiert."""
    lon = np.linspace(-np.pi, np.pi, n_lon + 1)
    lat = np.linspace(-np.pi / 2, np.pi / 2, n_lat + 1)
    lo, la = np.meshgrid(lon, lat)                      # (n_lat+1, n_lon+1)
    pts = np.column_stack([(np.cos(la) * np.cos(lo)).ravel(), (np.cos(la) * np.sin(lo)).ravel(),
                           np.sin(la).ravel()])
    tc = np.column_stack([((lo + np.pi) / (2 * np.pi)).ravel(), ((la + np.pi / 2) / np.pi).ravel()])
    w = n_lon + 1
    faces = []
    for i in range(n_lat):
        for j in range(n_lon):
            a, b = i * w + j, i * w + j + 1
            c, d = (i + 1) * w + j + 1, (i + 1) * w + j
            faces.append([4, a, b, c, d])
    mesh = pv.PolyData(pts, np.array(faces).ravel())
    mesh.active_texture_coordinates = tc
    mesh.point_data["Normals"] = pts                   # exakte Kugelnormalen
    mesh.GetPointData().SetActiveNormals("Normals")
    return mesh


def _annulus(r_in: float, r_out: float, u: tuple[float, float], n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    phi = np.linspace(0, 2 * np.pi, n + 1)
    circle = np.column_stack([np.cos(phi), np.sin(phi), np.zeros(n + 1)])
    pts = np.vstack([r_in * circle, r_out * circle])
    tc = np.column_stack([np.repeat(u, n + 1), np.full(2 * (n + 1), 0.5)])
    j = np.arange(n)
    faces = np.column_stack([np.full(n, 4), j, j + 1, n + 2 + j, n + 1 + j])
    return pts, tc, faces


def ring_mesh(r_in: float, r_out: float, n: int = RING_SEGMENTS, f_ring: bool = True) -> pv.PolyData:
    """Ringscheibe in der Äquatorebene (z = 0), Radien in Einheiten des Planetenradius.
    u läuft radial von innen (0) nach außen (1) – passend zur Ringtextur. Dazu ein schmaler Kranz für den
    F-Ring (u = 1; sein Profil rechnet der Shader, RING_LIGHT)."""
    parts = [_annulus(r_in, r_out, (0.0, 1.0), n)]
    if f_ring:
        f, h = F_RING_KM / SATURN_RADIUS_KM, F_RING_HALF_KM / SATURN_RADIUS_KM
        parts.append(_annulus(f - h, f + h, (1.0, 1.0), n))
    offset, pts, tc, faces = 0, [], [], []
    for p_, t_, f_ in parts:
        faces.append(f_ + np.array([0, offset, offset, offset, offset]))
        pts.append(p_)
        tc.append(t_)
        offset += len(p_)
    mesh = pv.PolyData(np.vstack(pts), np.vstack(faces).ravel())
    mesh.active_texture_coordinates = np.vstack(tc)
    return mesh


def _load_texture(filename: str) -> pv.Texture | None:
    path = TEXTURE_DIR / filename
    if not path.exists():
        return None
    if filename == TEXTURE_FILES["Earth"]:
        return _make_texture(_lift_ocean(pv.read(str(path))))
    tex = pv.read_texture(str(path))
    tex.mipmap = True
    tex.interpolate = True
    return tex


# Erdkarte: Die Tiefsee ist fast schwarzblau (Blauanteil ≈ 0,1), der Kontrast zu Schelf und Küste ginge
# verloren. Blau dominierte Punkte bekommen darum als hellsten Kanal OCEAN_SCALE · max^OCEAN_GAMMA (Farbton
# bleibt): die dunkelste Stufe etwa doppelt so hell, das hellste Meeresblau (≈ 0,56) kaum verändert – es wird
# nicht weiß. Land, Wolken und Eis (nicht blau dominiert) bleiben, wie sie sind.
OCEAN_GAMMA = 0.6
OCEAN_BRIGHTEST = 0.6


def _lift_ocean(image):
    """Meeresblau der Erdkarte aufhellen (siehe OCEAN_GAMMA); ``image`` wie ``pv.read`` (uint8, RGB[A])."""
    name = "image" if "image" in image.point_data else image.point_data.keys()[0]
    data = image.point_data[name]
    rgb = np.asarray(data[:, :3], dtype=np.float32) / 255.0
    mx = rgb.max(axis=1)
    dom = (rgb[:, 2] - np.maximum(rgb[:, 0], rgb[:, 1])) / (rgb[:, 2] + 0.01)
    w = np.clip((dom - 0.15) / 0.2, 0.0, 1.0)
    w = w * w * (3.0 - 2.0 * w)                    # weicher Übergang an den Küsten
    scale = OCEAN_BRIGHTEST / OCEAN_BRIGHTEST ** OCEAN_GAMMA
    gain = np.minimum(scale * np.maximum(mx, 1e-3) ** (OCEAN_GAMMA - 1.0), 3.0)
    gain = 1.0 + w * np.maximum(gain - 1.0, 0.0)  # nur aufhellen
    out = np.asarray(data).copy()
    out[:, :3] = np.clip(rgb * gain[:, None] * 255.0 + 0.5, 0, 255).astype(np.uint8)
    image.point_data[name] = out
    return image


# Kleinste Texturgrenze der Grafik, ab der die Reliefkarten geladen werden (verkleinert, wenn die Grafik
# weniger als ihre Breite schafft – z. B. Raspberry Pi: 4096). HD-Farbkarten kommen, sobald die Grenze über
# der Breite der normalen Karte liegt (sonst brächten sie nichts).
RELIEF_MIN_TEXTURE = 4096


def _read_limited(path, limit: int | None = None):
    """Im Hintergrund-Thread: Bilddatei lesen; ist sie breiter als ``limit`` (GL_MAX_TEXTURE_SIZE), auf
    diese Breite verkleinern (Seitenverhältnis bleibt). Ergebnis wie ``pv.read``: Zeilen von unten nach oben."""
    if limit is None:
        return pv.read(str(path))
    from PIL import Image
    with Image.open(path) as im:
        if im.width <= limit:
            return pv.read(str(path))
        size = (limit, max(1, round(im.height * limit / im.width)))
        im.draft(im.mode, size)                  # JPEG: gleich verkleinert dekodieren (schnell auf dem Pi)
        im = im.resize(size, Image.LANCZOS)
        a = np.asarray(im)[::-1]
    grid = pv.ImageData(dimensions=(a.shape[1], a.shape[0], 1))
    grid.point_data["image"] = a.reshape(a.shape[0] * a.shape[1], -1)
    return grid


def _read_hd_images(path, night_path, limit: int | None = None):
    """Im Hintergrund-Thread: Bilddateien lesen (die Textur selbst entsteht im Hauptthread); mit Nachtkarte
    ist es die Erde – deren Meer wird aufgehellt (_lift_ocean)."""
    image = _read_limited(path, limit)
    return (_lift_ocean(image) if night_path is not None else image,
            _read_limited(night_path, limit) if night_path is not None else None)


# Reliefkarte (Normal-Map, hd_textures.RELIEF_FILES) im Fragment-Shader: Die Karte speichert je Punkt die
# Flächennormale im lokalen System (Osten, Norden, oben); aus der Texturkoordinate (u, v) = Länge/Breite
# ergibt sich dieses System auf der Einheitskugel, normalMatrix dreht es mit dem Körper in Kamerakoordinaten.
# Die übrige Beleuchtung (Sonne, Restlicht) bleibt die der VTK-Standardschattierung.
RELIEF_TEXTURE = "reliefTex"
RELIEF_SHADER = """//VTK::Normal::Impl
  {
    vec2 tcR = tcoordVCVSOutput;
    float lamR = 6.28318530718 * tcR.x - 3.14159265359;
    float phiR = 3.14159265359 * tcR.y - 1.57079632679;
    vec3 upR = vec3(cos(phiR) * cos(lamR), cos(phiR) * sin(lamR), sin(phiR));
    vec3 eastR = vec3(-sin(lamR), cos(lamR), 0.0);
    vec3 northR = cross(upR, eastR);
    vec3 nR = texture(reliefTex, tcR).xyz * 2.0 - 1.0;
    normalVCVSOutput = normalize(normalMatrix * (nR.x * eastR + nR.y * northR + nR.z * upR));
  }
"""


# Sonne: Randverdunkelung I(μ)/I(1) = 1 − u·(1 − μ) (μ = cos Blickwinkel, linear genähert; u im Roten
# kleiner als im Blauen, der Rand wird rötlicher). Die HD-Karte (SDO) ist ohne Randverdunkelung gebaut.
# Mit HD-Sonne kommt die Granulation dazu (Modell, hd_textures.SUN_GRANULATION): nahtlose Kachel,
# dreiachsig auf die Kugel gelegt (aus u, v = Länge/Breite rekonstruiert, keine Naht, kaum Verzerrung an
# den Polen); die Mipmaps mitteln sie weg, sobald eine Zelle kleiner als ein Bildpunkt ist.
SUN_LIMB_U = (0.50, 0.62, 0.75)
PROM_FADE_PX = (520.0, 900.0)   # Protuberanzen einblenden: ab dem Umschalten auf die HD-Sonne (0,8 · 2048/π)
PROM_EXTENT = 1.25         # Saumbild bis 1,25 Sonnenradien (tools/fetch_assets.py: SUN_PROM_EXTENT)
GRAN_TEXTURE = "granTex"
GRAN_SCALE = 8.9           # Kachelperioden je Sonnenradius: 60 Zellen je Kachel, Zellabstand ≈ 1300 km
GRAN_STRENGTH = 0.3        # Kachel: Standardabweichung 0,31 → etwa ±9 % Helligkeit (Scheibenmitte)
_SUN_LIMB = """
    vec3 nS = normalize(normalVCVSOutput);
    float muS = clamp(dot(nS, normalize(-vertexVC.xyz)), 0.0, 1.0);
    fragOutput0.rgb *= vec3(1.0) - vec3(%.3f, %.3f, %.3f) * (1.0 - muS);
""" % SUN_LIMB_U
# Gegen sichtbare Wiederholung der Kachel (Streifen): je Projektionsebene zwei Abtastungen – die zweite
# gedreht (37°), anders skaliert (×1,37) und verschoben –, gemischt nach einem unregelmäßigen, weichen
# Muster aus nicht aufeinander abgestimmten Sinuswellen (nur je Ort fest, keine Textur nötig).
_GRAN_PLANE = """
    {
      vec2 a = %(uv)s;
      vec2 b = mat2(0.7986, -0.6018, 0.6018, 0.7986) * a * 1.37 + vec2(0.31, 0.77);
      float m = sin(1.7 * a.x + 0.9 * sin(1.3 * a.y)) * sin(1.1 * a.y + 0.8 * sin(2.3 * a.x))
              + 0.5 * sin(2.9 * a.x - 1.9 * a.y + 1.0);
      m = smoothstep(-0.25, 0.25, m);
      gG += %(w)s * mix(texture(granTex, a).r, texture(granTex, b).r, m);
    }
"""
_SUN_GRAN = """
    vec2 tcG = tcoordVCVSOutput;
    float lamG = 6.28318530718 * tcG.x - 3.14159265359;
    float phiG = 3.14159265359 * tcG.y - 1.57079632679;
    vec3 pG = vec3(cos(phiG) * cos(lamG), cos(phiG) * sin(lamG), sin(phiG));
    vec3 wG = pow(abs(pG), vec3(12.0));
    wG /= wG.x + wG.y + wG.z;
    vec3 qG = pG * %.3f;
    float gG = 0.0;
""" % GRAN_SCALE + "".join(_GRAN_PLANE % {"uv": uv, "w": w} for uv, w in
                           (("qG.yz", "wG.x"), ("qG.xz", "wG.y"), ("qG.xy", "wG.z"))) + """
    fragOutput0.rgb *= 1.0 + %.3f * muS * (gG * 255.0 / 128.0 - 1.0);
""" % GRAN_STRENGTH
SUN_SHADER = "//VTK::Light::Impl\n  {" + _SUN_LIMB + "  }\n"
SUN_GRAN_SHADER = "//VTK::Light::Impl\n  {" + _SUN_LIMB + _SUN_GRAN + "  }\n"


# Schatten am Saturn (Fragment-Shader, vor der Belichtung). Alle Größen in Kamerakoordinaten (VC), vor jedem
# Bild gesetzt (SceneView._update_ring_uniforms): Saturnmitte, Radius, Sonnenort, Normale der Ringebene.
# Ring: Der Strahl vom Ringpunkt zur Sonne trifft die Saturnkugel -> Ring im Schatten (Rand leicht weich).
# Planet: Der Strahl vom Oberflächenpunkt zur Sonne schneidet die Ringebene im Abstand r; die Deckkraft der
# Ringtextur bei r schwächt das Sonnenlicht – die Streifen des Ringschattens.
# Abgeschwächt wird nur der Sonnenanteil der Beleuchtung (Grundhelligkeit + Kopflicht bleiben), sonst würde
# der Schatten dunkler als die Nachtseite: Faktor (g + s·d) / (g + d), d = Sonnenlicht, g = übriges Licht.
RING_SHADOW_SOFT = 0.012       # Breite des Schattenrands (Saturnradien, je Seite)
RING_SHADOW_DEPTH = 0.9        # Abschwächung des Sonnenlichts bei voller Deckkraft des Rings
RING_SHADOW_REST = 0.1         # Restlicht des Rings im Planetenschatten (statt der Grundhelligkeit RING_AMBIENT)
RING_PROFILE_N = 256           # Deckkraft des Rings, radial gemittelt, als Uniform-Feld für den Planeten-Shader
HEADLIGHT = 0.11               # Kopflicht (Intensität), siehe set_bodies
RING_AMBIENT, RING_DIFFUSE = 0.25, 0.8
RING_SHADOW_ON_RING = """
    vec3 dR = normalize(sunVC - vertexVC.xyz);
    vec3 wR = satCenterVC - vertexVC.xyz;
    if (length(wR) / satRadius > %(f_in).4f) discard;           // F-Ring nur mit Streumodell
    float tR = dot(wR, dR);
    float pR = sqrt(max(dot(wR, wR) - tR * tR, 0.0)) / satRadius;
    float litR = tR > 0.0 ? smoothstep(1.0 - %(soft).4f, 1.0 + %(soft).4f, pR) : 1.0;
    float sunR = %(diff).3f * abs(dot(ringNormalVC, dR));
    float headR = %(head).3f * abs(ringNormalVC.z);
    fragOutput0.rgb *= (%(rest).3f + headR + (%(amb).3f - %(rest).3f + sunR) * litR) / (%(amb).3f + headR + sunR);
""" % {"soft": RING_SHADOW_SOFT, "diff": RING_DIFFUSE, "amb": RING_AMBIENT, "head": HEADLIGHT,
       "rest": RING_SHADOW_REST, "f_in": (F_RING_KM - F_RING_HALF_KM - 50.0) / SATURN_RADIUS_KM}
RING_SHADOW_ON_PLANET = """
    vec3 dP = normalize(sunVC - vertexVC.xyz);
    float dnP = dot(dP, ringNormalVC);
    float shadeP = 1.0;
    if (abs(dnP) > 1e-5) {
      float tP = dot(satCenterVC - vertexVC.xyz, ringNormalVC) / dnP;
      float uP = (length(vertexVC.xyz + tP * dP - satCenterVC) / satRadius - ringRange.x)
                 / (ringRange.y - ringRange.x);
      if (tP > 0.0 && uP > 0.0 && uP < 1.0) {
        float xP = uP * %(last)d.0;
        int iP = min(int(xP), %(last)d - 1);
        shadeP = 1.0 - %(depth).3f * mix(ringOpacity[iP], ringOpacity[iP + 1], xP - float(iP));
      }
    }
    vec3 nP = normalize(normalVCVSOutput);
    float sunP = max(dot(nP, dP), 0.0);
    float restP = %(amb).3f + %(head).3f * max(nP.z, 0.0);
    fragOutput0.rgb *= (restP + sunP * shadeP) / (restP + sunP);
""" % {"depth": RING_SHADOW_DEPTH, "amb": BODY_AMBIENT, "head": HEADLIGHT, "last": RING_PROFILE_N - 1}


# Helligkeit des Rings (mit Ringtextur): Einfachstreuung in einer dünnen Teilchenschicht (Chandrasekhar), optische
# Dicke τ aus der Deckkraft der Textur (τ = −ln(1 − α)), μ0/μ = |cos| von Sonnen- und Blickrichtung zur Ringnormalen:
#   beleuchtete Seite  I ∝ μ0/(μ0+μ) · (1 − exp(−τ(1/μ0 + 1/μ)))
#   Rückseite          I ∝ μ0/(μ−μ0) · (exp(−τ/μ) − exp(−τ/μ0))      (Durchlicht: dichter B-Ring dunkel,
#                                                                         C-Ring und Cassini-Teilung hell)
# Deckkraft je nach Blickwinkel 1 − exp(−τ/μ): flach gesehen deckt der Ring stärker. Die Farbe wird durch diese
# Deckkraft geteilt (VTK multipliziert danach mit ihr). VTK legt die Textur erst nach //VTK::Light::Impl auf,
# deshalb steht der Code hinter //VTK::TCoord::Impl (Variable tcolor); ohne Textur gilt RING_SHADOW_ON_RING.
RING_COLOR = "#e6d3aa"         # Tönung der Ringtextur (blasser als die Planetenfarbe: Eis, wenig Staub)
RING_GAIN = 3.2                # Helligkeit der beleuchteten Seite (I/F-Modell -> Bildhelligkeit)
RING_BACK_GAIN = 1.6           # Rückseite: Ringteilchen streuen bevorzugt vorwärts
RING_SHADOW_KEEP = 0.25        # im Planetenschatten bleibt dieser Anteil (Wunsch: Ring dort noch zu ahnen)
RING_FLOOR = 0.035             # Restlicht (sonst verschwände der Ring zur Tag-und-Nacht-Gleiche ganz)
# Feinstruktur beim Heranzoomen (die Textur löst etwa 30 km auf): radiales Rauschen aus vier Oktaven
# (Perioden RINGLET_KM), das τ und Helligkeit leicht moduliert. Jede Oktave wird nur eingeblendet, wenn ihre
# Periode mehrere Bildpunkte breit ist (fwidth des Radius) – aus der Ferne bleibt das Bild ruhig, ohne Flimmern.
# Erfunden, aber im Charakter echt: Cassini zeigte Ringlets bis hinab zu wenigen Kilometern.
# F-Ring: Kern (Gauß, F_SIGMA_KM, τ F_TAU) und Staubhülle (F_SHEATH_*); ist ein Bildpunkt breiter als das Profil,
# wird es auf Bildpunktbreite verbreitert und τ im selben Maß gesenkt (gleiche Gesamthelligkeit: schwache Linie aus
# der Ferne, scharf aus der Nähe). Klumpen entlang des Umfangs (F_CLUMPS), Staub streut stark vorwärts (F_FORWARD).
RINGLET_KM = (3.0, 7.0, 16.0, 37.0)
RINGLET_TAU = 0.8              # Modulation von τ (± etwa die Hälfte bei allen Oktaven)
RINGLET_BRIGHT = 0.4           # Modulation der Helligkeit (dichte Ringe sind in τ gesättigt)
F_SIGMA_KM, F_TAU = 15.0, 0.5
F_SHEATH_KM, F_SHEATH_TAU = 160.0, 0.02
F_CLUMPS = 48.0                # Rauschzellen je Umfang
F_FORWARD = 3.0
F_COLOR = (0.62, 0.58, 0.55)
RING_LIGHT = """//VTK::TCoord::Impl
  {
    vec3 dQ = normalize(sunVC - vertexVC.xyz);
    vec3 vQ = normalize(-vertexVC.xyz);
    vec3 wQ = satCenterVC - vertexVC.xyz;
    vec3 inQ = -(wQ - dot(wQ, ringNormalVC) * ringNormalVC);      // von der Saturnmitte in der Ringebene
    float rKm = length(inQ) / satRadius * %(rkm).1f;
    // km je Bildpunkt in radialer Richtung, aus Entfernung und Bildwinkel je Bildpunkt (pixAngle), ohne Ableitungsfunktion:
    // Ableitungen sind nach einem discard (Transparenz-Durchgänge) undefiniert, der Pi-Treiber (V3D) lieferte 0
    vec3 eQ = normalize(inQ + vec3(1e-20));
    float sideQ = sqrt(max(1.0 - dot(eQ, vQ) * dot(eQ, vQ), 4e-4));
    float fwQ = max(length(vertexVC.xyz) * pixAngle / satRadius * %(rkm).1f / sideQ, 1e-3);
    float sQ = dot(ringNormalVC, dQ), cQ = dot(ringNormalVC, vQ);
    float mu0 = max(abs(sQ), 0.002), mu = max(abs(cQ), 0.002);
    // fast durchsichtige Stellen der Textur (Ringränder) sind dunkelblau gefärbt – durch die Deckkraft geteilt
    // ergäbe das blaue Linien; dort nur die Helligkeit übernehmen
    vec3 albQ = mix(vec3(dot(tcolor.rgb, vec3(0.30, 0.59, 0.11))), tcolor.rgb, smoothstep(0.05, 0.3, tcolor.a));
    float tau, briQ = 1.0, fwdQ = 1.0;
    if (rKm > %(f_in).1f) {
      float sc = max(%(f_sig).2f, fwQ), sh = max(%(sh_sig).2f, fwQ), dr = rKm - %(f_r).1f;
      tau = %(f_tau).3f * %(f_sig).2f / sc * exp(-0.5 * dr * dr / (sc * sc))
          + %(sh_tau).4f * %(sh_sig).2f / sh * exp(-0.5 * dr * dr / (sh * sh));
      vec3 yQ = cross(ringNormalVC, ringXVC);
      float aC = (atan(dot(inQ, yQ), dot(inQ, ringXVC)) / 6.28318530718 + 0.5) * %(clumps).1f;
      float iC = floor(aC), fC = fract(aC);
      briQ = 0.6 + 0.8 * mix(ringHash(iC), ringHash(mod(iC + 1.0, %(clumps).1f)), fC * fC * (3.0 - 2.0 * fC));
      albQ = vec3(%(f_col)s);
      fwdQ = %(f_fwd).2f;
    } else {
      tau = -log(1.0 - min(tcolor.a, 0.995));
      float nQ = 0.0;
      for (int k = 0; k < 4; ++k) {
        float per = k == 0 ? %(p0).1f : (k == 1 ? %(p1).1f : (k == 2 ? %(p2).1f : %(p3).1f));
        float wK = smoothstep(2.0 * fwQ, 5.0 * fwQ, per);
        float xK = rKm / per + 37.0 * float(k);
        float iK = floor(xK), fK = fract(xK);
        nQ += wK * 0.5 * (mix(ringHash(iK), ringHash(iK + 1.0), fK * fK * (3.0 - 2.0 * fK)) - 0.5);
      }
      tau *= max(0.0, 1.0 + %(rl_tau).3f * nQ);
      briQ = 1.0 + %(rl_bri).3f * nQ;
    }
    float aQ = 1.0 - exp(-tau / mu);
    float iQ;
    if (sQ * cQ > 0.0)
      iQ = %(gain).3f * mu0 / (mu0 + mu) * (1.0 - exp(-tau * (1.0 / mu0 + 1.0 / mu)));
    else if (abs(mu - mu0) < 1e-3)
      iQ = fwdQ * %(back).3f * %(gain).3f * tau / mu0 * exp(-tau / mu0);
    else
      iQ = fwdQ * %(back).3f * %(gain).3f * mu0 / (mu - mu0) * (exp(-tau / mu) - exp(-tau / mu0));
    float tQ = dot(wQ, dQ);
    float pQ = sqrt(max(dot(wQ, wQ) - tQ * tQ, 0.0)) / satRadius;
    iQ *= briQ * (tQ > 0.0 ? mix(%(keep).3f, 1.0, smoothstep(1.0 - %(soft).4f, 1.0 + %(soft).4f, pQ)) : 1.0);
    vec3 cT = albQ * diffuseColorUniform * (iQ / max(aQ, 0.02) + %(floor).3f) * %(exp).3f;
    vec3 overT = max(cT - vec3(%(knee).3f), vec3(0.0));
    fragOutput0 = vec4(min(cT, vec3(%(knee).3f)) + %(room).3f * (vec3(1.0) - exp(-overT / %(room).3f)), aQ);
//RING_DEBUG
  }
""" % {"gain": RING_GAIN, "back": RING_BACK_GAIN, "floor": RING_FLOOR, "soft": RING_SHADOW_SOFT,
       "exp": RING_EXPOSURE, "knee": TONE_KNEE, "room": 1.0 - TONE_KNEE, "keep": RING_SHADOW_KEEP,
       "rkm": SATURN_RADIUS_KM, "f_in": F_RING_KM - F_RING_HALF_KM - 50.0, "f_r": F_RING_KM,
       "f_sig": F_SIGMA_KM, "f_tau": F_TAU, "sh_sig": F_SHEATH_KM, "sh_tau": F_SHEATH_TAU, "clumps": F_CLUMPS,
       "f_col": ", ".join(f"{c:.3f}" for c in F_COLOR), "f_fwd": F_FORWARD,
       "p0": RINGLET_KM[0], "p1": RINGLET_KM[1], "p2": RINGLET_KM[2], "p3": RINGLET_KM[3],
       "rl_tau": RINGLET_TAU, "rl_bri": RINGLET_BRIGHT}


# Sicherung: Lässt sich ein Saturn-Shader auf einem Rechner nicht übersetzen (Grafiktreiber, z. B. Mesa V3D auf dem
# Raspberry Pi), zeichnete VTK den Körper bzw. Ring gar nicht. SceneView._on_vtk_error erkennt den Fehler an der
# Meldung von vtkShaderProgram (sie enthält den Quelltext) und schaltet auf die einfache Darstellung (Stand 0.13):
# Ring mit Textur und VTK-Licht ohne Streumodell und Schatten, Saturn ohne Ringschatten.
SAFE_SHADERS = {"ring": False, "planet": False}
SHADER_MARKS = (("ring", "float rKm"), ("ring", "float litR"), ("planet", "ringOpacity[i"))


# Diagnose auf fremden Grafiktreibern: SONNENSYSTEM_RING_DEBUG=1…7 zeigt einen Zwischenwert des Ring-Shaders deckend
# als Farbe (1 Texturfarbe, 2 Texturdeckkraft, 3 berechnete Deckkraft, 4 Helligkeit iQ, 5 μ0/μ/Seite,
# 6 Radius und Bildpunktgröße, 7 Albedo·Farbe ohne Tonkurve); SONNENSYSTEM_RING_ANISO=0 schaltet die anisotrope
# Filterung ab.
RING_DEBUG_OUT = {
    1: "fragOutput0 = vec4(tcolor.rgb, 1.0);",
    2: "fragOutput0 = vec4(vec3(tcolor.a), 1.0);",
    3: "fragOutput0 = vec4(vec3(aQ), 1.0);",
    4: "fragOutput0 = vec4(vec3(clamp(0.5 * iQ, 0.0, 1.0)), 1.0);",
    5: "fragOutput0 = vec4(mu0, mu, sQ * cQ > 0.0 ? 1.0 : 0.0, 1.0);",
    6: "fragOutput0 = vec4(rKm / 140000.0, clamp(log(fwQ) / 6.9 + 0.5, 0.0, 1.0), 0.0, 1.0);",
    7: "fragOutput0 = vec4(clamp(albQ * diffuseColorUniform * 2.0, 0.0, 1.0), 1.0);",
    8: "fragOutput0.a = 1.0;",
    9: "fragOutput0.rgb = vec3(1.0, 0.5, 0.0);",
    10: "fragOutput0 = vec4(1.0, 0.5, 0.0, 0.8);",
}
try:
    RING_DEBUG = [int(os.environ.get("SONNENSYSTEM_RING_DEBUG", "0"))]   # zur Laufzeit änderbar (--ringcheck)
except ValueError:
    RING_DEBUG = [0]


def use_oit(capabilities: str) -> bool:
    """Ordnungsunabhängige Transparenz (VTK-Standard) verwenden? Nicht mit dem Broadcom-V3D-Treiber
    (Raspberry Pi 4/5): Er mischt die Deckkraft dort umgekehrt – der Saturnring wird durchsichtig, wo er dicht
    ist. ``capabilities``: Bericht des Grafiktreibers (vtkRenderWindow.ReportCapabilities); die Umgebungs-
    variable SONNENSYSTEM_OIT=0/1 erzwingt aus/an."""
    forced = os.environ.get("SONNENSYSTEM_OIT")
    if forced in ("0", "1"):
        return forced == "1"
    return "V3D" not in capabilities


def _ring_light() -> str:
    out = RING_DEBUG_OUT.get(RING_DEBUG[0])
    return RING_LIGHT.replace("//RING_DEBUG", "    " + out) if out else RING_LIGHT


# Pseudozufall für Ringlets und F-Ring-Klumpen nur mit Gleitkomma („hash without sine“): Der Ganzzahl-Hash
# (uint) rechnete auf dem Raspberry Pi falsch – der Ring wurde schwarz.
RING_HASH = """//VTK::TCoord::Dec
float ringHash(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
"""


def _set_ring_shader(actor, textured: bool) -> None:
    """Ring mit Textur: Streumodell (RING_LIGHT); ohne (Vergleichsmodus): VTK-Licht mit Schatten und Tonkurve.
    Nach einem Übersetzungsfehler (SAFE_SHADERS) nur Tonkurve."""
    shader = actor.GetShaderProperty()
    shader.ClearAllFragmentShaderReplacements()
    if SAFE_SHADERS["ring"]:
        _set_tone(actor, RING_EXPOSURE)
    elif textured:
        shader.AddFragmentShaderReplacement("//VTK::TCoord::Dec", True, RING_HASH, False)
        shader.AddFragmentShaderReplacement("//VTK::TCoord::Impl", True, _ring_light(), False)
    else:
        _set_tone(actor, RING_EXPOSURE, RING_SHADOW_ON_RING)


def ring_profile(texture, n: int = RING_PROFILE_N) -> np.ndarray:
    """Deckkraft der Ringtextur (Alphakanal, über die Höhe gemittelt) an n gleichabständigen Radien u = 0…1,
    zuvor auf n Abschnitte gemittelt – feinere Lücken als ein Abschnitt verwischen zu Halbschatten."""
    image = texture.to_image()
    name = image.point_data.keys()[0]
    w, h = image.dimensions[0], image.dimensions[1]
    alpha = np.asarray(image.point_data[name])[:, 3].reshape(h, w).mean(axis=0) / 255.0
    edges = np.linspace(0.0, 1.0, n + 1)
    cum = np.concatenate([[0.0], np.cumsum(alpha)]) / w            # Integral der Deckkraft über u
    box = np.diff(np.interp(edges, np.linspace(0.0, 1.0, w + 1), cum)) * n   # Mittel je Abschnitt
    return np.interp(np.linspace(0.0, 1.0, n), (edges[:-1] + edges[1:]) / 2, box)


def _tone_shader(exposure: float, pre: str = "", day_only: tuple[float, float] | None = None) -> str:
    """``day_only``: Belichtung nur, wo Licht ankommt – Faktor 1 bis zur ersten, voll ab der zweiten Schwelle
    des Lichts aller Lampen (VTK-Variable ``diffuse``)."""
    room = 1.0 - TONE_KNEE
    factor = (f"mix(1.0, {exposure:.3f}, smoothstep({day_only[0]:.3f}, {day_only[1]:.3f}, "
              f"max(max(diffuse.r, diffuse.g), diffuse.b)))" if day_only else f"{exposure:.3f}")
    return f"""//VTK::Light::Impl
  {{{pre}
    vec3 cT = fragOutput0.rgb * {factor};
    vec3 overT = max(cT - vec3({TONE_KNEE:.3f}), vec3(0.0));
    fragOutput0.rgb = min(cT, vec3({TONE_KNEE:.3f})) + {room:.3f} * (vec3(1.0) - exp(-overT / {room:.3f}));
  }}
"""


def _set_tone(actor, exposure: float, pre: str = "", day_only: tuple[float, float] | None = None) -> None:
    """Belichtung mit weicher Schulter (TONE_KNEE) für einen beleuchteten Körper oder Ring; ``pre``: Shader-Code
    davor (Ringschatten)."""
    actor.GetShaderProperty().AddFragmentShaderReplacement("//VTK::Light::Impl", True,
                                                           _tone_shader(exposure, pre, day_only), False)


def _body_tone(name: str, actor) -> None:
    shadow = name == "Saturn" and not SAFE_SHADERS["planet"]
    _set_tone(actor, BODY_EXPOSURE.get(name, DEFAULT_EXPOSURE), RING_SHADOW_ON_PLANET if shadow else "",
              DAY_EXPOSURE_ONLY.get(name))


def _set_sun_shader(actor, granulation) -> None:
    """Shader der Sonne setzen; ``granulation``: Kachel-Textur oder None."""
    prop, shader = actor.GetProperty(), actor.GetShaderProperty()
    shader.ClearAllFragmentShaderReplacements()
    if granulation is None:
        prop.RemoveTexture(GRAN_TEXTURE)
        shader.AddFragmentShaderReplacement("//VTK::Light::Impl", True, SUN_SHADER, False)
    else:
        prop.SetTexture(GRAN_TEXTURE, granulation)
        shader.AddFragmentShaderReplacement("//VTK::Light::Impl", True, SUN_GRAN_SHADER, False)


def _make_texture(image) -> pv.Texture:
    tex = pv.Texture(image)
    tex.mipmap = True
    tex.interpolate = True
    return tex


def _semi_major(dr: np.ndarray, dv: np.ndarray | None, mu: np.ndarray | None, r: np.ndarray) -> np.ndarray:
    """Oskulierende große Halbachsen a = 1 / (2/r − v²/μ) der Monde um ihren Planeten; ohne Geschwindigkeit oder
    bei ungebundener Bahn der momentane Abstand. Auf 0,5 … 2 r begrenzt (gestörte, sehr exzentrische Bahnen)."""
    if dv is None or mu is None:
        return r
    mu = np.broadcast_to(np.asarray(mu, dtype=float), r.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 2.0 / r - np.einsum("ij,ij->i", dv, dv) / mu
        a = np.where((inv > 0) & (mu > 0), 1.0 / inv, r)
    return np.clip(a, 0.5 * r, 2.0 * r)


def _box_hits_disc(box: tuple[float, float, float, float], disc: tuple[float, float, float]) -> bool:
    """Überdeckt das Rechteck (x0, y0, x1, y1) die Kreisscheibe (x, y, r)?"""
    x, y, r = disc
    nx, ny = min(max(x, box[0]), box[2]), min(max(y, box[1]), box[3])
    return (x - nx) ** 2 + (y - ny) ** 2 < r * r


def _ray_hits_sphere(eye: np.ndarray, target: np.ndarray, center: np.ndarray, radius: float) -> bool:
    """Trifft der Sehstrahl vom Auge zum Punkt ``target`` die Kugel, bevor er ``target`` erreicht?"""
    v = target - eye
    length = float(np.linalg.norm(v))
    if length == 0.0:
        return False
    w = center - eye
    tc = float(w @ v) / length
    perp2 = float(w @ w) - tc * tc
    if perp2 >= radius * radius:
        return False
    t_hit = tc - math.sqrt(radius * radius - perp2)
    return 0.0 < t_hit < length


def _place(actor, pos, scale: float, rot: np.ndarray | None) -> None:
    """Körper platzieren: x_welt = pos + scale · rot · x_körper.

    Alles steckt in einer einzigen UserMatrix (Position/Skalierung des Actors bleiben neutral).
    Grund: VTK wendet die UserMatrix NACH Position/Skalierung an – eine reine Drehmatrix
    würde sonst die Position um den Ursprung mitdrehen."""
    r = np.eye(3) if rot is None else rot
    m = vtkMatrix4x4()
    for i in range(3):
        for j in range(3):
            m.SetElement(i, j, float(scale * r[i, j]))
        m.SetElement(i, 3, float(pos[i]))
    actor.SetPosition(0.0, 0.0, 0.0)
    actor.SetScale(1.0)
    actor.SetUserMatrix(m)


def _set_points(poly: pv.PolyData, pts: np.ndarray) -> None:
    """Punktwolke ersetzen; die Vertex-Zellen müssen zur neuen Punktzahl passen."""
    poly.points = np.asarray(pts, dtype=np.float32)
    poly.verts = np.column_stack([np.ones(len(pts), dtype=int), np.arange(len(pts))]).ravel()


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


class SceneView(QtInteractor):
    """3D-Ansicht. Der Fokus-Körper liegt immer im Ursprung (Floating Origin, die Kamera
    „verfolgt“ ihn). Fokuswechsel und Ansichtswechsel laufen als weiche Kamerafahrten."""

    bodyClicked = Signal(str)          # einfacher Klick auf einen Körper/Namen
    bodyDoubleClicked = Signal(str)    # Doppelklick
    exitClicked = Signal()             # Klick auf „Vollbild beenden“ (Einblendung oben rechts)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_background(BACKGROUND)
        self.distance_mode = "komprimiert"
        self.size_factor = 631.0
        self.focus = "Sun"
        self.show_trails = True
        self.show_tails = True                     # Kometenschweife
        self._comets: set[str] = set()
        self._comet_set = None                     # comets.CometSet (Bahnellipsen)
        self._comet_radius_km: dict[str, float] = {}
        self.full_orbits: set[str] = set()   # Rechtsklick: ganze Kepler-Bahnellipse (Kometen: statt Bahnstück)
        self._tail_poly = None
        self._tail_actor = None
        self.show_city_lights = True
        self.show_labels = True
        self.no_labels: set[str] = set()           # einzelne Körper ohne Namen (Körperliste, Rechtsklick)
        self.horseshoe: dict | None = None         # Bahntausch im mitdrehenden System (Ansicht „horseshoe“)
        self._horseshoe_text = None
        self.follow_sun = False                    # Kamera dreht mit der Sonnenrichtung (Ansicht „followSun“)
        self._follow_az: float | None = None
        self.hidden: set[str] = set()
        self._names: list[str] = []
        self._actors: dict[str, dict] = {}
        self._trail: TrailHistory | None = None     # absolute Positionen, ältere ausgedünnt
        self._trail_spans: list[float | None] = []   # Spurlänge je Körper = eine Umlaufzeit (Tage)
        self._trail_centers: list[int] = []            # Zentralkörper je Körper (natural_center)
        self.kepler_orbits: set[str] = set()            # siehe _update_trails
        self._trail_spans_at = -1.0
        self._generation = -1
        self.area_sectors: dict | None = None           # Flächensegmente (Kepler II), sectors.parse
        self.start_view: str | None = None              # Szenario: "top", "oblique" oder "side" (view.camera)
        self._sector_hist: sectormod.SectorHistory | None = None
        self._sector_actor = None
        self._sector_mesh = None
        self._sector_labels: list = []
        self._sphere = textured_sphere()
        self._ring = ring_mesh(SATURN_RING_KM[0] / SATURN_RADIUS_KM, SATURN_RING_KM[1] / SATURN_RADIUS_KM)
        self._textures: dict[str, pv.Texture | None] = {}
        self._ring_profile: np.ndarray | None = None   # Deckkraft des Rings über den Radius (ring_profile)
        self.show_textures = True
        self._sky: vtkSkybox | None = None
        self._sky_base: np.ndarray | None = None
        self._max_texture: int | None = None           # GL_MAX_TEXTURE_SIZE, beim ersten Bild abgefragt
        self._sky_upgrade = False
        self._sky_map: tuple[str, int] | None = None   # geladene Sternkarte (Datei, Breite)
        # HD-Karten (hd_textures.py): Körper -> {"state": "loading"|"on"|"missing"|"failed", ...}
        self.hd_enabled = True
        self._hd: dict[str, dict] = {}
        self._hd_pool = None
        self._relief: dict[str, dict] = {}           # Reliefkarten, Zustände wie bei _hd
        self._sun_extras_on = False                     # Granulation und Protuberanzen-Saum (HD-Sonne)
        self._prom_actor = None
        self._spin_jd: float | None = None           # Datum, bei dem die Eigendrehung angehalten wurde
        self.sky_brightness = 0.6
        # Nahe Sterne vor der Sternkarte (Parallaxe, nearstars.py): Lichtpunkte in der Himmelsebene
        self.show_near_stars = False
        self.show_near_names = False
        self._near: dict | None = None
        self._near_ctx: tuple[np.ndarray, np.ndarray, float | None] | None = None   # Fokus, Sonne (AE), jd
        # Kleinkörper (Punktwolken): Gruppe -> {"orbits", "poly", "actor"}
        self._small: dict[str, dict] = {}
        self._small_cache: tuple[float, dict[str, np.ndarray]] | None = None
        self.show_small = {key: False for key in GROUPS}
        self.show_oort = False
        self._oort: dict | None = None
        # Heliosphäre (schematisch): Fläche -> {"helio", "poly", "actor", "normals", …}; Deckkraft je Blickwinkel
        self.show_heliosphere = False
        self.craft_models: dict[str, str] = {}     # Körper → Sondenmodell (Szenario: customBodies[].model)
        self._craft: dict[str, dict] = {}
        self._craft_renderer = None
        self._model_zoom = False
        self._helio: dict[str, dict] = {}
        self._helio_offset: np.ndarray | None = None      # Sonne relativ zum Fokus (für die Anzeige)
        # weite Punktwolken (Oortsche Wolke) dürfen die vordere Schnittebene nicht nach außen schieben
        self.renderer.SetNearClippingPlaneTolerance(1e-5)
        # Transparenz: VTK mischt durchscheinende Flächen ordnungsunabhängig (OIT); wo der Treiber das falsch
        # rechnet, gewöhnliches Alpha-Blending (use_oit, beim ersten Zeichnen geprüft)
        self.renderer.SetUseOIT(use_oit(""))
        self.renderer.AddObserver("StartEvent", self._query_max_texture)   # für HD-Karten, auch ohne Sternhimmel
        self._surfaces: tuple[np.ndarray, np.ndarray] = (np.zeros((0, 3)), np.zeros(0))   # Körper im Bild
        self.renderer.AddObserver("StartEvent", self._near_to_surface)
        self.renderer.AddObserver("StartEvent", self._update_ring_uniforms)
        self.renderer.AddObserver("StartEvent", self._update_heliosphere_alpha)
        ref = weakref.ref(self)

        def vtk_error(_obj, _event, text=None):
            view = ref()
            if view is not None:
                view._on_vtk_error(str(text or ""))
        vtk_error.CallDataType = "string0"
        self._vtk_error_observer = vtkOutputWindow.GetInstance().AddObserver(vtkCommand.ErrorEvent, vtk_error)
        self.add_axes(color="#9c9c9c", line_width=1)
        self._camera_initialized = False
        self._origin_anim: dict | None = None      # Fokuswechsel: Ursprung gleitet zum neuen Körper
        self._cam_anim: dict | None = None         # Richtung/Entfernung/Brennpunkt der Kamera
        self._want_zoom = False                    # Entfernung beim nächsten Schnappschuss an Fokus anpassen
        self.view_radius_au: float | None = None   # Szenario (view.viewRadiusAu): Bildradius bei Fokus Sonne
        self.view_radius_body: str | None = None   # … und beim Fokuskörper des Szenarios (view.focus)
        self._want_dir: np.ndarray | None = None
        self._fly = False                            # nächste Kamerafahrt: Anflug zur Tagseite
        self._want_up: np.ndarray | None = None
        self._screen: dict[str, tuple] = {}       # Name -> (x, y, Namensfeld oder None) in Display-Pixeln
        self._press_pos: tuple[int, int] | None = None
        self._no_pick: set[str] = set()            # z. B. Raumschiffe vor dem Start
        self._kinds: dict[str, str] = {}
        self._parents: dict[str, str] = {}         # Mond -> Planet
        self._moon_weight: dict[str, float] = {}
        self._satellites = {sat.name: sat for sat in satmod.load()}

    # ---------------------------------------------------------------- Aufbau
    def set_bodies(self, names: list[str], custom_names: dict[str, str], kinds: list[str] | None = None) -> None:
        for parts in self._actors.values():
            for key in ("actor", "trail_actor", "ring_actor", "night_actor"):
                if parts.get(key) is not None:
                    self.remove_actor(parts[key], render=False)
            self.renderer.RemoveViewProp(parts["label"])
        self._actors.clear()
        for parts in (self._ghosts or {}).values():
            for key in ("sphere", "track_actor", "link_actor"):
                self.remove_actor(parts[key], render=False)
            self.renderer.RemoveViewProp(parts["label"])
        self._ghosts = {}
        self._set_craft(names, kinds)
        self._hd.clear()                               # neue Körper tragen erst die normale Karte
        self._relief.clear()
        self._set_sun_extras(False)
        self._label_shift: dict[str, int] = {}
        self._names = list(names)
        if kinds is not None:
            self._kinds = dict(zip(self._names, kinds))
        custom_index = 0
        for name in names:
            kind = kinds[names.index(name)] if kinds is not None else ""
            if name in BODY_COLORS:
                color = BODY_COLORS[name]
            elif kind == "comet":
                color = COMET_COLOR
            elif kind == "blackhole":
                color = BLACK_HOLE_COLOR                 # Spur und Name; die Kugel selbst bleibt schwarz
            else:
                color = CUSTOM_COLORS[custom_index % len(CUSTOM_COLORS)]
                custom_index += 1
            is_sun = name == "Sun" or (kinds is not None and kinds[names.index(name)] == "star")
            if name in TEXTURE_FILES and name not in self._textures:
                self._textures[name] = _load_texture(TEXTURE_FILES[name])
            tex = self._textures.get(name)
            actor = self.add_mesh(self._sphere, color=color, smooth_shading=True, reset_camera=False,
                                  ambient=1.0 if is_sun else (EARTH_AMBIENT if name == "Earth" else BODY_AMBIENT),
                                  diffuse=0.0 if is_sun else 1.0,
                                  specular=0.0, name=f"body:{name}", render=False)
            # Rückseiten nicht zeichnen: Am Rand der Kugel liegen Vorder- und Rückseite in der Tiefe fast
            # gleichauf; bei der großen Tiefenspanne der Szene gewann dort sonst stellenweise die
            # (zweiseitig beleuchtete) Rückseite – einzelne helle Pixel, die beim Bewegen funkeln.
            actor.GetProperty().BackfaceCullingOn()
            if kind == "blackhole":                      # kein Licht, keine Farbe: verdeckt nur die Sterne
                actor.GetProperty().SetAmbient(0.0)
                actor.GetProperty().SetDiffuse(0.0)
            if name == "Sun":
                _set_sun_shader(actor, None)
            elif not is_sun and kind != "blackhole":
                _body_tone(name, actor)
            ring_actor = None
            if name == "Saturn":
                if "ring" not in self._textures:
                    self._textures["ring"] = _load_texture("saturn_ring_alpha.png")
                    if self._textures["ring"] is not None and os.environ.get("SONNENSYSTEM_RING_ANISO") != "0":
                        self._textures["ring"].SetMaximumAnisotropicFiltering(RING_ANISOTROPY)
                ring_actor = self.add_mesh(self._ring, color=RING_COLOR, reset_camera=False, ambient=RING_AMBIENT,
                                           diffuse=RING_DIFFUSE, specular=0.0, name="ring:Saturn", render=False,
                                           texture=self._textures["ring"], opacity=0.9 if self._textures["ring"] is None else 1.0)
                ring_actor.GetProperty().BackfaceCullingOff()
                _set_ring_shader(ring_actor, self._textures["ring"] is not None)
                if self._ring_profile is None:
                    ring_tex = self._textures["ring"]
                    self._ring_profile = ring_profile(ring_tex) if ring_tex is not None else np.zeros(RING_PROFILE_N)
                actor.GetShaderProperty().GetFragmentCustomUniforms().SetUniform1fv(
                    "ringOpacity", RING_PROFILE_N, [float(x) for x in self._ring_profile])
                for part in (ring_actor, actor):              # Startwerte, bis _update_ring_uniforms greift
                    uni = part.GetShaderProperty().GetFragmentCustomUniforms()
                    for key, val in (("satCenterVC", [0.0, 0.0, -1e9]), ("sunVC", [0.0, 0.0, 1e9]),
                                     ("ringNormalVC", [0.0, 0.0, 1.0]), ("ringXVC", [1.0, 0.0, 0.0])):
                        uni.SetUniform3f(key, val)
                    uni.SetUniformf("satRadius", 1.0)
                ring_actor.GetShaderProperty().GetFragmentCustomUniforms().SetUniformf("pixAngle", 1e-3)
                uni.SetUniform2f("ringRange", [SATURN_RING_KM[0] / SATURN_RADIUS_KM,
                                               SATURN_RING_KM[1] / SATURN_RADIUS_KM])
            trail = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
            trail_actor = self.add_mesh(trail, color=color, line_width=1.5, opacity=0.55,
                                        reset_camera=False, name=f"trail:{name}", render=False,
                                        lighting=False)
            # 2D-Text über dem Bild: unabhängig von Beleuchtung und Blickrichtung
            label = vtkTextActor()
            label.SetInput(display_name(name, custom_names))
            prop = label.GetTextProperty()
            prop.SetFontSize(LABEL_PX)          # VTK skaliert selbst für Retina
            prop.SetBold(True)
            prop.SetColor(0.88, 0.90, 0.93)        # Textfarbe neutral, Identität trägt die Kugel
            prop.ShadowOn()
            prop.SetShadowOffset(1, -1)
            prop.SetVerticalJustificationToCentered()
            label.PickableOff()
            self.renderer.AddViewProp(label)
            self._actors[name] = {"actor": actor, "trail": trail, "trail_actor": trail_actor,
                                  "label": label, "color": color, "texture": tex, "ring_actor": ring_actor,
                                  "night_actor": self._make_night_actor() if name == "Earth" else None}
            self._apply_texture(name)
        self.reset_trails()
        # Sonne als Lichtquelle in der Bildmitte des Sonnensystems
        self.remove_all_lights()
        self._sun_light = pv.Light(light_type="scene light", intensity=1.0)
        self._sun_light.positional = True
        self._sun_light.cone_angle = 180
        self.add_light(self._sun_light)
        self.add_light(pv.Light(light_type="headlight", intensity=HEADLIGHT))

    def _make_night_actor(self):
        """Stadtlichter (Black Marble) als selbstleuchtende Schale über der Erde.

        Die Deckkraft steckt je Punkt in RGBA-Farben, die die Textur modulieren; sie wird in
        jedem Bild aus dem Sonnenstand berechnet (nur Nachtseite, weicher Übergang)."""
        if "night" not in self._textures:
            self._textures["night"] = _load_texture("earth_night.png")
        tex = self._textures["night"]
        if tex is None:
            return None
        mesh = textured_sphere()
        mesh.point_data["night"] = np.zeros((mesh.n_points, 4), dtype=np.uint8)
        mesh.point_data["night"][:, :3] = 255
        self._night_mesh = mesh
        actor = self.add_mesh(mesh, scalars="night", rgba=True, texture=tex, lighting=False,
                              reset_camera=False, name="night:Earth", render=False, show_scalar_bar=False)
        actor.PickableOff()
        actor.GetProperty().BackfaceCullingOn()        # wie bei den Kugeln: kein Funkeln am Rand
        actor.GetShaderProperty().AddFragmentShaderReplacement("//VTK::TCoord::Impl", True, NIGHT_SHADER, False)
        return actor

    def _update_night(self, actor, rot: np.ndarray | None, sun_dir: np.ndarray | None) -> bool:
        """Deckkraft der Stadtlichter je Punkt; False, wenn nichts zu zeigen ist."""
        if (rot is None or sun_dir is None or not self.show_textures or not self.show_city_lights
                or self._cmp_mode):
            return False
        d = rot.T @ sun_dir                                  # Sonnenrichtung im körperfesten System
        cos = self._night_mesh.points @ d
        hi, lo = NIGHT_TWILIGHT
        alpha = np.clip((hi - cos) / (hi - lo), 0.0, 1.0)
        arr = self._night_mesh.point_data["night"]
        arr[:, 3] = (alpha * 255).astype(np.uint8)
        self._night_mesh.point_data["night"] = arr
        return bool(alpha.any())

    def _apply_texture(self, name: str) -> None:
        """Oberfläche, Spur und Ring eines Körpers einfärben: normal, oder im Integratorvergleich
        hellgrau (Referenzrechnung)."""
        parts = self._actors[name]
        actor, tex = parts["actor"], parts["texture"]
        gray = self._cmp_mode
        tprop = parts["trail_actor"].GetProperty()
        tprop.SetColor(*pv.Color(REFERENCE_GRAY if gray else parts["color"]).float_rgb)
        # Referenzbahnen breiter: liegt ein guter Lauf genau darauf, bleibt die graue Bahn als Saum sichtbar
        tprop.SetLineWidth(3.5 if gray else 1.5)
        tprop.SetOpacity(0.45 if gray else 0.55)
        ring = parts.get("ring_actor")
        if ring is not None:
            ring.texture = None if gray else self._textures.get("ring")
            _set_ring_shader(ring, ring.texture is not None)
            ring.GetProperty().SetColor(*pv.Color(REFERENCE_GRAY if gray else RING_COLOR).float_rgb)
        if gray:
            actor.texture = None
            actor.GetProperty().SetColor(*pv.Color(REFERENCE_GRAY).float_rgb)
        elif self.show_textures and tex is not None:
            actor.texture = tex
            actor.GetProperty().SetColor(1.0, 1.0, 1.0)      # Textur nicht einfärben
        else:
            actor.texture = None
            surface = "#000000" if self._kinds.get(name) == "blackhole" else parts["color"]
            actor.GetProperty().SetColor(*pv.Color(surface).float_rgb)
        if actor.texture is None and self._relief.get(name, {}).get("state") == "on":
            self._set_relief(name, None)                  # siehe _update_relief
            del self._relief[name]

    _cmp_mode = False

    def _set_comparison_mode(self, on: bool) -> None:
        self._cmp_mode = on
        for name in self._actors:
            self._apply_texture(name)
        if not on:
            self.reset_trails()               # Spuren der Referenz passen nicht zur Hauptsimulation
            self._cmp_trail = None

    def set_textures(self, on: bool) -> None:
        self.show_textures = bool(on)
        for name in self._actors:
            self._apply_texture(name)

    def set_hud(self, text: str | None) -> None:
        """Einblendung oben links (im Vollbild: Datum, Zeitraffer, Tasten); ``None`` blendet aus."""
        hud = getattr(self, "_hud", None)
        self._set_exit_label(text is not None)
        if text is None:
            if hud is not None:
                hud.SetVisibility(False)
            return
        if hud is None:
            hud = self._hud = vtkTextActor()
            prop = hud.GetTextProperty()
            prop.SetFontFamilyToCourier()           # feste Breite: Datum springt nicht
            prop.SetFontSize(LABEL_PX + 7)          # aus der Ferne lesbar (Beamer)
            prop.SetColor(0.80, 0.83, 0.88)
            prop.ShadowOn()
            prop.SetVerticalJustificationToTop()
            hud.PickableOff()
            self.renderer.AddViewProp(hud)
        h = max(self.renderer.GetSize()[1], 1)
        dpr = self.devicePixelRatioF()              # Renderer rechnet in Gerätepixeln
        hud.SetPosition(24 * dpr, h - 20 * dpr)
        if hud.GetInput() != text:
            hud.SetInput(text)
        hud.SetVisibility(True)

    def _set_exit_label(self, on: bool) -> None:
        """Klickbarer Ausstieg oben rechts – falls die Tasten (Esc, F11) nicht ankommen."""
        label = getattr(self, "_exit_label", None)
        if not on:
            if label is not None:
                label.SetVisibility(False)
            self._exit_box = None
            return
        if label is None:
            label = self._exit_label = vtkTextActor()
            label.SetInput(tr("✕ Vollbild beenden"))
            prop = label.GetTextProperty()
            prop.SetFontSize(LABEL_PX + 3)
            prop.SetColor(0.80, 0.83, 0.88)
            prop.ShadowOn()
            prop.SetJustificationToRight()
            prop.SetVerticalJustificationToTop()
            label.PickableOff()
            self.renderer.AddViewProp(label)
        w, h = self.renderer.GetSize()
        dpr = self.devicePixelRatioF()
        label.SetPosition(w - 24 * dpr, h - 20 * dpr)
        label.SetVisibility(True)
        box = [0.0] * 4
        label.GetBoundingBox(self.renderer, box)          # Display-Pixel: x0, x1, y0, y1
        pad = 8 * dpr
        self._exit_box = (box[0] - pad, box[2] - pad, box[1] + pad, box[3] + pad)

    def set_sky(self, on: bool, brightness: float | None = None) -> bool:
        """Sternhimmel (NASA Deep Star Maps, ins Ekliptiksystem umgerechnet) ein/aus.

        Gibt False zurück, wenn die Sternkarte fehlt (tools/fetch_assets.py)."""
        if brightness is not None:
            self.sky_brightness = float(brightness)
        if not on:
            if self._sky is not None:
                self._sky.SetVisibility(False)
            self._show_near_actors()
            return True
        if self._sky_base is None:
            img = self._load_sky_map()
            if img is None:
                return False
            self._sky_base = img
        img = self._sky_base
        if self.sky_brightness < 0.999:                  # Nachschlagetabelle: keine Gleitkommakopie (16k: 1,6 GB)
            img = (np.arange(256) * self.sky_brightness).astype(np.uint8)[img]
        if self.show_near_stars and self._near is not None:   # die nahen Sterne zeichnet die Szene selbst
            if img is self._sky_base:
                img = img.copy()
            self._retouch_near(img)
        tex = pv.Texture(img)
        tex.interpolate = True
        tex.mipmap = True
        if self._sky is None:
            self._sky = vtkSkybox()
            self._sky.SetProjectionToSphere()           # Abbildung: siehe skymap.py
            self._sky.PickableOff()
            self._sky_layer().AddActor(self._sky)
        self._sky.SetTexture(tex)
        self._sky.SetVisibility(True)
        self._show_near_actors()
        return True

    # ------------------------------------------------------------- nahe Sterne (Parallaxe)
    def set_near_stars(self, on: bool, names: bool | None = None) -> bool:
        """Nahe Sterne räumlich zeichnen (Parallaxe, Eigenbewegung) – nur zusammen mit dem Sternhimmel.

        Gibt False zurück, wenn der Katalog fehlt (tools/fetch_assets.py --only nearstars)."""
        if names is not None:
            self.show_near_names = bool(names)
        if on and self._near is None:
            stars = nearstars.load()
            if stars is None:
                return False
            self._near = self._make_near_actors(stars)
        changed = bool(on) != self.show_near_stars
        self.show_near_stars = bool(on)
        if changed and self._sky is not None and self._sky.GetVisibility():
            self.set_sky(True)                           # Karte mit bzw. ohne Abdeckung neu
        self._show_near_actors()
        return True

    def _make_near_actors(self, stars) -> dict:
        from vtkmodules.vtkCommonCore import vtkPoints
        from vtkmodules.vtkCommonDataModel import vtkPolyData
        from vtkmodules.vtkRenderingCore import vtkActor, vtkPointGaussianMapper

        poly = vtkPolyData()
        poly.SetPoints(vtkPoints())
        mapper = vtkPointGaussianMapper()
        mapper.SetInputData(poly)
        mapper.SetScaleArray("scale")
        mapper.SetScaleFactor(1.0)
        mapper.EmissiveOn()
        mapper.SetScalarModeToUsePointFieldData()
        mapper.SelectColorArray("rgba")
        mapper.SetColorModeToDirectScalars()
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        actor.SetVisibility(False)
        self._sky_layer().AddActor(actor)
        labels = {}
        for i in np.flatnonzero(stars.label):
            label = vtkTextActor()
            label.SetInput(nearstars.display_name(stars.names[i]))
            prop = label.GetTextProperty()
            prop.SetFontSize(LABEL_PX - 1)
            prop.SetItalic(True)
            prop.SetColor(0.72, 0.76, 0.84)
            prop.ShadowOn()
            prop.SetShadowOffset(1, -1)
            prop.SetVerticalJustificationToCentered()
            label.PickableOff()
            label.SetVisibility(False)
            self._sky_layer().AddViewProp(label)
            labels[int(i)] = label
        return {"stars": stars, "poly": poly, "actor": actor, "labels": labels}

    def _show_near_actors(self) -> None:
        if self._near is None:
            return
        on = self.show_near_stars and self._sky is not None and bool(self._sky.GetVisibility())
        self._near["actor"].SetVisibility(on)
        if not (on and self.show_near_names):
            for label in self._near["labels"].values():
                label.SetVisibility(False)

    def _retouch_near(self, img: np.ndarray) -> None:
        """Die nahen Sterne in der (Kopie der) Sternkarte abdecken – sie stehen in der Karte am Ort,
        an dem man sie von der Sonne aus zur Epoche des Katalogs sieht."""
        from .skymap import retouch_stars

        stars = self._near["stars"]
        sel = stars.vmag < nearstars.RETOUCH_V
        pos = stars.pos[sel]
        retouch_stars(img, pos / np.linalg.norm(pos, axis=1)[:, None],
                      nearstars.retouch_radius_px(stars.vmag[sel], img.shape[1]))

    def near_star_eye(self) -> np.ndarray | None:
        """Blickpunkt für die Parallaxe, heliozentrisch in AE: im linearen Maßstab der Kameraort; im
        komprimierten der Kameraort mit zurückgerechnetem Abstand r = s^(1/0,4) (die Oortsche Wolke bei
        100 000 AE liegt dort bei 100 Szeneneinheiten – wer sie ganz sieht, steht auch so weit draußen);
        im logarithmischen der Fokuskörper (zurückgerechnet ergäben sich unsinnige Abstände)."""
        if self._near_ctx is None:
            return None
        origin, sun, _jd = self._near_ctx
        eye = origin.copy()
        cam = np.array(self.renderer.GetActiveCamera().GetPosition(), dtype=float)
        if self.distance_mode == "linear":
            eye = eye + cam
        elif self.distance_mode == "komprimiert":
            s = float(np.linalg.norm(cam))
            if s > 0:
                eye = eye + cam / s * s ** (1.0 / COMPRESS_EXPONENT)
        helio = eye - sun
        r = float(np.linalg.norm(helio))
        if r > nearstars.EYE_MAX_AU:                 # nicht über die Oortsche Wolke hinaus
            helio = helio * (nearstars.EYE_MAX_AU / r)
        return helio

    def _update_near_stars(self) -> None:
        """Vor jedem Bild der Himmelsebene: Richtung, Helligkeit und Namen der nahen Sterne vom
        Blickpunkt aus. Die Himmelskamera steht im Ursprung; die Sterne liegen auf der Einheitskugel."""
        from vtkmodules.util.numpy_support import numpy_to_vtk

        near = self._near
        if near is None or not near["actor"].GetVisibility():
            return
        eye = self.near_star_eye()
        if eye is None:
            eye = np.zeros(3)
        jd = self._near_ctx[2] if self._near_ctx is not None else None
        stars = near["stars"]
        dirs, mag = stars.view(eye, jd)
        sky = self._sky_renderer
        height = max(sky.GetSize()[1], 1)
        rad_per_px = math.radians(sky.GetActiveCamera().GetViewAngle()) / height
        sigma, peak = nearstars.splat(mag, 0.6 * rad_per_px)
        sigma = sigma * nearstars.HIGHLIGHT_SIZE                 # etwas heller als die Kartensterne
        rgb = nearstars.star_rgb(stars.bv, nearstars.STAR_SATURATION * nearstars.HIGHLIGHT_SATURATION)
        rgb = rgb * (np.minimum(peak * nearstars.HIGHLIGHT_GAIN, 1.0) * self.sky_brightness)[:, None]
        rgba = np.empty((len(stars), 4), dtype=np.uint8)
        rgba[:, :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
        rgba[:, 3] = 255
        poly = near["poly"]
        poly.GetPoints().SetData(numpy_to_vtk(dirs.astype(np.float32), deep=True))
        scale = numpy_to_vtk(sigma.astype(np.float32), deep=True)
        scale.SetName("scale")
        colors = numpy_to_vtk(rgba, deep=True)
        colors.SetName("rgba")
        pd = poly.GetPointData()
        pd.AddArray(scale)
        pd.AddArray(colors)
        poly.Modified()
        if not self.show_near_names:
            return
        dpr = self._dpr()
        w, h = sky.GetSize()
        for i, label in near["labels"].items():
            sky.SetWorldPoint(*dirs[i], 1.0)
            sky.WorldToDisplay()
            x, y, z = sky.GetDisplayPoint()
            inside = 0.0 <= z <= 1.0 and 0 <= x <= w and 0 <= y <= h
            label.SetVisibility(inside)
            if inside:
                label.SetDisplayPosition(int(x + 7 * dpr), int(y - 7 * dpr))

    def _load_sky_map(self) -> np.ndarray | None:
        """Größte Sternkarte, die die Grafik als Textur annimmt (``SKY_MAPS``); bei kleinerer Grenze
        (z. B. Raspberry Pi 4: 4096) die 8k-Karte verkleinert. Ist die Grenze noch unbekannt (vor dem
        ersten Bild), erst die 8k-Karte – ``_sync_sky_camera`` lädt dann die größere nach."""
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        limit = self._max_texture
        maps = [(TEXTURE_DIR / f, w) for f, w in SKY_MAPS if (TEXTURE_DIR / f).exists()]
        if not maps:
            return None
        fits = [(path, w) for path, w in maps if limit is not None and w <= limit]
        path, width = fits[0] if fits else maps[-1]           # maps: größte zuerst
        self._sky_upgrade = limit is None and maps[0][1] > width
        im = Image.open(path).convert("RGB")
        if limit is not None and width > limit:
            im = im.resize((limit, limit // 2), Image.LANCZOS)
        self._sky_map = (path.name, im.width)
        return np.asarray(im)

    def _sky_layer(self):
        """Eigene Hintergrundebene für den Sternhimmel.

        vtkSkybox rechnet die Blickrichtung je Pixel aus der inversen Projektionsmatrix zurück. Die
        Hauptkamera umfasst wegen der kleinen Körper und der weiten Bahnen ein Tiefenverhältnis von
        1 : 100 000 – dann wird diese Rückrechnung in einfacher Genauigkeit so ungenau, dass der Himmel
        mit jeder Änderung des Tiefenbereichs (in jedem Bild) leicht verrutscht, er „wackelt“. Die
        Hintergrundebene hat eine eigene Kamera am Ursprung mit festem, kleinem Tiefenbereich; sie
        übernimmt vor jedem Bild nur Blickrichtung, Oben und Öffnungswinkel der Hauptkamera."""
        if getattr(self, "_sky_renderer", None) is None:
            from vtkmodules.vtkRenderingCore import vtkRenderer

            sky = vtkRenderer()
            sky.SetBackground(*pv.Color(BACKGROUND).float_rgb)
            sky.SetLayer(0)
            sky.InteractiveOff()
            self.ren_win.SetNumberOfLayers(max(2, self.ren_win.GetNumberOfLayers()))
            self.renderer.SetLayer(1)                    # zeichnet darüber, löscht nur die Tiefe
            self.ren_win.AddRenderer(sky)
            sky.AddObserver("StartEvent", self._sync_sky_camera)
            self._sky_renderer = sky
        return self._sky_renderer

    def _query_max_texture(self, *_args) -> None:
        """GL_MAX_TEXTURE_SIZE abfragen – geht nur, während gezeichnet wird (Kontext aktiv); daher als
        Beobachter am Zeichnen der Szene bzw. des Sternhimmels."""
        if self._max_texture is not None:
            return
        from vtkmodules.vtkRenderingOpenGL2 import vtkTextureObject
        size = vtkTextureObject.GetMaximumTextureSize(self.ren_win)
        if size > 0:
            self._max_texture = size
            self.renderer.SetUseOIT(use_oit(self.ren_win.ReportCapabilities()))
            if self._sky_upgrade:
                from PySide6.QtCore import QTimer
                self._sky_base = None
                QTimer.singleShot(0, lambda: self.set_sky(self._sky is not None and bool(self._sky.GetVisibility())))

    def _sync_sky_camera(self, *_args) -> None:
        self._query_max_texture()
        main = self.renderer.GetActiveCamera()
        cam = self._sky_renderer.GetActiveCamera()
        d = np.subtract(main.GetFocalPoint(), main.GetPosition())
        n = float(np.linalg.norm(d))
        if n == 0.0:
            return
        cam.SetPosition(0.0, 0.0, 0.0)
        cam.SetFocalPoint(*(d / n))
        cam.SetViewUp(*main.GetViewUp())
        cam.SetViewAngle(main.GetViewAngle())
        cam.SetClippingRange(0.1, 10.0)
        self._sky_renderer.SetViewport(*self.renderer.GetViewport())
        self._update_near_stars()

    def set_small_bodies(self, key: str, on: bool) -> bool:
        """Punktwolke einer Kleinkörpergruppe (GROUPS) bzw. ``"oort"`` ein-/ausblenden."""
        if key == "oort":
            self.show_oort = bool(on)
            if on and self._oort is None:
                pts = oort_cloud()
                poly = pv.PolyData(pts.astype(np.float32))
                actor = self.add_mesh(poly, color="#c9cdd3", style="points", point_size=2, opacity=0.55,
                                      lighting=False, reset_camera=False, render=False, name="small:oort")
                self._oort = {"helio": pts, "poly": poly, "actor": actor}
            if self._oort is not None:
                self._oort["actor"].SetVisibility(bool(on))
            return True
        self.show_small[key] = bool(on)
        if on and key not in self._small:
            groups = load_groups()
            if key not in groups:
                return False
            orbits = groups[key]
            poly = pv.PolyData(np.zeros((len(orbits), 3), np.float32))
            actor = self.add_mesh(poly, color=GROUPS[key][2], style="points", point_size=2, opacity=0.8,
                                  lighting=False, reset_camera=False, render=False, name=f"small:{key}")
            self._small[key] = {"orbits": orbits, "poly": poly, "actor": actor}
            self._small_cache = None
        if key in self._small:
            self._small[key]["actor"].SetVisibility(bool(on))
        return True

    def set_heliosphere(self, on: bool) -> None:
        """Heliosphäre (Termination Shock und Heliopause) als durchscheinende Schleier ein-/ausblenden."""
        self.show_heliosphere = bool(on)
        if on and not self._helio:
            for key, (color, peak, face) in helio.SURFACES.items():
                pts, quads, behind = helio.surface(key)
                poly = pv.PolyData(pts.astype(np.float32), quads)
                rgba = np.zeros((len(pts), 4), np.uint8)
                rgba[:, :3] = np.round(np.array(color) * 255)
                poly.point_data["rgba"] = rgba
                actor = self.add_mesh(poly, scalars="rgba", rgba=True, lighting=False, reset_camera=False,
                                      render=False, name=f"helio:{key}", show_scalar_bar=False)
                actor.PickableOff()
                fade = helio.tail_fade(behind) if key == "heliopause" else None
                self._helio[key] = {"helio": pts, "poly": poly, "actor": actor, "normals": None,
                                    "peak": peak, "face": face, "fade": fade}
        for part in self._helio.values():
            part["actor"].SetVisibility(bool(on))
        if on and self._helio_offset is not None:
            self._place_heliosphere(self._helio_offset)

    def _place_heliosphere(self, offset: np.ndarray) -> None:
        self._helio_offset = np.array(offset, dtype=float)
        if not self.show_heliosphere:
            return
        for part in self._helio.values():
            pts = scale_distances(part["helio"] + self._helio_offset, self.distance_mode)
            part["poly"].points = pts.astype(np.float32)
            part["normals"] = helio.grid_normals(pts)

    def _update_heliosphere_alpha(self, *_args) -> None:
        """Vor jedem Bild: Schleier am Rand (streifender Blick) dichter als frontal."""
        if not self.show_heliosphere or not self._helio:
            return
        eye = np.array(self.camera.position, dtype=float)
        for part in self._helio.values():
            if part["normals"] is None:
                continue
            alpha = helio.veil_alpha(np.asarray(part["poly"].points, dtype=float), part["normals"], eye,
                                     part["peak"], part["face"], part["fade"])
            rgba = part["poly"].point_data["rgba"]
            rgba[:, 3] = np.round(np.clip(alpha, 0.0, 1.0) * 255).astype(np.uint8)
            part["poly"].point_data["rgba"] = rgba

    def _update_small_bodies(self, jd: float, sun: np.ndarray, origin: np.ndarray) -> None:
        active = [k for k, v in self.show_small.items() if v and k in self._small]
        if active:
            if self._small_cache is None or self._small_cache[0] != jd:
                self._small_cache = (jd, {})
            cache = self._small_cache[1]
            for key in active:
                if key not in cache:                    # Keplerbahnen nur bei neuem Datum rechnen
                    cache[key] = self._small[key]["orbits"].positions(jd)
                rel = cache[key] + (sun - origin)
                self._small[key]["poly"].points = scale_distances(rel, self.distance_mode).astype(np.float32)
        if self.show_oort and self._oort is not None:
            rel = self._oort["helio"] + (sun - origin)
            self._oort["poly"].points = scale_distances(rel, self.distance_mode).astype(np.float32)

    def reset_trails(self) -> None:
        self._trail = None
        self._sector_hist = None
        self._trail_spans_at = -1.0
        self.kepler_orbits: set[str] = set()       # Körper, deren Spur gerade eine Bahnellipse ersetzt

    # --------------------------------------------------------------- Kamera
    def set_focus(self, name: str, animate: bool = True) -> None:
        """Fokus wechseln: Ursprung gleitet zum neuen Körper, Entfernung passt sich an. Mit ``animate``
        ein Anflug (FLY_S): Die Kamera dreht zur Tagseite und kommt von dort heran."""
        if name != self.focus and animate and self._names:
            self._origin_anim = {"t0": time.perf_counter(), "from": self.focus, "dur": FLY_S}
            self._fly = True
        self.focus = name
        self._want_zoom = True

    def refocus(self, fly: bool = False) -> None:
        """Entfernung neu an den Fokus anpassen (z. B. nach Wechsel des Abstandsmodus); ``fly``: erneut
        zur Tagseite drehen (zweiter Doppelklick)."""
        self._want_zoom = True
        self._fly = self._fly or fly

    def view_top(self) -> None:
        """Draufsicht auf die Ekliptik (Entfernung passend zum Fokus)."""
        self._want_dir, self._want_up = TOP_DIR, np.array([0.0, 1.0, 0.0])
        self._want_zoom = True

    def view_oblique(self) -> None:
        """Schrägansicht: 30° über der Ekliptik – zeigt die räumliche Lage am besten (Startansicht)."""
        self._want_dir, self._want_up = OBLIQUE_DIR, np.array([0.0, 0.0, 1.0])
        self._want_zoom = True

    def view_side(self) -> None:
        """Seitenansicht: Blick fast in der Ekliptikebene (Bahnneigungen sichtbar)."""
        self._want_dir, self._want_up = SIDE_DIR, np.array([0.0, 0.0, 1.0])
        self._want_zoom = True

    def view_pole(self) -> None:
        """Blick von Norden auf die Äquatorebene des Fokuskörpers (bei Saturn auf die Ringe)."""
        axis = spin_axis(self.view_radius_body or self.focus or "", POLE_VIEW_JD)
        d = _unit(axis) if axis is not None else np.array([0.0, 0.0, 1.0])
        if d[2] < 0:
            d = -d
        up = np.array([0.0, 1.0, 0.0])
        self._want_dir, self._want_up = d, _unit(up - float(up @ d) * d)
        self._want_zoom = True

    def view_tilt(self, elevation_deg: float, radii: float | None = None) -> None:
        """Kamera um den Fokus kippen: ``elevation_deg`` über (+) bzw. unter (−) der Äquatorebene des Fokuskörpers
        (bei Saturn die Ringebene); die Blickrichtung um die Achse bleibt. Entfernung: ``radii`` Körperradien
        (wie dargestellt), sonst unverändert (Rundgang „tilt“)."""
        parts = self._actors.get(self.focus or "")
        actor = (parts.get("ring_actor") or parts.get("actor")) if parts else None
        um = actor.GetUserMatrix() if actor is not None else None
        pole = np.array([0.0, 0.0, 1.0])
        fp, d0, up0, dist = self._camera_state()
        dist1 = dist
        if um is not None:
            col = np.array([um.GetElement(i, 2) for i in range(3)])
            pole = _unit(col)
            if radii:
                dist1 = float(radii) * float(np.linalg.norm(col))
        h = d0 - float(d0 @ pole) * pole
        if np.linalg.norm(h) < 1e-6:                     # Blick genau entlang der Achse
            h = np.cross(pole, [1.0, 0.0, 0.0]) if abs(pole[0]) < 0.9 else np.cross(pole, [0.0, 1.0, 0.0])
        h, e = _unit(h), math.radians(elevation_deg)
        self._want_zoom, self._want_dir, self._want_up = False, None, None
        self._cam_anim = {"t0": time.perf_counter(), "dur": FLY_S, "fp0": fp, "d0": d0,
                          "d1": _unit(math.cos(e) * h + math.sin(e) * pole), "up0": up0, "up1": pole,
                          "dist0": max(dist, 1e-9), "dist1": max(dist1, 1e-9)}

    def _focus_distance(self, snap, f: int) -> float:
        r = neighbourhood_radius(self._names, snap.state, snap.gm, f, self.hidden)
        if snap.kinds[f] == "comet" and "Sun" in self._names:     # Komet: Schweif ins Bild
            helio = snap.state[f] - snap.state[self._names.index("Sun")]
            r = cometmod.focus_radius(helio, self._comet_radius_km.get(self._names[f], 2.0))
        if self.view_radius_au and self._names[f] == self.view_radius_body and snap.kinds[f] != "star":
            r = self.view_radius_au                  # Szenario gibt den Ausschnitt um seinen Fokus vor
        elif r is None and self.view_radius_au:
            r = self.view_radius_au
        if r is None:
            return SYSTEM_DISTANCE[self.distance_mode]
        extent = float(np.linalg.norm(scale_distances(np.array([r, 0.0, 0.0]), self.distance_mode)))
        return extent / (FILL * math.tan(math.radians(self.camera.view_angle) / 2.0))

    def _side_fit_distance(self, snap, f: int, d: np.ndarray, up: np.ndarray) -> float:
        """Kameraabstand, bei dem in der Seitenansicht alle Planeten und Zwergplaneten im Bild liegen (die
        Neigungen bis Pluto sind ihr Zweck); linear nur die, die auch die Draufsicht zeigt (sonst wären die
        inneren winzig). Körper auf der Kameraseite der Bahn rücken nah heran und wandern perspektivisch
        weit nach außen bzw. (geneigte Bahnen) nach oben und unten – darum die Rechnung je Körper."""
        w, h = self.renderer.GetSize()
        tan_v = FILL * math.tan(math.radians(self.camera.view_angle) / 2.0)
        tan_h = tan_v * (w / h if h else 1.0)
        reach = SYSTEM_DISTANCE[self.distance_mode] * math.tan(math.radians(self.camera.view_angle) / 2.0) \
            * (w / h if h else 1.0)                      # halbe Bildbreite der Draufsicht (Weltmaß)
        right = np.cross(up, d)
        rel = snap.state[:, :3] - snap.state[f, :3]
        need = 0.0
        for j, name in enumerate(self._names):
            if j == f or name in self.hidden or snap.kinds[j] not in ("planet", "dwarf") or name in FAR_DWARFS:
                continue
            p = scale_distances(rel[j:j + 1], self.distance_mode)[0]
            if self.distance_mode == "linear" and float(np.hypot(p[0], p[1])) > reach:   # Draufsicht: außerhalb
                continue
            depth = float(p @ d)                         # Richtung Kamera positiv
            need = max(need, depth + abs(float(p @ right)) / tan_h, depth + abs(float(p @ up)) / tan_v)
        return need

    def _camera_state(self):
        cam = self.camera
        fp = np.array(cam.focal_point, dtype=float)
        off = np.array(cam.position, dtype=float) - fp
        return fp, _unit(off), _unit(cam.up), float(np.linalg.norm(off))

    def _day_side_dir(self, snap, f: int, dist: float) -> np.ndarray | None:
        """Blickrichtung (Fokus → Kamera) für den Anflug: Tagseite schräg von oben, und möglichst so, dass
        andere Körper (beim Mond sein Planet) im Hintergrund im Bild stehen. Bewertet ein Raster von
        Richtungen um die Sonnenrichtung; None ohne Sonne oder bei einem Stern im Fokus."""
        names, kinds = self._names, snap.kinds
        if "Sun" not in names or kinds[f] in ("star", "blackhole"):
            return None
        rel = scale_distances(snap.state[:, :3] - snap.state[f, :3], self.distance_mode)
        sun = _unit(rel[names.index("Sun")])
        az0 = math.atan2(sun[1], sun[0])
        w, h = self.renderer.GetSize()
        half = 0.85 * math.radians(self.camera.view_angle) / 2.0 * min(1.0, (w / h) if h else 1.0)
        parent = (getattr(snap, "parents", {}) or {}).get(names[f])
        weights = {}
        for j, n in enumerate(names):
            if j == f or n in self.hidden:
                continue
            if n == parent:
                weights[j] = 3.0
            elif kinds[j] in ("planet", "dwarf"):
                weights[j] = 1.0
            elif kinds[j] == "moon":
                weights[j] = 0.6
        best, best_score = None, -1e9
        for daz in range(-75, 76, 15):
            for el in (12.0, 22.0, 32.0):
                a, e = az0 + math.radians(daz), math.radians(el)
                d = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
                light = float(d @ sun)
                if light < 0.35:                          # Tagseite muss gut zu sehen sein
                    continue
                cam = d * dist
                score = 2.5 * (1.0 - abs(light - 0.87))  # ≈ 30° neben der Sonne: etwas Schatten, wirkt räumlich
                for j, wgt in weights.items():
                    v = rel[j] - cam
                    nv = float(np.linalg.norm(v))
                    if nv == 0 or float(v @ -d) <= 0:
                        continue
                    ang = math.acos(min(1.0, float(v @ -d) / nv))
                    if 0.04 < ang < half:                 # im Bild, aber nicht genau hinter dem Körper
                        score += wgt
                if score > best_score:
                    best, best_score = d, score
        return best

    def _start_camera_move(self, snap, f: int, instant: bool) -> None:
        fp, d0, up0, dist0 = self._camera_state()
        d1 = self._want_dir if self._want_dir is not None else d0
        up1 = self._want_up if self._want_up is not None else up0
        dist1 = self._focus_distance(snap, f)
        dur = TRANSITION_S
        craft = self._craft.get(self._names[f]) if self._model_zoom else None
        self._model_zoom = False
        if craft is not None:                            # Sonde: so nah, dass das Modell das Bild füllt
            r_m = float(display_radius(craft["frame_m"] / AU_M, self.size_factor, self.distance_mode, 0.0))
            dist1 = r_m / (CRAFT_FILL * math.tan(math.radians(self.camera.view_angle) / 2.0))
        if self._fly and not instant:
            r_f = float(display_radius(snap.radius[f], self.size_factor, self.distance_mode, 0.0))
            if r_f > 0 and snap.kinds[f] not in ("star", "spacecraft"):
                # kleines Ziel (z. B. der Mond neben der Erde): so nah heran, dass es ≈ 1/5 der Bildhöhe füllt
                tan_half = math.tan(math.radians(self.camera.view_angle) / 2.0)
                if r_f / (dist1 * tan_half) < 0.08:
                    dist1 = r_f / (0.2 * tan_half)
            day = self._day_side_dir(snap, f, dist1)
            if day is not None:
                d1, up1 = day, np.array([0.0, 0.0, 1.0])
            dur = FLY_S
        self._fly = False
        if abs(_unit(d1)[2]) < 0.5 and snap.kinds[f] == "star" and not self.view_radius_au:   # Seitenansicht des ganzen Systems
            dist1 = max(dist1, self._side_fit_distance(snap, f, _unit(d1), _unit(up1)))
        self._want_zoom, self._want_dir, self._want_up = False, None, None
        self._cam_anim = {"t0": time.perf_counter() - (dur if instant else 0.0), "dur": dur,
                          "fp0": fp, "d0": d0, "d1": _unit(d1), "up0": up0, "up1": _unit(up1),
                          "dist0": max(dist0, 1e-9), "dist1": dist1}

    def _follow_sun(self, rel: np.ndarray, f: int) -> None:
        """Mit ``follow_sun`` dreht die Kamera um die Ekliptik-Achse des Fokus mit, so weit sich die
        Sonnenrichtung seit dem letzten Bild gedreht hat: Der Blick auf die Tagseite (etwa im Tierkreis-
        Szenario) bleibt, der Sternhimmel dahinter wandert. Eigenes Drehen mit der Maus bleibt erhalten."""
        if not self.follow_sun or "Sun" not in self._names or self._names[f] == "Sun":
            self._follow_az = None
            return
        sun = rel[self._names.index("Sun")] - rel[f]
        az = math.atan2(float(sun[1]), float(sun[0]))
        prev, self._follow_az = self._follow_az, az
        if prev is None or self._cam_anim is not None:    # Kamerafahrt: deren Ziel gilt
            return
        da = (az - prev + math.pi) % (2.0 * math.pi) - math.pi
        if da == 0.0:
            return
        c, s_ = math.cos(da), math.sin(da)
        rot = np.array([[c, -s_, 0.0], [s_, c, 0.0], [0.0, 0.0, 1.0]])
        cam = self.camera
        fp = np.array(cam.focal_point, dtype=float)
        cam.position = tuple(fp + rot @ (np.array(cam.position, dtype=float) - fp))
        cam.up = tuple(rot @ np.array(cam.up, dtype=float))

    def _apply_camera(self, now: float) -> None:
        a = self._cam_anim
        if a is None:
            return
        t = (now - a["t0"]) / a["dur"]
        s = smoothstep(t)
        # Beim Anflug ist die Richtung früher erreicht als die Entfernung: das letzte Stück geht
        # geradewegs auf die Tagseite zu.
        sd = smoothstep(t / 0.7) if a["dur"] > TRANSITION_S else s
        d = _unit(a["d0"] * (1 - sd) + a["d1"] * sd)
        if np.linalg.norm(d) == 0:                 # entgegengesetzte Richtungen: direkt springen
            d = a["d1"]
        up = _unit(a["up0"] * (1 - sd) + a["up1"] * sd)
        up = _unit(up - np.dot(up, d) * d) if abs(np.dot(up, d)) < 0.999 else a["up1"]
        dist = math.exp(math.log(a["dist0"]) * (1 - s) + math.log(a["dist1"]) * s)
        fp = a["fp0"] * (1 - s)                    # Brennpunkt zurück auf den Fokus (Ursprung)
        cam = self.camera
        cam.focal_point = tuple(fp)
        cam.position = tuple(fp + d * dist)
        cam.up = tuple(up)
        if s >= 1.0:
            self._cam_anim = None

    # ------------------------------------------------------------- Maus
    # Klicks werden auf Qt-Ebene ausgewertet: die VTK-Kamerasteuerung verschluckt das
    # Loslassen der Maustaste, ein VTK-Beobachter sähe einfache Klicks nicht.
    def _display_xy(self, ev) -> tuple[float, float]:
        p = ev.position()
        dpr = self._dpr()
        return p.x() * dpr, (self.height() - p.y() - 1) * dpr

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.RightButton:
            self._right_press_pos = self._display_xy(ev)
        if ev.button() == Qt.LeftButton:
            self._press_pos = self._display_xy(ev)
            if ev.type() == QEvent.Type.MouseButtonDblClick:
                name = self.pick(*self._press_pos)
                if name:
                    if name == self.focus and name in self._craft:   # zweiter Doppelklick: bis ans Modell
                        self._model_zoom = True
                    self.bodyDoubleClicked.emit(name)
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev) -> None:
        self.mousePressEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() == Qt.RightButton and getattr(self, "_right_press_pos", None) is not None:
            x, y = self._display_xy(ev)
            x0, y0 = self._right_press_pos
            self._right_press_pos = None
            if math.hypot(x - x0, y - y0) < 5 * self._dpr():       # kein Zoomen mit gedrückter Taste
                name = self.pick(x, y)
                if name and name not in self._parents:              # Monde zeigen ihre Bahn ohnehin
                    self.toggle_full_orbit(name)
        if ev.button() == Qt.LeftButton and self._press_pos is not None:
            x, y = self._display_xy(ev)
            box = getattr(self, "_exit_box", None)
            if box and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                self._press_pos = None
                self.exitClicked.emit()
                return
            if math.hypot(x - self._press_pos[0], y - self._press_pos[1]) < 5 * self._dpr():
                name = self.pick(x, y)
                if name:
                    self.bodyClicked.emit(name)
            self._press_pos = None
        super().mouseReleaseEvent(ev)

    def pick(self, x: float, y: float) -> str | None:
        """Körper unter dem Display-Punkt (x, y).

        Ein Treffer auf ein Namensfeld gewinnt. Sonst zählt der Abstand zur Kugel
        (Fangradius PICK_PX); liegen Körper fast übereinander (Erde, Mond, Raumschiff
        im Erdorbit), gewinnt der wichtigere: Stern/Planet vor Mond vor Raumschiff.
        """
        dpr = self._dpr()
        for name, (_bx, _by, box) in self._screen.items():
            if box and box[0] <= x <= box[2] and box[1] <= y <= box[3] and name not in self._no_pick:
                return name
        best, best_score = None, math.inf
        for name, (bx, by, _box) in self._screen.items():
            if name in self._no_pick:
                continue
            d = math.hypot(x - bx, y - by)
            if d > PICK_PX * dpr:
                continue
            score = d + PICK_PENALTY_PX.get(self._kinds.get(name, "planet"), 0) * dpr
            if score < best_score:
                best, best_score = name, score
        return best

    def screen_position(self, name: str) -> tuple[float, float] | None:
        """Display-Position eines Körpers (für Tests und Werkzeuge)."""
        v = self._screen.get(name)
        return (v[0], v[1]) if v else None

    def keyPressEvent(self, ev) -> None:
        """VTK-Standardtasten (w = Drahtgitter, e/q = Beenden, …) abschalten; die
        Tastenkürzel der App laufen über das Hauptfenster."""
        ev.ignore()

    def keyReleaseEvent(self, ev) -> None:
        ev.ignore()

    # ------------------------------------------------------------ Aktualisieren
    def update_snapshot(self, snap, size_factor_sun_cap: float = 20.0) -> None:
        if snap.names != self._names:
            return
        if snap.generation != self._generation:
            self._generation = snap.generation
            self.reset_trails()
        now = time.perf_counter()
        pos = self._horseshoe_positions(snap, self._comparison_positions(snap))
        f = self._names.index(self.focus) if self.focus in self._names else 0
        g, s_origin = f, 1.0
        if self._origin_anim is not None:
            src = self._origin_anim["from"]
            s_origin = smoothstep((now - self._origin_anim["t0"]) / self._origin_anim.get("dur", TRANSITION_S))
            if s_origin >= 1.0 or src not in self._names:
                self._origin_anim, s_origin = None, 1.0
            else:
                g = self._names.index(src)
        origin = pos[g] + (pos[f] - pos[g]) * s_origin
        rel = pos - origin                                  # Floating Origin in float64
        disp = scale_distances(rel, self.distance_mode)

        if not self._camera_initialized:
            self._camera_initialized = True
            getattr(self, f"view_{self.start_view or 'oblique'}")()
            self._start_camera_move(snap, f, instant=True)
        elif self._want_zoom:
            self._start_camera_move(snap, f, instant=False)
        self._apply_camera(now)
        self._follow_sun(rel, f)

        # Mindestgröße: MIN_PIXELS Bildpunkte bei der aktuellen Kameraentfernung
        cam = self.camera
        dist = float(np.linalg.norm(np.array(cam.position) - np.array(cam.focal_point)))
        height_px = max(self.renderer.GetSize()[1], 1)
        world_per_px = 2.0 * dist * math.tan(math.radians(cam.view_angle) / 2.0) / height_px
        min_world = MIN_PIXELS * world_per_px

        factors = np.full(len(self._names), self.size_factor)
        if "Sun" in self._names:
            factors[self._names.index("Sun")] = min(self.size_factor, size_factor_sun_cap)
        radii = np.array([display_radius(r, fac, self.distance_mode, min_world)
                          for r, fac in zip(snap.radius, factors)])
        radii[snap.radius <= 0] = min_world * 1.5           # Raumschiffe ohne Radius
        parents = getattr(snap, "parents", {}) or {}
        self._parents = parents
        self._moon_weight = self._fit_moons(disp, pos, snap.radius, radii, parents, world_per_px, min_world, rel,
                                            np.asarray(snap.state)[:, 3:6], getattr(snap, "gm", None))

        jd = getattr(snap, "jd", None)
        spin_jd = self._spin_date(jd, bool(getattr(snap, "running", False)), float(getattr(snap, "rate", 0.0)))
        cam_pos = np.array(cam.position, dtype=float)
        px_per_world_at_1 = height_px / math.tan(math.radians(cam.view_angle) / 2.0)   # Durchmesser 2r: r·h/(d·tan)
        sun_px = 0.0
        for i, name in enumerate(self._names):
            parts = self._actors[name]
            visible = name not in self.hidden
            actor = parts["actor"]
            actor.SetVisibility(visible)
            parent = parents.get(name)
            if parent in self._names:                    # Mond: gebundene Rotation
                rot = synchronous_rotation(snap.state[i] - snap.state[self._names.index(parent)], parent)
            else:
                rot = display_rotation(name, spin_jd) if spin_jd is not None else None
            _place(actor, disp[i], radii[i], rot)
            if name in hd.HD_FILES or name in hd.RELIEF_FILES:
                cam_dist = float(np.linalg.norm(cam_pos - disp[i]))
                d_px = (radii[i] * px_per_world_at_1 / cam_dist) if cam_dist > radii[i] else float("inf")
                if not visible:
                    d_px = 0.0
                if name == "Sun":
                    sun_px = d_px
                if name in hd.HD_FILES:
                    self._update_hd(name, d_px)
                if name in hd.RELIEF_FILES:
                    self._update_relief(name, d_px, self.renderer.GetSize())
            night = parts.get("night_actor")
            if night is not None:
                sun_dir = None
                if "Sun" in self._names:
                    v = pos[self._names.index("Sun")] - pos[i]
                    sun_dir = v / np.linalg.norm(v)
                show = visible and self._update_night(night, rot, sun_dir)
                night.SetVisibility(show)
                if show:
                    _place(night, disp[i], radii[i] * NIGHT_SHELL, rot)
            ring = parts.get("ring_actor")
            if ring is not None:
                ring.SetVisibility(visible)
                _place(ring, disp[i], radii[i], rot)
        if "Sun" in self._names:
            k = self._names.index("Sun")
            self._sun_light.position = tuple(disp[k])
            if self._prom_actor is not None:
                self._place_prominences(disp[k], radii[k], display_rotation("Sun", spin_jd) if spin_jd else None,
                                        cam_pos, "Sun" not in self.hidden, sun_px)

        self._update_craft(snap, disp, radii, cam_pos, height_px)
        if jd is not None and "Sun" in self._names:
            self._update_small_bodies(jd, pos[self._names.index("Sun")], origin)
        if "Sun" in self._names:
            self._place_heliosphere(pos[self._names.index("Sun")] - origin)
            self._near_ctx = (np.array(origin, dtype=float), np.array(pos[self._names.index("Sun")], dtype=float), jd)
        self._kinds = dict(zip(self._names, snap.kinds))
        self._comets = {n for n, k in self._kinds.items() if k == "comet"}
        self._no_pick = set(getattr(snap, "not_launched", set()))
        self._place_labels(disp, snap.kinds, self._no_pick, snap.radius, radii)
        if now - self._trail_spans_at > TRAIL_PERIOD_S or len(self._trail_spans) != len(self._names):
            self._trail_spans_at = now
            self._trail_spans = self._orbit_spans(snap)
        self._update_trails(pos, f, g, s_origin, snap.t, snap)
        self._update_sectors(pos, origin, snap.t, snap)
        self._update_moon_orbits(pos, origin, jd, snap)
        self._update_horseshoe_text(jd)
        self._update_comets(snap, pos, origin, jd)
        self._update_preview(pos, origin, min_world)
        self._update_forecast(pos, f, origin, world_per_px, snap.t)
        self._update_comparison(getattr(snap, "comparison", None), pos, origin, snap.t)
        self._update_ghosts(getattr(snap, "ghosts", None) or {}, pos, origin, radii, world_per_px)
        visible = [i for i, n in enumerate(self._names) if n not in self.hidden]
        self._surfaces = (disp[visible].copy(), radii[visible].copy())
        self.renderer.ResetCameraClippingRange()
        self.render()

    # ------------------------------------------------------------- Sondenmodelle
    def _craft_layer(self):
        """Eigene Ebene über der Szene für die Sondenmodelle. Die Hauptkamera kann ihre vordere
        Schnittebene nicht näher als NEAR_MIN_RATIO der hinteren legen – weit draußen (Voyager bei
        150 AE) wären das Hunderte Kilometer, eine Sonde von wenigen Kilometern (×631) fiele ganz weg.
        Diese Ebene übernimmt die Hauptkamera und legt ihren Tiefenbereich eng um die Modelle; sie
        zeichnet über alles andere (eine Sonde hinter einem Planeten bliebe sichtbar – selten, weil das
        Modell nur aus der Nähe erscheint)."""
        if self._craft_renderer is None:
            from vtkmodules.vtkRenderingCore import vtkLight, vtkRenderer

            ren = vtkRenderer()
            ren.SetLayer(2)
            ren.InteractiveOff()
            ren.SetPreserveColorBuffer(True)
            ren.AutomaticLightCreationOff()
            self.ren_win.SetNumberOfLayers(max(3, self.ren_win.GetNumberOfLayers()))
            self.ren_win.AddRenderer(ren)
            sun = vtkLight()
            sun.SetLightTypeToSceneLight()
            sun.SetPositional(True)
            sun.SetConeAngle(180.0)
            head = vtkLight()
            head.SetLightTypeToHeadlight()
            head.SetIntensity(HEADLIGHT)
            ren.AddLight(sun)
            ren.AddLight(head)
            ren.AddObserver("StartEvent", self._sync_craft_camera)
            self._craft_renderer, self._craft_sun = ren, sun
        return self._craft_renderer

    def _set_craft(self, names: list[str], kinds: list[str] | None) -> None:
        for parts in self._craft.values():
            self._craft_renderer.RemoveActor(parts["actor"])
        self._craft = {}
        for k, name in enumerate(names):
            key = self.craft_models.get(name)
            mesh = craftmod.model(key) if key else None
            if mesh is None or (kinds is not None and kinds[k] != "spacecraft"):
                continue
            mapper = pv.DataSetMapper(mesh)
            mapper.SetScalarModeToUseCellFieldData()
            mapper.SelectColorArray("rgb")
            mapper.SetColorModeToDirectScalars()
            mapper.ScalarVisibilityOn()
            from vtkmodules.vtkRenderingCore import vtkActor
            actor = vtkActor()
            actor.SetMapper(mapper)
            prop = actor.GetProperty()
            prop.SetAmbient(0.2)
            prop.SetDiffuse(0.9)
            prop.SetSpecular(0.25)
            prop.SetSpecularPower(20.0)
            actor.SetVisibility(False)
            actor.PickableOff()
            self._craft_layer().AddActor(actor)
            self._craft[name] = {"actor": actor, "extent_m": craftmod.extent_m(key),
                                 "frame_m": craftmod.FRAME_M.get(key, craftmod.extent_m(key)), "center": np.zeros(3),
                                 "radius": 0.0}

    def _update_craft(self, snap, disp: np.ndarray, radii: np.ndarray, cam_pos: np.ndarray, height_px: int) -> None:
        """Sondenmodelle: vergrößert wie die Planeten (Größenregler), Hauptantenne zur Erde gerichtet;
        sichtbar, sobald das Modell mindestens CRAFT_MIN_PX Bildpunkte Radius hätte, sonst bleibt der Punkt."""
        if not self._craft:
            return
        tan_half = math.tan(math.radians(self.camera.view_angle) / 2.0)
        target = next((n for n in ("Earth", "Sun") if n in self._names), None)
        for name, parts in self._craft.items():
            i = self._names.index(name)
            r = float(display_radius(parts["extent_m"] / AU_M, self.size_factor, self.distance_mode, 0.0))
            dist = float(np.linalg.norm(cam_pos - disp[i]))
            px = r / (dist * tan_half) * height_px / 2.0 if dist > 0 else float("inf")
            show = name not in self.hidden and px >= CRAFT_MIN_PX
            actor = parts["actor"]
            actor.SetVisibility(show)
            parts["center"], parts["radius"] = disp[i].copy(), r if show else 0.0
            if not show:
                continue
            self._actors[name]["actor"].SetVisibility(False)        # Punkt aus, das Modell übernimmt
            radii[i] = r                                             # Beschriftung neben das Modell
            z = disp[self._names.index(target)] - disp[i] if target else np.array([0.0, 0.0, 1.0])
            z = _unit(z) if np.linalg.norm(z) > 0 else np.array([0.0, 0.0, 1.0])
            x = np.cross([0.0, 0.0, 1.0], z)
            x = _unit(x) if np.linalg.norm(x) > 1e-6 else np.array([1.0, 0.0, 0.0])
            rot = np.column_stack([x, np.cross(z, x), z])
            _place(actor, disp[i], r / parts["extent_m"], rot)
        if self._craft_renderer is not None and "Sun" in self._names:
            self._craft_sun.SetPosition(*disp[self._names.index("Sun")])

    def _sync_craft_camera(self, *_args) -> None:
        main = self.renderer.GetActiveCamera()
        cam = self._craft_renderer.GetActiveCamera()
        cam.SetPosition(*main.GetPosition())
        cam.SetFocalPoint(*main.GetFocalPoint())
        cam.SetViewUp(*main.GetViewUp())
        cam.SetViewAngle(main.GetViewAngle())
        self._craft_renderer.SetViewport(*self.renderer.GetViewport())
        pos = np.array(main.GetPosition())
        near, far = math.inf, 0.0
        for parts in self._craft.values():
            if parts["radius"] > 0 and parts["actor"].GetVisibility():
                d = float(np.linalg.norm(parts["center"] - pos))
                near, far = min(near, d - parts["radius"]), max(far, d + parts["radius"])
        if far > 0:
            cam.SetClippingRange(max(near, far * 1e-4), far)

    def _spin_date(self, jd: float | None, running: bool, rate: float) -> float | None:
        """Datum für die Eigendrehung der Körper. Ab SPIN_FREEZE_RATE dreht sich die Erde einmal je Sekunde
        und schneller – bei der Bildrate wirkt das wie ein Stroboskop (scheinbar langsam oder rückwärts).
        Dann bleibt die Drehung beim Datum des Umschaltens stehen; angehalten zeigt die Szene sie wieder
        zum aktuellen Datum. Gebundene Monde drehen weiter mit ihrer Bahn."""
        if jd is None or not running or abs(rate) < SPIN_FREEZE_RATE:
            self._spin_jd = None
            return jd
        if self._spin_jd is None:
            self._spin_jd = jd
        return self._spin_jd

    def _on_vtk_error(self, text: str) -> None:
        """Fehlermeldung von VTK: Ist ein Saturn-Shader nicht übersetzbar, auf die einfache Darstellung umschalten
        (SAFE_SHADERS) – nach dem laufenden Bild, nicht mitten darin."""
        if "vtkShaderProgram" not in text:
            return
        new = sorted({key for key, mark in SHADER_MARKS if mark in text and not SAFE_SHADERS[key]})
        if not new:
            return
        for key in new:
            SAFE_SHADERS[key] = True
        print("Sonnensystem: Saturn-Shader (" + ", ".join(new) + ") mit diesem Grafiktreiber nicht übersetzbar – "
              "einfache Darstellung", file=sys.stderr)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._apply_safe_shaders)

    def _apply_safe_shaders(self) -> None:
        parts = self._actors.get("Saturn")
        if not parts:
            return
        ring = parts.get("ring_actor")
        if ring is not None:
            _set_ring_shader(ring, ring.texture is not None)
        _body_tone("Saturn", parts["actor"])
        self.render()

    def _update_ring_uniforms(self, *_args) -> None:
        """Vor jedem Bild (StartEvent): Saturn, Sonne und Ringebene in Kamerakoordinaten für die Schatten-Shader
        (RING_SHADOW_ON_RING / _ON_PLANET); die Kamera ändert sich auch ohne neuen Schnappschuss."""
        parts = self._actors.get("Saturn")
        ring = parts.get("ring_actor") if parts else None
        if ring is None or ring.GetUserMatrix() is None or getattr(self, "_sun_light", None) is None:
            return
        um, vm = ring.GetUserMatrix(), self.camera.GetModelViewTransformMatrix()
        m = np.array([[um.GetElement(i, j) for j in range(4)] for i in range(4)])
        v = np.array([[vm.GetElement(i, j) for j in range(4)] for i in range(4)])
        center = v[:3, :3] @ m[:3, 3] + v[:3, 3]
        sun = v[:3, :3] @ np.asarray(self._sun_light.position, dtype=float) + v[:3, 3]
        normal = _unit(v[:3, :3] @ m[:3, 2])
        x_axis = _unit(v[:3, :3] @ m[:3, 0])
        radius = float(np.linalg.norm(m[:3, 2]))
        values = {"satCenterVC": center, "sunVC": sun, "ringNormalVC": normal, "ringXVC": x_axis}
        for actor in (ring, parts["actor"]):
            uni = actor.GetShaderProperty().GetFragmentCustomUniforms()
            for key, val in values.items():
                uni.SetUniform3f(key, [float(x) for x in val])
            uni.SetUniformf("satRadius", radius)
        h = max(self.renderer.GetSize()[1], 1)                  # Bildwinkel je Bildpunkt (RING_LIGHT, statt fwidth)
        ring.GetShaderProperty().GetFragmentCustomUniforms().SetUniformf(
            "pixAngle", 2.0 * math.tan(math.radians(self.camera.view_angle) / 2.0) / h)

    def _near_to_surface(self, *_args) -> None:
        """Vor jedem Bild (StartEvent): vordere Schnittebene bis knapp vor die nächste Körperoberfläche.

        VTK setzt sie auf mindestens 1e-5 der hinteren (NearClippingPlaneTolerance), auch beim Drehen
        mit der Maus; bei echter Größe schnitt das dicht über dem Mond die Oberfläche weg. Näher als
        NEAR_MIN_RATIO der hinteren Ebene geht es nicht (Tiefenauflösung)."""
        centers, radii = self._surfaces
        if len(radii) == 0:
            return
        cam = self.camera
        near, far = cam.GetClippingRange()
        gap = float(np.min(np.linalg.norm(centers - np.array(cam.GetPosition()), axis=1) - radii))
        if 0.0 < gap < 2.0 * near:
            cam.SetClippingRange(max(0.5 * gap, NEAR_MIN_RATIO * far), far)

    # ------------------------------------------------------------- HD-Karten
    def _update_hd(self, name: str, diameter_px: float) -> None:
        """HD-Karte laden, sobald der Körper groß im Bild ist; wieder freigeben, wenn er klein wird.
        Gelesen wird im Hintergrund, damit die Darstellung nicht stockt."""
        st = self._hd.get(name)
        base = self._textures.get(name)
        on = st is not None and st["state"] == "on"
        want = (self.hd_enabled and base is not None and (self._max_texture or 0) > base.dimensions[0]
                and hd.wants_hd(diameter_px, base.dimensions[0], on))
        if st is None:
            if not want:
                return
            path = hd.find(hd.HD_FILES[name])
            if path is None:
                self._hd[name] = {"state": "missing"}
                return
            night = hd.find(hd.NIGHT_FILE) if name == "Earth" else None
            self._hd[name] = {"state": "loading", "future": self._hd_submit(_read_hd_images, path, night,
                                                                       self._max_texture)}
        elif st["state"] == "loading" and st["future"].done():
            if not want:
                del self._hd[name]
                return
            try:
                image, night_image = st["future"].result()
            except Exception:                       # kaputte Datei: bei der normalen Karte bleiben
                self._hd[name] = {"state": "failed"}
                return
            self._set_body_texture(name, _make_texture(image),
                                   _make_texture(night_image) if night_image is not None else None)
            self._hd[name] = {"state": "on"}
            if name == "Sun":
                self._set_sun_extras(True)
        elif st["state"] == "on" and not want:
            self._set_body_texture(name, base, self._textures.get("night") if name == "Earth" else None)
            del self._hd[name]
            if name == "Sun":
                self._set_sun_extras(False)
        elif st["state"] in ("missing", "failed") and not want:
            del self._hd[name]                      # beim nächsten Heranzoomen erneut versuchen

    def _hd_submit(self, fn, *args):
        if self._hd_pool is None:
            from concurrent.futures import ThreadPoolExecutor
            self._hd_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hd-texturen")
        return self._hd_pool.submit(fn, *args)

    def _update_relief(self, name: str, diameter_px: float, window_px) -> None:
        """Reliefkarte zuschalten, sobald der Körper etwa ein Fünftel des Fensters bedeckt
        (hd_textures.wants_relief); gelesen wird im Hintergrund wie bei den HD-Karten."""
        st = self._relief.get(name)
        on = st is not None and st["state"] == "on"
        # nur mit Farbtextur: ohne sie nähme VTK die Reliefkarte selbst als Farbe (Integratorvergleich, Texturen aus)
        want = (self.hd_enabled and name in self._actors and self._actors[name]["actor"].texture is not None
                and (self._max_texture or 0) >= RELIEF_MIN_TEXTURE and hd.wants_relief(diameter_px, window_px, on))
        if st is None:
            if not want:
                return
            path = hd.find(hd.RELIEF_FILES[name])
            if path is None:
                self._relief[name] = {"state": "missing"}
                return
            self._relief[name] = {"state": "loading", "future": self._hd_submit(_read_limited, path,
                                                                           self._max_texture)}
        elif st["state"] == "loading" and st["future"].done():
            if not want:
                del self._relief[name]
                return
            try:
                image = st["future"].result()
            except Exception:                       # kaputte Datei: ohne Relief weiter
                self._relief[name] = {"state": "failed"}
                return
            self._set_relief(name, _make_texture(image))
            self._relief[name] = {"state": "on"}
        elif st["state"] == "on" and not want:
            self._set_relief(name, None)
            del self._relief[name]
        elif st["state"] in ("missing", "failed") and not want:
            del self._relief[name]

    def _set_relief(self, name: str, tex) -> None:
        parts = self._actors.get(name)
        if parts is None:
            return
        actor = parts["actor"]
        prop, shader = actor.GetProperty(), actor.GetShaderProperty()
        if tex is None:
            prop.RemoveTexture(RELIEF_TEXTURE)
            shader.ClearAllFragmentShaderReplacements()
            _body_tone(name, actor)
        else:
            prop.SetTexture(RELIEF_TEXTURE, tex)
            shader.AddFragmentShaderReplacement("//VTK::Normal::Impl", True, RELIEF_SHADER, False)

    def _set_body_texture(self, name: str, tex, night_tex) -> None:
        parts = self._actors.get(name)
        if parts is None:
            return
        parts["texture"] = tex
        self._apply_texture(name)
        night = parts.get("night_actor")
        if night is not None and night_tex is not None:
            night.texture = night_tex

    def _set_sun_extras(self, on: bool) -> None:
        """Zur HD-Sonne: Granulation (Modell) im Shader und Protuberanzen-Saum ein-/ausschalten."""
        parts = self._actors.get("Sun")
        if on == self._sun_extras_on and (not on or parts is not None):
            return
        self._sun_extras_on = on and parts is not None
        if parts is not None:
            gran = None
            if self._sun_extras_on and "granulation" not in self._textures:
                path = hd.find(hd.SUN_GRANULATION)
                self._textures["granulation"] = _make_texture(pv.read(str(path))) if path else None
            if self._sun_extras_on:
                gran = self._textures.get("granulation")
            _set_sun_shader(parts["actor"], gran)
        if self._sun_extras_on and self._prom_actor is None:
            path = hd.find(hd.SUN_PROMINENCES)
            if path is not None:
                self._prom_actor = self._make_prominence_actor(path)
        if self._prom_actor is not None:
            self._prom_actor.SetVisibility(self._sun_extras_on)

    def _make_prominence_actor(self, path):
        """Quadrat mit dem Saumbild (Sonnenmitte in der Bildmitte, Kante bei PROM_EXTENT Radien); wird
        in jedem Bild zur Kamera gedreht (``_place_prominences``)."""
        from vtkmodules.vtkFiltersSources import vtkPlaneSource
        from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper
        e = PROM_EXTENT
        src = vtkPlaneSource()
        src.SetOrigin(-e, -e, 0.0)
        src.SetPoint1(e, -e, 0.0)                       # Textur-u nach rechts (Westen)
        src.SetPoint2(-e, e, 0.0)                       # Textur-v nach oben (Sonnennorden)
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(src.GetOutputPort())
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.SetTexture(_make_texture(pv.read(str(path))))
        prop = actor.GetProperty()
        prop.LightingOff()
        prop.SetOpacity(0.999)                          # als durchscheinend zeichnen (nach den Körpern)
        actor.PickableOff()
        actor.SetVisibility(False)
        self.renderer.AddActor(actor)
        return actor

    def _place_prominences(self, center, radius: float, rot, cam_pos, visible: bool, d_px: float) -> None:
        """Saum zur Kamera drehen; „oben“ = Sonnennorden, wie er von der Kamera aus erscheint. Weich
        eingeblendet, während der Sonnendurchmesser im Bild von PROM_FADE_PX[0] auf [1] wächst."""
        actor = self._prom_actor
        if actor is None:
            return
        n = np.asarray(cam_pos, dtype=float) - center
        dist = float(np.linalg.norm(n))
        lo, hi = PROM_FADE_PX
        fade = min(max((d_px - lo) / (hi - lo), 0.0), 1.0)
        fade = fade * fade * (3.0 - 2.0 * fade)
        show = bool(self._sun_extras_on and visible and rot is not None and dist > radius and fade > 0.0)
        actor.SetVisibility(show)
        if not show:
            return
        actor.GetProperty().SetOpacity(min(fade, 0.999))   # < 1: als durchscheinend zeichnen
        n /= dist
        pole = np.asarray(rot)[:, 2]
        up = pole - pole.dot(n) * n
        if np.linalg.norm(up) < 1e-6:                   # genau über dem Pol
            up = np.cross(n, [1.0, 0.0, 0.0])
        up /= np.linalg.norm(up)
        right = np.cross(up, n)
        from vtkmodules.vtkCommonMath import vtkMatrix4x4
        m = vtkMatrix4x4()
        for r in range(3):
            m.SetElement(r, 0, right[r] * radius)
            m.SetElement(r, 1, up[r] * radius)
            m.SetElement(r, 2, n[r] * radius)
            m.SetElement(r, 3, center[r])
        actor.SetUserMatrix(m)

    def reset_hd(self) -> None:
        """Alle HD-Karten freigeben (z. B. nach Installieren/Entfernen des Pakets oder Abschalten)."""
        for name, st in list(self._hd.items()):
            if st["state"] == "on":
                self._set_body_texture(name, self._textures.get(name),
                                       self._textures.get("night") if name == "Earth" else None)
        self._hd.clear()
        self._set_sun_extras(False)
        for name, st in list(self._relief.items()):
            if st["state"] == "on":
                self._set_relief(name, None)
        self._relief.clear()

    def hd_status(self) -> dict[str, str]:
        return {name: st["state"] for name, st in self._hd.items()}

    def relief_status(self) -> dict[str, str]:
        return {name: st["state"] for name, st in self._relief.items()}

    def _fit_moons(self, disp, pos, radius_au, radii, parents, world_per_px, min_world, rel=None, vel=None,
                   gm=None) -> dict[str, float]:
        """Planeten mit Monden so weit verkleinern, dass der innerste sichtbare Mond außerhalb
        liegt: mindestens MOON_MIN_RATIO Planetenradien, bei Phobos/Mimas der echte Abstand.

        Die Monde werden im selben Verhältnis verkleinert. Wirkt erst, wenn die Monde im Bild
        vom Planeten getrennt sind (weicher Übergang). Damit die Monde dabei nicht zu Punkten
        schrumpfen, bleiben sie mindestens MOON_MIN_FRACTION ihres Bildabstands zum Planeten groß. Ändert ``radii`` an Ort und Stelle und
        gibt je Planet das Übergangsgewicht 0 … 1 zurück.

        Liegt der Planet weit vom Fokus (``rel``: Orte relativ zum Fokus), staucht die Abstandsskala dort radial
        stärker als quer; der Bildabstand eines Mondes schwankte dann mit seinem Umlauf (Io: viermal je Sekunde
        bei 1 Woche/s), und mit ihm die Größe des Planeten – er „pulsierte“. Darum zählt dort der wahre Abstand
        mal dem kleineren der beiden Stauchungsfaktoren (unabhängig vom Umlauf), und die Bildpunkte werden in
        der Entfernung des Planeten von der Kamera gemessen.

        Auch nahe am Fokus schwankte der Abstand mit der Exzentrizität der Mondbahn (Mimas: ±2 %, Saturn
        „atmete“ mit 0,94 Tagen, ±1 % bei komprimierten Abständen). Darum zählt statt des momentanen Abstands
        die große Halbachse (oskulierend, aus ``vel`` und ``gm``), im Bild in Richtung des Mondes."""
        cam_pos = np.array(self.camera.position, dtype=float)
        cam_dist = float(np.linalg.norm(cam_pos - np.array(self.camera.focal_point, dtype=float))) or 1.0
        idx = {n: i for i, n in enumerate(self._names)}
        weights: dict[str, float] = {}
        groups: dict[str, list[int]] = {}
        for moon, planet in parents.items():
            if moon in idx and planet in idx and moon not in self.hidden:
                groups.setdefault(planet, []).append(idx[moon])
        for planet, moons in groups.items():
            p = idx[planet]
            dd = np.linalg.norm(disp[moons] - disp[p], axis=1)
            true = np.linalg.norm(pos[moons] - pos[p], axis=1)
            moon_dd = dd                                      # für die Mindestgröße der Monde selbst
            semi = _semi_major(pos[moons] - pos[p], vel[moons] - vel[p] if vel is not None else None,
                               gm[p] + gm[moons] if gm is not None else None, true)
            if rel is not None and np.all(true > 0):
                u = (pos[moons] - pos[p]) / true[:, None]
                ref = scale_distances(rel[p] + semi[:, None] * u, self.distance_mode)
                dd = np.linalg.norm(ref - disp[p], axis=1)
                true = semi
            r_p = float(np.linalg.norm(rel[p])) if rel is not None else 0.0
            if r_p > 0 and self.distance_mode != "linear" and r_p > 20.0 * float(true.max()):
                d_p = float(np.linalg.norm(disp[p]))
                outer = float(np.linalg.norm(scale_distances(rel[p:p + 1] * (1.0 + 1e-4), self.distance_mode)[0]))
                dd = true * min(d_p / r_p, (outer - d_p) / (1e-4 * r_p))
            j = int(np.argmin(dd))
            depth = max(float(np.linalg.norm(disp[p] - cam_pos)), 1e-30)
            px = dd[j] / max(world_per_px * depth / cam_dist, 1e-30)
            lo, hi = MOON_RESOLVE_PX
            w = smoothstep((px - lo) / (hi - lo))
            weights[planet] = w
            if w <= 0.0 or radius_au[p] <= 0:
                continue
            true_ratio = float(true[j]) / radius_au[p]
            cap = dd[j] / min(true_ratio, MOON_MIN_RATIO)
            new = radii[p] * (1 - w) + min(radii[p], cap) * w
            scale = new / radii[p]
            radii[p] = max(new, min_world)
            for m, d in zip(moons, moon_dd):
                floor = min(radii[m], MOON_MIN_FRACTION * d) * w
                radii[m] = max(radii[m] * scale, floor, min_world)
        return weights

    # ------------------------------------------------------------ Bahnvorschau
    def set_preview(self, preview) -> None:
        """Gestrichelte Kepler-Bahn eines Körpers, der gerade im Dialog bearbeitet wird.

        ``preview``: (Zentralkörper oder None für das Baryzentrum, Bahnpunkte (k, 3),
        Startort (3,)) relativ zum Zentralkörper in AE; None blendet die Vorschau aus."""
        self._preview = preview
        if preview is None:
            for key in ("_preview_actor", "_preview_marker"):
                actor = getattr(self, key, None)
                if actor is not None:
                    actor.SetVisibility(False)
            self.render()

    def _update_preview(self, pos: np.ndarray, origin: np.ndarray, min_world: float) -> None:
        preview = getattr(self, "_preview", None)
        if preview is None:
            return
        center, pts, start = preview
        c = pos[self._names.index(center)] if center in self._names else np.zeros(3)
        if getattr(self, "_preview_actor", None) is None:
            self._preview_mesh = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
            self._preview_actor = self.add_mesh(self._preview_mesh, color="#fde68a", line_width=2.0,
                                                lighting=False, reset_camera=False, name="preview:orbit",
                                                render=False)
            self._preview_actor.PickableOff()
            self._preview_marker = self.add_mesh(pv.Sphere(radius=1.0, theta_resolution=16, phi_resolution=16),
                                                 color="#fde68a", lighting=False, reset_camera=False,
                                                 name="preview:start", render=False)
            self._preview_marker.PickableOff()
        if len(pts) >= 2:
            d = scale_distances(c + pts - origin, self.distance_mode)
            dpts, lines = dash_polyline(d, FORECAST_DASH_PX * min_world / MIN_PIXELS)
            self._preview_mesh.points = dpts.astype(np.float32)
            self._preview_mesh.lines = lines
            self._preview_actor.SetVisibility(len(lines) > 0)
        else:
            self._preview_actor.SetVisibility(False)
        m = scale_distances((c + start - origin)[None, :], self.distance_mode)[0]
        _place(self._preview_marker, m, 4.0 * min_world, None)
        self._preview_marker.SetVisibility(True)

    # ------------------------------------------------------------ Geisterkörper
    _ghosts: dict | None = None

    def _update_ghosts(self, ghosts: dict, pos: np.ndarray, origin: np.ndarray, radii: np.ndarray,
                       world_per_px: float) -> None:
        """Ungestörte Körper (Snapshot.ghosts): durchscheinende Kugel in der Körperfarbe, gestrichelte
        ungestörte Bahn, dünne Linie zum echten Körper und der Name mit „(ungestört)“."""
        if self._ghosts is None:
            self._ghosts = {}
        for name, parts in self._ghosts.items():
            if name not in ghosts or name not in self._names or name in self.hidden:
                for key in ("sphere", "track_actor", "link_actor", "label"):
                    parts[key].SetVisibility(False)
        for name, (gpos, track) in ghosts.items():
            if name not in self._names or name in self.hidden:
                continue
            i = self._names.index(name)
            parts = self._ghosts.get(name)
            color = self._actors[name]["color"]
            if parts is None:
                sphere = self.add_mesh(self._sphere, color=color, opacity=0.35, ambient=0.6, diffuse=0.5,
                                       specular=0.0, reset_camera=False, name=f"ghost:{name}", render=False)
                sphere.PickableOff()
                track_mesh = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
                track_actor = self.add_mesh(track_mesh, color=color, line_width=1.5, opacity=0.6, lighting=False,
                                            reset_camera=False, name=f"ghost-track:{name}", render=False)
                link_mesh = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
                link_actor = self.add_mesh(link_mesh, color="#e5e7eb", line_width=1.0, opacity=0.5,
                                           lighting=False, reset_camera=False, name=f"ghost-link:{name}",
                                           render=False)
                for a in (track_actor, link_actor):
                    a.PickableOff()
                label = vtkTextActor()
                label.SetInput(tr("{0} (ungestört)").format(display_name(name)))
                prop = label.GetTextProperty()
                prop.SetFontSize(LABEL_PX)
                prop.SetItalic(True)
                prop.SetColor(0.70, 0.73, 0.78)
                prop.ShadowOn()
                prop.SetShadowOffset(1, -1)
                prop.SetVerticalJustificationToCentered()
                label.PickableOff()
                self.renderer.AddViewProp(label)
                parts = self._ghosts[name] = {"sphere": sphere, "track": track_mesh, "track_actor": track_actor,
                                              "link": link_mesh, "link_actor": link_actor, "label": label}
            d = scale_distances((gpos - origin)[None, :], self.distance_mode)[0]
            _place(parts["sphere"], d, radii[i], None)
            parts["sphere"].SetVisibility(True)
            if len(track) >= 2:
                dt = scale_distances(track - origin, self.distance_mode)
                dpts, lines = dash_polyline(dt, FORECAST_DASH_PX * world_per_px)
                parts["track"].points = dpts.astype(np.float32)
                parts["track"].lines = lines
                parts["track_actor"].SetVisibility(len(lines) > 0)
            else:
                parts["track_actor"].SetVisibility(False)
            body = scale_distances((pos[i] - origin)[None, :], self.distance_mode)[0]
            parts["link"].points = np.array([body, d], dtype=np.float32)
            parts["link_actor"].SetVisibility(True)
            ren = self.renderer
            ren.SetWorldPoint(*d, 1.0)
            ren.WorldToDisplay()
            x, y, z = ren.GetDisplayPoint()
            label = parts["label"]
            ren.SetWorldPoint(*body, 1.0)
            ren.WorldToDisplay()
            bx, by, _bz = ren.GetDisplayPoint()
            apart = math.hypot(x - bx, y - by) > GHOST_LABEL_APART_PX * self._dpr()   # sonst über den Namen
            if self.show_labels and apart and 0.0 <= z <= 1.0:
                cam_pos = np.array(self.camera.position)
                focal = float(np.linalg.norm(cam_pos - np.array(self.camera.focal_point)))
                cam_dist = max(float(np.linalg.norm(cam_pos - d)), 1e-30)
                r_px = radii[i] * focal / (world_per_px * cam_dist)   # world_per_px gilt im Fokusabstand
                dx = 9 * self._dpr() + min(r_px, 0.25 * ren.GetSize()[0])
                label.SetDisplayPosition(int(x + dx), int(y - (LABEL_PX + 4) * self._dpr()))
                label.SetVisibility(True)
            else:
                label.SetVisibility(False)

    # ------------------------------------------------------------ Flächensegmente (Kepler II)
    SECTOR_COLORS = (np.array([250, 190, 70], np.uint8), np.array([90, 150, 240], np.uint8))

    def _sector_layer(self):
        if self._sector_actor is None:
            self._sector_mesh = pv.PolyData(np.zeros((3, 3)), faces=np.array([3, 0, 1, 2]))
            self._sector_mesh.cell_data["rgb"] = np.zeros((1, 3), np.uint8)
            self._sector_actor = self.add_mesh(self._sector_mesh, scalars="rgb", rgb=True, opacity=0.38,
                                               lighting=False, reset_camera=False, name="area-sectors",
                                               render=False)
            self._sector_actor.PickableOff()
        return self._sector_actor

    def _sector_label(self, k: int):
        while len(self._sector_labels) <= k:
            label = vtkTextActor()
            prop = label.GetTextProperty()
            prop.SetFontSize(LABEL_PX - 1)
            prop.SetColor(0.88, 0.90, 0.93)
            prop.ShadowOn()
            prop.SetShadowOffset(1, -1)
            prop.SetJustificationToCentered()
            prop.SetVerticalJustificationToCentered()
            label.PickableOff()
            label.SetVisibility(False)
            self.renderer.AddViewProp(label)
            self._sector_labels.append(label)
        return self._sector_labels[k]

    def sector_areas(self) -> list[tuple[int, float, bool]]:
        """(Segment, Fläche in AE², abgeschlossen?) der gezeigten Flächensegmente."""
        if self._sector_hist is None:
            return []
        return [(k, sectormod.fan_area(pts), done) for k, pts, done in self._sector_hist.sectors()]

    def _update_sectors(self, pos: np.ndarray, origin: np.ndarray, t: float, snap) -> None:
        """Vom Zentralkörper zum Körper überstrichene Flächen in gleichen Zeitabschnitten, abwechselnd
        gefärbt, abgeschlossene mit ihrer Fläche beschriftet (sectors.py). Die Flächen sind nur bei
        linearen Abständen auch im Bild gleich groß."""
        cfg = self.area_sectors
        labels_used = 0
        ok = (cfg is not None and cfg["body"] in self._names and cfg["center"] in self._names
              and cfg["body"] not in self.hidden)
        if ok:
            b, c = self._names.index(cfg["body"]), self._names.index(cfg["center"])
            hist = self._sector_hist
            if hist is None or hist.days != cfg["days"] or hist.count != cfg["count"]:
                hist = self._sector_hist = sectormod.SectorHistory(cfg["days"], cfg["count"])
            vel = np.asarray(snap.state)[:, 3:6]
            hist.append(t, pos[b] - pos[c], vel[b] - vel[c])
            secs = hist.sectors()
            ok = bool(secs)
        if not ok:
            if self._sector_actor is not None:
                self._sector_actor.SetVisibility(False)
            for label in self._sector_labels:
                label.SetVisibility(False)
            return
        apex = scale_distances((pos[c] - origin)[None], self.distance_mode)[0]
        points, faces, colors = [apex], [], []
        ren = self.renderer
        boxes: list[tuple[float, float, float, float]] = []
        dpr = self._dpr()
        for k, rel, done in secs:
            arc = scale_distances(pos[c] + rel - origin, self.distance_mode)
            i0 = len(points)
            points.extend(arc)
            n = len(arc) - 1
            tri = np.column_stack([np.full(n, 3), np.zeros(n, int), np.arange(i0, i0 + n), np.arange(i0 + 1, i0 + n + 1)])
            faces.append(tri.ravel())
            colors.append(np.repeat(self.SECTOR_COLORS[k % 2][None], n, axis=0))
            if not (done and self.show_labels):
                continue
            # Beschriftung im Schwerpunkt des Fächers, nur wo sie keine andere überdeckt
            mid = apex + (np.mean(arc, axis=0) - apex) * (2.0 / 3.0)
            ren.SetWorldPoint(*mid, 1.0)
            ren.WorldToDisplay()
            x, y, z = ren.GetDisplayPoint()
            text = num(f"{sectormod.fan_area(rel):.2f}") + " " + tr("AE²")
            w, h = (len(text) * 7 + 6) * dpr, (LABEL_PX + 4) * dpr
            box = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
            if not (0.0 <= z <= 1.0) or any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3]
                                            for q in boxes):
                continue
            boxes.append(box)
            label = self._sector_label(labels_used)
            labels_used += 1
            label.SetInput(text)
            label.SetDisplayPosition(int(x), int(y))
            label.SetVisibility(True)
        for label in self._sector_labels[labels_used:]:
            label.SetVisibility(False)
        actor = self._sector_layer()
        mesh = self._sector_mesh
        new = pv.PolyData(np.asarray(points, dtype=np.float64), faces=np.concatenate(faces))
        new.cell_data["rgb"] = np.concatenate(colors)
        mesh.copy_from(new)
        actor.SetVisibility(True)

    # ------------------------------------------------------------ Integratorvergleich
    show_comparison = True
    show_comparison_lines = False
    _cmp_trail = None
    _cmp_started = None

    def set_show_comparison(self, on: bool) -> None:
        self.show_comparison = on

    def set_show_comparison_lines(self, on: bool) -> None:
        """Abstandslinien zwischen den Körpern der Läufe und der Referenz (Standard: aus)."""
        self.show_comparison_lines = on

    def _comparison_positions(self, snap) -> np.ndarray:
        """Orte für die Darstellung. Läuft ein Integratorvergleich (und wird er gezeigt), stehen die
        Körper am Ort der Referenzrechnung (IAS15) – sie wird hellgrau gezeichnet, die Läufe farbig."""
        pos = snap.state[:, :3]
        cv = getattr(snap, "comparison", None)
        on = cv is not None and self.show_comparison and getattr(cv, "reference", None) is not None
        if on != self._cmp_mode:
            self._set_comparison_mode(on)
        if not on:
            return pos
        if cv.started != self._cmp_started:          # (Neu-)Start: Läufe beginnen am jetzigen Zustand
            self._cmp_started = cv.started
            self._cmp_trail = None
            if snap.integrator != "IAS15":           # Referenz springt auf den Hauptlauf zurück
                self.reset_trails()
        idx = {n: i for i, n in enumerate(self._names)}
        out = pos.copy()
        for j, name in enumerate(cv.names):
            i = idx.get(name)
            if i is not None and np.all(np.isfinite(cv.reference[j])):
                out[i] = cv.reference[j]
        for moon, planet in self._parents.items():    # kinematische Monde ziehen mit ihrem Planeten mit
            if moon in idx and planet in idx and moon not in cv.names:
                out[idx[moon]] += out[idx[planet]] - pos[idx[planet]]
        return out

    @staticmethod
    def _run_shades(k: int, n: int) -> np.ndarray:
        """(n, 3) RGB-Schattierungen der Farbe von Lauf ``k`` (0–255), je Körper eine."""
        lo, hi = RUN_LIGHTNESS[k]
        light = np.linspace(lo, hi, n) if n > 1 else np.array([(lo + hi) / 2])
        # Helligkeiten verschränken, damit benachbarte Körper (Erde, Mond) sich gut unterscheiden
        light = light[np.argsort(np.arange(n) % 2, kind="stable")] if n > 2 else light
        return np.array([colorsys.hls_to_rgb(RUN_HUES[k], l, 0.75) for l in light]) * 255

    def _update_comparison(self, cv, pos: np.ndarray, origin: np.ndarray, t_now: float = 0.0) -> None:
        """Läufe A (orange) und B (blau): Körper als Punkte und Spuren, je Körper eine Schattierung;
        wahlweise Abstandslinien zur Referenz (hellgrau, die eigentlichen Körper der Szene)."""
        actors = getattr(self, "_cmp_actors", None)
        if actors is None:
            actors = self._cmp_actors = []
            for k, color in enumerate(RUN_COLORS):
                pts = pv.PolyData(np.zeros((1, 3)))
                pts.point_data["rgb"] = np.zeros((1, 3), np.uint8)
                trail = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
                trail.point_data["rgb"] = np.zeros((2, 3), np.uint8)
                lines = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
                a_pts = self.add_mesh(pts, scalars="rgb", rgb=True, point_size=9.0,
                                      render_points_as_spheres=True, lighting=False, reset_camera=False,
                                      name=f"compare:pts{k}", render=False)
                a_trail = self.add_mesh(trail, scalars="rgb", rgb=True, line_width=1.4, opacity=0.9,
                                        lighting=False, reset_camera=False, name=f"compare:trail{k}", render=False)
                a_lines = self.add_mesh(lines, color=color, line_width=1.2, opacity=0.7, lighting=False,
                                        reset_camera=False, name=f"compare:lines{k}", render=False)
                for a in (a_pts, a_trail, a_lines):
                    a.PickableOff()
                actors.append((pts, a_pts, trail, a_trail, lines, a_lines))
        show = self._cmp_mode and cv is not None
        symbols = getattr(self, "_cmp_symbols", None)
        if symbols is None:
            symbols = self._cmp_symbols = {}
        used: set = set()
        if not show:
            for _p, a_pts, _t, a_trail, _l, a_lines in actors:
                for a in (a_pts, a_trail, a_lines):
                    a.SetVisibility(False)
            for a in symbols.values():
                a.SetVisibility(False)
            return
        idx = {n: i for i, n in enumerate(self._names)}
        m = len(cv.names)
        # Verlauf: Referenz und alle Läufe nebeneinander, gleiche Zeitpunkte
        stack = np.concatenate([cv.reference] + list(cv.positions), axis=0)
        if self._cmp_trail is None or self._cmp_trail.pos.shape[1] != len(stack):
            self._cmp_trail = TrailHistory(len(stack))
        self._cmp_trail.append(t_now, np.nan_to_num(stack, nan=0.0, posinf=0.0, neginf=0.0))
        tr_hist = self._cmp_trail
        kcount = len(tr_hist)
        fj = cv.names.index(self.focus) if self.focus in cv.names else None
        for k, (pts, a_pts, trail, a_trail, lines, a_lines) in enumerate(actors):
            if k >= len(cv.positions):
                for a in (a_pts, a_trail, a_lines):
                    a.SetVisibility(False)
                continue
            run = cv.positions[k]
            shades = self._run_shades(k, m)
            ok = [(j, idx[n]) for j, n in enumerate(cv.names)
                  if n in idx and n not in self.hidden and n not in self._parents and np.all(np.isfinite(run[j]))]
            if not ok:
                for a in (a_pts, a_trail, a_lines):
                    a.SetVisibility(False)
                continue
            ghost = scale_distances(np.array([run[j] for j, _ in ok]) - origin, self.distance_mode)
            # Planeten und Pluto: astronomisches Symbol in der Bahnfarbe statt eines Punktes
            dots = [q for q, (j, _) in enumerate(ok) if cv.names[j] not in PLANET_SYMBOLS]
            for q, (j, _i) in enumerate(ok):
                name = cv.names[j]
                if name in PLANET_SYMBOLS and self._place_symbol(symbols, k, name, ghost[q], shades[j]):
                    used.add((k, name))
            if dots:
                pts.points = ghost[dots].astype(np.float32)
                pts.verts = np.column_stack([np.ones(len(dots), int), np.arange(len(dots))]).ravel()
                pts.point_data["rgb"] = shades[[ok[q][0] for q in dots]].astype(np.uint8)
            a_pts.SetVisibility(bool(dots))
            # Spuren: je Körper so lang wie seine Spur in der Hauptansicht, relativ zum Fokus
            segs, cols, conn, start = [], [], [], 0
            if self.show_trails and kcount >= 2:
                for j, i in ok:
                    span = self._trail_spans[i] if i < len(self._trail_spans) else None
                    first = tr_hist.window(span)
                    if kcount - first < 2:
                        continue
                    h = tr_hist.pos[first:kcount, m * (k + 1) + j, :]
                    ref = tr_hist.pos[first:kcount, fj, :] if fj is not None else np.broadcast_to(origin, h.shape)
                    seg = smooth_polyline(scale_distances(h - ref, self.distance_mode))
                    segs.append(seg)
                    cols.append(np.repeat(shades[j][None, :], len(seg), axis=0))
                    conn.append(np.concatenate([[len(seg)], np.arange(start, start + len(seg))]))
                    start += len(seg)
            if segs:
                trail.points = np.vstack(segs).astype(np.float32)
                trail.lines = np.concatenate(conn)
                trail.point_data["rgb"] = np.vstack(cols).astype(np.uint8)
                a_trail.SetVisibility(True)
            else:
                a_trail.SetVisibility(False)
            if self.show_comparison_lines:
                true = scale_distances(np.array([pos[i] for _, i in ok]) - origin, self.distance_mode)
                n = len(ok)
                lines.points = np.vstack([true, ghost]).astype(np.float32)
                lines.lines = np.column_stack([np.full(n, 2), np.arange(n), np.arange(n) + n]).ravel()
                a_lines.SetVisibility(True)
            else:
                a_lines.SetVisibility(False)
        for key, a in symbols.items():
            if key not in used:
                a.SetVisibility(False)

    def _place_symbol(self, symbols: dict, k: int, name: str, point: np.ndarray, rgb: np.ndarray) -> bool:
        """Symbol von ``name`` in Lauf ``k`` mittig auf ``point`` (Weltkoordinaten) setzen;
        False, wenn der Punkt hinter der Kamera liegt."""
        actor = symbols.get((k, name))
        if actor is None:
            actor = vtkTextActor()
            actor.SetInput(PLANET_SYMBOLS[name])
            prop = actor.GetTextProperty()
            if SYMBOL_FONT.exists():
                prop.SetFontFamily(VTK_FONT_FILE)
                prop.SetFontFile(str(SYMBOL_FONT))
            prop.SetFontSize(SYMBOL_PX)
            prop.SetBold(False)
            prop.ShadowOn()
            prop.SetShadowOffset(1, -1)
            prop.SetJustificationToCentered()
            prop.SetVerticalJustificationToCentered()
            actor.PickableOff()
            self.renderer.AddViewProp(actor)
            symbols[(k, name)] = actor
        ren = self.renderer
        ren.SetWorldPoint(*point, 1.0)
        ren.WorldToDisplay()
        x, y, z = ren.GetDisplayPoint()
        if not (0.0 <= z <= 1.0):
            actor.SetVisibility(False)
            return False
        actor.GetTextProperty().SetColor(*(np.asarray(rgb, float) / 255.0))
        actor.SetDisplayPosition(int(round(x)), int(round(y)))
        actor.SetVisibility(True)
        return True

    def set_forecast(self, fc, whole: bool = False) -> None:
        """Vorhersagebahn (``nbody_core.forecast.Forecast``) gestrichelt zeigen; None blendet aus.

        ``whole``: ganze Vorhersage ab ihrem Beginn zeigen (Entwurf im Startassistenten mit
        eigenem Startdatum; das Schiff muss dafür noch nicht in der Szene sein)."""
        self._forecast = fc
        self._forecast_whole = whole
        if fc is None:
            for key in ("_fc_actor", "_fc_burns", "_fc_near"):
                actor = getattr(self, key, None)
                if actor is not None:
                    actor.SetVisibility(False)

    def _update_forecast(self, pos: np.ndarray, f: int, origin: np.ndarray, world_per_px: float, t: float) -> None:
        """Vorhersage ab jetzt, wie die Spuren relativ zum Fokus (zeitgleiche Orte)."""
        fc = getattr(self, "_forecast", None)
        if fc is None:
            return
        if getattr(self, "_fc_actor", None) is None:
            self._fc_mesh = pv.PolyData(np.zeros((2, 3)), lines=np.array([2, 0, 1]))
            self._fc_actor = self.add_mesh(self._fc_mesh, color=FORECAST_COLOR, line_width=2.0, lighting=False,
                                           reset_camera=False, name="forecast:path", render=False)
            self._fc_burn_pts = pv.PolyData(np.zeros((1, 3)))
            self._fc_burns = self.add_mesh(self._fc_burn_pts, color=BURN_COLOR, point_size=11.0,
                                           render_points_as_spheres=True, lighting=False, reset_camera=False,
                                           name="forecast:burns", render=False)
            self._fc_near_pts = pv.PolyData(np.zeros((1, 3)))
            self._fc_near = self.add_mesh(self._fc_near_pts, color="#ffffff", point_size=8.0,
                                          render_points_as_spheres=True, lighting=False, reset_camera=False,
                                          name="forecast:near", render=False)
            for a in (self._fc_actor, self._fc_burns, self._fc_near):
                a.PickableOff()
        focus = self._names[f] if f < len(self._names) else None
        ref_name = focus if focus in fc.names else self._parents.get(focus)
        whole = getattr(self, "_forecast_whole", False)
        k0 = 0 if whole else int(np.searchsorted(fc.t, t, side="right"))
        ship = fc.names.index(fc.body)
        if whole:
            t = fc.t[0]
        if k0 >= len(fc.t) or (not whole and (fc.body not in self._names or fc.body in self.hidden)):
            for a in (self._fc_actor, self._fc_burns, self._fc_near):
                a.SetVisibility(False)
            return

        def rel(idx) -> np.ndarray:
            p = fc.pos[idx, ship, :]
            if ref_name in fc.names:
                return p - fc.pos[idx, fc.names.index(ref_name), :]
            return p - origin                       # Fokus nicht in der Vorhersage: baryzentrisch

        path = rel(slice(k0, None))
        if not whole:
            path = np.vstack([(pos[self._names.index(fc.body)] - origin)[None, :], path])
        d = scale_distances(path, self.distance_mode)
        pts, lines = dash_polyline(d, FORECAST_DASH_PX * world_per_px)
        if len(lines):
            self._fc_mesh.points = pts.astype(np.float32)
            self._fc_mesh.lines = lines
            self._fc_actor.SetVisibility(True)
        else:
            self._fc_actor.SetVisibility(False)
        burns = [i for tb, i in fc.burns if tb >= t]
        self._fc_burns.SetVisibility(bool(burns))
        if burns:
            _set_points(self._fc_burn_pts, scale_distances(rel(burns), self.distance_mode))
        near = [a for a in fc.approaches.values()
                if a is not None and a.distance < APPROACH_MARK_AU and a.t >= t and a.distance > 0]
        idx = [min(int(np.searchsorted(fc.t, a.t)), len(fc.t) - 1) for a in near]
        self._fc_near.SetVisibility(bool(idx))
        if idx:
            _set_points(self._fc_near_pts, scale_distances(rel(idx), self.distance_mode))

    def _update_moon_orbits(self, pos: np.ndarray, origin: np.ndarray, jd: float | None, snap=None) -> None:
        """Statt Spuren: aktuelle Bahnellipse jedes Mondes um seinen Planeten (bei hohen
        Zeitraffern würden Spuren schneller Monde nur Zickzack zeigen). Monde, die als echte
        Körper mitgerechnet werden, bekommen ihre oskulierende Ellipse aus dem simulierten Zustand."""
        idx = {n: i for i, n in enumerate(self._names)}
        real = set(getattr(snap, "real_moons", ()) or ())
        for moon, planet in self._parents.items():
            parts = self._actors.get(moon)
            sat = self._satellites.get(moon)
            if parts is None or planet not in idx or (sat is None and moon not in real):
                continue
            w = self._moon_weight.get(planet, 0.0)
            visible = (self.show_trails and jd is not None and w > 0.0
                       and moon not in self.hidden and planet not in self.hidden)
            swap = visible and sat is not None and self._horseshoe_on() and moon in self.horseshoe["moons"]
            if sat is not None and sat.coorbital is not None:
                on = self._horseshoe_on() and moon in self.horseshoe["moons"]
                color = HORSESHOE_COLORS[self.horseshoe["moons"].index(moon)] if on else BODY_COLORS.get(moon, "#cccccc")
                for key in ("actor", "trail_actor"):
                    parts[key].GetProperty().SetColor(pv.Color(color).float_rgb)
            if swap:
                rel_pts = comod.path(sat, self.horseshoe["exaggeration"])
            elif visible and moon in real:
                i, j = idx[moon], idx[planet]
                rel = snap.state[i] - snap.state[j]
                rel_pts = conic_points(rel, float(snap.gm[i] + snap.gm[j]), n=120)
                visible = len(rel_pts) > 0
            elif visible:
                rel_pts = sat.orbit_points(jd)
            parts["trail_actor"].SetVisibility(visible)
            if not visible:
                continue
            pts = pos[idx[planet]] + rel_pts - origin
            trail = parts["trail"]
            trail.points = scale_distances(pts, self.distance_mode).astype(np.float32)
            trail.lines = np.concatenate([[len(pts) + 1], np.arange(len(pts)), [0]])
            parts["trail_actor"].GetProperty().SetOpacity((0.9 if swap else 0.45) * w)

    # ------------------------------------------------------------ Bahntausch (Janus und Epimetheus)
    def _horseshoe_on(self) -> bool:
        return comod.usable(self.horseshoe, self._satellites) and all(m in self._names for m in self.horseshoe["moons"])

    def _horseshoe_positions(self, snap, pos: np.ndarray) -> np.ndarray:
        """Ansicht „horseshoe“: die beiden Monde im mitdrehenden System, Bahnabweichung überhöht (coorbital.py)."""
        jd = getattr(snap, "jd", None)
        if jd is None or not self._horseshoe_on():
            return pos
        out = pos.copy()
        for m in self.horseshoe["moons"]:
            sat = self._satellites[m]
            if sat.planet in self._names:
                out[self._names.index(m)] = (pos[self._names.index(sat.planet)]
                                             + comod.rotating_positions(sat, jd, self.horseshoe["exaggeration"]))
        return out

    def _update_horseshoe_text(self, jd: float | None) -> None:
        """Unten rechts (links steht das Achsenkreuz): dass die Ansicht mitdreht und überhöht ist, dazu die wahren Werte."""
        label = self._horseshoe_text
        if jd is None or not self._horseshoe_on():
            if label is not None:
                label.SetVisibility(False)
            return
        if label is None:
            label = self._horseshoe_text = vtkTextActor()
            prop = label.GetTextProperty()
            prop.SetColor(0.88, 0.90, 0.93)
            prop.ShadowOn()
            prop.SetLineSpacing(1.25)
            prop.SetJustificationToRight()
            prop.SetVerticalJustificationToBottom()
            label.PickableOff()
            self.renderer.AddViewProp(label)
        dpr = self._dpr()
        label.GetTextProperty().SetFontSize(LABEL_PX)
        label.SetPosition(self.renderer.GetSize()[0] - 20 * dpr, 20 * dpr)
        label.SetInput("\n".join(self.horseshoe_lines(jd)))
        label.SetVisibility(True)

    def horseshoe_lines(self, jd: float) -> list[str]:
        a, b = (self._satellites[m] for m in self.horseshoe["moons"])
        inner, outer = sorted((a, b), key=lambda s: comod.offset_km(s, jd))

        def km(s) -> str:
            v = comod.offset_km(s, jd)
            return ("+" if v >= 0 else "−") + num(f"{abs(v):.1f}") + " km"

        phi = float(a.coorbital.phi(jd))
        phi = min(phi, 2.0 * math.pi - phi)
        gap = 2.0 * a.a * math.sin(phi / 2.0) * AU_M / 1000.0
        return [tr("Mitdrehende Ansicht, Bahnabweichung {0}-fach überhöht").format(
                    thousands(self.horseshoe["exaggeration"])),
                tr("Innen (schneller): {0} {1}").format(display_name(inner.name), km(inner)),
                tr("Außen (langsamer): {0} {1}").format(display_name(outer.name), km(outer)),
                tr("Winkel {0}°, Entfernung {1} km").format(num(f"{math.degrees(phi):.1f}"),
                                                             thousands(round(gap, -2))),
                tr("Nächster Bahntausch: {0}").format(jd_to_iso(a.coorbital.next_exchange(jd))[:7])]

    # ------------------------------------------------------------ Kometen
    def toggle_full_orbit(self, name: str) -> bool:
        """Ganze Bahnellipse eines Körpers ein- bzw. ausschalten (Rechtsklick); gibt den neuen Zustand zurück."""
        on = name not in self.full_orbits
        if on:
            self.full_orbits.add(name)
        else:
            self.full_orbits.discard(name)
        return on

    def set_comet_tails(self, on: bool) -> None:
        self.show_tails = bool(on)
        if self._tail_actor is not None and not on:
            self._tail_actor.SetVisibility(False)

    def _update_comets(self, snap, pos: np.ndarray, origin: np.ndarray, jd: float | None) -> None:
        """Kurze Bahnstücke hinter den Kometen (statt Spuren; ganze Ellipsen wären zu unruhig) und Schweife."""
        if not self._comets or jd is None or "Sun" not in self._names:
            if self._tail_actor is not None:
                self._tail_actor.SetVisibility(False)
            return
        if self._comet_set is None:
            self._comet_set = cometmod.load()
            if self._comet_set is not None:
                self._comet_radius_km = dict(zip(self._comet_set.names, self._comet_set.radius_km))
        cs = self._comet_set
        idx = {n: i for i, n in enumerate(self._names)}
        sun = idx["Sun"]
        orbits = cs.arcs(jd) if cs is not None and self.show_trails else None
        full = self.full_orbits & set(cs.names) if cs is not None else set()
        ellipses = cs.orbit_points(jd) if full else None
        for k, name in enumerate(cs.names if cs is not None else []):
            parts = self._actors.get(name)
            if parts is None:
                continue
            closed = name in full                              # ganze Ellipse, auch ohne Spuren
            show = (closed or orbits is not None) and name not in self.hidden
            parts["trail_actor"].SetVisibility(show)
            if show:
                pts = pos[sun] + (ellipses[k] if closed else orbits[k]) - origin
                trail = parts["trail"]
                trail.points = scale_distances(pts, self.distance_mode).astype(np.float32)
                ids = np.arange(len(pts))
                trail.lines = np.concatenate([[len(pts) + 1], ids, [0]] if closed else [[len(pts)], ids])
                parts["trail_actor"].GetProperty().SetOpacity(COMET_ORBIT_OPACITY)
        # Schweife: ein gemeinsames Netz für alle Kometen, Farbe und Deckkraft je Eckpunkt
        verts, faces, rgba = [], [], []
        if self.show_tails:
            cam = self.camera
            view = np.array(cam.focal_point) - np.array(cam.position)
            view /= np.linalg.norm(view) or 1.0
            for name in self._comets:
                if name in self.hidden or name not in idx:
                    continue
                i = idx[name]
                helio = snap.state[i] - snap.state[sun]
                for center, half, color in cometmod.tail_geometry(helio, self._comet_radius_km.get(name, 2.0)):
                    self._add_ribbon(center + pos[sun] - origin, half, color, view, verts, faces, rgba)
        if not verts:
            if self._tail_actor is not None:
                self._tail_actor.SetVisibility(False)
            return
        poly = pv.PolyData(np.vstack(verts).astype(np.float32), np.concatenate(faces))
        poly.point_data["rgba"] = np.vstack(rgba).astype(np.uint8)
        if self._tail_actor is None:
            self._tail_poly = poly
            self._tail_actor = self.add_mesh(self._tail_poly, scalars="rgba", rgba=True, lighting=False,
                                             reset_camera=False, render=False, name="comet:tails",
                                             pickable=False)
        else:
            self._tail_poly.copy_from(poly)
        self._tail_actor.SetVisibility(True)

    def _add_ribbon(self, center: np.ndarray, half: np.ndarray, color, view: np.ndarray,
                    verts: list, faces: list, rgba: list) -> None:
        """Band entlang ``center`` (n, 3; relativ zum Ursprung, AE) mit Halbbreite ``half`` (n,), quer zur
        Blickrichtung; Deckkraft in der Mitte am größten, zu Rand und Ende hin null."""
        n = len(center)
        tangent = np.gradient(center, axis=0)
        side = np.cross(tangent, view)
        norm = np.linalg.norm(side, axis=1, keepdims=True)
        side = np.where(norm > 0, side / np.where(norm > 0, norm, 1.0), 0.0)
        left, right = center - side * half[:, None], center + side * half[:, None]
        pts = np.vstack([scale_distances(left, self.distance_mode), scale_distances(center, self.distance_mode),
                         scale_distances(right, self.distance_mode)])
        base = sum(len(v) for v in verts)
        s = np.linspace(0.0, 1.0, n)
        alpha = 255 * np.clip(np.minimum(s / 0.04, 1.0), 0.3, 1.0) * (1 - s) ** 1.1
        col = np.array([int(255 * c) for c in color])
        rgb = np.tile(col, (3 * n, 1))
        a = np.concatenate([np.zeros(n), alpha, np.zeros(n)])
        quads = []
        for k in range(n - 1):
            for lane in (0, 1):                     # links–Mitte, Mitte–rechts
                a0, b0 = base + lane * n + k, base + (lane + 1) * n + k
                quads.append([4, a0, a0 + 1, b0 + 1, b0])
        verts.append(pts)
        faces.append(np.array(quads, dtype=np.int64).ravel())
        rgba.append(np.column_stack([rgb, a]))

    def _dpr(self) -> float:
        try:
            return float(self.devicePixelRatioF())
        except Exception:
            return 1.0

    def _place_labels(self, disp: np.ndarray, kinds: list[str], no_label: set[str] = frozenset(),
                      radius: np.ndarray | None = None, shown_radius: np.ndarray | None = None) -> None:
        """Namen neben die Körper setzen; bei Überlappung ausweichen, notfalls weglassen.

        Wichtigere Körper (Sonne, Raumschiffe, Planeten) werden zuerst platziert.
        Jeder Name behält seine letzte Position, solange sie frei ist (kein Flattern).
        ``no_label``: Körper ohne Namen, z. B. Raumschiffe vor ihrem Start.
        """
        shifts_prev = getattr(self, "_label_shift", {})
        self._label_shift = shifts_prev
        self._screen = {}
        ren = self.renderer
        dpr = self._dpr()
        view_w = ren.GetSize()[0]
        line = (LABEL_PX + 4) * dpr
        dx = 9 * dpr
        boxes: list[tuple[float, float, float, float]] = []
        size = radius if radius is not None else np.zeros(len(self._names))
        # bei gleicher Art zuerst die größeren Körper (Titan vor Mimas)
        order = sorted(range(len(self._names)), key=lambda i: (LABEL_PRIORITY.get(kinds[i], 3), -size[i], i))
        names_idx = {n: i for i, n in enumerate(self._names)}
        # Abstand des Namens vom Körpermittelpunkt: sichtbarer Kugelradius + 9 px
        cam = self.camera
        cam_pos = np.array(cam.position)
        px_per_world = ren.GetSize()[1] / (2.0 * math.tan(math.radians(cam.view_angle) / 2.0))
        discs = self._screen_discs(disp, shown_radius, cam_pos, px_per_world)
        for i in order:
            name = self._names[i]
            label = self._actors[name]["label"]
            if name in self.hidden:
                label.SetVisibility(False)
                continue
            ren.SetWorldPoint(*disp[i], 1.0)
            ren.WorldToDisplay()
            x, y, z = ren.GetDisplayPoint()
            if not (0.0 <= z <= 1.0):                   # hinter der Kamera
                label.SetVisibility(False)
                continue
            self._screen[name] = (x, y, None)           # für Mausklicks
            depth = float(np.linalg.norm(disp[i] - cam_pos))
            front = [(cx, cy, r) for j, (cx, cy, r, d) in discs.items() if j != i and d < depth]
            if any(_ray_hits_sphere(cam_pos, disp[i], disp[j], shown_radius[j]) for j in discs if j != i):
                label.SetVisibility(False)              # Körper hinter einer Kugel
                shifts_prev.pop(name, None)
                continue
            parent = self._parents.get(name)
            if parent in names_idx and parent not in self.hidden and parent in self._screen:
                px_, py_ = self._screen[parent][:2]       # Mond noch nicht vom Planeten getrennt
                too_close = math.hypot(x - px_, y - py_) < MOON_RESOLVE_PX[1] * dpr
            else:
                too_close = False
            if not self.show_labels or name in no_label or name in self.no_labels or too_close:
                label.SetVisibility(False)
                shifts_prev.pop(name, None)
                continue
            bbox = [0.0, 0.0, 0.0, 0.0]
            label.GetBoundingBox(ren, bbox)
            width = (bbox[1] - bbox[0]) or len(label.GetInput()) * 0.62 * LABEL_PX * dpr
            line = max(line, (bbox[3] - bbox[2]) + 3 * dpr)
            dx = 9 * dpr
            if shown_radius is not None:
                dist = float(np.linalg.norm(disp[i] - cam_pos))
                if dist > 0:
                    dx += min(shown_radius[i] * px_per_world / dist, 0.25 * view_w)
            left = x + dx + width > view_w                   # am rechten Rand: links vom Körper
            placed = False
            shifts = (0,) if kinds[i] == "moon" else (0, -1, 1, -2, 2)   # Monde nicht wegrücken
            prev = shifts_prev.get(name)
            if prev in shifts:                               # bisherige Position zuerst versuchen
                shifts = (prev,) + tuple(x for x in shifts if x != prev)
            for shift in shifts:
                bx = x - dx - width if left else x + dx
                bx = min(max(bx, 2 * dpr), max(view_w - width - 2 * dpr, 2 * dpr))   # nie über den Rand
                by = y + shift * line
                box = (bx, by - line / 2, bx + width, by + line / 2)
                if (all(box[2] < o[0] or box[0] > o[2] or box[3] < o[1] or box[1] > o[3] for o in boxes)
                        and not any(_box_hits_disc(box, c) for c in front)):   # nicht über nähere Kugeln
                    boxes.append(box)
                    label.SetDisplayPosition(int(bx), int(by))
                    placed = True
                    shifts_prev[name] = shift
                    self._screen[name] = (x, y, box)
                    break
            if not placed:
                shifts_prev.pop(name, None)
            label.SetVisibility(placed)

    def _screen_discs(self, disp: np.ndarray, shown_radius: np.ndarray | None, cam_pos: np.ndarray,
                      px_per_world: float) -> dict[int, tuple[float, float, float, float]]:
        """Bildscheiben der sichtbaren Körper, die groß genug sind, um Namen zu verdecken:
        Index → (x, y, Radius in Bildpunkten, Abstand des Mittelpunkts zur Kamera)."""
        discs: dict[int, tuple[float, float, float, float]] = {}
        if shown_radius is None:
            return discs
        ren = self.renderer
        for j, name in enumerate(self._names):
            if name in self.hidden:
                continue
            dist = float(np.linalg.norm(disp[j] - cam_pos))
            if dist <= shown_radius[j]:
                continue
            r_px = shown_radius[j] * px_per_world / dist
            if r_px < LABEL_PX:
                continue
            ren.SetWorldPoint(*disp[j], 1.0)
            ren.WorldToDisplay()
            x, y, z = ren.GetDisplayPoint()
            if 0.0 <= z <= 1.0:
                discs[j] = (x, y, r_px, dist)
        return discs

    def _orbit_spans(self, snap) -> list[float | None]:
        """Spurlänge je Körper: eine Umlaufzeit um seinen Zentralkörper (None = ganzer Verlauf,
        z. B. Sonne oder Raumschiff auf Fluchtbahn)."""
        spans = []
        rh = hill_radii(snap.state, snap.gm)
        self._trail_centers = []
        for i in range(len(self._names)):
            c = natural_center(snap.names, snap.state, snap.gm, i, rh)
            self._trail_centers.append(c)
            spans.append(orbital_period(snap.state, snap.gm, i, c))
        return spans

    def _sample_days(self) -> float:
        """Zeitabstand der jüngsten Spurpunkte (Tage, Median der letzten acht)."""
        k = len(self._trail)
        if k < 3:
            return 0.0
        return float(np.median(np.abs(np.diff(self._trail.t[max(0, k - 9):k]))))

    def _after_last_gap(self, i: int, start: int, k: int) -> int:
        """Erster Spurindex nach der letzten Lücke von mehr als 1/KEPLER_ON Umlauf: Solche Sehnen
        schnitten sonst eine ganze Umlaufzeit lang quer durch die Bahn."""
        period = self._trail_spans[i] if i < len(self._trail_spans) else None
        if period is None or k - start < 2:
            return start
        gaps = np.abs(np.diff(self._trail.t[start:k]))
        big = np.nonzero(gaps > period / KEPLER_ON)[0]
        return start + int(big[-1]) + 1 if len(big) else start

    def _choose_kepler(self, visible: list[int], snap) -> None:
        if snap is None or self._cmp_mode or not getattr(self, "_trail_centers", None):
            self.kepler_orbits = set()                 # Integratorvergleich: die gerechneten Bahnen sind der Inhalt
            return
        dt = self._sample_days()
        chosen = set()
        for i in visible:
            period = self._trail_spans[i] if i < len(self._trail_spans) else None
            if period is None or i >= len(self._trail_centers) or self._trail_centers[i] < 0:
                continue
            name = self._names[i]
            per_orbit = period / dt if dt > 0 else math.inf
            if per_orbit < (KEPLER_OFF if name in self.kepler_orbits else KEPLER_ON):
                chosen.add(name)
        self.kepler_orbits = chosen

    def _draw_kepler(self, parts: dict, i: int, snap, pos: np.ndarray, ref: np.ndarray, n: int = 240) -> None:
        c = self._trail_centers[i]
        rel = snap.state[i] - snap.state[c]
        rel_pts = conic_points(rel, float(snap.gm[c] + max(snap.gm[i], 0.0)), n=n)
        if len(rel_pts) == 0:
            parts["trail_actor"].SetVisibility(False)
            return
        pts = scale_distances(pos[c] + rel_pts - ref, self.distance_mode)
        trail = parts["trail"]
        trail.points = pts.astype(np.float32)
        trail.lines = np.concatenate([[len(pts)], np.arange(len(pts))])
        parts["trail_actor"].SetVisibility(True)

    def _draw_full_orbit(self, i: int, name: str, snap, pos: np.ndarray, ref: np.ndarray) -> bool:
        """Ganze Bahnellipse (Rechtsklick bzw. ``view.orbits``) statt der Spur; True, wenn gezeichnet."""
        if (name not in self.full_orbits or name in self.hidden or snap is None
                or i >= len(getattr(self, "_trail_centers", [])) or self._trail_centers[i] < 0):
            return False
        self._draw_kepler(self._actors[name], i, snap, pos, ref, n=720)
        return True

    def _update_trails(self, pos: np.ndarray, focus_index: int, from_index: int, s: float, t: float,
                       snap=None) -> None:
        """Spuren relativ zum (ggf. gerade gleitenden) Fokus, je Körper eine Umlaufzeit lang.
        Gespeichert werden absolute Positionen, daher bleiben die Spuren bei einem
        Fokuswechsel erhalten.

        Ist der Zeitraffer für die Bildrate zu hoch (weniger als KEPLER_ON Spurpunkte je Umlauf), wäre
        die Spur nur noch ein eckiger Linienzug; dann zeigt der Körper stattdessen seine momentane
        Kepler-Bahnellipse um den Zentralkörper (``kepler_orbits``), bis die Spur wieder fein genug ist."""
        n = len(self._names)
        if self._trail is None or self._trail.pos.shape[1] != n:
            self._trail = TrailHistory(n)
        self._trail.append(t, pos)
        k = len(self._trail)
        ref_now = pos[from_index] * (1 - s) + pos[focus_index] * s
        if k < 2 or not self.show_trails:
            for i, name in enumerate(self._names):
                if name in self._parents or name in self._comets:
                    continue
                if not self._draw_full_orbit(i, name, snap, pos, ref_now):
                    self._actors[name]["trail_actor"].SetVisibility(False)
            return
        visible = [i for i, name in enumerate(self._names)
                   if name not in self._parents and name not in self._comets and name not in self.hidden
                   and not (i == focus_index and s >= 1.0)]
        starts = {i: self._trail.window(self._trail_spans[i] if i < len(self._trail_spans) else None) for i in visible}
        first = min(starts.values(), default=k)
        hist = self._trail.pos[first:k]                     # nur der benötigte Teil, älteste zuerst
        ref = hist[:, from_index:from_index + 1, :] * (1 - s) + hist[:, focus_index:focus_index + 1, :] * s
        self._choose_kepler(visible, snap)
        for i, name in enumerate(self._names):
            if name in self._parents or name in self._comets:   # Bahnellipse bzw. -stück: _update_moon_orbits, _update_comets
                continue
            parts = self._actors[name]
            if self._draw_full_orbit(i, name, snap, pos, ref_now):
                continue
            if name in self.kepler_orbits and i in starts:
                self._draw_kepler(parts, i, snap, pos, ref[-1, 0, :])
                continue
            if i in starts:                             # Spur erst hinter der letzten groben Lücke (Zeitraffer
                starts[i] = self._after_last_gap(i, starts[i], k)   # war höher, Darstellung stockte)
            show = i in starts and k - starts[i] >= 2
            parts["trail_actor"].SetVisibility(show)
            if show:
                j = starts[i] - first
                pts = smooth_polyline(scale_distances(hist[j:, i, :] - ref[j:, 0, :], self.distance_mode))
                trail = parts["trail"]
                trail.points = pts.astype(np.float32)
                trail.lines = np.concatenate([[len(pts)], np.arange(len(pts))])
