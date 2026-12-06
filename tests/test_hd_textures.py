"""Optionales HD-Paket: Umschaltschwelle, Paket prüfen und installieren, Herunterladen, Entfernen."""
import hashlib
import json
import math
import zipfile

import numpy as np
import pytest

from sonnensystem_app import hd_textures as hd


def _package(path, files, manifest_files=None):
    entries = [{"name": n, "size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in files.items()]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(hd.MANIFEST, json.dumps({"files": manifest_files or entries}))
        for n, d in files.items():
            z.writestr(n, d)
    return path


@pytest.fixture
def user_dir(tmp_path, monkeypatch):
    target = tmp_path / "app" / "HD-Texturen"
    monkeypatch.setattr(hd, "user_dir", lambda: target)
    monkeypatch.setattr(hd, "DEV_DIR", tmp_path / "kein_entwicklungsstand")
    return target


def test_switch_threshold_has_hysteresis():
    w = 2048
    limit = w / math.pi                                   # ab hier würde die normale Karte gestreckt
    assert not hd.wants_hd(0.79 * limit, w, current=False)
    assert hd.wants_hd(0.81 * limit, w, current=False)
    assert hd.wants_hd(0.6 * limit, w, current=True)      # einmal geladen: bleibt bis unter 0,5
    assert not hd.wants_hd(0.49 * limit, w, current=True)


def test_install_checks_and_replaces(tmp_path, user_dir):
    files = {"moon.jpg": b"mond", "SOURCES.json": b"{}"}
    hd.install_zip(_package(tmp_path / "p.zip", files))
    assert (user_dir / "moon.jpg").read_bytes() == b"mond" and (user_dir / hd.MANIFEST).is_file()
    assert hd.find("moon.jpg") == user_dir / "moon.jpg" and hd.installed()
    hd.install_zip(_package(tmp_path / "q.zip", {"earth.jpg": b"erde"}))       # neue Fassung ersetzt die alte
    assert not (user_dir / "moon.jpg").exists() and (user_dir / "earth.jpg").is_file()
    assert hd.remove() and not user_dir.exists() and not hd.installed()


def test_broken_packages_are_rejected_and_leave_the_old_one(tmp_path, user_dir):
    hd.install_zip(_package(tmp_path / "ok.zip", {"moon.jpg": b"mond"}))
    bad_sum = [{"name": "moon.jpg", "size": 4, "sha256": "0" * 64}]
    with pytest.raises(ValueError, match="Prüfsumme"):
        hd.install_zip(_package(tmp_path / "a.zip", {"moon.jpg": b"anders"}, bad_sum))
    evil = [{"name": "../boese.jpg", "size": 1, "sha256": hashlib.sha256(b"x").hexdigest()}]
    with pytest.raises(ValueError, match="fehlerhaft"):
        hd.install_zip(_package(tmp_path / "b.zip", {"../boese.jpg": b"x"}, evil))
    assert (user_dir / "moon.jpg").read_bytes() == b"mond"                       # alte Fassung unberührt
    assert not (tmp_path / "app" / "boese.jpg").exists()
    assert [p.name for p in user_dir.parent.iterdir()] == ["HD-Texturen"]        # keine Reste


def test_download_reports_progress_and_can_be_cancelled(tmp_path, user_dir):
    url = _package(tmp_path / "p.zip", {"moon.jpg": b"m" * 300_000}).as_uri()
    seen = []
    hd.download(lambda done, total: seen.append((done, total)), url=url)
    assert hd.find("moon.jpg") is not None and seen[-1][0] == seen[-1][1] > 0
    hd.remove()
    with pytest.raises(InterruptedError):
        hd.download(lambda done, total: False, url=url)
    assert not user_dir.exists()


def test_package_tool_matches_the_app():
    """Das Paket enthält, was die App sucht; der Release-Name hat keine Versionsnummer."""
    from sonnensystem_app.scene import TEXTURE_FILES

    assert set(hd.HD_FILES) <= set(TEXTURE_FILES)          # nur Körper mit normaler Karte
    assert len(set(hd.HD_FILES.values())) == len(hd.HD_FILES)
    assert hd.HD_URL.endswith("/releases/latest/download/" + hd.HD_PACKAGE)
    assert not any(ch.isdigit() for ch in hd.HD_PACKAGE)


def test_relief_threshold_has_hysteresis():
    window = (1000, 800)
    d_20 = math.sqrt(0.20 * 1000 * 800 * 4 / math.pi)     # Scheibe = 20 % der Fensterfläche
    assert not hd.wants_relief(0.98 * d_20, window, current=False)
    assert hd.wants_relief(1.02 * d_20, window, current=False)
    assert hd.wants_relief(0.85 * d_20, window, current=True)   # bleibt bis unter 12 %
    assert not hd.wants_relief(0.75 * d_20, window, current=True)


def _hill_normals(nx=512, ny=256):
    """Normal-Map eines Hügels bei 0° Länge/Breite, Aufbereitung wie tools/fetch_assets.py."""
    relief_normals = _fetch_assets().relief_normals
    lat = np.deg2rad(-90 + (np.arange(ny) + 0.5) * 180 / ny)[:, None]
    lon = np.deg2rad(-180 + (np.arange(nx) + 0.5) * 360 / nx)[None, :]
    h = 100.0 * np.exp(-((lon / 0.15) ** 2 + (lat / 0.15) ** 2))
    return relief_normals(h, 1000.0, 1.0)


def test_relief_normals_point_away_from_the_hill():
    n = _hill_normals().astype(float) / 127.5 - 1.0          # Zeile 0 = Süden, Spalte 0 = 180° W
    row, col = 128, 256                                       # Gipfel
    assert n[row, col + 10, 0] > 0.1 > -0.1 > n[row, col - 10, 0]       # Osthang zeigt nach Osten
    assert n[row + 10, col, 1] > 0.1 > -0.1 > n[row - 10, col, 1]       # Nordhang nach Norden
    assert np.allclose(np.linalg.norm(n, axis=2), 1.0, atol=0.02) and n[..., 2].min() > 0


@pytest.mark.parametrize("light, near, far", [((1, 1, 0), (0, 12), (0, -12)),     # Sonne aus Osten
                                              ((1, 0, 1), (12, 0), (-12, 0))])    # Sonne aus Norden
def test_relief_shader_lights_the_sunward_slope(light, near, far):
    """Der Shader (scene.RELIEF_SHADER) übersetzt und hellt den zur Sonne geneigten Hang auf."""
    pv = pytest.importorskip("pyvista")
    if not pv.system_supports_plotting():
        pytest.skip("kein OpenGL")
    from sonnensystem_app.scene import RELIEF_SHADER, RELIEF_TEXTURE, textured_sphere

    nm = _hill_normals()
    img = pv.ImageData(dimensions=(nm.shape[1], nm.shape[0], 1))
    img.point_data["n"] = nm.reshape(-1, 3)
    tex = pv.Texture(img)
    tex.interpolate = True
    blank = pv.ImageData(dimensions=(4, 2, 1))
    blank.point_data["c"] = np.full((8, 3), 255, np.uint8)
    white = pv.Texture(blank)                                 # wie in der App: Relief nur zusammen mit Farbtextur

    def shot(relief):
        p = pv.Plotter(off_screen=True, window_size=(300, 300))
        a = p.add_mesh(textured_sphere(), texture=white, smooth_shading=True, ambient=0.0, diffuse=1.0, specular=0.0)
        if relief:
            a.GetProperty().SetTexture(RELIEF_TEXTURE, tex)
            a.GetShaderProperty().AddFragmentShaderReplacement("//VTK::Normal::Impl", True, RELIEF_SHADER, False)
        p.remove_all_lights()
        p.add_light(pv.Light(position=light, focal_point=(0, 0, 0), light_type="scene light"))
        p.camera.position, p.camera.focal_point, p.camera.up = (5, 0, 0), (0, 0, 0), (0, 0, 1)
        p.camera.view_angle = 30
        out = p.screenshot(None, return_img=True)[..., 0].astype(float)
        p.close()
        return out

    def at(im, d):                                            # d = (Pixel nach oben/Norden, nach rechts/Osten)
        return im[150 - d[0], 150 + d[1]]                     # Bildmitte = Gipfel

    flat, bumpy = shot(False), shot(True)
    assert bumpy.max() > 0                                    # Shader übersetzt, Bild nicht leer
    assert at(bumpy, near) > at(flat, near) + 10              # zugewandter Hang heller als ohne Relief
    assert at(bumpy, far) < at(flat, far) - 10                # abgewandter dunkler


def _fetch_assets():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import fetch_assets
    return fetch_assets


def test_fetch_tool_builds_every_hd_map_the_app_uses():
    fa = _fetch_assets()
    assert set(fa.HD_TEXTURES) | set(fa.HD_SURVEY) == set(hd.HD_FILES.values())


def test_orientation_check_catches_mirrored_and_shifted_maps():
    """Die HD-Aufbereitung bricht ab, wenn eine Karte gespiegelt oder in Länge verschoben ist."""
    from PIL import Image

    fa = _fetch_assets()
    rng = np.random.default_rng(3)
    ref = np.asarray(Image.fromarray(rng.random((256, 512)).astype(np.float32) * 255, "F")
                     .resize((1024, 512), Image.BICUBIC))                     # glatte Zufallslandschaft
    hd_map = np.asarray(Image.fromarray(ref, "F").resize((2048, 1024), Image.BICUBIC)) + rng.normal(0, 5, (1024, 2048))
    fa._check_orientation("ok.jpg", hd_map, ref)
    for bad in (hd_map[::-1], hd_map[:, ::-1], np.roll(hd_map, 1024, axis=1), np.roll(hd_map, 100, axis=1)):
        with pytest.raises(RuntimeError, match="Lage"):
            fa._check_orientation("bad.jpg", np.ascontiguousarray(bad), ref)


def test_galaxy_photos_are_placed_by_their_reference_points():
    """M31: Kern, M32 und M110 legen Maßstab und Drehung fest (ohne Spiegelung, wie der Plate-Solve);
    vertauschte Bezugspunkte (gespiegeltes Foto) werden abgelehnt."""
    fa = _fetch_assets()
    pts = fa.GALAXIES["galaxy_m31"]["points"]
    a, b = fa.galaxy_fit(pts)
    assert 3600.0 / abs(a) == pytest.approx(8.88, abs=0.05)            # Bogensekunden je Bildpunkt
    assert b == pytest.approx(complex(*pts[0][1]), abs=1.0)            # Mitte = Kern
    mirrored = [(q, (2 * pts[0][1][0] - x, y)) for q, (x, y) in pts]   # links/rechts gespiegelt
    with pytest.raises(RuntimeError, match="Bezugspunkte"):
        fa.galaxy_fit(mirrored)
    a33, _ = fa.galaxy_fit(fa.GALAXIES["galaxy_m33"]["points"])
    assert 3600.0 / abs(a33) == pytest.approx(68.01 * 60 / 1526, rel=0.06)   # ESO: etwa 68′ auf 1526 px


def test_mosaic_gaps_are_filled_from_their_surroundings():
    """Lücken (Nullwerte) eines Mosaiks: weich aus der Umgebung gefüllt, Daten bleiben unverändert."""
    fa = _fetch_assets()
    x = np.linspace(0, 1, 256)[None, :] * np.ones((128, 1))
    img = np.stack([100 + 50 * x, 80 + 0 * x, 60 + 20 * x], axis=-1).astype(np.float32)
    gap = np.zeros((128, 256), bool)
    gap[100:, 40:120] = True                          # Lücke am „Südpol“
    filled = fa.fill_nodata(np.where(gap[..., None], 0.0, img), gap)
    assert np.array_equal(filled[~gap], img[~gap])
    assert np.abs(filled[gap] - img[gap]).max() < 12  # glatter Verlauf, kein Schwarz, kein Weiß
