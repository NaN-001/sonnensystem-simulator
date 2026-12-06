"""Spurspeicher: ausgedünnter Verlauf, Spur genau eine Umlaufzeit lang."""
import numpy as np
import pytest

from sonnensystem_app.geometry import TrailHistory, orbital_period

GM_SUN = 0.01720209895 ** 2


def circle(t, period, r=1.0):
    w = 2 * np.pi * t / period
    return np.array([[0.0, 0.0, 0.0], [r * np.cos(w), r * np.sin(w), 0.0]])


def test_orbital_period_earth_like():
    v = np.sqrt(GM_SUN / 1.0)
    state = np.array([[0, 0, 0, 0, 0, 0], [1.0, 0, 0, 0, v, 0]])
    gm = np.array([GM_SUN, 0.0])
    assert orbital_period(state, gm, 1, 0) == pytest.approx(365.2569, rel=1e-4)
    assert orbital_period(state, gm, 0, -1) is None
    state[1, 4] = 2 * v                                     # Fluchtbahn
    assert orbital_period(state, gm, 1, 0) is None


@pytest.mark.parametrize("dt", [0.1, 2.0])
def test_history_covers_long_times_with_few_points(dt):
    h = TrailHistory(2)
    t_end = 60 * 365.25
    for t in np.arange(0.0, t_end, dt):
        h.append(t, circle(t, 365.25))
    assert len(h) < 4000                                    # statt 219 000 bzw. 11 000 Punkten
    assert h.t[0] < 0.05 * t_end                            # reicht (fast) bis zum Anfang zurück
    # jüngster Abschnitt bleibt dicht
    assert h.t[h.count - 1] - h.t[h.count - 2] == pytest.approx(dt)


def test_window_closes_the_orbit():
    """Spur über genau eine Umlaufzeit: Anfang und Ende treffen sich (kein abgerissener Schwanz)."""
    period = 365.25
    h = TrailHistory(2)
    for t in np.arange(0.0, 3 * period, 0.25):               # drei Umläufe
        h.append(t, circle(t, period))
    j = h.window(period)
    t_now = h.t[h.count - 1]
    assert t_now - h.t[j] >= period                          # Bahn vollständig …
    assert t_now - h.t[j] < period * 1.03                    # … aber kaum mehr als ein Umlauf
    pts = h.pos[j:h.count, 1]
    ang = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
    assert ang[-1] - ang[0] >= 2 * np.pi - 1e-9              # geschlossener Kreis
    # Auflösung am alten Ende: mindestens ~200 Punkte über den Umlauf
    assert h.count - j > 150
    assert h.window(None) == 0


def test_duplicate_times_ignored():
    h = TrailHistory(2)
    h.append(1.0, circle(1.0, 10))
    h.append(1.0, circle(1.0, 10))
    assert len(h) == 1


def test_smooth_polyline_rounds_coarse_circle():
    from sonnensystem_app.geometry import smooth_polyline

    ang = np.linspace(0, 2 * np.pi, 31)
    pts = np.column_stack([np.cos(ang), np.sin(ang), np.zeros_like(ang)])
    sm = smooth_polyline(pts)
    assert len(sm) >= 240
    assert np.allclose(sm[0], pts[0]) and np.allclose(sm[-1], pts[-1])
    r = np.linalg.norm(sm[:, :2], axis=1)
    f = (len(sm) - 1) // 30                                 # Punkte je Originalabschnitt
    assert np.abs(r[f:-f] - 1).max() < 5e-4                 # innen: Sehnen (Fehler 5e-3) werden zum Kreis
    assert np.abs(r - 1).max() < 5e-3                       # Endabschnitte (gespiegelte Hilfspunkte)
    dense = np.zeros((500, 3))
    assert smooth_polyline(dense) is dense                  # dichte Spuren bleiben unverändert


def _fake_scene(dt, n_points, period=88.0):
    """Nur die Felder, die SceneView._choose_kepler/_after_last_gap brauchen (ohne Fenster)."""
    import types

    pytest.importorskip("pyvistaqt")
    from sonnensystem_app.scene import SceneView

    hist = TrailHistory(2)
    for k in range(n_points):
        hist.append(k * dt, circle(k * dt, period))
    fake = types.SimpleNamespace(_trail=hist, _trail_spans=[None, period], _trail_centers=[-1, 0],
                                 _names=["Sun", "Mercury"], _cmp_mode=False, kepler_orbits=set())
    for name in ("_sample_days", "_choose_kepler", "_after_last_gap"):
        setattr(fake, name, types.MethodType(getattr(SceneView, name), fake))
    return fake


@pytest.mark.parametrize("dt, kepler", [(12.0, True), (2.0, False)])      # Merkur: 7 bzw. 44 Punkte je Umlauf
def test_coarse_trail_becomes_kepler_orbit(dt, kepler):
    """Zu hoher Zeitraffer (Rückmeldung unter Windows: eckige Bahnen): Bahnellipse statt Spur."""
    fake = _fake_scene(dt, 20)
    fake._choose_kepler([1], snap=object())
    assert ("Mercury" in fake.kepler_orbits) is kepler


def test_kepler_switch_has_hysteresis_and_skips_comparison():
    from sonnensystem_app.scene import KEPLER_OFF, KEPLER_ON

    dt = 88.0 / ((KEPLER_ON + KEPLER_OFF) / 2)          # zwischen beiden Schwellen
    fake = _fake_scene(dt, 20)
    fake._choose_kepler([1], snap=object())
    assert not fake.kepler_orbits                        # noch Spur
    fake.kepler_orbits = {"Mercury"}
    fake._choose_kepler([1], snap=object())
    assert fake.kepler_orbits == {"Mercury"}             # bleibt Ellipse
    fake._cmp_mode = True                                # Integratorvergleich: gerechnete Bahnen zeigen
    fake._choose_kepler([1], snap=object())
    assert not fake.kepler_orbits


def test_trail_starts_after_the_last_coarse_gap():
    """Nach dem Zurückschalten auf langsamen Zeitraffer: keine Sehnen quer durch die Bahn."""
    fake = _fake_scene(1.0, 1)
    for t in [10.0, 30.0, 50.0, 51.0, 52.0, 53.0]:      # Lücken von 20 Tagen > 88/32, dann dicht
        fake._trail.append(t, circle(t, 88.0))
    k = len(fake._trail)
    assert fake._trail.t[fake._after_last_gap(1, 0, k)] == 50.0


def test_spin_freezes_at_high_speed_and_resumes_when_paused():
    """Ab 1 Tag/s steht die Eigendrehung still (Stroboskop), angehalten gilt wieder das aktuelle Datum."""
    from types import SimpleNamespace

    from sonnensystem_app.scene import SPIN_FREEZE_RATE, SceneView

    fake = SimpleNamespace(_spin_jd=None)
    spin = lambda jd, running, rate: SceneView._spin_date(fake, jd, running, rate)   # noqa: E731
    assert spin(100.0, True, 0.25) == 100.0                 # 6 h/s: dreht mit
    assert spin(101.0, True, SPIN_FREEZE_RATE) == 101.0 and spin(108.0, True, 7.0) == 101.0   # steht
    assert spin(95.0, True, -7.0) == 101.0                  # rückwärts ebenso
    assert spin(95.0, False, 7.0) == 95.0                   # Pause: wahre Drehung
    assert spin(96.0, True, 7.0) == 96.0 and spin(120.0, True, 7.0) == 96.0
