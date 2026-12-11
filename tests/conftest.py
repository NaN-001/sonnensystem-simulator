"""Gemeinsame Einstellungen der Tests."""
import os

# Hauptfenster in der vollen Ansicht (nicht Einsteiger) – und die gespeicherte Wahl des Nutzers bleibt unberührt
os.environ.setdefault("SONNENSYSTEM_UI", "expert")

import sys

import pytest


@pytest.fixture(autouse=True)
def _no_modal_message_boxes(monkeypatch):
    """Meldungsfenster (QMessageBox.information/warning/critical/question) blockieren in Tests nicht: Ohne
    Nutzer wartete ihre Ereignisschleife ewig. Zeitabhängige Hinweise (z. B. „Zeitraffer zu hoch“ bei langsamer
    Grafik) ließen so die CI auf ARM-Linux hängen. Der Titel erscheint in der Ausgabe; Tests, die selbst ersetzen,
    überschreiben dies."""
    try:
        from PySide6.QtWidgets import QMessageBox
    except ImportError:
        return

    def fake(kind):
        def show(parent, title, text, *args, **kwargs):
            print(f"[Meldungsfenster {kind} unterdrückt] {title}: {str(text)[:80]}", file=sys.stderr)
            return QMessageBox.StandardButton.Ok if kind != "question" else QMessageBox.StandardButton.No
        return staticmethod(show)

    for kind in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, kind, fake(kind))
