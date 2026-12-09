"""Notebook-Archiv für das Release: ``dist/Sonnensystem-Notebooks.zip``.

Aufruf: ``.venv/bin/python tools/build_notebooks_zip.py [--wheel PFAD]``

Inhalt (Ordner ``Sonnensystem-Notebooks/``):
  deutsch/   – notebooks/ ohne en/ (Übungsnotebooks 01–03, einstieg/, ohne_loesungen/)
  english/   – notebooks/en/ (01–03, getting_started/, no_solutions/)
  requirements.txt      – nbody_core (Wheel dieser Version aus dem Release), matplotlib, jupyterlab
  start-windows.bat, start-macos-linux.sh – starten JupyterLab mit uv (holt passendes Python selbst)
  LIESMICH.txt / README.txt
Die Notebooks kommen aus dem letzten Commit (git archive), also ohne lokale Checkpoints und ohne die von
Notebook 03 erzeugten Szenario-Dateien. ``--wheel``: requirements.txt verweist auf eine lokale Datei
(nur zum Testen vor dem Release).
"""
import argparse
import io
import re
import subprocess
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/NaN-001/sonnensystem-simulator"
TOP = "Sonnensystem-Notebooks"
PYTHON = "3.13"            # rebound hat Wheels für 3.11–3.14 (Windows, macOS, Linux x86_64), nicht für 3.15

START_BAT = r"""@echo off
rem Startet JupyterLab mit den Notebooks. Fehlt uv (https://docs.astral.sh/uv/), wird es zuerst installiert.
cd /d "%~dp0"
set UV=uv
where uv >nul 2>nul || set UV=%USERPROFILE%\.local\bin\uv.exe
"%UV%" --version >nul 2>nul
if errorlevel 1 (
  echo uv wird installiert / installing uv ...
  powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  set UV=%USERPROFILE%\.local\bin\uv.exe
)
"%UV%" --version >nul 2>nul
if errorlevel 1 (
  echo uv liess sich nicht installieren - Internetverbindung pruefen.
  echo Could not install uv - check the internet connection.
  echo Von Hand / by hand, in PowerShell:
  echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  pause
  exit /b 1
)
rem Windows auf ARM (Snapdragon): x64-Python in der Emulation - rebound gibt es nicht fuer Windows-ARM
set PY={python}
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set PY=cpython-{python}-windows-x86_64-none
"%UV%" run --python %PY% --with-requirements requirements.txt jupyter lab
pause
"""

START_SH = """#!/bin/sh
# Startet JupyterLab mit den Notebooks (braucht uv: https://docs.astral.sh/uv/).
# Aufruf im Terminal: sh start-macos-linux.sh
cd "$(dirname "$0")" || exit 1
UV=$(command -v uv || echo "$HOME/.local/bin/uv")
if [ ! -x "$UV" ]; then
  echo "uv fehlt - einmal installieren / uv is missing - install it once:"
  echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
  echo "Danach erneut starten. / Then start again."
  exit 1
fi
exec "$UV" run --python {python} --with-requirements requirements.txt jupyter lab
"""

LIESMICH = """Sonnensystem – Jupyter-Notebooks (Version {version})

Anleitung: Sonnensystem-Notebooks-Kurzanleitung-de.pdf (auf der Download-Seite,
{repo}/releases/latest).

Schnellster Weg:
  Windows: start-windows.bat doppelklicken (installiert beim ersten Mal selbst das Hilfsprogramm uv).
  macOS/Linux: uv einmal im Terminal installieren
       curl -LsSf https://astral.sh/uv/install.sh | sh
     dann im Terminal in diesem Ordner  sh start-macos-linux.sh
  JupyterLab öffnet sich im Browser; die deutschen Notebooks liegen in "deutsch".

Ohne uv: Python 3.11 bis 3.14 (nicht 3.15) installieren, dann in diesem Ordner
  python -m venv .venv
  Windows: .venv\\Scripts\\pip install -r requirements.txt   dann  .venv\\Scripts\\jupyter lab
  macOS/Linux: .venv/bin/pip install -r requirements.txt     dann  .venv/bin/jupyter lab
  Windows auf ARM (Snapdragon): den x64-Installer von python.org nehmen, nicht ARM64.

iPad, Chromebook oder ohne Installation: im Browser auf mybinder.org (Anleitung, Abschnitt 4).
"""

README = """Sonnensystem – Jupyter notebooks (version {version})

Instructions: Sonnensystem-Notebooks-Quick-Start-en.pdf (on the download page,
{repo}/releases/latest).

Quickest way:
  Windows: double-click start-windows.bat (on the first run it installs the helper program uv itself).
  macOS/Linux: install uv once in a terminal
       curl -LsSf https://astral.sh/uv/install.sh | sh
     then, in a terminal in this folder, run  sh start-macos-linux.sh
  JupyterLab opens in the browser; the English notebooks are in "english".

Without uv: install Python 3.11 to 3.14 (not 3.15), then in this folder
  python -m venv .venv
  Windows: .venv\\Scripts\\pip install -r requirements.txt   then  .venv\\Scripts\\jupyter lab
  macOS/Linux: .venv/bin/pip install -r requirements.txt     then  .venv/bin/jupyter lab
  Windows on ARM (Snapdragon): use the x64 installer from python.org, not ARM64.

iPad, Chromebook or without installing anything: in the browser on mybinder.org (guide, section 4).
"""


def version() -> str:
    m = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert m, "Version in pyproject.toml nicht gefunden"
    return m.group(1)


def notebooks_from_git() -> dict[str, bytes]:
    """notebooks/ aus HEAD: Pfad relativ zu notebooks/ → Inhalt."""
    tar = subprocess.run(["git", "archive", "--format=tar", "HEAD", "notebooks"], cwd=ROOT, check=True,
                         capture_output=True).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        for m in t.getmembers():
            if m.isfile():
                rel = m.name.removeprefix("notebooks/")
                if rel.endswith(".ipynb"):
                    out[rel] = t.extractfile(m).read()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wheel", help="lokales Wheel statt der Release-Adresse (Test)")
    ap.add_argument("--out", default=str(ROOT / "dist" / "Sonnensystem-Notebooks.zip"))
    args = ap.parse_args()
    v = version()
    wheel = f"nbody_core-{v}-py3-none-any.whl"
    url = Path(args.wheel).resolve().as_uri() if args.wheel else f"{REPO}/releases/download/v{v}/{wheel}"
    requirements = f"nbody-core @ {url}\nmatplotlib\njupyterlab\n"
    files = {"requirements.txt": requirements,
             "start-windows.bat": START_BAT.replace("{python}", PYTHON).replace("\n", "\r\n"),
             "start-macos-linux.sh": START_SH.replace("{python}", PYTHON),
             "LIESMICH.txt": LIESMICH.format(version=v, repo=REPO),
             "README.txt": README.format(version=v, repo=REPO)}
    nbs = notebooks_from_git()
    for rel, data in sorted(nbs.items()):
        assert b"/Users/" not in data and b"/home/" not in data, f"Heimatpfad in {rel}"
        files[("english/" + rel.removeprefix("en/")) if rel.startswith("en/") else ("deutsch/" + rel)] = data
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(f"{TOP}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if name.endswith(".sh") else 0o644) << 16
            z.writestr(info, data)
    print(f"{out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}: {len(nbs)} Notebooks, "
          f"{out.stat().st_size / 1e6:.1f} MB; requirements: {url}")


if __name__ == "__main__":
    main()
