from app.schemas.common import EnergyUnit, PowerUnit

ENERGY_TO_MWH = {
    EnergyUnit.kwh: 0.001,
    EnergyUnit.mwh: 1.0,
    EnergyUnit.gwh: 1000.0,
}

POWER_TO_MW = {
    PowerUnit.kw: 0.001,
    PowerUnit.mw: 1.0,
}


def energy_to_mwh(value: float, unit: EnergyUnit) -> float:
    return value * ENERGY_TO_MWH[unit]


def power_to_mw(value: float, unit: PowerUnit) -> float:
    return value * POWER_TO_MW[unit]
