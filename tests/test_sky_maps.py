"""Sternkarte nach der Texturgrenze der Grafik wählen (16k, 8k, oder 8k verkleinert)."""
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("pyvista")
from PIL import Image  # noqa: E402

from sonnensystem_app import scene  # noqa: E402


@pytest.fixture
def maps(tmp_path, monkeypatch):
    for name, w in (("big.jpg", 64), ("small.jpg", 32)):
        Image.fromarray(np.full((w // 2, w, 3), 100, np.uint8)).save(tmp_path / name)
    monkeypatch.setattr(scene, "TEXTURE_DIR", tmp_path)
    monkeypatch.setattr(scene, "SKY_MAPS", (("big.jpg", 64), ("small.jpg", 32)))
    return tmp_path


def _load(limit):
    view = SimpleNamespace(_max_texture=limit, _sky_upgrade=False, _sky_map=None)
    img = scene.SceneView._load_sky_map(view)
    return view, img


@pytest.mark.parametrize("limit,width,upgrade", [(64, 64, False), (16384, 64, False), (32, 32, False),
                                                 (16, 16, False), (None, 32, True)])
def test_picks_largest_map_the_gpu_accepts(maps, limit, width, upgrade):
    view, img = _load(limit)
    assert img.shape == (width // 2, width, 3)
    assert view._sky_map[1] == width and view._sky_upgrade is upgrade


def test_falls_back_when_large_map_is_missing(maps):
    (maps / "big.jpg").unlink()
    view, img = _load(16384)
    assert view._sky_map == ("small.jpg", 32)


def test_shipped_maps_exist_with_the_declared_size():
    for name, width in scene.SKY_MAPS:
        path = scene.TEXTURE_DIR / name
        assert path.is_file(), name
        with Image.open(path) as im:
            assert im.size == (width, width // 2)
