"""Comprehensive tests for Phase 10 P3.2.2: Registered Grid Asset Geometry Storage and Provenance.

Verifies:
1. Every supported geometry type (Point, LineString, Polygon, MultiLineString, MultiPolygon, Unknown).
2. GeoJSON [longitude, latitude] coordinate ordering and bounds validation.
3. Separation of provenance, structural validation, and independent verification.
4. Soft reference linking and lifecycle (link, resolve, deletion, cross-asset, mismatch).
5. Protection against direct DB bypass of invalid lineage.
6. Payload and vertex safety limits.
7. P3.1 distance calculation engine integration and containment detection.
8. Screening invariance: supplementary geometry distance NEVER overrides primary distance or flips 10 km rule.
9. Historical snapshot compatibility and API serialization.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models.grid_asset import GridAsset, GridAssetObservation
from app.models.facility import Facility
from app.models.assessment import Assessment
from app.schemas.grid_asset import (
    GridAssetCategory,
    GridAssetCreate,
    GridAssetObservationCreate,
    GridAssetObservationRead,
    GridAssetOperationalStatus,
    GridAssetRead,
    GridAssetVerificationStatus,
    GridGeometryOrigin,
    GridGeometryRole,
    GridGeometryValidationStatus,
    GridGeometryVerificationStatus,
)
from app.schemas.grid_proximity import GridProximityAssetRead, GridProximityResponse
from app.services.geo import GeometryType, geodesic_distance_m
from app.services.grid_asset_geometry import (
    calculate_supplementary_grid_asset_distance,
    link_geometry_source_observation,
    resolve_grid_asset_geometry,
)
from app.services.grid_proximity import analyze_grid_proximity, summarize_grid_assets


@pytest.fixture
def memory_db() -> Session:
    """In-memory SQLite database with schema created for isolated unit testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


# -----------------------------------------------------------------------------
# 1. Geometry Type Support & GeoJSON Ordering
# -----------------------------------------------------------------------------

def test_point_geometry_support_and_order() -> None:
    # GeoJSON: [lon, lat]
    coords = [77.5946, 12.9716]
    geom_json = json.dumps({"type": "Point", "coordinates": coords})

    obs_create = GridAssetObservationCreate(
        source_provider="NPP",
        observed_latitude=12.9716,
        observed_longitude=77.5946,
        geometry_json=geom_json,
        geometry_type="Point",
        geometry_crs="EPSG:4326",
    )
    assert obs_create.geometry_validation_status == GridGeometryValidationStatus.valid
    assert obs_create.geometry_type == "Point"


def test_linestring_geometry_support_and_order() -> None:
    line_coords = [[77.591, 12.971], [77.593, 12.973], [77.595, 12.975]]
    geom_json = json.dumps({"type": "LineString", "coordinates": line_coords})

    obs_create = GridAssetObservationCreate(
        source_provider="CEA",
        geometry_json=geom_json,
        geometry_type="LineString",
        geometry_crs="EPSG:4326",
    )
    assert obs_create.geometry_validation_status == GridGeometryValidationStatus.valid


def test_polygon_geometry_support_closed_ring() -> None:
    # Closed ring with 5 vertices (first == last)
    poly_coords = [
        [
            [77.591, 12.971],
            [77.595, 12.971],
            [77.595, 12.975],
            [77.591, 12.975],
            [77.591, 12.971],
        ]
    ]
    geom_json = json.dumps({"type": "Polygon", "coordinates": poly_coords})

    obs_create = GridAssetObservationCreate(
        source_provider="State_TRANSCO",
        geometry_json=geom_json,
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
    )
    assert obs_create.geometry_validation_status == GridGeometryValidationStatus.valid


def test_unclosed_polygon_rejected_without_silent_repair() -> None:
    # Unclosed ring (first != last)
    unclosed_coords = [
        [
            [77.591, 12.971],
            [77.595, 12.971],
            [77.595, 12.975],
            [77.591, 12.975],
        ]
    ]
    geom_json = json.dumps({"type": "Polygon", "coordinates": unclosed_coords})

    obs_create = GridAssetObservationCreate(
        source_provider="State_TRANSCO",
        geometry_json=geom_json,
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
    )
    assert obs_create.geometry_validation_status == GridGeometryValidationStatus.invalid
    assert any("not_closed" in issue for issue in obs_create.geometry_validation_issues)


def test_multilinestring_and_multipolygon_support() -> None:
    mls = {
        "type": "MultiLineString",
        "coordinates": [
            [[77.591, 12.971], [77.593, 12.973]],
            [[77.594, 12.974], [77.596, 12.976]],
        ],
    }
    obs_mls = GridAssetObservationCreate(
        source_provider="TRANSCO",
        geometry_json=json.dumps(mls),
        geometry_type="MultiLineString",
        geometry_crs="EPSG:4326",
    )
    assert obs_mls.geometry_validation_status == GridGeometryValidationStatus.valid

    mpoly = {
        "type": "MultiPolygon",
        "coordinates": [
            [
                [
                    [77.591, 12.971],
                    [77.595, 12.971],
                    [77.595, 12.975],
                    [77.591, 12.975],
                    [77.591, 12.971],
                ]
            ]
        ],
    }
    obs_mpoly = GridAssetObservationCreate(
        source_provider="TRANSCO",
        geometry_json=json.dumps(mpoly),
        geometry_type="MultiPolygon",
        geometry_crs="EPSG:4326",
    )
    assert obs_mpoly.geometry_validation_status == GridGeometryValidationStatus.valid


# -----------------------------------------------------------------------------
# 2. Provenance vs Structural Validation vs Verification Separation
# -----------------------------------------------------------------------------

def test_official_source_does_not_infer_verification() -> None:
    poly_coords = [
        [
            [77.591, 12.971],
            [77.595, 12.971],
            [77.595, 12.975],
            [77.591, 12.975],
            [77.591, 12.971],
        ]
    ]
    obs = GridAssetObservationCreate(
        source_provider="National_Power_Portal",
        geometry_origin=GridGeometryOrigin.source_reported,
        geometry_role=GridGeometryRole.exact_boundary,
        geometry_json=json.dumps({"type": "Polygon", "coordinates": poly_coords}),
        geometry_crs="EPSG:4326",
    )
    # Provenance is source_reported, validation is valid, but verification is unverified/None
    assert obs.geometry_origin == GridGeometryOrigin.source_reported
    assert obs.geometry_validation_status == GridGeometryValidationStatus.valid
    assert obs.geometry_verification_status is None


def test_verified_geometry_requires_method_and_reference() -> None:
    poly_coords = [
        [
            [77.591, 12.971],
            [77.595, 12.971],
            [77.595, 12.975],
            [77.591, 12.975],
            [77.591, 12.971],
        ]
    ]
    # Missing method and reference must raise ValueError
    with pytest.raises(ValueError, match="requires a verification method and evidence reference"):
        GridAssetObservationCreate(
            source_provider="Survey",
            geometry_json=json.dumps({"type": "Polygon", "coordinates": poly_coords}),
            geometry_crs="EPSG:4326",
            geometry_verification_status=GridGeometryVerificationStatus.verified_exact,
        )

    # Valid verification
    obs = GridAssetObservationCreate(
        source_provider="Survey",
        geometry_json=json.dumps({"type": "Polygon", "coordinates": poly_coords}),
        geometry_crs="EPSG:4326",
        geometry_verification_status=GridGeometryVerificationStatus.verified_exact,
        geometry_verification_method="DGPS_Ground_Survey_2026",
        geometry_verification_reference="https://cadastre.gov.in/surveys/substation_101",
    )
    assert obs.geometry_verification_status == GridGeometryVerificationStatus.verified_exact


# -----------------------------------------------------------------------------
# 3. Soft-Reference Linking, Ownership, and Lifecycle
# -----------------------------------------------------------------------------

def test_link_geometry_source_observation_success(memory_db: Session) -> None:
    asset = GridAsset(
        id="asset-1",
        name="Hebbal 220kV Substation",
        category="substation",
        latitude=12.9716,
        longitude=77.5946,
    )
    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [77.591, 12.971],
                [77.595, 12.971],
                [77.595, 12.975],
                [77.591, 12.975],
                [77.591, 12.971],
            ]
        ],
    }
    obs = GridAssetObservation(
        id="obs-1",
        asset_id="asset-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    memory_db.add(asset)
    memory_db.add(obs)
    memory_db.flush()

    link_geometry_source_observation(asset, obs)
    assert asset.geometry_source_observation_id == "obs-1"
    # Scalar coordinates remain unchanged!
    assert asset.latitude == 12.9716
    assert asset.longitude == 77.5946

    # Test resolution
    status, resolved_obs, clean_geom, reason = resolve_grid_asset_geometry(asset)
    assert status == "resolved"
    assert resolved_obs.id == "obs-1"
    assert clean_geom["type"] == "Polygon"
    assert reason is None


def test_link_geometry_refuses_cross_asset(memory_db: Session) -> None:
    asset_a = GridAsset(id="asset-a", category="substation", latitude=12.97, longitude=77.59)
    asset_b = GridAsset(id="asset-b", category="substation", latitude=12.98, longitude=77.60)
    poly = {
        "type": "Polygon",
        "coordinates": [[[77.59, 12.97], [77.60, 12.97], [77.60, 12.98], [77.59, 12.98], [77.59, 12.97]]],
    }
    obs_b = GridAssetObservation(
        id="obs-b",
        asset_id="asset-b",
        source_provider="KPTCL",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    memory_db.add_all([asset_a, asset_b, obs_b])
    memory_db.flush()

    with pytest.raises(ValueError, match="must belong to the same grid asset"):
        link_geometry_source_observation(asset_a, obs_b)


def test_soft_reference_lifecycle_stale_or_deleted_observation(memory_db: Session) -> None:
    asset = GridAsset(id="asset-1", category="substation", latitude=12.97, longitude=77.59)
    # Reference pointing to non-existent observation ID
    asset.geometry_source_observation_id = "deleted-obs-999"
    memory_db.add(asset)
    memory_db.flush()

    status, resolved_obs, clean_geom, reason = resolve_grid_asset_geometry(asset)
    assert status == "unresolved"
    assert resolved_obs is None
    assert clean_geom is None
    assert "not found" in reason


def test_direct_db_bypass_cross_asset_detected_at_read(memory_db: Session) -> None:
    asset_a = GridAsset(id="asset-a", category="substation", latitude=12.97, longitude=77.59)
    asset_b = GridAsset(id="asset-b", category="substation", latitude=12.98, longitude=77.60)
    poly = {
        "type": "Polygon",
        "coordinates": [[[77.59, 12.97], [77.60, 12.97], [77.60, 12.98], [77.59, 12.98], [77.59, 12.97]]],
    }
    obs_b = GridAssetObservation(
        id="obs-b",
        asset_id="asset-b",
        source_provider="KPTCL",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    # Direct bypass: forcefully setting pointer to observation of asset_b
    asset_a.geometry_source_observation_id = "obs-b"
    memory_db.add_all([asset_a, asset_b, obs_b])
    memory_db.flush()

    status, resolved_obs, clean_geom, reason = resolve_grid_asset_geometry(asset_a)
    assert status == "cross_asset"
    assert clean_geom is None
    assert "different grid asset" in reason


def test_direct_db_bypass_invalid_geometry_detected_at_read(memory_db: Session) -> None:
    asset = GridAsset(id="asset-1", category="substation", latitude=12.97, longitude=77.59)
    # Unclosed ring written directly to DB
    bad_poly = {
        "type": "Polygon",
        "coordinates": [[[77.59, 12.97], [77.60, 12.97], [77.60, 12.98], [77.59, 12.98]]],
    }
    obs = GridAssetObservation(
        id="obs-bad",
        asset_id="asset-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(bad_poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",  # falsely claimed valid
    )
    asset.geometry_source_observation_id = "obs-bad"
    asset.observations.append(obs)
    memory_db.add_all([asset, obs])
    memory_db.flush()

    status, resolved_obs, clean_geom, reason = resolve_grid_asset_geometry(asset)
    assert status == "invalid_geometry"
    assert clean_geom is None
    assert "not_closed" in reason


# -----------------------------------------------------------------------------
# 4. Payload and Vertex Limits
# -----------------------------------------------------------------------------

def test_payload_size_limit_enforced() -> None:
    asset = GridAsset(id="asset-1", category="substation", latitude=12.97, longitude=77.59)
    # Create payload exceeding 100 bytes limit
    line = {"type": "LineString", "coordinates": [[77.591, 12.971], [77.592, 12.972], [77.593, 12.973]]}
    obs = GridAssetObservation(
        id="obs-1",
        asset_id="asset-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(line),
        geometry_type="LineString",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    with pytest.raises(ValueError, match="exceeds configured safety limit"):
        link_geometry_source_observation(asset, obs, max_bytes=50)


def test_vertex_count_limit_enforced() -> None:
    asset = GridAsset(id="asset-1", category="substation", latitude=12.97, longitude=77.59)
    # Line with 10 vertices
    coords = [[77.59 + i * 0.001, 12.97 + i * 0.001] for i in range(10)]
    line = {"type": "LineString", "coordinates": coords}
    obs = GridAssetObservation(
        id="obs-1",
        asset_id="asset-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(line),
        geometry_type="LineString",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    with pytest.raises(ValueError, match="vertex count 10 exceeds limit of 5"):
        link_geometry_source_observation(asset, obs, max_vertices=5)


# -----------------------------------------------------------------------------
# 5. Spatial Calculations & Supplementary Distance (Screening Invariance)
# -----------------------------------------------------------------------------

def test_supplementary_geometry_distance_and_containment(memory_db: Session) -> None:
    # Substation site at (12.973, 77.593)
    # Polygon boundary surrounding it: [12.971, 77.591] to [12.975, 77.595]
    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [77.591, 12.971],
                [77.595, 12.971],
                [77.595, 12.975],
                [77.591, 12.975],
                [77.591, 12.971],
            ]
        ],
    }
    asset = GridAsset(
        id="substation-1",
        name="Peenya 400kV Substation",
        category="substation",
        latitude=12.970,  # Scalar representative point is outside the boundary
        longitude=77.590,
    )
    obs = GridAssetObservation(
        id="obs-poly",
        asset_id="substation-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset.geometry_source_observation_id = "obs-poly"
    asset.observations.append(obs)
    memory_db.add_all([asset, obs])
    memory_db.flush()

    # Query point INSIDE the polygon: (12.973, 77.593)
    inside_lat, inside_lon = 12.973, 77.593
    res_inside = calculate_supplementary_grid_asset_distance(inside_lat, inside_lon, asset)
    assert res_inside["geometry_lineage_status"] == "resolved"
    assert res_inside["geometry_is_contained"] is True
    assert res_inside["geometry_distance_m"] == 0.0
    assert res_inside["geometry_distance_to_boundary_m"] > 0.0

    # Query point OUTSIDE the polygon: (12.970, 77.590)
    outside_lat, outside_lon = 12.970, 77.590
    res_outside = calculate_supplementary_grid_asset_distance(outside_lat, outside_lon, asset)
    assert res_outside["geometry_lineage_status"] == "resolved"
    assert res_outside["geometry_is_contained"] is False
    assert res_outside["geometry_distance_m"] > 0.0
    assert res_outside["geometry_nearest_point"] is not None


def test_screening_invariance_scalar_distance_never_overridden(memory_db: Session) -> None:
    # Crucial Invariant: Supplementary geometry distance MUST NOT flip screening determinations.
    # Suppose a transmission line asset has a scalar point at (13.10, 77.59) -> ~15 km from site.
    # But the transmission line passes within 2 km of the site!
    # Screening rules based on registered grid proximity evaluate against the scalar distance.
    site_lat, site_lon = 12.97, 77.59

    # Line passing right near site
    line = {
        "type": "LineString",
        "coordinates": [
            [77.59, 12.96],
            [77.59, 12.98],
        ],
    }
    # Scalar point is 15 km away
    far_lat, far_lon = 13.10, 77.59
    scalar_dist_m = geodesic_distance_m(site_lat, site_lon, far_lat, far_lon)
    assert scalar_dist_m > 14000.0  # > 14 km

    asset = GridAsset(
        id="line-1",
        name="220kV Transmission Line",
        category="transmission_line",
        latitude=far_lat,
        longitude=far_lon,
    )
    obs = GridAssetObservation(
        id="obs-line",
        asset_id="line-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(line),
        geometry_type="LineString",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset.geometry_source_observation_id = "obs-line"
    asset.observations.append(obs)
    memory_db.add_all([asset, obs])
    memory_db.flush()

    prox = analyze_grid_proximity(memory_db, site_lat, site_lon, radius_km=25.0)
    assert prox.status == "evaluated"
    assert prox.closest_asset_distance_km == round(scalar_dist_m / 1000.0, 3)
    # The classification reflects the SCALAR distance (> 10 km -> moderate_distance, NOT nearby)
    assert prox.classification == "moderate_distance"

    # In the assets list, scalar distance_km remains the primary metric
    item = prox.assets_by_category["transmission_line"][0]
    assert item.distance_km == round(scalar_dist_m / 1000.0, 3)
    # The geometry distance is exposed strictly as supplementary!
    assert item.geometry_distance_m is not None
    assert item.geometry_distance_m < 2000.0  # Geometry is indeed closer (< 2 km)
    assert item.geometry_distance_km < 2.0


# -----------------------------------------------------------------------------
# 6. Summary Endpoint & Historical Snapshot Compatibility
# -----------------------------------------------------------------------------

def test_summarize_grid_assets_geometry_coverage(memory_db: Session) -> None:
    asset1 = GridAsset(id="a1", category="substation", latitude=12.97, longitude=77.59)
    poly = {
        "type": "Polygon",
        "coordinates": [[[77.59, 12.97], [77.60, 12.97], [77.60, 12.98], [77.59, 12.98], [77.59, 12.97]]],
    }
    obs1 = GridAssetObservation(
        id="o1",
        asset_id="a1",
        source_provider="NPP",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset1.geometry_source_observation_id = "o1"
    asset1.observations.append(obs1)

    asset2 = GridAsset(id="a2", category="substation", latitude=12.98, longitude=77.60)
    # asset2 has no geometry

    memory_db.add_all([asset1, obs1, asset2])
    memory_db.flush()

    summary = summarize_grid_assets(memory_db)
    assert summary.total_registered_assets == 2
    assert summary.assets_with_geometry == 1
    assert summary.geometry_coverage.present_count == 1
    assert summary.geometry_coverage.missing_count == 1
    assert summary.geometry_coverage.percentage == 50.0
    assert summary.geometry_type_counts.get("Polygon") == 1


def test_historical_assessment_snapshot_compatibility(memory_db: Session) -> None:
    # Older assessment stored prior to geometry fields
    legacy_infra = {"available": True, "features": [], "search_radius_m": 15000}
    legacy_prox = {
        "status": "evaluated",
        "classification": "moderate_distance",
        "classification_basis": "Historical test",
        "total_assets": 0,
        "coordinate_valid_asset_count": 0,
        "closest_asset_distance_km": None,
        "closest_asset_category": None,
        "assets_by_category": {},
        "limitations": ["Pre-geometry snapshot"],
    }
    assessment = Assessment(
        id="hist-1",
        facility_id="fac-1",
        search_radius_m=15000,
        infrastructure_json=json.dumps(legacy_infra),
        grid_proximity_json=json.dumps(legacy_prox),
        grid_screening_json="{}",
        energy_result_json="{}",
        screening_result_json="{}",
        grid_context_json="{}",
    )
    memory_db.add(assessment)
    memory_db.flush()

    # Verify deserialization into GridProximityResponse
    parsed = GridProximityResponse.model_validate(json.loads(assessment.grid_proximity_json))
    assert parsed.status == "evaluated"
    assert parsed.nearest_geometry_type is None
    assert parsed.nearest_geometry_distance_km is None


def test_end_to_end_multilinestring_and_multipolygon_supplementary_distance(memory_db: Session) -> None:
    # 1. MultiLineString asset
    mls_coords = [
        [[77.590, 12.970], [77.595, 12.975]],
        [[77.600, 12.980], [77.605, 12.985]],
    ]
    mls = {"type": "MultiLineString", "coordinates": mls_coords}
    asset_mls = GridAsset(
        id="line-multi-1",
        name="Double Circuit Corridor",
        category="transmission_line",
        latitude=12.970,
        longitude=77.590,
    )
    obs_mls = GridAssetObservation(
        id="obs-mls-1",
        asset_id="line-multi-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(mls),
        geometry_type="MultiLineString",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset_mls.geometry_source_observation_id = "obs-mls-1"
    asset_mls.observations.append(obs_mls)

    # 2. MultiPolygon asset (two distinct substation yards)
    mpoly_coords = [
        [
            [
                [77.591, 12.971],
                [77.595, 12.971],
                [77.595, 12.975],
                [77.591, 12.975],
                [77.591, 12.971],
            ]
        ],
        [
            [
                [77.601, 12.981],
                [77.605, 12.981],
                [77.605, 12.985],
                [77.601, 12.985],
                [77.601, 12.981],
            ]
        ],
    ]
    mpoly = {"type": "MultiPolygon", "coordinates": mpoly_coords}
    asset_mpoly = GridAsset(
        id="substation-multi-1",
        name="Combined 400kV/220kV Yard",
        category="substation",
        latitude=12.970,
        longitude=77.590,
    )
    obs_mpoly = GridAssetObservation(
        id="obs-mpoly-1",
        asset_id="substation-multi-1",
        source_provider="KPTCL",
        geometry_json=json.dumps(mpoly),
        geometry_type="MultiPolygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset_mpoly.geometry_source_observation_id = "obs-mpoly-1"
    asset_mpoly.observations.append(obs_mpoly)

    memory_db.add_all([asset_mls, obs_mls, asset_mpoly, obs_mpoly])
    memory_db.flush()

    # Query point for MultiLineString
    res_mls = calculate_supplementary_grid_asset_distance(12.972, 77.592, asset_mls)
    assert res_mls["geometry_lineage_status"] == "resolved"
    assert res_mls["geometry_type"] == "MultiLineString"
    assert res_mls["geometry_distance_m"] is not None
    assert res_mls["geometry_distance_m"] > 0.0
    assert res_mls["geometry_distance_km"] is not None
    assert res_mls["geometry_nearest_point"] is not None
    assert len(res_mls["geometry_nearest_point"]) == 2

    # Query point INSIDE Yard 1 of MultiPolygon
    res_mpoly_in = calculate_supplementary_grid_asset_distance(12.973, 77.593, asset_mpoly)
    assert res_mpoly_in["geometry_lineage_status"] == "resolved"
    assert res_mpoly_in["geometry_type"] == "MultiPolygon"
    assert res_mpoly_in["geometry_is_contained"] is True
    assert res_mpoly_in["geometry_distance_m"] == 0.0
    assert res_mpoly_in["geometry_distance_to_boundary_m"] is not None
    assert res_mpoly_in["geometry_distance_to_boundary_m"] > 0.0
    assert res_mpoly_in["geometry_nearest_point"] is not None

    # Query point OUTSIDE both yards of MultiPolygon
    res_mpoly_out = calculate_supplementary_grid_asset_distance(12.960, 77.580, asset_mpoly)
    assert res_mpoly_out["geometry_lineage_status"] == "resolved"
    assert res_mpoly_out["geometry_type"] == "MultiPolygon"
    assert res_mpoly_out["geometry_is_contained"] is False
    assert res_mpoly_out["geometry_distance_m"] > 0.0
    assert res_mpoly_out["geometry_nearest_point"] is not None


def test_asset_with_null_scalar_coordinates_and_valid_geometry(memory_db: Session) -> None:
    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [77.591, 12.971],
                [77.595, 12.971],
                [77.595, 12.975],
                [77.591, 12.975],
                [77.591, 12.971],
            ]
        ],
    }
    asset = GridAsset(
        id="substation-null-coords",
        name="Ungeocoded Cadastral Substation",
        category="substation",
        latitude=None,  # Null scalar coordinates
        longitude=None,
    )
    obs = GridAssetObservation(
        id="obs-poly-null-coords",
        asset_id="substation-null-coords",
        source_provider="LandRegistry",
        geometry_json=json.dumps(poly),
        geometry_type="Polygon",
        geometry_crs="EPSG:4326",
        geometry_validation_status="valid",
    )
    asset.geometry_source_observation_id = "obs-poly-null-coords"
    asset.observations.append(obs)
    memory_db.add_all([asset, obs])
    memory_db.flush()

    # 1. Proximity evaluation: must exclude asset with null coordinates and execute without exceptions
    prox = analyze_grid_proximity(memory_db, 12.973, 77.593, radius_km=10.0)
    assert prox.status == "insufficient_data"
    assert prox.coordinate_valid_asset_count == 0
    assert prox.total_assets == 0
    assert prox.closest_asset_distance_km is None

    # 2. Registry summary: must include asset in geometry coverage and count as missing scalar coordinates
    summary = summarize_grid_assets(memory_db)
    assert summary.total_registered_assets == 1
    assert summary.assets_with_valid_coordinates == 0
    assert summary.missing_metadata_counts.coordinates == 1
    assert summary.coordinate_coverage.valid_count == 0
    assert summary.coordinate_coverage.missing_count == 1
    assert summary.coordinate_coverage.percentage == 0.0
    # Included in geometry coverage!
    assert summary.assets_with_geometry == 1
    assert summary.geometry_coverage.present_count == 1
    assert summary.geometry_coverage.missing_count == 0
    assert summary.geometry_coverage.percentage == 100.0
    assert summary.geometry_type_counts.get("Polygon") == 1

