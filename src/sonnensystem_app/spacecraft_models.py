"""Einfache 3D-Modelle echter Raumsonden in wahrer Größe (Meter).

Die Szene zeigt eine Sonde mit Modell (Szenario: ``customBodies[].model``) wie die Planeten mit dem
Größenregler vergrößert; ist sie im Bild klein, bleibt es beim Punkt. Die Modelle sind aus Grundkörpern
zusammengesetzt (Schüssel, Zylinder, Quader, Kegel) und geben Form und Maße der Sonden wieder, nicht jede
Einzelheit. Koordinaten: +z ist die Blickrichtung der Hauptantenne (im Flug zur Erde gerichtet), der
Ursprung liegt etwa im Schwerpunkt. Maße nach den Missionsbeschreibungen von NASA/JPL bzw. JHU-APL:

* Voyager 1/2: Antenne 3,66 m, zehneckiger Bus 1,78 m, drei RTG an einem Ausleger, Instrumenten-Plattform
  am Gegenausleger, Magnetometer-Ausleger 13 m, zwei Plasmawellen-Antennen 10 m.
* Galileo: Schirmantenne 4,8 m (öffnete sich im Flug nicht ganz; gezeigt wie geplant), zwei RTG-Ausleger,
  Magnetometer-Ausleger 11 m, entdrehter Teil mit Plattform; Höhe etwa 6,2 m.
* Cassini: Antenne 4 m, Höhe 6,8 m, goldener Treibstoffteil, Huygens-Sonde (2,7 m) an der Seite,
  drei RTG, zwei Haupttriebwerke, Magnetometer-Ausleger 11 m.
* New Horizons: dreieckiger Körper etwa 0,7 × 2,1 × 2,7 m, Antenne 2,1 m, ein RTG.
"""
from __future__ import annotations

import numpy as np
import pyvista as pv

WHITE = (0.92, 0.92, 0.90)
SILVER = (0.66, 0.67, 0.70)
DARK = (0.22, 0.22, 0.24)
GOLD = (0.84, 0.64, 0.24)
BRONZE = (0.55, 0.42, 0.25)

MODELS = ("voyager", "galileo", "cassini", "new_horizons")
# Halbe Größe des Sondenkörpers mit Antenne (m) – dafür rahmt die Kamera beim Heranfliegen ein; die
# langen Ausleger (Magnetometer bis 13 m) dürfen über den Bildrand hinausragen.
FRAME_M = {"voyager": 2.6, "galileo": 3.0, "cassini": 3.6, "new_horizons": 1.8}


def _colored(mesh: pv.PolyData, color) -> pv.PolyData:
    mesh = mesh.triangulate()
    mesh.cell_data["rgb"] = np.tile(np.asarray(color, dtype=np.float32), (mesh.n_cells, 1))
    return mesh


def _dish(diameter: float, depth: float, z0: float, color=WHITE, n: int = 40) -> pv.PolyData:
    """Parabolschüssel, Scheitel bei z0, öffnet nach +z."""
    nr = 10
    r = np.linspace(0.0, diameter / 2.0, nr)
    phi = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    rr, pp = np.meshgrid(r, phi)                                   # (n, nr)
    z = z0 + depth * (rr / (diameter / 2.0)) ** 2
    pts = np.column_stack([(rr * np.cos(pp)).ravel(), (rr * np.sin(pp)).ravel(), z.ravel()])
    quads = [[4, i * nr + j, i * nr + j + 1, ((i + 1) % n) * nr + j + 1, ((i + 1) % n) * nr + j]
             for i in range(n) for j in range(nr - 1)]
    return _colored(pv.PolyData(pts, np.hstack(quads)), color)


def _cyl(a, b, radius: float, color, res: int = 24) -> pv.PolyData:
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    return _colored(pv.Cylinder(center=(a + b) / 2.0, direction=d, radius=radius, height=float(np.linalg.norm(d)),
                                resolution=res), color)


def _box(center, size, color) -> pv.PolyData:
    return _colored(pv.Cube(center=center, x_length=size[0], y_length=size[1], z_length=size[2]), color)


def _cone(center, direction, height: float, radius: float, color, res: int = 32) -> pv.PolyData:
    return _colored(pv.Cone(center=center, direction=direction, height=height, radius=radius, resolution=res), color)


def _rtg(a, b, color=DARK) -> list[pv.PolyData]:
    """Radioisotopen-Generator: Zylinder mit vier Kühlrippen."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    parts = [_cyl(a, b, 0.2, color)]
    axis = (b - a) / np.linalg.norm(b - a)
    side = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [1.0, 0.0, 0.0])
    side /= np.linalg.norm(side)
    for v in (side, np.cross(axis, side)):
        for s in (1.0, -1.0):
            parts.append(_cyl(a + s * 0.26 * v, b + s * 0.26 * v, 0.03, color, res=6))
    return parts


def voyager() -> pv.PolyData:
    p = [
        _colored(pv.Cylinder(center=(0, 0, -0.24), direction=(0, 0, 1), radius=0.89, height=0.47, resolution=10),
                 SILVER),
        _colored(pv.Sphere(radius=0.36, center=(0, 0, -0.55)), SILVER),           # Treibstofftank
        _dish(3.66, 0.6, 0.0),
        _colored(pv.Disc(center=(0, 0, 1.35), inner=0.0, outer=0.28, normal=(0, 0, 1), c_res=24), WHITE),
        _cyl((0, 0, -0.45), (0, 0, 0.0), 0.12, DARK),
    ]
    for k in range(3):                                                           # Streben zum Subreflektor
        a = 2 * np.pi * k / 3
        p.append(_cyl((1.1 * np.cos(a), 1.1 * np.sin(a), 0.55), (0.2 * np.cos(a), 0.2 * np.sin(a), 1.35), 0.02,
                      WHITE, res=6))
    p.append(_cyl((-0.85, 0, -0.3), (-3.4, 0, -0.3), 0.04, SILVER, res=8))       # RTG-Ausleger
    for x in (-1.75, -2.35, -2.95):
        p += _rtg((x + 0.25, 0, -0.3), (x - 0.25, 0, -0.3))
    p.append(_cyl((0.85, 0, -0.3), (3.0, 0, -0.3), 0.05, SILVER, res=8))         # Instrumenten-Ausleger
    p.append(_box((3.05, 0, -0.3), (0.55, 0.5, 0.45), DARK))                       # Plattform
    p.append(_cyl((3.05, 0.25, -0.2), (3.05, 0.75, -0.2), 0.09, SILVER, res=12))   # Kameras
    p.append(_cyl((3.05, 0.25, -0.42), (3.05, 0.6, -0.42), 0.06, SILVER, res=12))
    p.append(_cyl((0, -0.85, -0.25), (-0.4, -13.0, -0.7), 0.035, SILVER, res=6))  # Magnetometer 13 m
    p.append(_cyl((-0.25, -7.0, -0.45), (-0.27, -7.4, -0.46), 0.08, DARK, res=8))
    p.append(_cyl((-0.38, -12.6, -0.68), (-0.4, -13.0, -0.7), 0.08, DARK, res=8))
    for s in (1.0, -1.0):                                                        # Plasmawellen-Antennen 10 m
        p.append(_cyl((0.3, 0.5 * s, -0.47), (0.3 + 4.0, 0.5 * s + 9.1 * s, -0.47 - 1.5), 0.012, SILVER, res=5))
    return pv.merge(p)


def galileo() -> pv.PolyData:
    p = [
        _colored(pv.Cylinder(center=(0, 0, 0), direction=(0, 0, 1), radius=0.95, height=1.0, resolution=10), DARK),
        _cyl((0, 0, 0.5), (0, 0, 2.3), 0.14, SILVER),                              # Antennenmast
        _dish(4.8, 1.0, 0.75, color=(0.86, 0.84, 0.74), n=18),                      # Schirm mit 18 Rippen
        _colored(pv.Disc(center=(0, 0, 2.35), inner=0.0, outer=0.3, normal=(0, 0, 1), c_res=18), WHITE),
        _cyl((0, 0, -0.5), (0, 0, -1.3), 0.7, SILVER),                             # entdrehter Teil
        _box((0.0, -0.95, -1.55), (0.6, 0.7, 0.5), DARK),                          # Plattform
        _cyl((0.0, -0.95, -1.8), (0.0, -0.95, -2.3), 0.12, SILVER, res=12),
        _cone((0, 0, -1.55), (0, 0, -1), 0.5, 0.62, BRONZE),                         # Relaisantenne/Adapter
    ]
    for s in (1.0, -1.0):                                                        # RTG-Ausleger
        p.append(_cyl((0.9 * s, 0, -0.1), (2.6 * s, 0, -0.9), 0.04, SILVER, res=8))
        p += _rtg((2.4 * s, 0, -0.8), (3.0 * s, 0, -1.25))
    p.append(_cyl((0, 0.9, 0.2), (0, 11.0, 0.6), 0.035, SILVER, res=6))           # Magnetometer 11 m
    p.append(_cyl((0, 10.6, 0.58), (0, 11.0, 0.6), 0.08, DARK, res=8))
    return pv.merge(p)


def cassini() -> pv.PolyData:
    p = [
        _dish(4.0, 0.55, 2.45),
        _colored(pv.Disc(center=(0, 0, 3.4), inner=0.0, outer=0.25, normal=(0, 0, 1), c_res=24), WHITE),
        _cyl((0, 0, 1.9), (0, 0, 2.45), 1.0, DARK, res=12),                         # Elektronik-Bus
        _cyl((0, 0, 1.55), (0, 0, 1.9), 0.7, SILVER),
        _cyl((0, 0, -2.5), (0, 0, 1.55), 1.0, GOLD, res=32),                        # Treibstoffteil
        _cyl((0, 0, -2.85), (0, 0, -2.5), 0.85, DARK),                              # unteres Modul
        _box((0, -1.25, 1.1), (1.5, 0.5, 1.1), SILVER),                             # Fernerkundungs-Plattform
        _cone((0, 1.45, 0.6), (0, 1, 0), 0.45, 1.35, GOLD),                         # Huygens (2,7 m)
        _cyl((0, 1.0, 0.6), (0, 1.25, 0.6), 0.5, SILVER),
    ]
    for s in (1.0, -1.0):                                                        # Haupttriebwerke
        p.append(_cone((0.35 * s, 0, -3.2), (0, 0, 1), 0.7, 0.3, DARK))
    for x, y in ((-1.2, 0.55), (-1.2, -0.55), (1.25, -0.3)):                     # RTG
        p += _rtg((x, y, -1.7), (x, y, -2.8))
    for x, y in ((-1.2, 0.55), (-1.2, -0.55), (1.25, -0.3)):
        p.append(_cyl((0.8 * x / abs(x), 0.0, -2.25), (x, y, -2.25), 0.05, SILVER, res=8))
    p.append(_cyl((-1.0, 0, 2.0), (-11.0, 0, 2.3), 0.035, SILVER, res=6))         # Magnetometer 11 m
    p.append(_cyl((-10.6, 0, 2.29), (-11.0, 0, 2.3), 0.08, DARK, res=8))
    return pv.merge(p)


def new_horizons() -> pv.PolyData:
    tri = np.array([[1.45, 0.0], [-0.72, 1.12], [-0.72, -1.12]])
    pts = np.array([[x, y, z] for z in (-0.35, 0.35) for x, y in tri])
    faces = np.hstack([[3, 0, 1, 2], [3, 3, 5, 4], [4, 0, 3, 4, 1], [4, 1, 4, 5, 2], [4, 2, 5, 3, 0]])
    body = _colored(pv.PolyData(pts, faces), GOLD)
    p = [
        body,
        _cyl((0, 0, 0.35), (0, 0, 0.45), 0.4, SILVER),
        _dish(2.1, 0.35, 0.45),
        _cyl((0, 0, 0.5), (0, 0, 1.05), 0.07, WHITE, res=12),                      # Zweitantenne in der Mitte
        _cyl((0.2, -0.95, 0.0), (0.2, -1.5, 0.0), 0.12, SILVER, res=16),           # LORRI
        _box((0.8, 0.55, 0.0), (0.4, 0.35, 0.4), DARK),                              # Ralph / Alice
    ]
    p += _rtg((-0.95, -1.45, 0.0), (-1.4, -2.45, 0.0))
    p.append(_cyl((-0.72, -1.12, 0.0), (-0.95, -1.45, 0.0), 0.12, SILVER, res=12))
    return pv.merge(p)


_BUILDERS = {"voyager": voyager, "galileo": galileo, "cassini": cassini, "new_horizons": new_horizons}
_CACHE: dict[str, pv.PolyData] = {}


def model(key: str) -> pv.PolyData | None:
    """Modell ``key`` (Meter, Zellfarben in ``rgb``) oder None, wenn es keines gibt."""
    if key not in _BUILDERS:
        return None
    if key not in _CACHE:
        _CACHE[key] = _BUILDERS[key]()
    return _CACHE[key]


def extent_m(key: str) -> float:
    """Radius der umhüllenden Kugel um den Ursprung (m)."""
    m = model(key)
    return float(np.max(np.linalg.norm(m.points, axis=1))) if m is not None else 0.0
