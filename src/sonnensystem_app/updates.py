"""Nach Updates suchen: neueste Version im öffentlichen GitHub-Repository.

Nur auf Wunsch (Menü *Hilfe › Nach Updates suchen …* oder Knopf im Fenster *Über Sonnensystem*). Die
Anfrage geht an die öffentliche GitHub-API und enthält nichts außer einem allgemeinen Programmnamen.
Installiert wird nichts: Ist eine neuere Version da, öffnet die App auf Wunsch die Download-Seite.
"""
from __future__ import annotations

import json
import re
import urllib.request

REPO = "NaN-001/sonnensystem-simulator"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"


def parse_version(text: str) -> tuple[int, ...]:
    """„v0.13.0“, „0.13.0“ oder „0.13.0rc1“ → (0, 13, 0); ohne Zahlen: ()."""
    nums = re.match(r"\s*v?(\d+(?:\.\d+)*)", str(text))
    return tuple(int(n) for n in nums.group(1).split(".")) if nums else ()


def is_newer(remote: str, local: str) -> bool:
    """Ist ``remote`` eine höhere Version als ``local``? (0.13 == 0.13.0)"""
    r, l = parse_version(remote), parse_version(local)
    if not r:
        return False
    n = max(len(r), len(l))
    return r + (0,) * (n - len(r)) > l + (0,) * (n - len(l))


def latest_release(timeout: float = 10.0) -> tuple[str, str]:
    """(Version, Adresse der Release-Seite) der neuesten veröffentlichten Version; wirft bei Netzwerkfehlern."""
    req = urllib.request.Request(API_URL, headers={"User-Agent": "Sonnensystem (Update-Pruefung)",
                                                   "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    tag = str(data.get("tag_name") or "")
    if not parse_version(tag):
        raise ValueError(f"unerwartete Antwort von GitHub (tag_name = {tag!r})")
    url = str(data.get("html_url") or RELEASES_URL)
    if not url.startswith(f"https://github.com/{REPO}/"):       # nur die eigene Release-Seite öffnen
        url = RELEASES_URL
    return tag.lstrip("v"), url
