"""Ordner für eigene Integratoren der App (Schnittstelle: ``nbody_core.integrators``).

Ort: ``Dokumente/Sonnensystem/Integratoren`` (mit der Umgebungsvariablen ``SONNENSYSTEM_INTEGRATORS``
änderbar). Die App lädt beim Start alle ``*.py``-Dateien daraus; beim ersten Öffnen des Ordners über das
Menü „Integratoren“ legt sie ihn an und kopiert die mitgelieferten Beispiele und die Vorlage hinein.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from nbody_core.integrators import custom_integrators, examples_dir, load_integrator_folder

from .choices import INTEGRATOR_CHOICES
from .i18n import language, tr


def folder() -> Path:
    env = os.environ.get("SONNENSYSTEM_INTEGRATORS")
    if env:
        return Path(env)
    from PySide6.QtCore import QStandardPaths
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    return Path(docs) / "Sonnensystem" / "Integratoren"


def ensure_folder() -> Path:
    """Ordner anlegen; ist er neu, die Beispiele und die Vorlage hineinkopieren."""
    f = folder()
    if not f.is_dir():
        f.mkdir(parents=True)
        for p in sorted(examples_dir().glob("*.py")):
            shutil.copy2(p, f / p.name)
    return f


def reload() -> tuple[list[str], list[str]]:
    """Alle Dateien des Ordners (neu) laden. Rückgabe: (Namen, Fehlermeldungen)."""
    return load_integrator_folder(folder())


def integrator_choices() -> list[tuple[str, str, str]]:
    """(Name, Anzeige, Erklärung) für Auswahllisten, übersetzt: eingebaute, dann eigene Verfahren."""
    out = [(k, tr(label), tr(tip)) for k, label, tip in INTEGRATOR_CHOICES]
    lang = language()
    for info in custom_integrators():
        tip = info.text("description", lang)
        if info.source:
            tip = (tip + "\n" if tip else "") + tr('Eigener Integrator aus {0}').format(Path(info.source).name)
        out.append((info.key, info.text("label", lang), tip))
    return out
