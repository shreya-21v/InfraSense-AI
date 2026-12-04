import math
from typing import Any

from app.schemas.phase8 import SolarScreenInput


def screen_renewables(
    solar_input: SolarScreenInput | dict[str, Any] | None,
    declared_monthly_energy_mwh: float | None,
    *,
    facility_type: str | None,
    latitude: float | None,
    longitude: float | None,
) -> dict[str, Any]:
    data = SolarScreenInput() if solar_input is None else (
        SolarScreenInput.model_validate(solar_input) if isinstance(solar_input, dict) else solar_input
    )
    missing = []
    for name, value in [
        ("usable rooftop area in square metres", data.usable_rooftop_area_sqm),
        ("capacity density assumption in kWp per square metre", data.capacity_density_kwp_per_sqm),
        ("site-specific or user-provided annual solar yield in kWh/kWp/year", data.annual_yield_kwh_per_kwp),
    ]:
        if value is None:
            missing.append(name)
    capacity_inputs_available = data.usable_rooftop_area_sqm is not None and data.capacity_density_kwp_per_sqm is not None
    capacity = (
        data.usable_rooftop_area_sqm * data.capacity_density_kwp_per_sqm
        if capacity_inputs_available else None
    )
    annual = (
        capacity * data.annual_yield_kwh_per_kwp
        if capacity is not None and data.annual_yield_kwh_per_kwp is not None else None
    )
    monthly = annual / 12 if annual is not None else None
    valid_demand = (
        declared_monthly_energy_mwh is not None
        and math.isfinite(declared_monthly_energy_mwh)
        and declared_monthly_energy_mwh > 0
    )
    demand_kwh = declared_monthly_energy_mwh * 1000 if valid_demand else None
    offset = min(1.0, monthly / demand_kwh) if monthly is not None and demand_kwh is not None and demand_kwh > 0 else None
    if demand_kwh is None:
        missing.append("positive declared or deterministic monthly electricity consumption for demand-offset calculation")
    source_provenance = None
    if data.annual_yield_kwh_per_kwp is not None:
        source_provenance = {
            "classification": "user_provided_assumption",
            "source_name": data.solar_resource_source_name,
            "source_url": data.solar_resource_source_url,
            "publication_or_effective_date": data.solar_resource_publication_date,
            "geographic_applicability": data.solar_resource_geographic_applicability,
            "resource_value": data.annual_yield_kwh_per_kwp,
            "resource_unit": "kWh/kWp/year",
        }
    recommendations = [
        {"option": "rooftop_solar", "status": "screened" if capacity is not None else "insufficient_data", "message": ("Indicative rooftop PV capacity calculated from explicit usable area and capacity density; generation is not available without annual yield." if annual is None else "Indicative rooftop PV capacity and generation scenario calculated from explicit area, capacity density, and annual-yield assumptions.") if capacity is not None else "Provide usable rooftop area and capacity density to estimate capacity; floor area is not substituted.", "rationale": "Capacity uses only explicitly supplied usable rooftop area and capacity density; yield-dependent values remain unavailable until yield is supplied.", "provenance": source_provenance},
        {"option": "ground_mounted_solar", "status": "insufficient_data", "message": "Available contiguous land area, ownership, setbacks, terrain, and permitting inputs are absent.", "rationale": "A ground-mounted scenario needs a verified parcel or available-land area.", "provenance": {"basis": "Assessment inputs; land availability not recorded"}},
        {"option": "battery_storage", "status": "potential_option" if demand_kwh is not None else "insufficient_data", "message": "Storage could be evaluated with interval load, solar profile, outage/resilience objective, and storage design assumptions; no size or savings is estimated.", "rationale": "Potential screening option only; interval demand and a storage objective are not available.", "provenance": {"demand_basis": "declared_or_deterministically_calculated_energy_assessment; ML forecast excluded"}},
        {"option": "grid_connected_or_captive", "status": "scenario_only", "message": "Both may be considered for screening; interconnection approval, applicable open-access rules, tariffs, and captive-use qualification are not assessed.", "rationale": "Scenario note only; eligibility and tariffs are not determined.", "provenance": {"basis": "No tariff, regulatory, or interconnection determination in this assessment"}},
    ]
    return {
        "schema_version": "1.0", "status": "scenario" if capacity is not None else "unavailable",
        "available": capacity is not None, "estimate_type": "illustrative_scenario" if capacity is not None else "unavailable",
        "site": {"facility_type": facility_type, "latitude": latitude, "longitude": longitude},
        "rooftop_solar": {
            "capacity_kwp": capacity, "generation_monthly_kwh": monthly,
            "generation_annual_kwh": annual, "declared_demand_monthly_kwh": demand_kwh,
            "demand_offset_fraction": offset, "demand_offset_percent": offset * 100 if offset is not None else None,
            "usable_rooftop_area_sqm": data.usable_rooftop_area_sqm,
            "capacity_density_kwp_per_sqm": data.capacity_density_kwp_per_sqm,
            "annual_yield_kwh_per_kwp": data.annual_yield_kwh_per_kwp,
            "demand_basis": "declared_or_deterministically_calculated_energy_assessment; ML forecast excluded",
            "resource_provenance": source_provenance,
        },
        "recommendations": recommendations,
        "assumptions": [
            "Only explicitly identified usable rooftop area is considered; facility floor area is not treated as roof area.",
            "Generation = capacity (kWp) × entered annual specific yield (kWh/kWp/year); monthly generation is annual/12 and does not model seasonality.",
            "Demand offset is capped at 100% and compares indicative monthly PV generation with declared/calculated demand only.",
        ] if capacity is not None else [],
        "missing_information": missing,
        "limitations": [
            "NIWE provides point solar-resource values through a public map portal, but this application does not currently query that service; entered yield is an assumption unless independently sourced by the user.",
            "No roof shading, orientation, tilt, structural capacity, system losses, module performance, degradation, or hourly matching analysis is available.",
            "No financial payback or emissions savings is calculated without evidenced tariffs, system costs, and emissions factors.",
            "This is a screening scenario, not a validated site-specific generation prediction or interconnection approval.",
        ],
    }
