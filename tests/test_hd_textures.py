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
    # sun: fetch_sun, saturn: fetch_saturn_hd
    assert set(fa.HD_TEXTURES) | set(fa.HD_SURVEY) | {"sun.jpg", "saturn.jpg"} == set(hd.HD_FILES.values())


def test_saturn_pole_mapping_and_color_transfer():
    """Saturn-HD: Polabstand/Länge -> Cassini-Bildpunkt (Pol in der Mitte, Ostlänge gegen den Uhrzeigersinn),
    Farbübertragung bildet Mittel und Kovarianz ab, die Polkappe kommt aus dem Bild, der Rest aus der Karte."""
    fa = _fetch_assets()
    pole = dict(fa.SATURN_POLE, center=(50.0, 50.0), scale=200.0, rotation=0.0, blend=(10.0, 12.0))
    y, x = fa.polar_to_panel(np.array([0.0, 10.0, 10.0]), np.array([0.0, 0.0, 90.0]), pole)
    r10 = 200.0 * 2 * math.tan(math.radians(5.0))
    assert np.allclose(y, [50, 50, 50 - r10]) and np.allclose(x, [50, 50 + r10, 50])   # 90° O: im Bild oben
    rng = np.random.default_rng(1)
    src = rng.normal([100, 150, 90], [20, 10, 5], (4000, 3)) @ np.array([[1, .3, 0], [0, 1, .2], [0, 0, 1]])
    dst = rng.normal([180, 170, 140], [15, 12, 9], (4000, 3))
    t = fa.color_transfer(src, dst)
    assert np.allclose(np.cov(((src - src.mean(0)) @ t.T).T), np.cov(dst.T), rtol=1e-6, atol=1e-6)
    base = np.clip(rng.normal(200.0, 8.0, (90, 180, 3)), 0, 255)   # Karte mit etwas Streuung, Bild mit Muster
    panel = np.zeros((101, 101, 3))
    panel[..., 0] = np.indices((101, 101))[1] * 2.0
    hd_map = fa.saturn_hd_map(base, panel, width=360, pole=pole)
    assert hd_map.shape == (180, 360, 3)
    red = hd_map[5, :, 0].astype(int)                        # Polkappe trägt das Muster: rechts im Bild (0° O)
    assert red[180] > red[0] + 5 and red[180] > red[90] and red[180] > red[270]   # heller als bei ±180°, ±90°
    from PIL import Image
    big = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((360, 180), Image.LANCZOS)).astype(int)
    assert np.abs(hd_map[20:].astype(int) - big[20:]).max() <= 1     # außerhalb: normale Karte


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


def test_hd_images_are_reduced_to_the_texture_limit(tmp_path):
    """Raspberry Pi (GL_MAX_TEXTURE_SIZE 4096): HD-Karten verkleinert laden, gleich ausgerichtet wie pv.read."""
    import numpy as np
    import pyvista as pv
    from PIL import Image

    from sonnensystem_app.scene import _read_limited
    a = np.zeros((64, 128, 3), np.uint8)
    a[:16, :, 0] = 255                                     # oben rot (Norden)
    a[:, :32, 2] = 255                                     # links blau (Westen)
    path = tmp_path / "map.png"
    Image.fromarray(a).save(path)
    full = _read_limited(path, None)
    assert full.dimensions == (128, 64, 1)
    small = _read_limited(path, 64)
    assert small.dimensions == (64, 32, 1)
    img = small.point_data["image"].reshape(32, 64, 3)     # Zeile 0 = unten wie bei pv.read
    ref = pv.read(str(path)).point_data[pv.read(str(path)).point_data.keys()[0]].reshape(64, 128, 3)
    assert img[-1, 40, 0] > 200 and ref[-1, 40, 0] > 200   # Norden oben
    assert img[0, 40, 0] < 50 and img[16, 2, 2] > 200       # unten nicht rot, links blau
    assert _read_limited(path, 4096).dimensions == (128, 64, 1)


def test_sun_map_puts_a_spot_where_sdo_saw_it():
    """HD-Sonne: Ein Fleck im (künstlichen) SDO-Bild landet auf der Karte an seiner Länge/Breite, die
    Randverdunkelung ist herausgerechnet (ruhige Photosphäre ≈ 1)."""
    fa = _fetch_assets()
    jd, width, n = 2461379.5, 512, 1024
    x, y, mu = fa.sun_view(jd, width)
    row, col = np.argwhere((mu > 0.75) & (mu < 0.8))[0]    # Kartenpunkt mit dem Fleck (vorn auf der Scheibe)
    r = 0.47 * n
    yy, xx = np.indices((n, n)) + 0.5
    px, py = (xx - n / 2) / r, (n / 2 - yy) / r              # rechts, oben in Sonnenradien
    rr = np.hypot(px, py)
    img = np.where(rr < 1, 200 * (1 - 0.6 * (1 - np.sqrt(np.clip(1 - rr ** 2, 0, 1)))), 0.0)
    spot = np.hypot(px - x[row, col], py - y[row, col]) < 0.03
    img[spot] *= 0.3
    flat = fa.sun_flat_map([(img, jd)], width)
    ys, xs = np.nonzero((flat < 0.6) & (mu > 0.3))           # Fleck auf der Karte: Schwerpunkt
    assert abs(ys.mean() - row) <= 1 and abs(xs.mean() - col) <= 1
    quiet = (mu > 0.5) & (np.abs(np.arange(width)[None, :] - col) > 20)
    assert abs(np.median(flat[quiet]) - 1.0) < 0.03


def test_granulation_tile_is_seamless_and_centred():
    fa = _fetch_assets()
    g = fa.granulation_tile(n=256, cells=100).astype(float)
    assert abs(g.mean() - 128) < 2
    inner = np.abs(np.diff(g, axis=1)).mean()
    seam = np.abs(g[:, 0] - g[:, -1]).mean()
    assert seam < 1.5 * inner and np.abs(g[0] - g[-1]).mean() < 1.5 * np.abs(np.diff(g, axis=0)).mean()


def test_prominence_ring_leaves_the_disc_clear():
    fa = _fetch_assets()
    n = 1024
    yy, xx = np.indices((n, n))
    rr = np.hypot(xx - (n - 1) / 2, yy - (n - 1) / 2) / 400.0
    blob = (rr > 1.0) & (rr < 1.12) & (xx < n / 2 - 300)              # Protuberanz am Ostrand (links)
    img = np.where(rr < 1, 150, np.where(blob, 180, 8)).astype(np.uint8)[..., None].repeat(3, axis=2)
    ring = fa.prominence_ring(img, size=256)
    t = (np.arange(256) + 0.5) / 256 * 2 - 1
    gx, gy = np.meshgrid(t, t)
    rad = np.hypot(gx, gy) * fa.SUN_PROM_EXTENT
    assert ring[..., 3][rad < 0.97].max() == 0                      # Scheibe frei
    assert ring[..., 3][(rad > 1.03) & (rad < 1.09) & (gx < -0.5)].mean() > 150   # Protuberanz deckt
    assert ring[..., 3][(rad > 1.03) & (rad < 1.09) & (gx > 0.5)].mean() < 20      # schwacher Rand kaum


def test_outdated_package_is_detected(user_dir):
    """Ein Paket aus einer älteren Version (es fehlt eine Datei, die diese Version kennt) → „Aktualisieren …“."""
    assert not hd.outdated()                                   # nichts installiert
    user_dir.mkdir(parents=True)
    names = (*hd.HD_FILES.values(), *hd.RELIEF_FILES.values(), hd.NIGHT_FILE, hd.SUN_GRANULATION, hd.SUN_PROMINENCES)
    for name in names:
        (user_dir / name).write_bytes(b"x")
    assert not hd.outdated()
    (user_dir / "saturn.jpg").unlink()                         # Paket von 0.13: ohne Saturn
    assert hd.outdated()
