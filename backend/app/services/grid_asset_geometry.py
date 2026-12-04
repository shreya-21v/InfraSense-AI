"""Safe helpers for linking, resolving, and validating registered grid asset geometry."""

from __future__ import annotations

import json
from typing import Any

from app.config import get_settings
from app.models.grid_asset import GridAsset, GridAssetObservation
from app.services.geo import GeometryType, calculate_geometry_distance, normalize_geometry_type, validate_geometry


def link_geometry_source_observation(
    asset: GridAsset,
    observation: GridAssetObservation,
    *,
    max_bytes: int | None = None,
    max_vertices: int | None = None,
) -> None:
    """Link the asset's geometry to an observation belonging to the same asset.

    SQLite cannot add a foreign key from grid_assets back to grid_asset_observations
    without a cyclic table dependency. The nullable soft reference is written through
    this validator and independently checked by proximity readers and API serializers.
    This helper does not alter scalar asset latitude/longitude or persist/commit the session.
    """
    settings = get_settings()
    bytes_limit = max_bytes or settings.grid_asset_max_geometry_bytes
    vertices_limit = max_vertices or settings.grid_asset_max_geometry_vertices

    if observation.asset_id != asset.id:
        raise ValueError("Geometry source observation must belong to the same grid asset.")

    if not observation.geometry_json:
        raise ValueError("Geometry source observation must contain normalized geometry_json.")

    raw_json = str(observation.geometry_json).strip()
    if len(raw_json.encode("utf-8")) > bytes_limit:
        raise ValueError(f"Geometry payload exceeds configured safety limit of {bytes_limit} bytes.")

    crs = (observation.geometry_crs or "").strip().upper()
    if crs != "EPSG:4326":
        raise ValueError("Geometry source observation must explicitly declare EPSG:4326.")

    val_status = (observation.geometry_validation_status or "").strip().lower()
    if val_status != "valid":
        raise ValueError("Geometry source observation must be structurally validated as 'valid'.")

    try:
        geom_dict = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValueError(f"Geometry payload is not valid JSON: {exc}") from exc

    if not isinstance(geom_dict, dict):
        raise ValueError("Geometry payload must be a GeoJSON Geometry object.")

    val_res, _ = validate_geometry(
        geom_dict,
        expected_type=observation.geometry_type,
        allow_repair=False,
    )
    if not val_res.is_valid:
        raise ValueError(f"Geometry structural validation failed: {'; '.join(val_res.issues)}")

    if val_res.vertex_count > vertices_limit:
        raise ValueError(f"Geometry vertex count {val_res.vertex_count} exceeds limit of {vertices_limit}.")

    declared_type = normalize_geometry_type(observation.geometry_type)
    if declared_type != GeometryType.unknown and declared_type != val_res.geometry_type:
        raise ValueError(
            f"Observation geometry_type '{observation.geometry_type}' does not match "
            f"parsed GeoJSON type '{val_res.geometry_type.value}'."
        )

    asset.geometry_source_observation_id = observation.id


def resolve_grid_asset_geometry(
    asset: Any,
    *,
    session: Any | None = None,
    max_bytes: int | None = None,
    max_vertices: int | None = None,
) -> tuple[str, Any | None, dict[str, Any] | None, str | None]:
    """Defensively resolve the referenced geometry observation and parse its GeoJSON.

    Returns:
        (lineage_status, observation, clean_geometry_dict, reason)
        where lineage_status is one of:
          - 'not_recorded': No geometry source observation linked.
          - 'unresolved': Referenced observation ID not found among asset's observations.
          - 'cross_asset': Observation belongs to a different asset.
          - 'invalid_geometry': Observation geometry failed structural validation or exceeded limits.
          - 'mismatch': CRS or geometry type mismatch.
          - 'resolved': Valid, usable normalized GeoJSON geometry.
    """
    settings = get_settings()
    bytes_limit = max_bytes or settings.grid_asset_max_geometry_bytes
    vertices_limit = max_vertices or settings.grid_asset_max_geometry_vertices

    obs_id = getattr(asset, "geometry_source_observation_id", None)
    if not obs_id:
        return "not_recorded", None, None, "No geometry source observation linked."

    observations = getattr(asset, "observations", None) or []
    observation = next((obs for obs in observations if getattr(obs, "id", None) == obs_id), None)
    if observation is None:
        db = session
        if db is None:
            try:
                from sqlalchemy.orm import object_session
                db = object_session(asset)
            except Exception:
                db = None
        if db is not None:
            try:
                from app.models.grid_asset import GridAssetObservation
                obs_db = db.get(GridAssetObservation, obs_id)
                if obs_db is not None:
                    observation = obs_db
            except Exception:
                pass

    if observation is None:
        return "unresolved", None, None, f"Referenced geometry observation '{obs_id}' not found."

    asset_id = getattr(asset, "id", None) or getattr(asset, "asset_id", None)
    if getattr(observation, "asset_id", None) != asset_id:
        return "cross_asset", observation, None, "Referenced observation belongs to a different grid asset."

    if not observation.geometry_json:
        return "invalid_geometry", observation, None, "Observation geometry_json is null or empty."

    raw_json = str(observation.geometry_json).strip()
    if len(raw_json.encode("utf-8")) > bytes_limit:
        return "invalid_geometry", observation, None, f"Geometry payload exceeds safety limit of {bytes_limit} bytes."

    crs = (observation.geometry_crs or "").strip().upper()
    if crs != "EPSG:4326":
        return "mismatch", observation, None, f"Geometry CRS must be EPSG:4326, got '{observation.geometry_crs}'."

    try:
        geom_dict = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError, ValueError):
        return "invalid_geometry", observation, None, "Observation geometry_json is not valid JSON."

    if not isinstance(geom_dict, dict):
        return "invalid_geometry", observation, None, "Geometry payload must be a GeoJSON object."

    val_res, clean_geom = validate_geometry(
        geom_dict,
        expected_type=observation.geometry_type,
        allow_repair=False,
    )
    if not val_res.is_valid or clean_geom is None:
        return "invalid_geometry", observation, None, f"Geometry structural validation failed: {'; '.join(val_res.issues)}"

    if val_res.vertex_count > vertices_limit:
        return "invalid_geometry", observation, None, f"Geometry vertex count {val_res.vertex_count} exceeds limit of {vertices_limit}."

    declared_type = normalize_geometry_type(observation.geometry_type)
    if declared_type != GeometryType.unknown and declared_type != val_res.geometry_type:
        return (
            "mismatch",
            observation,
            None,
            f"Observation geometry_type '{observation.geometry_type}' does not match "
            f"parsed GeoJSON type '{val_res.geometry_type.value}'.",
        )

    return "resolved", observation, clean_geom, None


def calculate_supplementary_grid_asset_distance(
    site_latitude: float,
    site_longitude: float,
    asset: Any,
    *,
    max_bytes: int | None = None,
    max_vertices: int | None = None,
) -> dict[str, Any]:
    """Calculate supplementary geometry distance for a registered grid asset.

    Calculates metric distance to geometry using the P3.1 engine without modifying
    or overriding primary scalar point geodesic distance or screening determination.
    """
    lineage_status, obs, geom_dict, reason = resolve_grid_asset_geometry(
        asset, max_bytes=max_bytes, max_vertices=max_vertices
    )

    if lineage_status != "resolved" or geom_dict is None or obs is None:
        return {
            "geometry_source_observation_id": getattr(asset, "geometry_source_observation_id", None),
            "geometry_lineage_status": lineage_status,
            "geometry_type": getattr(obs, "geometry_type", None) if obs else None,
            "geometry_origin": getattr(obs, "geometry_origin", None) if obs else None,
            "geometry_role": getattr(obs, "geometry_role", None) if obs else None,
            "geometry_crs": getattr(obs, "geometry_crs", None) if obs else None,
            "geometry_validation_status": getattr(obs, "geometry_validation_status", "unavailable") if obs else "unavailable",
            "geometry_validation_issues": [reason] if reason else [],
            "geometry_verification_status": getattr(obs, "geometry_verification_status", None) if obs else None,
            "geometry_verification_method": getattr(obs, "geometry_verification_method", None) if obs else None,
            "geometry_verification_reference": getattr(obs, "geometry_verification_reference", None) if obs else None,
            "geometry_verified_at": getattr(obs, "geometry_verified_at", None) if obs else None,
            "geometry_accuracy_m": getattr(obs, "geometry_accuracy_m", None) if obs else None,
            "geometry_distance_m": None,
            "geometry_distance_km": None,
            "geometry_distance_methodology": None,
            "geometry_nearest_point": None,
            "geometry_is_contained": None,
            "geometry_distance_to_boundary_m": None,
            "geometry_unavailable_reason": reason,
        }

    dist_res = calculate_geometry_distance(
        site_latitude,
        site_longitude,
        geom_dict,
        expected_type=obs.geometry_type,
        allow_repair=False,
    )

    if not dist_res.is_valid or dist_res.distance_m is None:
        return {
            "geometry_source_observation_id": obs.id,
            "geometry_lineage_status": "invalid_geometry",
            "geometry_type": dist_res.geometry_type,
            "geometry_origin": obs.geometry_origin,
            "geometry_role": obs.geometry_role,
            "geometry_crs": obs.geometry_crs,
            "geometry_validation_status": "invalid",
            "geometry_validation_issues": dist_res.validation_issues,
            "geometry_verification_status": obs.geometry_verification_status,
            "geometry_verification_method": obs.geometry_verification_method,
            "geometry_verification_reference": obs.geometry_verification_reference,
            "geometry_verified_at": obs.geometry_verified_at,
            "geometry_accuracy_m": obs.geometry_accuracy_m,
            "geometry_distance_m": None,
            "geometry_distance_km": None,
            "geometry_distance_methodology": dist_res.distance_methodology,
            "geometry_nearest_point": None,
            "geometry_is_contained": None,
            "geometry_distance_to_boundary_m": None,
            "geometry_unavailable_reason": dist_res.unavailable_reason or "Distance calculation unavailable.",
        }

    return {
        "geometry_source_observation_id": obs.id,
        "geometry_lineage_status": "resolved",
        "geometry_type": dist_res.geometry_type,
        "geometry_origin": obs.geometry_origin,
        "geometry_role": obs.geometry_role,
        "geometry_crs": obs.geometry_crs,
        "geometry_validation_status": "valid",
        "geometry_validation_issues": dist_res.validation_issues,
        "geometry_verification_status": obs.geometry_verification_status,
        "geometry_verification_method": obs.geometry_verification_method,
        "geometry_verification_reference": obs.geometry_verification_reference,
        "geometry_verified_at": obs.geometry_verified_at,
        "geometry_accuracy_m": obs.geometry_accuracy_m,
        "geometry_distance_m": dist_res.distance_m,
        "geometry_distance_km": round(dist_res.distance_m / 1000.0, 3),
        "geometry_distance_methodology": dist_res.distance_methodology,
        "geometry_nearest_point": dist_res.nearest_point,
        "geometry_is_contained": dist_res.is_contained,
        "geometry_distance_to_boundary_m": dist_res.distance_to_boundary_m,
        "geometry_unavailable_reason": None,
    }
