"""Raketengleichung von Ziolkowski: Δv = I_sp · g0 · ln(m0 / m1)."""
from __future__ import annotations

import math

G0 = 9.80665  # Normfallbeschleunigung in m/s²


def propellant_mass(delta_v_kms: float, dry_mass_kg: float, isp_s: float) -> float:
    """Treibstoffmasse in kg, damit ein Fahrzeug mit Trockenmasse ``dry_mass_kg``
    insgesamt ``delta_v_kms`` erreicht."""
    if delta_v_kms < 0 or dry_mass_kg <= 0 or isp_s <= 0:
        raise ValueError("Δv ≥ 0, Trockenmasse > 0 und Isp > 0 erforderlich")
    return dry_mass_kg * (math.exp(delta_v_kms * 1000.0 / (isp_s * G0)) - 1.0)


def delta_v(dry_mass_kg: float, propellant_kg: float, isp_s: float) -> float:
    """Erreichbares Δv in km/s bei gegebener Trocken- und Treibstoffmasse."""
    if dry_mass_kg <= 0 or propellant_kg < 0 or isp_s <= 0:
        raise ValueError("Trockenmasse > 0, Treibstoff ≥ 0 und Isp > 0 erforderlich")
    return isp_s * G0 * math.log((dry_mass_kg + propellant_kg) / dry_mass_kg) / 1000.0


def propellant_used(delta_v_kms: float, dry_mass_kg: float, fuel_kg: float, isp_s: float) -> float:
    """Verbrauchter Treibstoff in kg für insgesamt ``delta_v_kms`` bei vollem Tank zu Beginn:
    m_verbraucht = m0 · (1 − e^(−Δv / (Isp · g0))). Kann größer als ``fuel_kg`` werden –
    dann reicht der Treibstoff nicht."""
    if delta_v_kms < 0 or dry_mass_kg <= 0 or fuel_kg < 0 or isp_s <= 0:
        raise ValueError("Δv ≥ 0, Trockenmasse > 0, Treibstoff ≥ 0 und Isp > 0 erforderlich")
    m0 = dry_mass_kg + fuel_kg
    return m0 * (1.0 - math.exp(-delta_v_kms * 1000.0 / (isp_s * G0)))
