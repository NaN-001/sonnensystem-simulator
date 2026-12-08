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
    for textured, tag in ((True, "//VTK::TCoord::Impl"), (False, "//VTK::Light::Impl")):
        scene._set_ring_shader(actor, textured)
        sp = actor.GetShaderProperty()
        assert sp.GetNumberOfShaderReplacements() == 1
        name, first, value, every = (reference(""), reference(False), reference(""), reference(False))
        sp.GetNthShaderReplacement(0, name, first, value, every)
        assert sp.GetNthShaderReplacementTypeAsString(0) == "Fragment" and str(name) == tag and bool(first)
