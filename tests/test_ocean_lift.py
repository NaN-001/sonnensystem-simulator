"""Erdkarte: Tiefsee wird aufgehellt, helles Meeresblau bleibt blau, Land unverändert (scene._lift_ocean)."""
import numpy as np
import pyvista as pv

from sonnensystem_app.scene import _lift_ocean


def _grid(colors):
    a = np.array(colors, dtype=np.uint8)
    g = pv.ImageData(dimensions=(len(a), 1, 1))
    g.point_data["image"] = a
    return g


def test_deep_ocean_brighter_light_blue_not_white_land_unchanged():
    deep, light, land, cloud = (2, 7, 27), (34, 85, 148), (150, 120, 80), (240, 240, 245)
    out = np.asarray(_lift_ocean(_grid([deep, light, land, cloud])).point_data["image"]).astype(int)
    assert out[0, 2] >= 1.8 * deep[2]                       # dunkelste Stufe etwa doppelt so hell
    assert out[0, 2] > out[0, 1] > out[0, 0]                # Farbton bleibt blau
    assert out[1, 2] <= 160 and out[1, 0] < 60              # helles Blau wird nicht weiß
    assert tuple(out[2]) == land and tuple(out[3]) == cloud
