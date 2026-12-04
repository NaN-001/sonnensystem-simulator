"""Sprachen der Oberfläche: Deutsch (Quelle), Englisch, Französisch.

Alle sichtbaren Texte stehen im Quelltext auf Deutsch und laufen über ``tr``::

    QPushButton(tr("Springen"))
    tr("Geöffnet: {0}").format(name)

Die Übersetzungen liegen in ``locale/<sprache>.json`` als Zuordnung deutscher Text → Übersetzung.
Fehlt ein Eintrag, erscheint der deutsche Text (``tests/test_i18n.py`` prüft, dass keiner fehlt).
Neue Texte eintragen: ``python tools/i18n_update.py`` ergänzt fehlende Schlüssel in den Dateien.

Konstanten auf Modulebene (z. B. Integratorlisten) bleiben deutsch und werden erst bei der Anzeige
mit ``tr`` übersetzt – so wirkt ein Sprachwechsel ohne Neustart des Programms.
"""
from __future__ import annotations

import json
from pathlib import Path

LOCALE_DIR = Path(__file__).resolve().parent / "locale"
LANGUAGES = {"de": "Deutsch", "en": "English", "fr": "Français"}
DEFAULT = "de"

_lang = DEFAULT
_table: dict[str, str] = {}


def _load(lang: str) -> dict[str, str]:
    path = LOCALE_DIR / f"{lang}.json"
    if lang == DEFAULT or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if v}


def set_language(lang: str) -> str:
    """Sprache umstellen (unbekannte Kürzel → Deutsch); gibt das gültige Kürzel zurück."""
    global _lang, _table
    _lang = lang if lang in LANGUAGES else DEFAULT
    _table = _load(_lang)
    return _lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    """Übersetzung eines deutschen Oberflächentexts in die eingestellte Sprache."""
    return _table.get(text, text) if _table else text


def decimal_comma() -> bool:
    """Dezimalkomma (Deutsch, Französisch) oder Dezimalpunkt (Englisch)."""
    return _lang != "en"


def num(text: str) -> str:
    """Zahlentext (mit Punkt formatiert) in die Schreibweise der Sprache bringen."""
    return text.replace(".", ",") if decimal_comma() else text


def thousands(x: float) -> str:
    """Ganze Zahl mit Tausendertrennung: 1.234.567 (de), 1,234,567 (en), 1 234 567 (fr)."""
    s = f"{x:,.0f}"
    return s.replace(",", {"de": ".", "fr": "\u202f"}.get(_lang, ","))


_qt_translators: list = []


def install_qt_translations(app) -> None:
    """Qt-Standardtexte (Knöpfe „Abbrechen“, Dateidialoge …) in der eingestellten Sprache."""
    from PySide6.QtCore import QLibraryInfo, QTranslator

    for t in _qt_translators:
        app.removeTranslator(t)
    _qt_translators.clear()
    if _lang == "en":                                   # Qt ist im Original englisch
        return
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    for name in ("qtbase",):
        t = QTranslator(app)
        if t.load(f"{name}_{_lang}", path):
            app.installTranslator(t)
            _qt_translators.append(t)


def saved_language() -> str:
    """Gespeicherte Wahl (QSettings), sonst die Sprache des Systems."""
    from PySide6.QtCore import QSettings

    code = QSettings("Sonnensystem", "Sonnensystem").value("language", "")
    return code if code in LANGUAGES else system_language()


def save_language(code: str) -> None:
    from PySide6.QtCore import QSettings

    QSettings("Sonnensystem", "Sonnensystem").setValue("language", code)


def system_language() -> str:
    """Sprache des Betriebssystems, falls unterstützt, sonst Deutsch."""
    from PySide6.QtCore import QLocale

    code = QLocale.system().name().split("_")[0]
    return code if code in LANGUAGES else DEFAULT


__all__ = ["LANGUAGES", "set_language", "language", "tr", "num", "thousands", "decimal_comma", "system_language",
           "saved_language", "save_language", "install_qt_translations"]
