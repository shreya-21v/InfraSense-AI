import json
import math
import json
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.models.grid_asset import GridAsset, GridAssetObservation
from app.schemas.grid_asset import GridAssetCategory, GridAssetRead, GridAssetVerificationStatus
from app.schemas.grid_proximity import (
    GridAssetCoordinateCoverage,
    GridAssetFieldCoverage,
    GridAssetMissingMetadataCounts,
    GridAssetObservationCoverage,
    GridAssetRegistrySummary,
    GridProximityAssetRead,
    GridProximityResponse,
)
from app.services.geo import geodesic_distance_m

LIMITATIONS = [
    "Straight-line geodesic distance does not establish electrical connectivity.",
    "Nearby registered assets do not establish available transformer capacity, power availability, or connection approval.",
    "OSM features and CEA regional statistics are not treated as registered assets in this assessment.",
    "Coordinates and verification labels reflect registry records and may be incomplete or conflicting.",
]


def grid_proximity_not_recorded() -> dict:
    return {
        "status": "not_recorded",
        "classification": "insufficient_data",
        "classification_basis": "This assessment predates registered-grid proximity snapshots.",
        "search_radius_km": None,
        "total_assets": 0,
        "coordinate_valid_asset_count": 0,
        "closest_asset_distance_km": None,
        "closest_asset_category": None,
        "assets_by_category": {},
        "limitations": list(LIMITATIONS),
    }

_VERIFICATION_EXPLANATIONS = {
    "verified_official": "The normalized registry record is marked verified_official.",
    "authorized_unverified": "The source is authorized, but this record is not independently verified.",
    "community_mapped_unverified": "The record is community-mapped and unverified.",
    "pending_verification": "The record is pending verification.",
    "conflicting_records": "Source observations conflict; no observation is selected as authoritative.",
    "missing_information": "The record is marked as missing required information.",
}

_OBSERVATION_FIELDS = (
    "observed_name", "observed_category", "observed_state", "observed_district", "observed_city",
    "observed_owner_utility", "observed_latitude", "observed_longitude", "observed_voltage_level",
    "observed_transformer_rating_mva", "observed_operational_status",
)


def _valid_coordinates(latitude: object, longitude: object) -> bool:
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        return False
    try:
        lat, lon = float(latitude), float(longitude)
        return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
    except (TypeError, ValueError, OverflowError):
        return False


def fetch_coordinate_valid_grid_assets(db: Session) -> tuple[list[GridAsset], int]:
    """Return registered assets with usable WGS84 coordinate pairs and total count."""
    assets = db.query(GridAsset).options(selectinload(GridAsset.observations)).order_by(GridAsset.id).all()
    valid = [asset for asset in assets if _valid_coordinates(asset.latitude, asset.longitude)]
    return valid, len(assets)


def _observation_conflict_detected(asset: GridAssetRead | GridAsset) -> bool:
    status = getattr(asset.verification_status, "value", asset.verification_status)
    if status == GridAssetVerificationStatus.conflicting_records.value:
        return True
    for field in _OBSERVATION_FIELDS:
        values = {
            json.dumps(getattr(observation, field), sort_keys=True, default=str)
            for observation in asset.observations
            if getattr(observation, field) is not None
        }
        if len(values) > 1:
            return True
    return False


def _asset_read(
    asset: GridAsset,
    distance_m: float,
    query_latitude: float | None = None,
    query_longitude: float | None = None,
) -> GridProximityAssetRead:
    normalized = GridAssetRead.model_validate(asset)
    lineage_status, coordinate_observation = _coordinate_lineage(normalized)
    conflict = _observation_conflict_detected(normalized)
    notes = list(normalized.data_quality_notes)
    confidence = _VERIFICATION_EXPLANATIONS.get(
        normalized.verification_status.value,
        "Verification status is unknown.",
    )
    if conflict and normalized.verification_status.value != "conflicting_records":
        confidence = "Source observations disagree; the stored normalized values are shown without choosing an observation as authoritative."
    last_observation = max(
        (observation.retrieved_at for observation in normalized.observations),
        default=None,
    )

    from app.services.grid_asset_geometry import calculate_supplementary_grid_asset_distance, resolve_grid_asset_geometry

    if query_latitude is not None and query_longitude is not None:
        geom_info = calculate_supplementary_grid_asset_distance(
            query_latitude, query_longitude, normalized
        )
    else:
        g_status, g_obs, _, g_reason = resolve_grid_asset_geometry(normalized)
        geom_info = {
            "geometry_source_observation_id": normalized.geometry_source_observation_id,
            "geometry_lineage_status": g_status,
            "geometry_type": getattr(g_obs, "geometry_type", None) if g_obs else None,
            "geometry_origin": getattr(g_obs, "geometry_origin", None) if g_obs else None,
            "geometry_role": getattr(g_obs, "geometry_role", None) if g_obs else None,
            "geometry_crs": getattr(g_obs, "geometry_crs", None) if g_obs else None,
            "geometry_validation_status": getattr(g_obs, "geometry_validation_status", "unavailable") if g_obs else "unavailable",
            "geometry_validation_issues": [g_reason] if g_reason else [],
            "geometry_verification_status": getattr(g_obs, "geometry_verification_status", None) if g_obs else None,
            "geometry_verification_method": getattr(g_obs, "geometry_verification_method", None) if g_obs else None,
            "geometry_verification_reference": getattr(g_obs, "geometry_verification_reference", None) if g_obs else None,
            "geometry_verified_at": getattr(g_obs, "geometry_verified_at", None) if g_obs else None,
            "geometry_accuracy_m": getattr(g_obs, "geometry_accuracy_m", None) if g_obs else None,
            "geometry_distance_m": None,
            "geometry_distance_km": None,
            "geometry_distance_methodology": None,
            "geometry_nearest_point": None,
            "geometry_is_contained": None,
            "geometry_distance_to_boundary_m": None,
            "geometry_unavailable_reason": g_reason,
        }

    return GridProximityAssetRead(
        asset_id=normalized.id,
        name=normalized.name,
        category=normalized.category,
        state=normalized.state,
        district=normalized.district,
        city=normalized.city,
        owner_utility=normalized.owner_utility,
        latitude=normalized.latitude,
        longitude=normalized.longitude,
        voltage_level=normalized.voltage_level,
        transformer_rating_mva=normalized.transformer_rating_mva,
        operational_status=normalized.operational_status,
        verification_status=normalized.verification_status,
        observation_conflict_detected=conflict,
        confidence_summary=confidence,
        source_provider=normalized.source_provider,
        source_reference=normalized.source_reference,
        source_publication_date=normalized.source_publication_date,
        source_as_of_date=normalized.source_as_of_date,
        coordinate_source_observation_id=normalized.coordinate_source_observation_id,
        coordinate_lineage_status=lineage_status,
        coordinate_origin=coordinate_observation.coordinate_origin if coordinate_observation else None,
        coordinate_role=coordinate_role if coordinate_observation and (coordinate_role := coordinate_observation.coordinate_role) else None,
        coordinate_crs=coordinate_observation.coordinate_crs if coordinate_observation else None,
        coordinate_accuracy_m=coordinate_observation.coordinate_accuracy_m if coordinate_observation else None,
        coordinate_accuracy_method=coordinate_observation.coordinate_accuracy_method if coordinate_observation else None,
        coordinate_verification_status=(
            coordinate_observation.coordinate_verification_status if coordinate_observation else None
        ),
        coordinate_verification_method=(
            coordinate_observation.coordinate_verification_method if coordinate_observation else None
        ),
        coordinate_verification_reference=(
            coordinate_observation.coordinate_verification_reference if coordinate_observation else None
        ),
        coordinate_verified_at=coordinate_observation.coordinate_verified_at if coordinate_observation else None,
        geometry_source_observation_id=geom_info.get("geometry_source_observation_id"),
        geometry_lineage_status=geom_info.get("geometry_lineage_status", "not_recorded"),
        geometry_type=geom_info.get("geometry_type"),
        geometry_origin=geom_info.get("geometry_origin"),
        geometry_role=geom_info.get("geometry_role"),
        geometry_crs=geom_info.get("geometry_crs"),
        geometry_validation_status=geom_info.get("geometry_validation_status"),
        geometry_validation_issues=geom_info.get("geometry_validation_issues") or [],
        geometry_verification_status=geom_info.get("geometry_verification_status"),
        geometry_verification_method=geom_info.get("geometry_verification_method"),
        geometry_verification_reference=geom_info.get("geometry_verification_reference"),
        geometry_verified_at=geom_info.get("geometry_verified_at"),
        geometry_accuracy_m=geom_info.get("geometry_accuracy_m"),
        geometry_distance_m=geom_info.get("geometry_distance_m"),
        geometry_distance_km=geom_info.get("geometry_distance_km"),
        geometry_distance_methodology=geom_info.get("geometry_distance_methodology"),
        geometry_nearest_point=geom_info.get("geometry_nearest_point"),
        geometry_is_contained=geom_info.get("geometry_is_contained"),
        geometry_distance_to_boundary_m=geom_info.get("geometry_distance_to_boundary_m"),
        geometry_unavailable_reason=geom_info.get("geometry_unavailable_reason"),
        imported_at=normalized.imported_at,
        last_observation_at=last_observation,
        distance_km=round(distance_m / 1000, 3),
        data_quality_notes=notes,
        source_observations=normalized.observations,
    )


def _coordinate_lineage(asset: GridAssetRead) -> tuple[str, Any | None]:
    observation_id = asset.coordinate_source_observation_id
    if not observation_id:
        return "not_recorded", None
    observation = next(
        (item for item in asset.observations if item.id == observation_id and item.asset_id == asset.id),
        None,
    )
    if observation is None or not _valid_coordinates(observation.observed_latitude, observation.observed_longitude):
        return "unresolved", None
    same_point = (
        float(observation.observed_latitude) == float(asset.latitude)
        and float(observation.observed_longitude) == float(asset.longitude)
    )
    return ("resolved" if same_point else "coordinates_mismatch"), observation


def _coordinate_evidence_quality(lineage_status: str, observation: Any | None) -> str:
    if lineage_status == "coordinates_mismatch":
        return "conflicting_evidence"
    if lineage_status != "resolved" or observation is None:
        return "not_recorded" if lineage_status == "not_recorded" else "conflicting_evidence"
    status = observation.coordinate_verification_status
    role = observation.coordinate_role
    if status == "conflicting_evidence":
        return "conflicting_evidence"
    if status == "insufficient_location_evidence":
        return "insufficient_location_evidence"
    if status == "verified_exact" and role == "asset_point":
        return "verified_exact"
    if role == "representative_point":
        return "representative_point"
    if status == "verified_approximate":
        return "verified_approximate"
    return "unverified"


def classify_proximity(distance_km: float | None, radius_km: float, *, has_coordinates: bool) -> str:
    if not has_coordinates:
        return "insufficient_data"
    if distance_km is None or distance_km > radius_km:
        return "outside_search_radius"
    if distance_km <= 5:
        return "very_close"
    if distance_km <= 10:
        return "nearby"
    if distance_km <= 25:
        return "moderate_distance"
    return "beyond_25_km"


def analyze_grid_proximity(
    db: Session,
    latitude: float,
    longitude: float,
    radius_km: float,
) -> GridProximityResponse:
    """Screen registered assets by coordinate distance only; make no connectivity claims."""
    if not _valid_coordinates(latitude, longitude):
        raise ValueError("Facility coordinates must be finite valid WGS84 values.")
    if isinstance(radius_km, bool) or not math.isfinite(float(radius_km)) or not 1 <= float(radius_km) <= 100:
        raise ValueError("Search radius must be between 1 and 100 km.")

    valid_assets, _total = fetch_coordinate_valid_grid_assets(db)
    distances: list[tuple[GridAsset, float]] = []
    by_category: dict[str, list[GridProximityAssetRead]] = defaultdict(list)
    for asset in valid_assets:
        try:
            distance_m = geodesic_distance_m(latitude, longitude, asset.latitude, asset.longitude)
        except ValueError:
            continue
        distances.append((asset, distance_m))
        if distance_m <= float(radius_km) * 1000:
            by_category[asset.category].append(
                _asset_read(asset, distance_m, query_latitude=latitude, query_longitude=longitude)
            )

    for items in by_category.values():
        items.sort(key=lambda item: (item.distance_km, item.asset_id))

    closest = min(distances, key=lambda item: item[1], default=None)
    closest_km = closest[1] / 1000 if closest else None
    closest_lineage = _coordinate_lineage(GridAssetRead.model_validate(closest[0])) if closest else ("not_recorded", None)
    coordinate_quality = (
        _coordinate_evidence_quality(*closest_lineage) if closest else "no_coordinate_valid_assets"
    )
    classification = classify_proximity(closest_km, float(radius_km), has_coordinates=bool(valid_assets))

    from app.services.grid_asset_geometry import calculate_supplementary_grid_asset_distance
    nearest_geom_info = (
        calculate_supplementary_grid_asset_distance(latitude, longitude, closest[0])
        if closest
        else {}
    )

    return GridProximityResponse(
        search_location={"latitude": float(latitude), "longitude": float(longitude)},
        search_radius_km=float(radius_km),
        status="evaluated" if valid_assets else "insufficient_data",
        classification=classification,
        classification_basis=(
            "Nearest coordinate-valid registered asset; WGS84 straight-line geodesic distance. "
            "Coordinate evidence quality is reported separately and does not establish connectivity."
        ),
        total_assets=sum(len(items) for items in by_category.values()),
        coordinate_valid_asset_count=len(valid_assets),
        closest_asset_distance_km=round(closest_km, 3) if closest_km is not None else None,
        closest_asset_category=closest[0].category if closest else None,
        coordinate_evidence_quality=coordinate_quality,
        nearest_coordinate_role=(closest_lineage[1].coordinate_role if closest_lineage[1] else None),
        nearest_coordinate_verification_status=(
            closest_lineage[1].coordinate_verification_status if closest_lineage[1] else None
        ),
        nearest_geometry_type=nearest_geom_info.get("geometry_type"),
        nearest_geometry_distance_km=nearest_geom_info.get("geometry_distance_km"),
        nearest_geometry_is_contained=nearest_geom_info.get("geometry_is_contained"),
        nearest_geometry_validation_status=nearest_geom_info.get("geometry_validation_status"),
        assets_by_category=dict(by_category),
        limitations=list(LIMITATIONS),
    )


def summarize_grid_assets(db: Session) -> GridAssetRegistrySummary:
    all_assets = db.query(GridAsset).options(selectinload(GridAsset.observations)).all()
    normalized_provider = func.nullif(func.trim(GridAssetObservation.source_provider), "")
    observation_provider_rows = (
        db.query(normalized_provider, func.count(GridAssetObservation.id))
        .group_by(normalized_provider)
        .all()
    )
    total = len(all_assets)
    valid_coordinates = 0
    missing_coordinates = 0
    invalid_coordinates = 0
    categories = Counter()
    verification_statuses = {
        status.value: 0 for status in GridAssetVerificationStatus
    }
    verification_statuses["unknown"] = 0
    observation_providers = Counter({
        (provider or "(missing)"): int(count)
        for provider, count in observation_provider_rows
    })
    total_observations = sum(observation_providers.values())
    assets_with_multiple_observations = 0
    conflicts = 0
    missing_voltage = 0
    missing_provider = 0
    missing_reference = 0
    missing_source_information = 0
    missing_publication_date = 0
    missing_name = 0
    incomplete = 0
    assets_with_geometry = 0
    geom_types = Counter()
    geom_val_statuses = Counter()
    geom_ver_statuses = Counter()
    for asset in all_assets:
        category = str(getattr(asset.category, "value", asset.category) or "").strip()
        if category in {item.value for item in GridAssetCategory}:
            categories[category] += 1
        else:
            categories["other_or_unknown"] += 1

        if _valid_coordinates(asset.latitude, asset.longitude):
            valid_coordinates += 1
        elif asset.latitude is None or asset.longitude is None:
            missing_coordinates += 1
        else:
            invalid_coordinates += 1

        raw_status = str(getattr(asset.verification_status, "value", asset.verification_status) or "").strip()
        if raw_status in verification_statuses and raw_status != "unknown":
            verification_statuses[raw_status] += 1
        else:
            verification_statuses["unknown"] += 1

        has_voltage = bool((asset.voltage_level or "").strip())
        has_provider = bool((asset.source_provider or "").strip())
        has_reference = bool((asset.source_reference or "").strip())
        has_name = bool((asset.name or "").strip())
        missing_voltage += not has_voltage
        missing_provider += not has_provider
        missing_reference += not has_reference
        missing_source_information += not (has_provider or has_reference)
        missing_publication_date += asset.source_publication_date is None
        missing_name += not has_name
        conflicts += _observation_conflict_detected(asset)
        observations = asset.observations or []
        assets_with_multiple_observations += len(observations) > 1
        incomplete += (
            raw_status == "missing_information"
            or not _valid_coordinates(asset.latitude, asset.longitude)
            or not has_name
        )

        from app.services.grid_asset_geometry import resolve_grid_asset_geometry
        g_status, g_obs, _, _ = resolve_grid_asset_geometry(asset)
        if g_status == "resolved" and g_obs is not None:
            assets_with_geometry += 1
            geom_types[str(getattr(g_obs, "geometry_type", "Unknown") or "Unknown")] += 1
            geom_val_statuses[str(getattr(g_obs, "geometry_validation_status", "valid") or "valid")] += 1
            geom_ver_statuses[str(getattr(g_obs, "geometry_verification_status", "unverified") or "unverified")] += 1

    denominator = total

    def field_coverage(missing_count: int) -> GridAssetFieldCoverage:
        present_count = denominator - missing_count
        return GridAssetFieldCoverage(
            present_count=present_count,
            missing_count=missing_count,
            denominator=denominator,
            percentage=round(present_count * 100 / denominator, 2) if denominator else None,
        )

    verified = verification_statuses[GridAssetVerificationStatus.verified_official.value]
    return GridAssetRegistrySummary(
        total_registered_assets=total,
        substation_count=categories[GridAssetCategory.substation.value],
        transformer_count=categories[GridAssetCategory.power_transformer.value],
        assets_with_valid_coordinates=valid_coordinates,
        verified_assets=verified,
        # Preserve the legacy aggregate for existing consumers. The explicit
        # status counts distinguish unknown values from known unverified states.
        unverified_assets=total - verified,
        conflicting_assets=conflicts,
        incomplete_assets=incomplete,
        transmission_line_count=categories[GridAssetCategory.transmission_line.value],
        distribution_feeder_count=categories[GridAssetCategory.distribution_feeder.value],
        other_or_unknown_category_count=categories["other_or_unknown"] + categories[GridAssetCategory.other_grid_asset.value],
        coordinate_coverage=GridAssetCoordinateCoverage(
            valid_count=valid_coordinates,
            missing_count=missing_coordinates,
            invalid_count=invalid_coordinates,
            denominator=denominator,
            percentage=round(valid_coordinates * 100 / denominator, 2) if denominator else None,
        ),
        voltage_coverage=field_coverage(missing_voltage),
        source_provider_coverage=field_coverage(missing_provider),
        source_reference_coverage=field_coverage(missing_reference),
        source_information_coverage=field_coverage(missing_source_information),
        source_publication_date_coverage=field_coverage(missing_publication_date),
        asset_name_coverage=field_coverage(missing_name),
        verification_status_counts=verification_statuses,
        unknown_verification_status_count=verification_statuses["unknown"],
        observation_coverage=GridAssetObservationCoverage(
            total_observations=total_observations,
            counts_by_source_provider=dict(sorted(observation_providers.items())),
            assets_with_multiple_observations=assets_with_multiple_observations,
            assets_with_conflicting_observations=conflicts,
        ),
        missing_metadata_counts=GridAssetMissingMetadataCounts(
            coordinates=missing_coordinates + invalid_coordinates,
            voltage=missing_voltage,
            source_provider=missing_provider,
            source_reference=missing_reference,
            source_information=missing_source_information,
            source_publication_date=missing_publication_date,
            asset_name=missing_name,
        ),
        assets_with_geometry=assets_with_geometry,
        geometry_coverage=field_coverage(total - assets_with_geometry),
        geometry_type_counts=dict(geom_types),
        geometry_validation_status_counts=dict(geom_val_statuses),
        geometry_verification_status_counts=dict(geom_ver_statuses),
    )
