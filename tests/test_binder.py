"""mybinder.org-Umgebung (binder/): installiert den Physik-Kern aus dem Repository mit seinen Abhängigkeiten."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_binder_matches_package_dependencies():
    req = (ROOT / "binder" / "requirements.txt").read_text().split()
    deps = re.search(r"^dependencies = \[(.*?)\]", (ROOT / "pyproject.toml").read_text(), re.M | re.S).group(1)
    for dep in re.findall(r'"([^"]+)"', deps):
        assert dep in req, f"{dep} fehlt in binder/requirements.txt"
    assert "matplotlib" in req
    post = ROOT / "binder" / "postBuild"
    assert "pip install --no-deps ." in post.read_text()
    if sys.platform != "win32":                                 # Windows kennt kein Ausführrecht
        assert post.stat().st_mode & 0o111, "binder/postBuild muss ausführbar sein"
    py = (ROOT / "binder" / "runtime.txt").read_text().strip()
    assert re.fullmatch(r"python-3\.1[1-4]", py), py          # rebound: Wheels für 3.11–3.14
