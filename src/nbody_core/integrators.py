"""Eigene Integratoren einbinden – im Python-Paket und in der App.

Ein eigener Integrator ist eine **Schrittfunktion** mit fester Schrittweite::

    def step(pos, vel, gm, h, acc):
        ...
        return pos_neu, vel_neu

======  =====================================================================================
pos     Orte, NumPy-Array (N, 3) in AE (baryzentrisch, Ekliptik J2000)
vel     Geschwindigkeiten (N, 3) in AE/Tag
gm      Gravitationsparameter (N,) in AE³/Tag² (G = 1; Raumschiffe haben 0)
h       Schrittweite in Tagen (negativ beim Rückwärtslauf; der letzte Schritt kann kürzer sein)
acc     Funktion ``acc(pos, gm, vel) -> (N, 3)`` mit allen Beschleunigungen in AE/Tag²: Newton und,
        falls im Szenario eingeschaltet, Relativität und Abplattung. Bei geschwindigkeitsabhängigen
        Kräften (Relativität) die passende Geschwindigkeit mitgeben; sonst ist ``vel`` gleichgültig.
======  =====================================================================================

Die Funktion darf ``pos`` und ``vel`` nicht verändern, sondern gibt neue Arrays zurück. Angemeldet
wird sie mit ``register_integrator`` (direkt oder als Dekorator)::

    from nbody_core import register_integrator

    @register_integrator("HEUN", label="Heun (2. Ordnung)", order=2,
                         description="Verbessertes Euler-Verfahren: Mittelwert zweier Steigungen.")
    def heun(pos, vel, gm, h, acc):
        a1 = acc(pos, gm, vel)
        p2, v2 = pos + h * vel, vel + h * a1
        a2 = acc(p2, gm, v2)
        return pos + h / 2 * (vel + v2), vel + h / 2 * (a1 + a2)

**Mehrschrittverfahren** (Adams-Bashforth u. a.) brauchen zurückliegende Schritte. Mit
``multistep=True`` erhält die Schrittfunktion ein sechstes Argument ``memory``, ein Wörterbuch, das von
Schritt zu Schritt erhalten bleibt::

    @register_integrator("AB2_EIGEN", label="Adams-Bashforth 2", order=2, multistep=True)
    def ab2(pos, vel, gm, h, acc, memory):
        a = acc(pos, gm, vel)
        prev = memory.get("f")                  # (vel, a) des vorigen Schritts
        memory["f"] = (vel, a)
        if prev is None:                        # Anlauf: ein Heun-Schritt
            a2 = acc(pos + h * vel, gm, vel + h * a)
            return pos + h * (vel + h / 2 * a), vel + h / 2 * (a + a2)
        return (pos + h * (1.5 * vel - 0.5 * prev[0]),
                vel + h * (1.5 * a - 0.5 * prev[1]))

Die Simulation leert ``memory``, sobald die alten Schritte nicht mehr passen: beim Start, nach einem
Manöver, Sprung oder Integratorwechsel, wenn sich die Schrittweite ändert (auch beim gekürzten letzten
Schritt und beim Richtungswechsel) und wenn der Zustand von außen verändert wurde. Das Verfahren muss
dann neu anlaufen, etwa mit Runge-Kutta-Schritten. Die eingebauten Verfahren AB2 und AB4 arbeiten so.

Danach ist ``"HEUN"`` ein Integrator wie jeder andere: im Szenario (``{"type": "HEUN", "dtDays": 1}``),
mit ``SolarSystemSimulation.set_integrator("HEUN", 1.0)`` und im Integratorvergleich
(``RunConfig("HEUN", 1.0)``). Die App lädt beim Start alle ``*.py``-Dateien aus ihrem Ordner für
eigene Integratoren (Menü „Integratoren“) mit ``load_integrator_folder``.

Wie bei Euler und RK4 dient REBOUND dann nur als Zustandsspeicher: Es gibt keine Kollisionserkennung,
und die Kräfte werden direkt summiert (N² Paare). Manöver werden wie gewohnt exakt ausgeführt.
"""
from __future__ import annotations

import importlib.util
import re
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

Step = Callable[..., tuple[np.ndarray, np.ndarray]]

#: Fest eingebaute Verfahren (REBOUND bzw. teaching.py); diese Namen sind vergeben.
BUILTIN = ("IAS15", "WHFAST", "LEAPFROG", "BS", "EULER", "RK4", "AB2", "AB4")
_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,23}$")


class IntegratorError(ValueError):
    """Fehler beim Anmelden, Laden oder Rechnen eines eigenen Integrators."""


@dataclass(frozen=True)
class IntegratorInfo:
    key: str                     # Name im Szenario, z. B. "HEUN" (Großbuchstaben, Ziffern, _)
    step: Step
    label: str | dict            # Anzeige in der App; Text oder {"de": …, "en": …, "fr": …}
    description: str | dict = ""  # Erklärung (Tooltip), ebenso
    order: int | None = None     # Konvergenzordnung, falls bekannt
    symplectic: bool = False
    source: str = ""             # Datei, aus der er geladen wurde ("" = im Programm angemeldet)
    multistep: bool = False      # Schrittfunktion mit sechstem Argument ``memory`` (Mehrschrittverfahren)

    def text(self, field: str, language: str = "de") -> str:
        """``label`` oder ``description`` in der Sprache ``language`` (sonst Deutsch, Englisch,
        der erste vorhandene Text)."""
        return localized(getattr(self, field), language)


def localized(value, language: str = "de") -> str:
    if isinstance(value, dict):
        for lang in (language, "de", "en"):
            if value.get(lang):
                return str(value[lang])
        return str(next(iter(value.values()), ""))
    return str(value or "")


_REGISTRY: dict[str, IntegratorInfo] = {}
_SOURCE: list[str] = []          # Datei, die gerade geladen wird (für IntegratorInfo.source)


def register_integrator(key: str, step: Step | None = None, *, label: str | dict | None = None,
                        description: str | dict = "", order: int | None = None, symplectic: bool = False,
                        multistep: bool = False, replace: bool = True):
    """Meldet die Schrittfunktion ``step`` unter dem Namen ``key`` an.

    Ohne ``step`` wirkt die Funktion als Dekorator. ``label`` und ``description`` dürfen Texte oder
    Wörterbücher je Sprache sein (``{"de": "…", "en": "…"}``). ``key`` wird in Großbuchstaben umgewandelt und darf
    keinen eingebauten Namen (IAS15, WHFAST, LEAPFROG, BS, EULER, RK4, AB2, AB4) verdecken. Mit
    ``multistep=True`` wird ``step(pos, vel, gm, h, acc, memory)`` aufgerufen (siehe oben). Ein erneutes
    Anmelden unter demselben Namen ersetzt den alten Eintrag (``replace=False``: Fehler)."""
    if step is None:
        def deco(fn: Step) -> Step:
            register_integrator(key, fn, label=label, description=description, order=order,
                                symplectic=symplectic, multistep=multistep, replace=replace)
            return fn
        return deco
    k = str(key).strip().upper()
    if not _KEY.match(k):
        raise IntegratorError(f"Ungültiger Name {key!r}: Großbuchstaben, Ziffern und _, höchstens 24 "
                              "Zeichen, am Anfang ein Buchstabe")
    if k in BUILTIN:
        raise IntegratorError(f"{k} ist ein eingebautes Verfahren; bitte einen anderen Namen wählen")
    if not callable(step):
        raise IntegratorError(f"{k}: die Schrittfunktion ist nicht aufrufbar")
    if not replace and k in _REGISTRY:
        raise IntegratorError(f"{k} ist schon angemeldet")
    _REGISTRY[k] = IntegratorInfo(k, step, label or k, description, order, symplectic,
                                  _SOURCE[-1] if _SOURCE else "", bool(multistep))
    return step


def unregister_integrator(key: str) -> None:
    _REGISTRY.pop(str(key).upper(), None)


def get_integrator(key: str) -> IntegratorInfo | None:
    """Der eigene Integrator ``key`` (oder None)."""
    return _REGISTRY.get(str(key).upper())


def custom_integrators() -> list[IntegratorInfo]:
    """Alle eigenen Integratoren in der Reihenfolge der Anmeldung."""
    return list(_REGISTRY.values())


def load_integrator_file(path: str | Path) -> list[str]:
    """Führt die Python-Datei ``path`` aus; sie meldet ihre Integratoren mit ``register_integrator``
    an. Rückgabe: die neu angemeldeten Namen. Fehler in der Datei → ``IntegratorError`` mit der
    Fehlermeldung (die bisher angemeldeten Integratoren bleiben erhalten).

    Achtung: Die Datei wird wie jedes Python-Programm ausgeführt – nur eigene oder geprüfte Dateien
    laden."""
    path = Path(path)
    # alte Einträge derselben Datei entfernen (Neuladen nach einer Änderung)
    for k in [k for k, v in _REGISTRY.items() if v.source == str(path)]:
        del _REGISTRY[k]
    name = f"nbody_user_integrator_{abs(hash(str(path.resolve())))}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise IntegratorError(f"{path.name}: keine Python-Datei")
    module = importlib.util.module_from_spec(spec)
    _SOURCE.append(str(path))
    no_pyc = sys.dont_write_bytecode
    sys.dont_write_bytecode = True                  # kein __pycache__ im Ordner der Anwender
    try:
        sys.modules[name] = module
        spec.loader.exec_module(module)
    except Exception as e:
        sys.modules.pop(name, None)
        tb = traceback.extract_tb(e.__traceback__)
        line = next((f.lineno for f in reversed(tb) if f.filename == str(path)), None)
        where = f", Zeile {line}" if line else ""
        raise IntegratorError(f"{path.name}{where}: {type(e).__name__}: {e}") from e
    finally:
        _SOURCE.pop()
        sys.dont_write_bytecode = no_pyc
    return [k for k, v in _REGISTRY.items() if v.source == str(path)]


def load_integrator_folder(folder: str | Path) -> tuple[list[str], list[str]]:
    """Lädt alle ``*.py``-Dateien aus ``folder`` (alphabetisch; Dateien, die mit ``_`` beginnen, nicht).
    Rückgabe: (angemeldete Namen, Fehlermeldungen). Integratoren aus Dateien, die es nicht mehr gibt,
    werden abgemeldet."""
    folder = Path(folder)
    files = sorted(p for p in folder.glob("*.py") if not p.name.startswith("_")) if folder.is_dir() else []
    present = {str(p) for p in files}
    for k in [k for k, v in _REGISTRY.items() if v.source and Path(v.source).parent == folder
              and v.source not in present]:
        del _REGISTRY[k]
    keys, errors = [], []
    for p in files:
        try:
            keys += load_integrator_file(p)
        except IntegratorError as e:
            errors.append(str(e))
    return keys, errors


def examples_dir() -> Path:
    """Ordner mit den mitgelieferten Beispielen (Adams-Bashforth 3, Heun, symplektischer Euler, Yoshida, Vorlage)."""
    from .resources import DATA_DIR
    return Path(DATA_DIR) / "integrators"


def check_step_result(key: str, result, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Prüft das Ergebnis einer Schrittfunktion (zwei Arrays der Form (n, 3))."""
    try:
        pos, vel = result
        pos = np.asarray(pos, dtype=float)
        vel = np.asarray(vel, dtype=float)
    except Exception:
        raise IntegratorError(f"{key}: die Schrittfunktion muss (pos, vel) zurückgeben") from None
    if pos.shape != (n, 3) or vel.shape != (n, 3):
        raise IntegratorError(f"{key}: (pos, vel) müssen die Form ({n}, 3) haben, nicht "
                              f"{pos.shape} und {vel.shape}")
    return pos, vel


__all__ = ["BUILTIN", "IntegratorError", "IntegratorInfo", "localized", "examples_dir", "register_integrator", "unregister_integrator",
           "get_integrator", "custom_integrators", "load_integrator_file", "load_integrator_folder",
           "check_step_result"]
