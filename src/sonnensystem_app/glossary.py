"""Glossar: Fachbegriffe der Oberfläche, durchsuchbar (Hilfe → Glossar).

Quelle: ``texts/glossar.json`` – Liste von Einträgen ``{"id", "symbol"?, "de"/"en"/"fr": {"term", "text"},
"see": [ids]}``. Dieselbe Datei liefert den Glossar-Anhang des Handbuchs (``tools/make_glossar_tex.py``).
"""
from __future__ import annotations

import html
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from .i18n import language, tr

PATH = Path(__file__).resolve().parent / "texts" / "glossar.json"


@lru_cache(maxsize=1)
def entries() -> list[dict]:
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in data if isinstance(e, dict) and e.get("id")]


def _fold(text: str) -> str:
    """Für die Suche: Kleinbuchstaben, ohne Akzente (é → e, ä → a)."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def _part(e: dict, lang: str) -> dict:
    return e.get(lang) or e.get("de") or {"term": e["id"], "text": ""}


def search(query: str, lang: str | None = None) -> list[dict]:
    """Einträge, deren Begriff (in irgendeiner Sprache), Formelzeichen oder Text die Suchwörter enthält;
    Treffer im Begriff zuerst, sonst alphabetisch."""
    lang = lang or language()
    words = [_fold(w) for w in query.split() if w.strip()]
    items = sorted(entries(), key=lambda e: _fold(_part(e, lang)["term"]))
    if not words:
        return items
    head, body = [], []
    for e in items:
        terms = " ".join(_fold(e.get(k, {}).get("term", "")) for k in ("de", "en", "fr")) + " " + _fold(e.get("symbol", ""))
        text = _fold(_part(e, lang).get("text", ""))
        if all(w in terms for w in words):
            head.append(e)
        elif all(w in terms or w in text for w in words):
            body.append(e)
    return head + body


def to_html(e: dict, lang: str | None = None) -> str:
    lang = lang or language()
    p = _part(e, lang)
    sym = f" <span style='color:#8a8f98'>({html.escape(e['symbol'])})</span>" if e.get("symbol") else ""
    out = f"<h3>{html.escape(p['term'])}{sym}</h3><p>{html.escape(p.get('text', ''))}</p>"
    by_id = {x["id"]: x for x in entries()}
    see = [by_id[s] for s in e.get("see", []) if s in by_id]
    if see:
        links = ", ".join(f"<a href='#{s['id']}'>{html.escape(_part(s, lang)['term'])}</a>" for s in see)
        out += f"<p style='color:#8a8f98'>{html.escape(tr('Siehe auch:'))} {links}</p>"
    return out


class GlossaryDialog(QDialog):
    def __init__(self, parent=None, query: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("Glossar"))
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Suchen:")))
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("Begriff oder Stichwort, z. B. Exzentrizität, Δv, Hohmann"))
        row.addWidget(self.search, 1)
        lay.addLayout(row)
        split = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.list)
        self.count = QLabel()
        self.count.setStyleSheet("color: #8a8f98;")
        lv.addWidget(self.count)
        split.addWidget(left)
        split.addWidget(self.view)
        split.setSizes([280, 540])
        lay.addWidget(split, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(tr("Schließen"))
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.search.textChanged.connect(self._fill)
        self.list.currentItemChanged.connect(self._show)
        self.search.setText(query)
        self._fill()
        self.search.setFocus()

    def _fill(self, *_args) -> None:
        current = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None
        found = search(self.search.text())
        self.list.blockSignals(True)
        self.list.clear()
        lang = language()
        for e in found:
            it = QListWidgetItem(_part(e, lang)["term"])
            it.setData(Qt.UserRole, e["id"])
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.count.setText(tr("{0} von {1} Begriffen").format(len(found), len(entries())))
        ids = [e["id"] for e in found]
        self.select(current if current in ids else (ids[0] if ids else None))

    def select(self, entry_id: str | None) -> None:
        for k in range(self.list.count()):
            if self.list.item(k).data(Qt.UserRole) == entry_id:
                self.list.setCurrentRow(k)
                return
        self.view.setHtml("" if entry_id is None else to_html({x["id"]: x for x in entries()}[entry_id]))

    def _show(self, item, _prev=None) -> None:
        if item is None:
            self.view.clear()
            return
        e = {x["id"]: x for x in entries()}.get(item.data(Qt.UserRole))
        if e is not None:
            self.view.setHtml(to_html(e))

    def _link(self, url: QUrl) -> None:
        target = url.fragment() or url.toString().lstrip("#")
        if self.list.count() and target not in [self.list.item(k).data(Qt.UserRole) for k in range(self.list.count())]:
            self.search.blockSignals(True)
            self.search.clear()                      # Ziel liegt außerhalb der Treffer: alle zeigen
            self.search.blockSignals(False)
            self._fill()
        self.select(target)


__all__ = ["GlossaryDialog", "entries", "search", "to_html"]
