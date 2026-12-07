"""Steckbriefe: kurze populärwissenschaftliche Beschreibung und Eckdaten eines Körpers.

Quelle: ``texts/steckbriefe.json`` – je Körper (Kennung wie in der Simulation, Kometen mit vollem Namen
„1P/Halley“), Kleinkörpergruppe (``group:belt`` …) oder Körperart für eigene Körper (``kind:planet`` …)
ein Eintrag mit ``facts`` (Zahlen, sprachneutral) und den Texten ``de``/``en``/``fr``.
"""
from __future__ import annotations

import html
import json
import math
from functools import lru_cache
from pathlib import Path

from .i18n import language, num, thousands, tr

TEXT_DIR = Path(__file__).resolve().parent / "texts"


@lru_cache(maxsize=1)
def _all() -> dict[str, dict]:
    path = TEXT_DIR / "steckbriefe.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    for key in list(data):                      # Kometen auch unter der Kurzbezeichnung („1P“)
        if "/" in key and not key.startswith(("group:", "kind:")):
            data.setdefault(key.split("/")[0], data[key])
    return data


def entry(name: str, kind: str | None = None) -> dict | None:
    """Eintrag zum Körper ``name``; sonst der allgemeine Text seiner Art (eigene Körper)."""
    data = _all()
    if name in data:
        return data[name]
    if kind and f"kind:{kind}" in data:
        return data[f"kind:{kind}"]
    return None


def _g(x: float, digits: int = 3) -> str:
    """Zahl mit ``digits`` geltenden Ziffern in der Schreibweise der Sprache (große ganze Zahlen getrennt)."""
    if x == 0:
        return "0"
    mag = math.floor(math.log10(abs(x)))
    if mag >= digits - 1:
        return thousands(round(x, -(mag - digits + 1)))
    return num(f"{x:.{max(0, digits - 1 - mag)}f}")


def _sci(x: float) -> str:
    """Masse: 6,42 · 10²³"""
    mag = math.floor(math.log10(abs(x)))
    sup = str(mag).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return f"{num(f'{x / 10 ** mag:.2f}')} · 10{sup}"


def _period(days: float) -> str:
    if abs(days) >= 2 * 365.25:
        return _g(days / 365.25) + " " + tr("Jahre")
    if abs(days) < 2:
        return _g(days * 24) + " " + tr("Stunden")
    return _g(days) + " " + tr("Tage")


def _rotation(hours: float) -> str:
    text = _period(abs(hours) / 24.0)
    return text + (" " + tr("(rückläufig)") if hours < 0 else "")


def _temperature(t) -> str:
    vals = t if isinstance(t, list) else [t]
    vals = [num(f"{v:.0f}").replace("-", "−") for v in vals]
    return (" … ".join(vals)) + " °C"


def _range_au(v) -> str:
    if isinstance(v, list):
        return " … ".join(_g(x) for x in v) + " " + tr("AE")
    return _g(v) + " " + tr("AE")


def fact_rows(facts: dict) -> list[tuple[str, str]]:
    """Eckdaten als (Bezeichnung, Wert) in fester Reihenfolge."""
    rows: list[tuple[str, str]] = []

    def add(key, label, fmt):
        if key in facts and facts[key] not in (None, "", []):
            try:
                rows.append((label, fmt(facts[key])))
            except (TypeError, ValueError):
                rows.append((label, html.escape(str(facts[key]))))

    add("diameter_km", tr("Durchmesser"), lambda v: _g(v, 4) + " km")
    add("nucleus_km", tr("Kern"), lambda v: (_g(v) if isinstance(v, (int, float)) else num(str(v))) + " km")
    add("mass_kg", tr("Masse"), lambda v: _sci(v) + " kg")
    add("gravity_ms2", tr("Schwerebeschleunigung"), lambda v: _g(v) + " m/s²")
    if facts.get("synchronous"):
        rows.append((tr("Eigendrehung"), tr("gebunden (zeigt dem Planeten immer dieselbe Seite)")))
    else:
        add("rotation_h", tr("Eigendrehung"), _rotation)
    add("distance_au", tr("Mittlerer Abstand"), _range_au)
    add("distance_km", tr("Mittlerer Abstand"), lambda v: _g(v) + " km")
    add("perihelion_au", tr("Perihel"), lambda v: _g(v) + " " + tr("AE"))
    add("aphelion_au", tr("Aphel"), lambda v: _g(v) + " " + tr("AE"))
    add("orbit_days", tr("Umlaufzeit"), _period)
    add("orbit_years", tr("Umlaufzeit"), lambda v: _g(v) + " " + tr("Jahre"))
    add("eccentricity", tr("Exzentrizität"), lambda v: _g(v, 2) if v < 0.1 else num(f"{v:.3f}"))
    add("inclination_deg", tr("Bahnneigung"), lambda v: _g(v, 2) + "°")
    add("temperature_c", tr("Temperatur"), _temperature)
    add("moons", tr("Monde"), lambda v: thousands(v))
    add("last_perihelion", tr("Letztes Perihel"), str)
    add("next_perihelion", tr("Nächstes Perihel"), str)
    d = facts.get("discovery")
    if isinstance(d, dict) and d.get("year"):
        rows.append((tr("Entdeckt"), f"{d['year']}" + (f", {html.escape(str(d['by']))}" if d.get("by") else "")))
    if facts.get("missions"):
        rows.append((tr("Raumsonden"), html.escape(", ".join(facts["missions"]))))
    return rows


def to_html(name: str, kind: str | None, title: str, kind_label: str) -> str:
    """Steckbrief als Rich Text für ein ``QTextBrowser``; ohne Eintrag ein kurzer Hinweis."""
    e = entry(name, kind)
    head = f"<h3 style='margin-bottom:2px'>{html.escape(title)}</h3><p style='color:#8a8f98; margin-top:0'>" \
           f"{html.escape(kind_label)}</p>"
    if e is None:
        return head + "<p>" + html.escape(tr("Zu diesem Körper gibt es keinen Steckbrief.")) + "</p>"
    lang = language()
    text = e.get(lang) or e.get("de") or ""
    rows = fact_rows(e.get("facts") or {})
    table = ""
    if rows:
        cells = "".join(f"<tr><td style='color:#8a8f98; padding-right:10px'>{lab}</td><td>{val}</td></tr>"
                        for lab, val in rows)
        table = f"<table cellspacing='0' cellpadding='1'>{cells}</table>"
    return head + table + f"<p style='margin-top:8px'>{html.escape(text)}</p>"


__all__ = ["entry", "fact_rows", "to_html"]
