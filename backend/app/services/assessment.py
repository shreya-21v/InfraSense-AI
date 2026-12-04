import json
import math
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.clients.energy_atlas import EnergyAtlasClient
from app.clients.overpass import OSM_DISTANCE_BASIS, OSM_DISTANCE_BASIS_NOTE
from app.clients.overpass import OverpassClient
from app.config import get_settings
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.services.energy import estimate_energy
from app.services.energy_forecasting import predict_monthly_energy
from app.services.grid_screening import build_grid_screening, grid_screening_not_recorded
from app.services.grid_proximity import analyze_grid_proximity, grid_proximity_not_recorded
from app.services.land_suitability import analyze_land_suitability, land_suitability_not_recorded
from app.services.screening import PRELIMINARY_SCREENING_DISCLAIMER, run_screening
from app.services.infrastructure_cost import estimate_infrastructure_cost
from app.services.renewable import screen_renewables
from app.schemas.phase8 import InfrastructureCostInput, SolarScreenInput


def facility_to_dict(facility: Facility) -> dict[str, Any]:
    return {
        column.name: getattr(facility, column.name) for column in facility.__table__.columns
    }


def create_assessment(
    db: Session,
    facility: Facility,
    radius_m: int | None = None,
    overpass: OverpassClient | None = None,
    atlas: EnergyAtlasClient | None = None,
    infrastructure_cost_input: InfrastructureCostInput | None = None,
    solar_screen_input: SolarScreenInput | None = None,
) -> Assessment:
    settings = get_settings()
    radius = radius_m or settings.overpass_default_radius_m
    overpass = overpass or OverpassClient()
    atlas = atlas or EnergyAtlasClient()

    payload = facility_to_dict(facility)
    facility_snapshot = _build_facility_snapshot(payload)
    energy = estimate_energy(payload)
    # Store any genuine model result in the assessment snapshot. Historical
    # reports read this value; they never load a newer model artifact.
    energy["ml_forecast"] = predict_monthly_energy(payload)
    infrastructure_cost = estimate_infrastructure_cost(infrastructure_cost_input)
    renewable = screen_renewables(
        solar_screen_input,
        (energy.get("monthly_energy_mwh") if energy.get("available") else None),
        facility_type=payload.get("facility_type"),
        latitude=payload.get("latitude"), longitude=payload.get("longitude"),
    )
    infrastructure = overpass.nearby_power_features(facility.latitude, facility.longitude, radius)
    grid_proximity = analyze_grid_proximity(
        db,
        facility.latitude,
        facility.longitude,
        settings.grid_asset_search_radius_km,
    ).model_dump(mode="json")
    grid_screening = build_grid_screening(
        db,
        payload,
        energy,
        infrastructure,
        grid_proximity,
    ).model_dump(mode="json")
    land_suitability = analyze_land_suitability(
        facility.latitude,
        facility.longitude,
        site_context_provider=overpass,
        road_radius_m=settings.land_suitability_road_radius_m,
    )
    state_slug = _state_slug(facility.state)
    grid_context = atlas.summary(state_slug=state_slug)
    screening = run_screening(
        facility=payload,
        energy=energy,
        infrastructure=infrastructure,
        grid_context=grid_context,
    )

    record = Assessment(
        facility_id=facility.id,
        search_radius_m=radius,
        energy_result_json=json.dumps(energy),
        screening_result_json=json.dumps(screening),
        infrastructure_json=json.dumps(infrastructure),
        grid_context_json=json.dumps(grid_context),
        land_suitability_json=json.dumps(land_suitability),
        grid_proximity_json=json.dumps(grid_proximity),
        grid_screening_json=json.dumps(grid_screening),
        facility_snapshot_json=json.dumps(facility_snapshot),
        infrastructure_cost_json=json.dumps(infrastructure_cost),
        renewable_assessment_json=json.dumps(renewable),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def assessment_to_response(record: Assessment, facility: Facility | None = None) -> dict[str, Any]:
    """Serialize persisted assessment snapshots; facility is accepted for legacy callers only."""
    facility_snapshot = _facility_snapshot_for_response(
        getattr(record, "facility_snapshot_json", None)
    )
    grid_screening = (
        json.loads(record.grid_screening_json)
        if getattr(record, "grid_screening_json", None)
        else grid_screening_not_recorded().model_dump(mode="json")
    )
    osm_observations = grid_screening.get("osm_infrastructure_observations")
    if isinstance(osm_observations, dict):
        grid_screening["osm_infrastructure_observations"] = _annotate_osm_distance_basis(osm_observations)

    return {
        "id": record.id,
        "facility_id": record.facility_id,
        "created_at": record.created_at,
        "search_radius_m": record.search_radius_m,
        # A live Facility row must never be substituted for a missing historical snapshot.
        "facility": facility_snapshot["profile"],
        "facility_snapshot": facility_snapshot,
        "energy": json.loads(record.energy_result_json),
        "infrastructure_cost": _snapshot_json(getattr(record, "infrastructure_cost_json", None), "infrastructure_cost"),
        "renewable_assessment": _snapshot_json(getattr(record, "renewable_assessment_json", None), "renewable_assessment"),
        "infrastructure": _annotate_osm_distance_basis(json.loads(record.infrastructure_json)),
        "grid_context": json.loads(record.grid_context_json),
        "grid_proximity": (
            json.loads(record.grid_proximity_json)
            if getattr(record, "grid_proximity_json", None)
            else grid_proximity_not_recorded()
        ),
        "grid_screening": grid_screening,
        "land_suitability": (
            json.loads(record.land_suitability_json)
            if getattr(record, "land_suitability_json", None)
            else land_suitability_not_recorded()
        ),
        "screening": _screening_for_response(json.loads(record.screening_result_json)),
    }


def _snapshot_json(raw: str | None, kind: str) -> dict[str, Any]:
    if not raw:
        return {"schema_version": "1.0", "status": "not_recorded", "available": False,
                "missing_information": [f"{kind.replace('_', ' ')} was not recorded for this historical assessment."],
                "limitations": ["Historical assessment values are not recalculated from current inputs."]}
    try:
        value = json.loads(raw, parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)))
        if not isinstance(value, dict) or _contains_non_finite(value):
            raise ValueError("snapshot is not finite JSON")
        return value
    except (json.JSONDecodeError, TypeError, ValueError):
        return {"schema_version": "1.0", "status": "unavailable", "available": False,
                "missing_information": [f"Saved {kind.replace('_', ' ')} snapshot is malformed."], "limitations": []}


def _contains_non_finite(value: Any) -> bool:
    if isinstance(value, float):
        return not math.isfinite(value)
    if isinstance(value, dict):
        return any(_contains_non_finite(child) for child in value.values())
    if isinstance(value, list):
        return any(_contains_non_finite(child) for child in value)
    return False


FACILITY_SNAPSHOT_SCHEMA_VERSION = "1.0"
FACILITY_SNAPSHOT_NOT_RECORDED = (
    "No facility profile snapshot was recorded for this assessment. "
    "The current facility record is not used to reconstruct historical values."
)


def _build_facility_snapshot(facility_payload: dict[str, Any]) -> dict[str, Any]:
    profile = {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in facility_payload.items()
    }
    return {
        "schema_version": FACILITY_SNAPSHOT_SCHEMA_VERSION,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "profile": profile,
    }


def _facility_snapshot_for_response(snapshot_json: str | None) -> dict[str, Any]:
    if not snapshot_json:
        return {
            "status": "not_recorded",
            "schema_version": None,
            "captured_at": None,
            "profile": None,
            "message": FACILITY_SNAPSHOT_NOT_RECORDED,
        }

    try:
        snapshot = json.loads(snapshot_json)
        profile = snapshot.get("profile")
        captured_at = snapshot.get("captured_at")
        schema_version = snapshot.get("schema_version")
        if not isinstance(profile, dict) or not isinstance(captured_at, str):
            raise ValueError("Facility snapshot is missing required fields.")
    except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
        return {
            "status": "unavailable",
            "schema_version": None,
            "captured_at": None,
            "profile": None,
            "message": "The stored facility profile snapshot is malformed and cannot be displayed.",
        }

    return {
        "status": "recorded",
        "schema_version": schema_version,
        "captured_at": captured_at,
        "profile": profile,
        "message": None,
    }


def _screening_for_response(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Apply current display wording to a copy; persisted historical JSON remains untouched."""
    result = dict(snapshot)
    if result.get("category") == "positive_preliminary_indicators":
        result["category_label"] = "Preliminary screening signals present"
    result["disclaimer"] = PRELIMINARY_SCREENING_DISCLAIMER
    result["distance_type_note"] = (
        "For OSM ways and relations: straight-line geodesic distance to the Overpass bounding-box center. "
        "For OSM nodes: straight-line geodesic distance to the OSM node coordinate. "
        "It is not a nearest-boundary or electrical-equipment distance, a road distance, or a measure of electrical connectivity."
    )
    return result


def _annotate_osm_distance_basis(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Clarify legacy generic distance metadata in the response copy only."""
    result = dict(snapshot)
    result["distance_basis"] = OSM_DISTANCE_BASIS
    result["distance_basis_note"] = OSM_DISTANCE_BASIS_NOTE

    def annotate(feature: Any) -> Any:
        if not isinstance(feature, dict):
            return feature
        item = dict(feature)
        expected_basis = "osm_node_coordinate" if item.get("osm_type") == "node" else "overpass_bbox_center"
        if item.get("distance_basis") not in {"osm_node_coordinate", "overpass_bbox_center"}:
            item["distance_basis"] = expected_basis
        return item

    result["features"] = [annotate(feature) for feature in result.get("features", [])]
    nearest = result.get("nearest_by_category")
    if isinstance(nearest, dict):
        result["nearest_by_category"] = {key: annotate(value) for key, value in nearest.items()}
    return result


def _state_slug(state: str | None) -> str | None:
    if not state:
        return None
    return state.strip().lower().replace(" ", "-")
