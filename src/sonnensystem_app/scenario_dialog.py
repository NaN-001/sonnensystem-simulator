"""Dialog „Szenario-Eigenschaften“: Name und Beschreibung (Lehrtext) eines Szenarios."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QVBoxLayout)
from .i18n import num, tr


class ScenarioDialog(QDialog):
    def __init__(self, parent, name: str, description: str, epoch: str):
        super().__init__(parent)
        self.setWindowTitle(tr("Szenario-Eigenschaften"))
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(name)
        self.name.setPlaceholderText(tr("z. B. Hohmann-Transfer zum Mars 2028"))
        form.addRow(tr("Name:"), self.name)
        form.addRow(tr("Startdatum:"), QLabel(epoch.replace("T", " ").replace("Z", " TDB")))
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("Beschreibung (erscheint beim Öffnen im Inspektor und im Beispiele-Menü):")))
        self.description = QPlainTextEdit(description)
        self.description.setPlaceholderText(tr("Was zeigt das Szenario? Worauf sollen Lernende achten? "
                                            "Welche Fragen kann man damit untersuchen?"))
        self.description.setMinimumSize(520, 200)
        lay.addWidget(self.description, 1)
        hint = QLabel(tr("Beim Speichern werden auch Fokus, Abstandsmodus, Zeitraffer und Vorhersagedauer gemerkt."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #8a8f98;")
        lay.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def values(self) -> tuple[str, str]:
        return self.name.text().strip(), self.description.toPlainText().strip()
