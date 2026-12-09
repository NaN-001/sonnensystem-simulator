"""Notebook-Archiv für das Release (tools/build_notebooks_zip.py)."""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_notebook_archive_layout(tmp_path):
    out = tmp_path / "nb.zip"
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_notebooks_zip.py"), "--out", str(out)],
                   cwd=ROOT, check=True, capture_output=True)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        top = "Sonnensystem-Notebooks/"
        assert all(n.startswith(top) for n in names)
        for f in ("requirements.txt", "start-windows.bat", "start-macos-linux.sh", "LIESMICH.txt", "README.txt",
                  "deutsch/einstieg/1_erste_ordnung_1d.ipynb", "deutsch/ohne_loesungen/einstieg/1_erste_ordnung_1d.ipynb",
                  "english/getting_started/1_first_order_1d.ipynb", "english/03_hohmann_earth_mars.ipynb"):
            assert top + f in names, f
        assert not any("checkpoint" in n or n.endswith(".json") for n in names)
        req = z.read(top + "requirements.txt").decode()
        version = next(line.split('"')[1] for line in (ROOT / "pyproject.toml").read_text().splitlines()
                       if line.startswith("version = "))
        assert f"/releases/download/v{version}/nbody_core-{version}-py3-none-any.whl" in req
        assert "matplotlib" in req and "jupyterlab" in req
        assert z.getinfo(top + "start-macos-linux.sh").external_attr >> 16 & 0o111
        bat = z.read(top + "start-windows.bat").decode()
        assert "\r\n" in bat
        # Windows auf ARM: x64-Python (rebound hat kein Windows-ARM-Paket)
        assert '"%PROCESSOR_ARCHITECTURE%"=="ARM64" set PY=cpython-3.13-windows-x86_64-none' in bat
        assert "--python %PY%" in bat
        for n in names:
            data = z.read(n)
            assert b"/Users/" not in data and b"/home/" not in data, n
