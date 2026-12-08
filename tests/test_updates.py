"""Nach Updates suchen: Versionen vergleichen, GitHub-Antwort auswerten (ohne Netz), Meldung im Hauptfenster."""
import io
import json

import pytest

from sonnensystem_app import updates


def test_versions_compare_numerically():
    assert updates.parse_version("v0.13.0") == (0, 13, 0)
    assert updates.parse_version("0.13.0rc1") == (0, 13, 0)
    assert updates.parse_version("Release") == ()
    assert updates.is_newer("v0.13.1", "0.13.0") and updates.is_newer("0.14", "0.13.9")
    assert updates.is_newer("1.0.0", "0.99.99") and updates.is_newer("0.10.0", "0.9.4")      # nicht als Text
    assert not updates.is_newer("v0.13.0", "0.13.0") and not updates.is_newer("0.13", "0.13.0")
    assert not updates.is_newer("0.12.2", "0.13.0") and not updates.is_newer("kaputt", "0.13.0")


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_urlopen(payload, seen):
    def urlopen(req, timeout):
        seen.append((req.full_url, dict(req.header_items()), timeout))
        return _Answer(json.dumps(payload).encode())
    return urlopen


def test_latest_release_reads_tag_and_only_trusts_own_release_page(monkeypatch):
    seen = []
    page = "https://github.com/NaN-001/sonnensystem-simulator/releases/tag/v0.14.0"
    monkeypatch.setattr(updates.urllib.request, "urlopen", _fake_urlopen({"tag_name": "v0.14.0", "html_url": page}, seen))
    assert updates.latest_release() == ("0.14.0", page)
    url, headers, _ = seen[0]
    assert url == updates.API_URL and "Sonnensystem" in headers["User-agent"]
    monkeypatch.setattr(updates.urllib.request, "urlopen",
                        _fake_urlopen({"tag_name": "v0.14.0", "html_url": "https://example.org/x"}, seen))
    assert updates.latest_release()[1] == updates.RELEASES_URL
    monkeypatch.setattr(updates.urllib.request, "urlopen", _fake_urlopen({"message": "Not Found"}, seen))
    with pytest.raises(ValueError):
        updates.latest_release()


@pytest.mark.parametrize("remote,expect", [("99.0.0", "question"), (None, "information"), ("error", "warning")])
def test_main_window_reports_update_state(monkeypatch, remote, expect):
    pytest.importorskip("pyvistaqt")
    import sys

    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    from nbody_core import Scenario
    from sonnensystem_app import __version__
    from sonnensystem_app.__main__ import SonnensystemApp
    from sonnensystem_app.main_window import MainWindow

    def latest(timeout=10.0):
        if remote == "error":
            raise OSError("offline")
        return (remote or __version__, updates.RELEASES_URL)

    monkeypatch.setattr(updates, "latest_release", latest)
    shown, opened = [], []
    kinds = {QMessageBox.Question: "question", QMessageBox.Information: "information", QMessageBox.Warning: "warning"}
    monkeypatch.setattr(MainWindow, "_update_dialog", lambda self, icon, text, offer: shown.append(kinds[icon]) or False)
    monkeypatch.setattr("sonnensystem_app.main_window.QDesktopServices.openUrl", lambda url: opened.append(url))
    app = QApplication.instance() or SonnensystemApp(sys.argv[:1])
    w = MainWindow(Scenario(epoch="2026-12-05T00:00:00Z", name="Test"))
    app.window = w
    try:
        w._check_updates()
        for _ in range(50):
            if shown:
                break
            QTest.qWait(50)
        assert shown == [expect] and opened == []                 # „Schließen“ gewählt: nichts geöffnet
    finally:
        w._dirty = False
        w.close()


def test_notebook_guide_links_point_to_release_files(monkeypatch):
    """Hilfe › Jupyter-Notebooks öffnet die Kurzanleitung der neuesten Version (Französisch: englische Fassung);
    die Dateinamen müssen zu den Release-Notizen passen."""
    from pathlib import Path

    from sonnensystem_app import main_window

    notes = (Path(__file__).resolve().parents[1] / "packaging" / "release-notes.md").read_text(encoding="utf-8")
    for lang, name in (("de", "Kurzanleitung-de"), ("en", "Quick-Start-en"), ("fr", "Quick-Start-en")):
        monkeypatch.setattr(main_window, "language", lambda lang=lang: lang)
        url = main_window.MainWindow.notebook_guide_url(None)
        assert url.startswith(main_window.RELEASES_URL + "/download/") and name in url
        assert url.rsplit("/", 1)[1] in notes
