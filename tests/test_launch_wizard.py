"""Startassistent mit Porkchop-Diagramm und Einschwenken (Meilenstein 5). Die gespeicherte Sprache bleibt unberührt."""
import sys

import pytest

pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from nbody_core import AU_KM, Scenario  # noqa: E402
from nbody_core.ephemeris import Ephemeris  # noqa: E402
from nbody_core.simulation import SolarSystemSimulation  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(sys.argv[:1])


def test_porkchop_aim_and_capture_reach_a_mars_orbit(app, monkeypatch):
    from sonnensystem_app import launch_wizard as lw
    from sonnensystem_app.porkchop_dialog import PorkchopDialog

    eph = Ephemeris.load()
    wiz = lw.LaunchWizard(None, Scenario(epoch="2028-06-01T00:00:00Z", name="Test"), eph)
    wiz.target.setCurrentIndex(wiz.target.findData("Mars"))
    wiz.capture.setChecked(True)
    wiz.goal_alt.setValue(500)
    seen = {}

    def fake_exec(dlg):
        seen["dlg"] = dlg
        return QDialog.Accepted
    monkeypatch.setattr(PorkchopDialog, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail("Warnung beim Starten"))
    wiz._porkchop()
    dlg = seen["dlg"]
    i, j = dlg.choice
    assert (i, j) == dlg.result.best()
    assert 3.4 < dlg.result.dv_dep[i, j] < 3.9 and dlg.result.dv_arr[i, j] < 2.6
    assert wiz._lambert is not None and wiz._lambert[0] == "Mars"
    assert abs(wiz.inc.value()) > 1.0                       # v∞ liegt außerhalb der Ekliptik
    wiz._aim()
    assert wiz._capture_estimate is not None and 1.8 < wiz._capture_estimate[1] < 2.6
    wiz.accept()
    assert wiz._capture is not None and wiz._capture.center == "Mars"
    sc = wiz.new_scenario()
    assert [m.center for m in sc.maneuvers] == ["Earth", "Mars"]
    sc.validate()
    sim = SolarSystemSimulation(sc, eph)
    sim.integrate_to(wiz._capture_estimate[0] + 5)
    el = sim.orbital_elements(wiz._id, "Mars")
    assert el.e < 0.01 and abs((el.a - eph.bodies["Mars"].radius) * AU_KM - 500) < 50
