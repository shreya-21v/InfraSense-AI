from typing import Any

from app.schemas.common import ScreeningCategory

DISALLOWED_CLAIMS = (
    "confirmed spare capacity",
    "available electricity connection",
    "legal clearance",
    "official approval",
    "official engineering approval",
    "utility approval",
)

SITE_CAPACITY_MESSAGE = (
    "Site-specific spare grid capacity, connection availability, fault level, and utility "
    "approval could not be evaluated. No authoritative evidence for those facts was supplied. "
    "A qualified electrical engineer and the relevant DISCOM/utility must verify them."
)
PRELIMINARY_SCREENING_DISCLAIMER = (
    "These results indicate preliminary geographic and energy screening signals only. "
    "They do not establish grid feasibility, electrical connectivity, spare capacity, or utility approval."
)


def run_screening(
    *,
    facility: dict[str, Any],
    energy: dict[str, Any],
    infrastructure: dict[str, Any],
    grid_context: dict[str, Any],
) -> dict[str, Any]:
    rules: list[dict[str, Any]] = []

    rules.append(_rule_coordinates(facility))
    rules.append(_rule_infrastructure_availability(infrastructure))
    rules.append(_rule_nearest_substation(infrastructure))
    rules.append(_rule_voltage_evidence(infrastructure))
    rules.append(_rule_energy(energy))
    rules.append(_rule_peak(energy))
    rules.append(_rule_site_capacity())
    rules.append(_rule_grid_context_not_capacity(grid_context))

    category, category_reason = _select_category(rules, infrastructure, energy)
    next_steps = [
        "Ask the local distribution company (DISCOM) or transmission utility about connection feasibility and spare capacity at the relevant substation.",
        "Commission a qualified electrical engineer for load flow, short-circuit, and connection-design studies.",
        "Do not treat this screening as an official approval or as proof of an available connection.",
    ]
    if not energy.get("available"):
        next_steps.insert(
            0,
            "Provide measured monthly or annual energy, or production plus a documented SEC, so energy need can be estimated.",
        )
    if not infrastructure.get("available"):
        next_steps.insert(
            0,
            "Retry infrastructure lookup or inspect official utility maps; OpenStreetMap coverage may be incomplete.",
        )

    result = {
        "category": category.value,
        "category_label": _label(category),
        "category_reason": category_reason,
        "disclaimer": PRELIMINARY_SCREENING_DISCLAIMER,
        "rules": rules,
        "positive_indicators": [r["summary"] for r in rules if r["status"] == "passed" and r.get("positive")],
        "risks_and_uncertainties": _risks(rules, infrastructure, energy),
        "missing_information": [r["missing"] for r in rules if r.get("missing")],
        "recommended_next_steps": next_steps,
        "site_specific_capacity": {
            "evaluated": False,
            "confirmed_spare_capacity": False,
            "official_approval": False,
            "available_connection": False,
            "message": SITE_CAPACITY_MESSAGE,
        },
        "distance_type": "straight_line_geodesic",
        "distance_type_note": (
            "For OSM ways and relations: straight-line geodesic distance to the Overpass bounding-box center. "
            "For OSM nodes: straight-line geodesic distance to the OSM node coordinate. These are not nearest-boundary or electrical-equipment distances, "
            "road distances, or electrical network connectivity."
        ),
    }
    _assert_no_disallowed_claims(result)
    return result


def _label(category: ScreeningCategory) -> str:
    return {
        ScreeningCategory.positive_preliminary_indicators: "Preliminary screening signals present",
        ScreeningCategory.further_technical_investigation_required: "Further technical investigation required",
        ScreeningCategory.insufficient_data: "Insufficient data",
    }[category]


def _rule_coordinates(facility: dict[str, Any]) -> dict[str, Any]:
    lat, lon = facility.get("latitude"), facility.get("longitude")
    ok = lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180
    return {
        "id": "coordinates_valid",
        "title": "Facility coordinates are valid",
        "status": "passed" if ok else "failed",
        "positive": True if ok else False,
        "evidence": {"latitude": lat, "longitude": lon},
        "summary": "Coordinates are within valid WGS84 ranges." if ok else "Coordinates are missing or invalid.",
        "missing": None if ok else "Valid latitude and longitude",
    }


def _rule_infrastructure_availability(infrastructure: dict[str, Any]) -> dict[str, Any]:
    available = bool(infrastructure.get("available"))
    count = len(infrastructure.get("features") or [])
    return {
        "id": "mapped_infrastructure_retrieved",
        "title": "Mapped electricity features retrieved",
        "status": "passed" if available else "not_evaluated",
        "positive": available and count > 0,
        "evidence": {
            "available": available,
            "feature_count": count,
            "source": infrastructure.get("source_name"),
            "error": infrastructure.get("error"),
        },
        "summary": (
            f"{count} mapped OSM power features were retrieved."
            if available
            else "Mapped infrastructure could not be retrieved or none were returned."
        ),
        "missing": None if available else "OpenStreetMap/Overpass infrastructure data",
    }


def _rule_nearest_substation(infrastructure: dict[str, Any]) -> dict[str, Any]:
    features = [
        f
        for f in (infrastructure.get("features") or [])
        if f.get("power_tag") == "substation" and f.get("distance_m") is not None
    ]
    if not features:
        return {
            "id": "nearest_mapped_substation",
            "title": "Distance to nearest mapped substation",
            "status": "not_evaluated",
            "positive": False,
            "evidence": {},
            "summary": "No mapped substations with a computable distance were available.",
            "missing": "Mapped substation locations",
            "distance_type": "straight_line_geodesic",
        }
    nearest = min(features, key=lambda f: f["distance_m"])
    km = nearest["distance_m"] / 1000.0
    positive = km <= 10.0
    return {
        "id": "nearest_mapped_substation",
        "title": "Distance to nearest mapped substation",
        "status": "passed" if positive else "failed",
        "positive": positive,
        "evidence": {
            "osm_id": nearest.get("osm_id"),
            "name": nearest.get("name"),
            "distance_m": nearest["distance_m"],
            "distance_km": round(km, 3),
            "distance_type": "straight_line_geodesic",
        },
        "summary": (
            f"Nearest mapped substation is {km:.2f} km away (straight-line geodesic). "
            "This is not proof of an electrical connection."
        ),
        "missing": None,
        "distance_type": "straight_line_geodesic",
    }


def _rule_voltage_evidence(infrastructure: dict[str, Any]) -> dict[str, Any]:
    with_v = [f for f in (infrastructure.get("features") or []) if f.get("voltage_kv")]
    if not with_v:
        return {
            "id": "voltage_tags",
            "title": "Voltage information on mapped features",
            "status": "not_evaluated",
            "positive": False,
            "evidence": {},
            "summary": "No parseable voltage tags were found. Voltage alone would not prove connection feasibility.",
            "missing": "Voltage tags on nearby mapped features",
        }
    return {
        "id": "voltage_tags",
        "title": "Voltage information on mapped features",
        "status": "passed",
        "positive": True,
        "evidence": {"features_with_voltage": len(with_v)},
        "summary": f"{len(with_v)} mapped feature(s) include parseable voltage tags. Tags can be wrong or outdated.",
        "missing": None,
    }


def _rule_energy(energy: dict[str, Any]) -> dict[str, Any]:
    available = bool(energy.get("available"))
    monthly_mwh = energy.get("monthly_energy_mwh")
    meaningful = available and monthly_mwh is not None and monthly_mwh > 0
    zero_recorded = available and monthly_mwh == 0
    return {
        "id": "energy_estimate",
        "title": "Energy requirement estimate",
        "status": "passed" if meaningful else "not_evaluated",
        "positive": meaningful,
        "evidence": {
            "method": energy.get("method"),
            "monthly_energy_mwh": monthly_mwh,
            "requirement_interpretation": energy.get("requirement_interpretation"),
        },
        "summary": (
            f"Monthly energy estimate available via {energy.get('method')}."
            if meaningful
            else "Zero monthly energy was recorded; a meaningful energy requirement cannot be evaluated from this value."
            if zero_recorded
            else "No defensible energy estimate could be made from the supplied inputs."
        ),
        "missing": (
            None
            if meaningful
            else "Confirm that the site is intentionally zero-load or provide a non-zero energy requirement."
            if zero_recorded
            else "User energy or production + user SEC"
        ),
    }


def _rule_peak(energy: dict[str, Any]) -> dict[str, Any]:
    peak = energy.get("peak") or {}
    ok = bool(peak.get("available"))
    return {
        "id": "peak_demand",
        "title": "Peak demand evidence",
        "status": "passed" if ok else "not_evaluated",
        "positive": ok,
        "evidence": peak,
        "summary": (
            "User-provided peak demand is available."
            if ok
            else "Peak demand is unavailable; it was not inferred from average power."
        ),
        "missing": None if ok else "Measured or design peak demand",
    }


def _rule_site_capacity() -> dict[str, Any]:
    return {
        "id": "site_specific_capacity",
        "title": "Site-specific spare capacity and connection approval",
        "status": "not_evaluated",
        "positive": False,
        "evidence": {"authoritative_capacity_record": False},
        "summary": SITE_CAPACITY_MESSAGE,
        "missing": "Utility statement of spare capacity / connection feasibility for this site",
        "confirmed_spare_capacity": False,
        "official_approval": False,
    }


def _rule_grid_context_not_capacity(grid_context: dict[str, Any]) -> dict[str, Any]:
    available = bool(grid_context.get("available"))
    return {
        "id": "state_or_national_demand_is_not_site_capacity",
        "title": "Regional demand context is not site capacity",
        "status": "passed",
        "positive": False,
        "evidence": {
            "grid_context_available": available,
            "classification": grid_context.get("data_classification"),
        },
        "summary": (
            "If Energy Atlas demand/frequency is present, it is regional/national context only. "
            "It is not evidence of spare capacity at the proposed site."
        ),
        "missing": None,
    }


def _select_category(
    rules: list[dict[str, Any]], infrastructure: dict[str, Any], energy: dict[str, Any]
) -> tuple[ScreeningCategory, str]:
    coord = next(r for r in rules if r["id"] == "coordinates_valid")
    if coord["status"] != "passed":
        return ScreeningCategory.insufficient_data, "Valid coordinates are required before screening can proceed."

    infra_ok = bool(infrastructure.get("available") and infrastructure.get("features"))
    monthly_mwh = energy.get("monthly_energy_mwh")
    energy_ok = bool(energy.get("available") and monthly_mwh is not None and monthly_mwh > 0)
    nearest = next(r for r in rules if r["id"] == "nearest_mapped_substation")
    nearby = nearest["status"] == "passed"

    if not infra_ok and not energy_ok:
        if energy.get("available") and monthly_mwh == 0:
            return (
                ScreeningCategory.insufficient_data,
                "Zero energy was recorded, but a meaningful energy requirement and mapped infrastructure evidence are unavailable.",
            )
        return (
            ScreeningCategory.insufficient_data,
            "Neither mapped infrastructure nor a defensible energy estimate was available.",
        )
    if nearby and energy_ok:
        return (
            ScreeningCategory.positive_preliminary_indicators,
            "A mapped substation is within 10 km (straight-line) and an energy figure exists. "
            "These are preliminary geographic/energy indicators only. Site-specific capacity remains unevaluated.",
        )
    if energy.get("available") and monthly_mwh == 0:
        return (
            ScreeningCategory.further_technical_investigation_required,
            "Zero energy was recorded, so the energy requirement is not evaluated. Confirm an intentional zero-load scenario or provide a non-zero requirement. Site-specific capacity remains unevaluated.",
        )
    return (
        ScreeningCategory.further_technical_investigation_required,
        "Some inputs exist, but mapped proximity and/or energy evidence is incomplete, distant, or only partial. "
        "Site-specific capacity remains unevaluated.",
    )


def _risks(rules: list[dict[str, Any]], infrastructure: dict[str, Any], energy: dict[str, Any]) -> list[str]:
    risks = [
        "Mapped proximity is not electrical connectivity.",
        "OpenStreetMap tags may be missing, outdated, or incorrect.",
        SITE_CAPACITY_MESSAGE,
    ]
    for flag in infrastructure.get("quality_summary", {}).get("flags", []) if infrastructure.get("quality_summary") else []:
        risks.append(f"Infrastructure quality flag: {flag}")
    if energy.get("method") == "user_provided_annual_energy":
        risks.append("Monthly energy was approximated by dividing annual energy by 12.")
    if energy.get("method") == "user_provided_sec":
        risks.append("SEC was user-provided and is not an official imported benchmark in Phase 1.")
    if energy.get("available") and energy.get("monthly_energy_mwh") == 0:
        risks.append("Zero energy is preserved as user input but is not treated as a meaningful energy requirement.")
    return risks


def _assert_no_disallowed_claims(result: dict[str, Any]) -> None:
    blob = str(result).lower()
    for phrase in DISALLOWED_CLAIMS:
        # The phrases may appear inside "could not confirm X" sentences; forbid affirmative claims only.
        forbidden = (
            f"has {phrase}",
            f"confirmed {phrase}",
            f"grants {phrase}",
            f"with {phrase}",
        )
        for item in forbidden:
            if item in blob:
                raise RuntimeError(f"Screening output contained a disallowed claim: {item}")
    if result["site_specific_capacity"]["confirmed_spare_capacity"]:
        raise RuntimeError("Screening must not set confirmed_spare_capacity true.")
    if result["site_specific_capacity"]["official_approval"]:
        raise RuntimeError("Screening must not set official_approval true.")
