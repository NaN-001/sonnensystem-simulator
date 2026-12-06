"""Physikalische Konstanten und Zeitumrechnung.

Interne Einheiten: Länge in AE, Zeit in Tagen, "Masse" als GM in AE^3/Tag^2
(die REBOUND-Simulation läuft mit G = 1).
"""
from __future__ import annotations

from datetime import datetime, timezone

AU_KM = 149_597_870.7          # 1 AE in km (IAU 2012, exakt)
DAY_S = 86_400.0               # 1 Tag in s
G_KM3_KG_S2 = 6.67430e-20      # Gravitationskonstante in km^3/(kg s^2), CODATA 2018

KMS_TO_AU_PER_DAY = DAY_S / AU_KM          # 1 km/s in AE/Tag
AU_PER_DAY_TO_KMS = AU_KM / DAY_S          # 1 AE/Tag in km/s

JD_J2000 = 2451545.0                        # 2000-01-01 12:00 TDB
_J2000 = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

MAX_CUSTOM_BODIES = 12


def gm_km3_s2_to_internal(gm: float) -> float:
    """GM in km^3/s^2 -> AE^3/Tag^2."""
    return gm * DAY_S**2 / AU_KM**3


def mass_kg_to_internal(m_kg: float) -> float:
    """Masse in kg -> GM in AE^3/Tag^2."""
    return gm_km3_s2_to_internal(G_KM3_KG_S2 * m_kg)


def iso_to_jd(text: str) -> float:
    """ISO-Datum ('2028-11-10' oder '2028-11-10T06:30:00Z') -> Julianisches Datum.

    Die Zeit wird als TDB interpretiert. Der Unterschied zu UTC (rund 69 s)
    wird in Version 1 bewusst vernachlässigt.
    """
    s = text.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return JD_J2000 + (dt - _J2000).total_seconds() / DAY_S


def jd_to_iso(jd: float) -> str:
    """Julianisches Datum -> ISO-Zeitstempel, auf die Sekunde gerundet (nicht abgeschnitten:
    sonst verliert der Weg ISO → JD → ISO wegen Gleitkomma-Rundung oft eine Sekunde)."""
    from datetime import timedelta

    dt = _J2000 + timedelta(seconds=round((jd - JD_J2000) * DAY_S))
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
