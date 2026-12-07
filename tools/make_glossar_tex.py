"""Glossar-Anhang des Handbuchs aus ``src/sonnensystem_app/texts/glossar.json`` erzeugen.

Aufruf: ``.venv/bin/python tools/make_glossar_tex.py`` → ``docs/handbuch/{de,en}/08_glossar.tex``.
Das Handbuch wird mit pdfLaTeX gesetzt; Zeichen außerhalb von Latin-1 (griechische Buchstaben,
Hoch-/Tiefzahlen, mathematische Zeichen) werden hier in LaTeX übersetzt. Unbekannte Zeichen brechen ab.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "sonnensystem_app" / "texts" / "glossar.json"

MATH = {"Δ": r"\Delta", "δ": r"\delta", "μ": r"\mu", "∞": r"\infty", "∝": r"\propto", "·": r"\cdot",
        "≈": r"\approx", "≤": r"\leq", "≥": r"\geq", "θ": r"\theta", "φ": r"\varphi", "ω": r"\omega",
        "Ω": r"\Omega", "π": r"\pi", "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "ε": r"\varepsilon",
        "λ": r"\lambda", "ν": r"\nu", "σ": r"\sigma", "τ": r"\tau", "ϖ": r"\varpi", "ρ": r"\rho", "η": r"\eta",
        "⊕": r"\oplus", "☉": r"\odot", "→": r"\to", "×": r"\times", "−": "-", "±": r"\pm", "√": r"\surd",
        "∑": r"\sum", "∫": r"\int", "≠": r"\neq", "≪": r"\ll", "≫": r"\gg", "∼": r"\sim", "∂": r"\partial",
        "⋅": r"\cdot", "∈": r"\in", "⟂": r"\perp", "⊥": r"\perp", "∠": r"\angle", "∆": r"\Delta"}
SUP = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺ⁿ", "0123456789-+n"))
SUB = dict(zip("₀₁₂₃₄₅₆₇₈₉₊₋ₙₚ", "0123456789+-np"))
TEXT = {"ʻ": "`", "♈": r"\aries{}", "ᵖ": r"\textsuperscript{p}", "„": r"\glqq{}", "“": r"\grqq{}", "”": "''", "‘": "`", "’": "'", "«": r"\guillemotleft{}",
        "»": r"\guillemotright{}", "–": "--", "—": "---", "…": r"\dots{}", " ": "~", " ": r"\,",
        " ": r"\,", "°": r"\textdegree{}", "′": "$'$", "″": "$''$", "€": "EUR", "⟲": "", "♁": "", "⛢": "",
        "%": r"\%", "&": r"\&", "#": r"\#", "_": r"\_", "$": r"\$", "{": r"\{", "}": r"\}", "^": r"\^{}",
        "~": r"\textasciitilde{}", "\\": r"\textbackslash{}"}


def tex(s: str) -> str:
    out = []
    for c in s:
        if c in TEXT:
            out.append(TEXT[c])
        elif c in MATH:
            out.append(f"${MATH[c]}$")
        elif c in SUP:
            out.append(f"\\textsuperscript{{{SUP[c]}}}")
        elif c in SUB:
            out.append(f"\\textsubscript{{{SUB[c]}}}")
        elif ord(c) < 256:
            out.append(c)
        else:
            raise SystemExit(f"Zeichen {c!r} (U+{ord(c):04X}) in tools/make_glossar_tex.py ergänzen: {s[:60]}")
    return "".join(out).replace("$$", "")


TITLE = {"de": ("Glossar", r"Die Fachbegriffe der Oberfläche; im Programm auch unter \prog{Hilfe $\to$ Glossar} "
                r"(\taste{F1}), dort durchsuchbar."),
         "en": ("Glossary", r"The technical terms of the user interface; in the program also under "
                r"\prog{Help $\to$ Glossary} (\taste{F1}), searchable there.")}
SEE = {"de": "siehe auch", "en": "see also"}


def build(lang: str, entries: list[dict]) -> str:
    title, intro = TITLE[lang]
    by_id = {e["id"]: e for e in entries}
    items = sorted(entries, key=lambda e: e[lang]["term"].casefold())
    lines = ["% erzeugt von tools/make_glossar_tex.py aus src/sonnensystem_app/texts/glossar.json – nicht von Hand ändern",
             f"\\chapter{{{title}}}\\label{{chap:glossar}}", "", intro, "",
             "\\begin{description}[style=nextline,leftmargin=1.2em]"]
    for e in items:
        p = e[lang]
        sym = f" ({tex(e['symbol'])})" if e.get("symbol") else ""
        see = [by_id[s][lang]["term"] for s in e.get("see", []) if s in by_id]
        tail = f" \\emph{{{SEE[lang]}:}} {tex(', '.join(see))}." if see else ""
        lines.append(f"  \\item[{tex(p['term'])}{sym}] {tex(p['text'])}{tail}")
    lines += ["\\end{description}", ""]
    return "\n".join(lines)


def main() -> None:
    entries = json.loads(SRC.read_text(encoding="utf-8"))
    for lang in ("de", "en"):
        out = ROOT / "docs" / "handbuch" / lang / "08_glossar.tex"
        out.write_text(build(lang, entries), encoding="utf-8")
        print("geschrieben:", out.relative_to(ROOT), f"({len(entries)} Begriffe)")


if __name__ == "__main__":
    sys.exit(main())
