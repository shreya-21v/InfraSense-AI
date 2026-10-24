from enum import Enum


class FacilityType(str, Enum):
    manufacturing = "manufacturing"
    warehouse = "warehouse"
    data_centre = "data_centre"
    food_processing = "food_processing"
    textile = "textile"
    cement = "cement"
    steel = "steel"
    pharmaceutical = "pharmaceutical"
    other = "other"


class AreaUnit(str, Enum):
    sqm = "sqm"
    sqft = "sqft"
    acre = "acre"
    hectare = "hectare"


class EnergyUnit(str, Enum):
    kwh = "kWh"
    mwh = "MWh"
    gwh = "GWh"


class PowerUnit(str, Enum):
    kw = "kW"
    mw = "MW"


class DataClassification(str, Enum):
    official = "official"
    measured = "measured"
    user_provided = "user_provided"
    modelled = "modelled"
    derived = "derived"
    estimated = "estimated"
    demonstration = "demonstration"
    unavailable = "unavailable"


class SecBasis(str, Enum):
    per_unit = "per_unit"
    per_1000_units = "per_1000_units"


class ScreeningCategory(str, Enum):
    positive_preliminary_indicators = "positive_preliminary_indicators"
    further_technical_investigation_required = "further_technical_investigation_required"
    insufficient_data = "insufficient_data"


FACILITY_TYPE_LABELS = {
    FacilityType.manufacturing: "Manufacturing facility",
    FacilityType.warehouse: "Warehouse",
    FacilityType.data_centre: "Data centre",
    FacilityType.food_processing: "Food processing plant",
    FacilityType.textile: "Textile industry",
    FacilityType.cement: "Cement facility",
    FacilityType.steel: "Steel facility",
    FacilityType.pharmaceutical: "Pharmaceutical facility",
    FacilityType.other: "Other industrial or commercial facility",
}

ALLOWED_PRODUCTION_UNITS = {
    "tonne",
    "tonnes",
    "kg",
    "unit",
    "units",
    "m3",
    "litre",
    "litres",
    "t",
    "piece",
    "pieces",
}
