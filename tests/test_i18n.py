"""Sprachen der Oberfläche: Vollständigkeit und Form der Übersetzungen, Zahlenformat."""
import json
import re
import string
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from sonnensystem_app import i18n  # noqa: E402

LANGS = [code for code in i18n.LANGUAGES if code != "de"]


@pytest.fixture(scope="module")
def catalog():
    import i18n_update
    return i18n_update.catalog()


def _table(lang):
    return json.loads((i18n.LOCALE_DIR / f"{lang}.json").read_text(encoding="utf-8"))


def _fields(text):
    return sorted(f"{name}!{conv}:{spec}" for _lit, name, spec, conv in string.Formatter().parse(text)
                  if name is not None)


def _tags(text):
    return sorted(re.findall(r"</?\w+", text))


@pytest.mark.parametrize("lang", LANGS)
def test_every_text_is_translated(lang, catalog):
    table = _table(lang)
    missing = [k for k in catalog if not table.get(k)]
    assert not missing, f"{lang}: {len(missing)} Texte ohne Übersetzung, z. B. {missing[:3]}"
    stale = [k for k in table if k not in catalog]
    assert not stale, f"{lang}: veraltete Einträge (tools/i18n_update.py ausführen): {stale[:3]}"


@pytest.mark.parametrize("lang", LANGS)
def test_translations_keep_placeholders_tags_and_spacing(lang, catalog):
    for de, tr in _table(lang).items():
        if not tr:
            continue
        assert _fields(tr) == _fields(de), f"{lang}: Platzhalter verändert in {de!r} → {tr!r}"
        assert _tags(tr) == _tags(de), f"{lang}: HTML-Tags verändert in {de!r} → {tr!r}"
        assert (de[:1].isspace(), de[-1:].isspace()) == (tr[:1].isspace(), tr[-1:].isspace()), \
            f"{lang}: Leerzeichen am Rand verändert in {de!r} → {tr!r}"
        tr.format(*range(10)) if not _fields(de) or _fields(de)[0][0].isdigit() else None


def test_switching_language_and_fallback():
    try:
        assert i18n.set_language("en") == "en"
        assert i18n.tr("Sonne") == "Sun"
        assert i18n.tr("gibt es nicht") == "gibt es nicht"         # Rückfall auf den Quelltext
        assert i18n.set_language("xx") == "de"
        assert i18n.tr("Sonne") == "Sonne"
    finally:
        i18n.set_language("de")


@pytest.mark.parametrize("lang, decimal, big", [("de", "1,5", "1.234.567"), ("en", "1.5", "1,234,567"),
                                                ("fr", "1,5", "1 234 567")])
def test_number_format(lang, decimal, big):
    try:
        i18n.set_language(lang)
        assert i18n.num("1.5") == decimal
        assert i18n.thousands(1234567) == big
    finally:
        i18n.set_language("de")


def test_body_names_follow_language():
    from sonnensystem_app.scene import display_name
    try:
        i18n.set_language("fr")
        assert display_name("Earth") == "Terre"
        assert display_name("probe", {"probe": "Ma sonde"}) == "Ma sonde"     # eigene Namen bleiben
    finally:
        i18n.set_language("de")
    assert display_name("Earth") == "Erde"


@pytest.mark.parametrize("lang,yes", [("de", "&Ja"), ("fr", "&Oui"), ("en", "&Yes")])
def test_qt_standard_buttons_follow_the_language(monkeypatch, lang, yes):
    """Ja/Nein, Abbrechen … der Qt-Standarddialoge in der Sprache der Oberfläche (qtbase-Übersetzung beim Start,
    auch in den Paketen enthalten). Die gespeicherte Sprache bleibt unberührt."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(i18n, "_lang", lang)
    try:
        i18n.install_qt_translations(app)
        assert QCoreApplication.translate("QPlatformTheme", "&Yes") == yes
    finally:
        monkeypatch.undo()
        i18n.install_qt_translations(app)
