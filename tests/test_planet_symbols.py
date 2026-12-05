"""Integratorvergleich: Planeten und Pluto tragen ihr astronomisches Symbol; die mitgelieferte
Schrift (Teilmenge von DejaVu Sans) muss alle diese Zeichen enthalten."""
import pytest

pytest.importorskip("pyvista")
from sonnensystem_app import scene  # noqa: E402

PLANETS = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]


def test_every_planet_and_pluto_has_a_symbol():
    assert sorted(scene.PLANET_SYMBOLS) == sorted(PLANETS)
    assert len(set(scene.PLANET_SYMBOLS.values())) == len(PLANETS)


def test_font_is_shipped_with_licence_and_contains_the_symbols():
    assert scene.SYMBOL_FONT.is_file()
    assert (scene.SYMBOL_FONT.parent / "LICENSE_DEJAVU.txt").is_file()
    ttlib = pytest.importorskip("fontTools.ttLib")
    cmap = ttlib.TTFont(scene.SYMBOL_FONT).getBestCmap()
    assert all(ord(ch) in cmap for ch in scene.PLANET_SYMBOLS.values())
