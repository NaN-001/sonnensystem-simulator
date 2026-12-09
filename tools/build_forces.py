"""Übersetzt src/nbody_core/_forces.c (Zusatzkräfte in C) zu einer gemeinsam genutzten Bibliothek
neben der Quelle: ``_forces.so`` (Linux), ``_forces.dylib`` (macOS) oder ``_forces.dll`` (Windows).

Aufruf (aus dem Projektordner, vor dem Bau der App-Pakete):
    .venv/bin/python tools/build_forces.py

Nimmt den C-Compiler, den auch setuptools benutzt (clang, gcc, MSVC). Ohne die Bibliothek rechnet
nbody_core dieselben Kräfte mit NumPy – richtig, aber bei echten Monden oder Satelliten in niedriger
Erdbahn deutlich langsamer.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from setuptools._distutils.ccompiler import new_compiler
from setuptools._distutils.sysconfig import customize_compiler

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "nbody_core" / "_forces.c"
EXT = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
OUT = SRC.with_suffix(EXT)
# macOS: eine Universal-Bibliothek für Apple Silicon und Intel (beide App-Fassungen, beide .venv)
MAC_ARCHS = ["-arch", "arm64", "-arch", "x86_64"]


def main() -> int:
    cc = new_compiler()
    customize_compiler(cc)
    with tempfile.TemporaryDirectory() as tmp:
        if sys.platform == "win32":
            args = ["/O2"]
        else:
            args = ["-O2", "-fPIC"] + (MAC_ARCHS if sys.platform == "darwin" else [])
        objs = cc.compile([str(SRC)], output_dir=tmp, extra_postargs=args)
        link_args = [] if sys.platform == "win32" else (MAC_ARCHS if sys.platform == "darwin" else [])
        cc.link_shared_object(objs, str(OUT), extra_postargs=link_args + ([] if sys.platform == "win32" else ["-lm"]))
    # nur ASCII ausgeben: die Windows-Konsole in CI (cp1252) kennt z. B. „→“ nicht
    print(f"-> {OUT.relative_to(ROOT)} ({OUT.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
