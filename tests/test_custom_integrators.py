"""Eigene Integratoren (nbody_core.integrators): Anmelden, Laden aus Dateien, Rechnen, Vergleich."""
import numpy as np
import pytest

from nbody_core import IntegratorError, Scenario, register_integrator
from nbody_core import integrators as reg
from nbody_core.comparison import IntegratorComparison, RunConfig
from nbody_core.ephemeris import Ephemeris
from nbody_core.simulation import FIXED_STEP, SolarSystemSimulation
from nbody_core.teaching import euler_step, rk4_step

EPH = Ephemeris.load()


@pytest.fixture(autouse=True)
def clean_registry():
    saved = dict(reg._REGISTRY)
    yield
    reg._REGISTRY.clear()
    reg._REGISTRY.update(saved)


def _sim(integrator, **physics):
    return SolarSystemSimulation(Scenario(epoch="2020-01-01T00:00:00Z", integrator=integrator,
                                          physics=physics), EPH)


def test_custom_copy_of_euler_and_rk4_matches_builtin_bitwise():
    register_integrator("MY_EULER", lambda p, v, g, h, acc: euler_step(p, v, g, h, acc=acc))
    register_integrator("MY_RK4", lambda p, v, g, h, acc: rk4_step(p, v, g, h, acc=acc))
    for mine, builtin, phys in (("MY_EULER", "EULER", {}), ("MY_RK4", "RK4", {"relativity": True})):
        a, b = _sim({"type": mine, "dtDays": 1.0}, **phys), _sim({"type": builtin, "dtDays": 1.0}, **phys)
        a.integrate_to(30.0)
        b.integrate_to(30.0)
        assert np.array_equal(a.positions(), b.positions())
        assert mine in FIXED_STEP and a.integrator == (mine, 1.0)


def test_shipped_examples_have_the_stated_order():
    keys, errors = reg.load_integrator_folder(reg.examples_dir())
    assert errors == [] and keys == ["AB3", "HEUN", "SYMPL_EULER", "YOSHIDA4"]  # _vorlage.py wird übersprungen
    ref = _sim({"type": "IAS15"})
    ref.integrate_to(20.0)
    for key, order in (("AB3", 3), ("HEUN", 2), ("SYMPL_EULER", 1), ("YOSHIDA4", 4)):
        err = []
        for dt in (0.5, 0.25):
            s = _sim({"type": key, "dtDays": dt})
            s.integrate_to(20.0)
            err.append(np.abs(s.positions() - ref.positions()).max())
        assert err[0] / err[1] == pytest.approx(2 ** order, rel=0.25), key
    assert reg.get_integrator("AB3").multistep and not reg.get_integrator("HEUN").multistep
    info = reg.get_integrator("YOSHIDA4")
    assert info.symplectic and info.order == 4 and info.text("label", "en").startswith("Yoshida (4th")


def test_template_works_after_copying(tmp_path):
    (tmp_path / "mein.py").write_text((reg.examples_dir() / "_vorlage.py").read_text(encoding="utf-8"),
                                     encoding="utf-8")
    assert reg.load_integrator_folder(tmp_path) == (["MEIN_VERFAHREN"], [])
    s = _sim({"type": "MEIN_VERFAHREN", "dtDays": 1.0})
    s.integrate_to(3.0)
    assert np.isfinite(s.positions()).all()


def test_names_are_checked():
    with pytest.raises(IntegratorError):
        register_integrator("RK4", euler_step)                 # eingebaut
    with pytest.raises(IntegratorError):
        register_integrator("1abc", euler_step)
    register_integrator("ok_name", euler_step)
    assert reg.get_integrator("OK_NAME") is not None


def test_errors_in_files_are_reported_with_line(tmp_path):
    (tmp_path / "kaputt.py").write_text("from nbody_core import register_integrator\n\nx = 1 / 0\n",
                                        encoding="utf-8")
    (tmp_path / "gut.py").write_text("from nbody_core import register_integrator\n"
                                     "register_integrator('GUT', lambda p, v, g, h, acc: (p, v))\n",
                                     encoding="utf-8")
    keys, errors = reg.load_integrator_folder(tmp_path)
    assert keys == ["GUT"] and len(errors) == 1 and "kaputt.py, Zeile 3" in errors[0]
    (tmp_path / "gut.py").unlink()                               # entfernte Datei → abgemeldet
    reg.load_integrator_folder(tmp_path)
    assert reg.get_integrator("GUT") is None


def test_bad_step_results_raise_integrator_error():
    register_integrator("WRONG_SHAPE", lambda p, v, g, h, acc: (p[:2], v))
    register_integrator("RAISES", lambda p, v, g, h, acc: 1 / 0)
    for key in ("WRONG_SHAPE", "RAISES"):
        s = _sim({"type": key, "dtDays": 1.0})
        with pytest.raises(IntegratorError):
            s.integrate_to(2.0)


def test_unknown_integrator_gives_clear_error():
    with pytest.raises(IntegratorError, match="nicht angemeldet|eigene"):
        _sim({"type": "GIBTS_NICHT", "dtDays": 1.0})


def test_custom_integrator_in_comparison():
    register_integrator("MY_RK4", lambda p, v, g, h, acc: rk4_step(p, v, g, h, acc=acc))
    base = _sim({"type": "IAS15"})
    cmp = IntegratorComparison.start(base, [RunConfig("MY_RK4", 1.0), RunConfig("EULER", 1.0)])
    cmp.advance(10.0)
    a, b = cmp.runs
    assert not a.error and a.energy_error < b.energy_error
    assert a.label.startswith("MY_RK4")
