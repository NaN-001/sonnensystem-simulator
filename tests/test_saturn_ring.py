"""Saturnring: feines Netz, radiales Deckkraftprofil für den Ringschatten (scene.ring_mesh, scene.ring_profile)."""
import numpy as np
import pytest

from sonnensystem_app import scene


def test_ring_mesh_is_fine_and_spans_the_ring():
    r_in, r_out = scene.SATURN_RING_KM[0] / scene.SATURN_RADIUS_KM, scene.SATURN_RING_KM[1] / scene.SATURN_RADIUS_KM
    f, h = scene.F_RING_KM / scene.SATURN_RADIUS_KM, scene.F_RING_HALF_KM / scene.SATURN_RADIUS_KM
    mesh = scene.ring_mesh(r_in, r_out)
    assert mesh.n_cells == 2 * scene.RING_SEGMENTS and scene.RING_SEGMENTS >= 720   # Hauptring + F-Ring
    r = np.linalg.norm(mesh.points[:, :2], axis=1)
    assert np.allclose(np.unique(r.round(6)), np.round([r_in, r_out, f - h, f + h], 6))
    assert np.allclose(mesh.points[:, 2], 0.0)
    u = np.asarray(mesh.active_texture_coordinates)[:, 0]
    assert np.all(u[r < 1.5 * r_in] == 0.0) and np.all(u[r > 1.5 * r_in] == 1.0)   # innen u = 0, außen u = 1
    assert scene.ring_mesh(r_in, r_out, f_ring=False).n_cells == scene.RING_SEGMENTS
    assert scene.F_RING_KM - scene.F_RING_HALF_KM > scene.SATURN_RING_KM[1]        # F-Ring außerhalb des A-Rings


def test_ring_profile_follows_the_ring_structure():
    tex = scene._load_texture("saturn_ring_alpha.png")
    if tex is None:
        pytest.skip("Ringtextur fehlt")
    prof = scene.ring_profile(tex)
    assert prof.shape == (scene.RING_PROFILE_N,) and prof.min() >= 0.0 and prof.max() <= 1.0
    radius_km = scene.SATURN_RING_KM[0] + np.linspace(0, 1, len(prof)) * np.diff(scene.SATURN_RING_KM)[0]
    at = lambda km: prof[np.argmin(abs(radius_km - km))]
    assert at(110_000) > 0.8                        # B-Ring: fast undurchsichtig
    assert at(80_000) < 0.4                         # C-Ring: dünn
    assert at(119_000) < at(110_000) - 0.3          # Cassini-Teilung deutlich durchlässiger
    assert at(130_000) > at(80_000)                 # A-Ring dichter als C-Ring


def test_shadow_shaders_use_the_uniforms_set_each_frame():
    for name in ("satCenterVC", "sunVC", "satRadius", "ringNormalVC"):
        assert name in scene.RING_SHADOW_ON_RING and name in scene.RING_SHADOW_ON_PLANET
    assert "ringOpacity" in scene.RING_SHADOW_ON_PLANET and "ringRange" in scene.RING_SHADOW_ON_PLANET
    assert "fragOutput0.rgb *=" in scene._tone_shader(1.0, scene.RING_SHADOW_ON_RING)


def test_ring_light_runs_after_the_texture_and_falls_back_without_it():
    import pyvista as pv
    from vtkmodules.vtkCommonCore import reference
    assert scene.RING_LIGHT.startswith("//VTK::TCoord::Impl")      # Platzhalter bleibt: VTK-Textur davor
    assert "tcolor" in scene.RING_LIGHT and "satRadius" in scene.RING_LIGHT and "ringXVC" in scene.RING_LIGHT
    assert "discard" in scene.RING_SHADOW_ON_RING                     # ohne Textur kein F-Ring als Vollband
    actor = pv.Actor(mapper=pv.DataSetMapper(scene.ring_mesh(1.24, 2.27)))
    # Raspberry Pi (Mesa V3D, 0.14.0): fwidth lieferte 0, der uint-Hash rechnete falsch – beides nicht mehr benutzen
    assert "fwidth" not in scene.RING_LIGHT and "uint" not in scene.RING_LIGHT and "pixAngle" in scene.RING_LIGHT
    for textured, tags in ((True, ["//VTK::TCoord::Dec", "//VTK::TCoord::Impl"]), (False, ["//VTK::Light::Impl"])):
        scene._set_ring_shader(actor, textured)
        sp = actor.GetShaderProperty()
        assert sp.GetNumberOfShaderReplacements() == len(tags)
        for i, tag in enumerate(tags):
            name, first, value, every = (reference(""), reference(False), reference(""), reference(False))
            sp.GetNthShaderReplacement(i, name, first, value, every)
            assert sp.GetNthShaderReplacementTypeAsString(i) == "Fragment" and str(name) == tag and bool(first)
            assert str(value).startswith(tag)                       # Platzhalter bleibt erhalten


_FALLBACK_CHECK = """
import os, sys
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from nbody_core import Scenario
from sonnensystem_app import scene as sc
from sonnensystem_app.__main__ import SonnensystemApp
from sonnensystem_app.main_window import MainWindow
broken = os.environ["BROKEN_SHADER"]
key = "ring" if broken == "RING_LIGHT" else "planet"
setattr(sc, broken, getattr(sc, broken).replace("vec3 dQ =" if key == "ring" else "vec3 dP =", "kaputt; vec3 dX ="))
app = SonnensystemApp(sys.argv[:1])
w = MainWindow(Scenario(epoch="2026-12-05T00:00:00Z", name="Test")); app.window = w
w.show(); w._set_focus("Saturn")
for _ in range(80):
    QTest.qWait(100)
    if sc.SAFE_SHADERS[key]:
        break
QTest.qWait(500)
parts = w.scene._actors["Saturn"]
actor = parts["ring_actor"] if key == "ring" else parts["actor"]
print("RESULT", sc.SAFE_SHADERS["ring"], sc.SAFE_SHADERS["planet"],
      actor.GetShaderProperty().GetNumberOfShaderReplacements(), flush=True)
w._dirty = False; w.close()
"""


@pytest.mark.parametrize("broken", ["RING_LIGHT", "RING_SHADOW_ON_PLANET"])
def test_untranslatable_saturn_shader_falls_back(broken):
    """Lässt sich ein Saturn-Shader nicht übersetzen (Grafiktreiber), schaltet die Szene auf die einfache
    Darstellung um, statt Ring bzw. Planet wegzulassen (Raspberry Pi, 0.14.0). Eigener Prozess: Andere Tests
    schalten Qt auf „offscreen“ (ohne OpenGL)."""
    pytest.importorskip("pyvistaqt")
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    env.update(BROKEN_SHADER=broken, SONNENSYSTEM_UI="expert")
    out = subprocess.run([sys.executable, "-c", _FALLBACK_CHECK], env=env, capture_output=True, text=True,
                         timeout=120)
    line = next((ln for ln in out.stdout.splitlines() if ln.startswith("RESULT")), None)
    assert line is not None, out.stderr[-2000:]
    ring, planet, replaced = line.split()[1:]
    assert (ring, planet) == (("True", "False") if broken == "RING_LIGHT" else ("False", "True"))
    assert replaced == "1"                                         # nur noch die Tonkurve
    assert "nicht übersetzbar" in out.stderr


def test_oit_off_for_v3d(monkeypatch):
    """Raspberry Pi (Broadcom V3D) mischt ordnungsunabhängige Transparenz falsch → gewöhnliches Blending."""
    from sonnensystem_app.scene import use_oit
    monkeypatch.delenv("SONNENSYSTEM_OIT", raising=False)
    assert use_oit("OpenGL vendor string:  Apple\nOpenGL renderer string:  Apple M4 Max")
    assert use_oit("OpenGL renderer string:  llvmpipe (LLVM 15.0.7, 256 bits)")
    assert not use_oit("OpenGL vendor string:  Broadcom\nOpenGL renderer string:  V3D 7.1.10.2")
    monkeypatch.setenv("SONNENSYSTEM_OIT", "1")
    assert use_oit("OpenGL renderer string:  V3D 7.1.10.2")
    monkeypatch.setenv("SONNENSYSTEM_OIT", "0")
    assert not use_oit("OpenGL renderer string:  Apple M4 Max")


def test_earth_exposure_day_only():
    from sonnensystem_app import scene
    code = scene._tone_shader(1.6, "", scene.DAY_EXPOSURE_ONLY["Earth"])
    assert "smoothstep" in code and "diffuse" in code
    assert "smoothstep" not in scene._tone_shader(1.2)
    assert "pow(" in scene.NIGHT_SHADER and scene.NIGHT_ALPHA_GAMMA < 1.0
