"""Steckbriefe und Glossar: vollständig, dreisprachig, gültige Querverweise."""
import json
from pathlib import Path

import numpy as np

from nbody_core.resources import DATA_DIR

TEXTS = Path(__file__).resolve().parents[1] / "src" / "sonnensystem_app" / "texts"
LANGS = ("de", "en", "fr")
FACT_KEYS = {"diameter_km", "nucleus_km", "mass_kg", "gravity_ms2", "rotation_h", "synchronous", "orbit_days",
             "orbit_years", "distance_au", "distance_km", "perihelion_au", "aphelion_au", "eccentricity",
             "inclination_deg", "temperature_c", "moons", "discovery", "missions", "last_perihelion", "next_perihelion"}


def _sheets():
    return json.loads((TEXTS / "steckbriefe.json").read_text(encoding="utf-8"))


def test_every_body_has_a_factsheet_in_three_languages():
    sheets = _sheets()
    sats = list(json.loads((DATA_DIR / "satellites.json").read_text())["satellites"])
    comets = [str(n) for n in np.load(DATA_DIR / "comets.npz", allow_pickle=True)["names"]]
    from nbody_core.ephemeris import STANDARD_BODIES

    wanted = (list(STANDARD_BODIES)
              + sats + comets + [f"group:{g}" for g in ("belt", "trojans", "centaurs", "kuiper", "oort")]
              + [f"kind:{k}" for k in ("star", "planet", "moon", "dwarf", "asteroid", "comet", "spacecraft", "blackhole")])
    missing = [w for w in wanted if w not in sheets]
    assert not missing, missing
    for key, e in sheets.items():
        for lang in LANGS:
            assert len(e.get(lang, "")) > 200, (key, lang)
        assert set(e.get("facts", {})) <= FACT_KEYS, (key, set(e["facts"]) - FACT_KEYS)


def test_factsheet_html_formats_numbers_in_the_language():
    from sonnensystem_app import factsheets, i18n

    old = i18n.language()
    try:
        i18n._lang = "de"                      # nur im Speicher, die gespeicherte Sprache bleibt unberührt
        rows = dict(factsheets.fact_rows({"diameter_km": 6779, "mass_kg": 6.417e23, "rotation_h": -5832.5,
                                          "eccentricity": 0.0934, "temperature_c": [-153, 20]}))
        assert rows["Durchmesser"] == "6.779 km"
        assert rows["Masse"] == "6,42 · 10²³ kg"
        assert "rückläufig" in rows["Eigendrehung"]
        assert rows["Temperatur"] == "−153 … 20 °C"
        html = factsheets.to_html("1P", "comet", "Halley", "Komet")      # Kurzname des Kometen
        assert "Halley" in html and "<table" in html
        assert "Planet" in factsheets.to_html("", "planet", "Mein Planet", "Planet")   # eigener Körper: Text der Art
    finally:
        i18n._lang = old


def test_glossary_is_consistent_and_searchable():
    from sonnensystem_app import glossary

    entries = glossary.entries()
    assert len(entries) >= 60
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids))
    for e in entries:
        for lang in LANGS:
            assert e[lang]["term"] and len(e[lang]["text"]) > 80, (e["id"], lang)
        assert set(e.get("see", [])) <= set(ids), e["id"]
    hits = glossary.search("exzentr", "de")
    assert hits and "xzentri" in hits[0]["de"]["term"]
    assert glossary.search("eccentricity", "de")[0] is hits[0]        # auch englische Begriffe finden
    assert glossary.search("Δv", "de")
