from typing import Any

import math

from app.schemas.phase8 import InfrastructureCostInput, quantity_to_rate_unit_multiplier


LIMITATIONS = [
    "Preliminary screening only; this is not a utility quotation, DPR, tender estimate, or confirmed project cost.",
    "No electrical route length, connection point, voltage, sanctioned load, equipment design, land parcel, or site survey is available from OSM proximity.",
    "Taxes, escalation, financing, right-of-way, statutory charges, and owner-specific scope are excluded unless explicitly entered as components.",
]


def estimate_infrastructure_cost(data: InfrastructureCostInput | dict[str, Any] | None) -> dict[str, Any]:
    if data is None:
        data = InfrastructureCostInput()
    elif isinstance(data, dict):
        data = InfrastructureCostInput.model_validate(data)
    components = []
    for item in data.rates:
        multiplier = quantity_to_rate_unit_multiplier(item.component, item.unit, item.rate_unit)
        normalized_quantity = item.quantity * multiplier
        amount = normalized_quantity * item.rate_inr
        components.append({
            **item.model_dump(),
            "quantity_in_rate_units": normalized_quantity,
            "currency": "INR",
            "amount_inr": amount,
            "formula": f"{item.quantity:g} {item.unit} = {normalized_quantity:g} {item.rate_unit} × ₹{item.rate_inr:g}/{item.rate_unit}",
            "estimate_status": "illustrative" if item.rate_basis == "user_assumption" else "benchmark_based",
        })
    subtotal = sum(component["amount_inr"] for component in components) if components else None
    contingency = (
        subtotal * data.contingency_percent / 100
        if subtotal is not None and data.contingency_percent is not None else None
    )
    total = subtotal + (contingency or 0) if subtotal is not None else None
    if total is not None and not math.isfinite(total):
        raise ValueError("Total estimated cost must be finite.")
    missing = []
    supported = {component["component"] for component in components}
    for component, label in [
        ("grid_connection", "Utility connection charges and connection scope"),
        ("line_extension", "Verified electrical route length and line design"),
        ("transformer", "Required transformer rating and supplier quotation"),
        ("substation", "Substation scope and equipment design"),
        ("connection_bay", "Required bay count and voltage class"),
        ("switching_equipment", "Switchgear and protection scope"),
        ("civil_installation", "Site-specific civil and installation quantities"),
        ("land_site_preparation", "Land, access, geotechnical and site-preparation inputs"),
    ]:
        if component not in supported:
            missing.append(label)
    if not components:
        status = "unavailable"
        explanation = "No cost rates and quantities were supplied; no component or total cost is estimated."
    elif missing:
        status = "partial_illustrative" if any(c["estimate_status"] == "illustrative" for c in components) else "partial_benchmark"
        explanation = "The total sums only the explicitly supplied components and excludes unsupported scope. It is not a complete project cost."
    else:
        status = "illustrative" if any(c["estimate_status"] == "illustrative" for c in components) else "benchmark_based"
        explanation = "All listed categories have entered rates, but the result remains preliminary and scope-dependent."
    if data.contingency_percent is not None:
        components.append({
            "component": "contingency", "quantity": data.contingency_percent,
            "unit": "% of entered subtotal", "rate_inr": None, "amount_inr": contingency,
            "currency": "INR", "rate_basis": "user_assumption", "source_name": "User-provided contingency assumption",
            "scope_note": data.contingency_basis, "formula": f"₹{subtotal:g} × {data.contingency_percent:g}%",
            "estimate_status": "illustrative",
        })
    return {
        "schema_version": "1.0", "status": status, "available": subtotal is not None,
        "currency": "INR", "unit": "INR", "component_costs": components,
        "subtotal_inr": subtotal, "total_estimated_cost_inr": total,
        "assumptions": ["Every amount is calculated as entered quantity × entered rate.", "Contingency is applied only when explicitly configured."],
        "missing_information": missing,
        "limitations": LIMITATIONS,
        "uncertainty_explanation": explanation,
    }
