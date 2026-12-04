from typing import Any

from app.schemas.common import DataClassification, EnergyUnit, PowerUnit, SecBasis
from app.services.units import energy_to_mwh, power_to_mw


def estimate_energy(facility: dict[str, Any]) -> dict[str, Any]:
    """Transparent energy estimate. No official SEC library is used in Phase 1."""
    assumptions: list[str] = []
    limitations: list[str] = [
        "Phase 1 does not contain a verified official industrial SEC benchmark table.",
        "Average operating power is not peak demand and is not installed capacity.",
        "Results are preliminary and depend on the quality of user inputs.",
    ]
    provenance = {
        "source_name": None,
        "source_url": None,
        "data_classification": DataClassification.unavailable.value,
        "retrieval_timestamp": None,
    }

    monthly_mwh, monthly_meta = _monthly_from_user_energy(facility, assumptions)
    method = monthly_meta.get("method")

    if monthly_mwh is None:
        monthly_mwh, monthly_meta = _monthly_from_user_sec(facility, assumptions)
        method = monthly_meta.get("method")

    peak_mw = None
    peak_meta: dict[str, Any] = {
        "available": False,
        "reason": "No user-provided peak demand and no defensible equipment load profile in Phase 1.",
    }
    if facility.get("known_peak_power") is not None and facility.get("known_peak_power_unit"):
        unit = PowerUnit(facility["known_peak_power_unit"])
        peak_mw = power_to_mw(float(facility["known_peak_power"]), unit)
        peak_meta = {
            "available": True,
            "method": "user_provided_peak",
            "input_value": facility["known_peak_power"],
            "input_unit": unit.value,
            "formula": "peak_MW = peak_input × unit_conversion_to_MW",
        }

    average_mw = None
    average_meta: dict[str, Any] = {"available": False}
    hours = _monthly_operating_hours(facility)
    if monthly_mwh is not None and hours is not None and hours > 0:
        average_mw = monthly_mwh / hours
        average_meta = {
            "available": True,
            "monthly_operating_hours": hours,
            "formula": "average_operating_power_MW = monthly_energy_MWh / monthly_operating_hours",
            "note": "This is average power over the stated operating hours, not maximum demand.",
        }
        assumptions.append(
            f"Monthly operating hours = {facility.get('operating_hours_per_day')} h/day × "
            f"{facility.get('operating_days_per_month')} days/month = {hours} h."
        )
    elif monthly_mwh is not None:
        average_meta = {
            "available": False,
            "reason": "Operating hours per day and operating days per month are required to compute average power.",
        }

    if monthly_mwh is None:
        return {
            "available": False,
            "requirement_interpretation": "unavailable",
            "method": "unavailable",
            "monthly_energy_mwh": None,
            "average_operating_power_mw": None,
            "peak_demand_mw": peak_mw,
            "peak": peak_meta,
            "average_power": average_meta,
            "inputs_used": _inputs_used(facility),
            "formula": None,
            "intermediate_values": monthly_meta.get("intermediate_values", {}),
            "assumptions": assumptions,
            "limitations": limitations
            + [
                "No defensible monthly energy figure: provide measured/estimated monthly or annual energy, "
                "or monthly production plus a user-provided SEC value and units."
            ],
            "explanation": monthly_meta.get(
                "explanation",
                "Energy could not be estimated from the supplied fields.",
            ),
            "benchmark": {
                "kind": "none",
                "note": "No official benchmark was applied.",
            },
            "provenance": provenance,
        }

    provenance["data_classification"] = monthly_meta.get(
        "classification", DataClassification.user_provided.value
    )
    provenance["source_name"] = monthly_meta.get("source_name", "User-provided facility inputs")

    return {
        "available": True,
        "requirement_interpretation": (
            "zero_recorded_not_evaluated" if monthly_mwh == 0 else "energy_estimate_available"
        ),
        "method": method,
        "monthly_energy_mwh": monthly_mwh,
        "average_operating_power_mw": average_mw,
        "peak_demand_mw": peak_mw,
        "peak": peak_meta,
        "average_power": average_meta,
        "inputs_used": _inputs_used(facility),
        "formula": monthly_meta.get("formula"),
        "intermediate_values": monthly_meta.get("intermediate_values", {}),
        "assumptions": assumptions + monthly_meta.get("assumptions", []),
        "limitations": limitations + monthly_meta.get("limitations", []),
        "explanation": monthly_meta.get("explanation"),
        "benchmark": monthly_meta.get(
            "benchmark",
            {"kind": "none", "note": "No official benchmark was applied."},
        ),
        "provenance": provenance,
    }


def _monthly_from_user_energy(
    facility: dict[str, Any], assumptions: list[str]
) -> tuple[float | None, dict[str, Any]]:
    if facility.get("known_monthly_energy") is not None and facility.get("known_monthly_energy_unit"):
        unit = EnergyUnit(facility["known_monthly_energy_unit"])
        mwh = energy_to_mwh(float(facility["known_monthly_energy"]), unit)
        classification = facility.get("monthly_energy_classification") or DataClassification.user_provided.value
        return mwh, {
            "method": "user_provided_monthly_energy",
            "classification": classification,
            "source_name": "User-provided monthly energy",
            "formula": "monthly_energy_MWh = monthly_energy_input × unit_conversion_to_MWh",
            "intermediate_values": {
                "input": facility["known_monthly_energy"],
                "input_unit": unit.value,
                "conversion_to_mwh": mwh / float(facility["known_monthly_energy"])
                if facility["known_monthly_energy"]
                else 0,
            },
            "explanation": (
                "A zero monthly energy value was recorded. It is preserved as user input, but does not establish a meaningful operating energy requirement."
                if mwh == 0
                else "Monthly energy is taken from the user-provided monthly figure (priority 1)."
            ),
            "benchmark": {"kind": "none", "note": "User energy used; no SEC benchmark applied."},
        }

    if facility.get("known_annual_energy") is not None and facility.get("known_annual_energy_unit"):
        unit = EnergyUnit(facility["known_annual_energy_unit"])
        annual_mwh = energy_to_mwh(float(facility["known_annual_energy"]), unit)
        monthly = annual_mwh / 12.0
        assumptions.append("Annual energy was divided by 12 to obtain an approximate average month.")
        classification = facility.get("annual_energy_classification") or DataClassification.user_provided.value
        return monthly, {
            "method": "user_provided_annual_energy",
            "classification": classification,
            "source_name": "User-provided annual energy",
            "formula": "monthly_energy_MWh = (annual_energy_input × unit_conversion_to_MWh) / 12",
            "intermediate_values": {
                "annual_mwh": annual_mwh,
                "months": 12,
            },
            "assumptions": [
                "The facility's energy use is assumed evenly distributed across 12 months. This is an assumption, not a measurement."
            ],
            "limitations": ["Seasonal production would make this monthly figure misleading."],
            "explanation": (
                "A zero annual energy value was recorded and divided by 12. It is preserved as user input, but does not establish a meaningful operating energy requirement."
                if monthly == 0
                else "Monthly energy is derived from user-provided annual energy divided by 12 (priority 1, annual path)."
            ),
            "benchmark": {"kind": "none", "note": "User energy used; no SEC benchmark applied."},
        }
    return None, {"explanation": "No monthly or annual energy figure was provided."}


def _monthly_from_user_sec(
    facility: dict[str, Any], assumptions: list[str]
) -> tuple[float | None, dict[str, Any]]:
    if facility.get("user_sec_value") is None or facility.get("production_quantity") is None:
        return None, {
            "explanation": (
                "No user energy and no complete user-provided SEC path "
                "(needs production quantity, SEC value, SEC basis, and SEC energy unit)."
            )
        }

    sec_unit = EnergyUnit(facility["user_sec_energy_unit"])
    sec_mwh = energy_to_mwh(float(facility["user_sec_value"]), sec_unit)
    production = float(facility["production_quantity"])
    basis = SecBasis(facility["user_sec_basis"])
    if basis == SecBasis.per_1000_units:
        monthly = (production / 1000.0) * sec_mwh
        formula = "monthly_energy_MWh = (monthly_production / 1000) × SEC_in_MWh_per_1000_units"
    else:
        monthly = production * sec_mwh
        formula = "monthly_energy_MWh = monthly_production × SEC_in_MWh_per_production_unit"

    assumptions.append(
        "SEC value was supplied by the user and is classified as user_provided, not as an official industry benchmark."
    )
    return monthly, {
        "method": "user_provided_sec",
        "classification": DataClassification.user_provided.value,
        "source_name": "User-provided specific energy consumption",
        "formula": formula,
        "intermediate_values": {
            "production_quantity": production,
            "production_unit": facility.get("production_unit"),
            "sec_input": facility["user_sec_value"],
            "sec_energy_unit": sec_unit.value,
            "sec_mwh": sec_mwh,
            "sec_basis": basis.value,
        },
        "explanation": "Monthly energy uses the user-provided SEC and monthly production (priority 3: user estimate, not official SEC).",
        "benchmark": {
            "kind": "user_provided_sec",
            "label": "User-provided SEC (not an official BEE/Zerowatt record)",
            "value": facility["user_sec_value"],
            "energy_unit": sec_unit.value,
            "basis": basis.value,
            "data_classification": DataClassification.user_provided.value,
        },
        "limitations": [
            "This SEC was not loaded from a verified official publication in Phase 1.",
            "A sector average does not necessarily apply to this specific plant.",
        ],
    }


def _monthly_operating_hours(facility: dict[str, Any]) -> float | None:
    hours = facility.get("operating_hours_per_day")
    days = facility.get("operating_days_per_month")
    if hours is None or days is None:
        return None
    return float(hours) * float(days)


def _inputs_used(facility: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "known_monthly_energy",
        "known_monthly_energy_unit",
        "monthly_energy_classification",
        "known_annual_energy",
        "known_annual_energy_unit",
        "annual_energy_classification",
        "operating_hours_per_day",
        "operating_days_per_month",
        "production_quantity",
        "production_unit",
        "user_sec_value",
        "user_sec_basis",
        "user_sec_energy_unit",
        "known_peak_power",
        "known_peak_power_unit",
        "facility_type",
    ]
    return {key: facility.get(key) for key in keys}
