"""Rundgang durch die App (texts/rundgang.json, tour.py): Drehbuch vollständig und gültig."""
from nbody_core import iso_to_jd, load_scenario
from nbody_core.ephemeris import STANDARD_BODIES
from nbody_core.resources import SCENARIO_DIR

from sonnensystem_app.tour import VERBS, VIEWS, load_tour, scenario_of

LANGS = ("de", "en", "fr")


def test_tour_texts_in_three_languages():
    stations = load_tour()
    assert 6 <= len(stations) <= 10
    for st in stations:
        assert all(st.title.get(lang) for lang in LANGS), st.title
        assert st.steps
        for step in st.steps:
            assert all(len(step.text.get(lang, "")) > 40 for lang in LANGS), step.text
            assert 4 <= step.seconds <= 30
    total = sum(step.seconds for st in stations for step in st.steps)
    assert 120 <= total <= 300, total                       # etwa 2 bis 5 Minuten


def test_tour_commands_are_valid():
    from sonnensystem_app.choices import INTEGRATOR_CHOICES
    from sonnensystem_app.geometry import DISTANCE_MODES

    stations = load_tour()
    assert stations[0].scenario != "keep"
    integrators = {key for key, _label, _tip in INTEGRATOR_CHOICES}
    for i, st in enumerate(stations):
        name = scenario_of(stations, i)
        if name == "today":
            bodies, epoch = set(STANDARD_BODIES), None
        else:
            assert (SCENARIO_DIR / name).is_file(), name
            sc = load_scenario(SCENARIO_DIR / name)
            bodies, epoch = set(sc.standard_bodies) | {b.id for b in sc.custom_bodies}, sc.epoch
        for step in st.steps:
            for verb, arg in step.actions:
                assert verb in VERBS, verb
                if verb == "view":
                    assert arg in VIEWS
                elif verb in ("focus", "select"):
                    assert arg in bodies, (name, arg)
                elif verb == "mode":
                    assert arg in DISTANCE_MODES
                elif verb == "tilt":                  # Grad oder [Grad, Abstand in Körperradien]
                    deg, radii = (arg, 5) if isinstance(arg, (int, float)) else arg
                    assert -90 <= float(deg) <= 90 and float(radii) > 1
                elif verb in ("rate", "zoom"):
                    assert float(arg) >= 0
                elif verb in ("run", "follow"):
                    assert isinstance(arg, bool)
                elif verb == "sky":                   # an/aus oder Helligkeit 0..1
                    assert isinstance(arg, bool) or 0 < float(arg) <= 1
                elif verb in ("hide", "nolabel"):
                    assert arg and set(arg) <= bodies, (name, arg)
                elif verb == "show":
                    assert arg == "all" or set(arg) <= bodies, (name, arg)
                elif verb == "jump":
                    assert epoch is not None and iso_to_jd(arg) > iso_to_jd(epoch), (name, arg)
                elif verb == "compare" and arg:
                    assert arg["a"][0] in integrators and arg["b"][0] in integrators
                    assert arg.get("body", "Sun") in bodies
