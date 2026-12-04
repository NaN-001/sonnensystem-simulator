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
