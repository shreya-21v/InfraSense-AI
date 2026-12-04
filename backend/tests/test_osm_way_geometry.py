"""Comprehensive tests for Phase 10 P3.2.1: OSM Way Geometry Integration and Supplementary Spatial Distance.

Verifies:
1. Overpass query construction requesting 'out geom' for ways while keeping nodes/relations bounded.
2. Way LineString geometry extraction, GeoJSON [lon, lat] ordering, and AEQD supplementary distance.
3. Way Polygon geometry extraction with optional repair for unclosed area features.
4. Closed ways with power=line remaining LineStrings (not converted to Polygon).
5. Site containment within polygon area setting geometry_is_contained=True and geometry_distance_m=0.0.
6. Node supplementary Point geometry matching primary geodesic distance.
7. Relation fallback with explicit reason preserving bbox center geodesic distance.
8. Vertex count limits (overpass_max_way_vertices) triggering safe fallback.
9. Malformed / degenerate geometry triggering safe fallback.
10. Screening Invariance: Supplementary geometry distance NEVER overrides primary distance_m or flips
    preliminary screening determinations or 10 km thresholds.
11. Historical assessment snapshot and schema backward/forward compatibility.
"""

from __future__ import annotations

import httpx
import pytest

from app.clients.overpass import OverpassClient, _build_query
from app.config import Settings
from app.schemas.grid_screening import (
    OSMInfrastructureFeature,
    OSMInfrastructureObservations,
)
from app.services.geo import geodesic_distance_m
from app.services.screening import _rule_nearest_substation, run_screening


class _MockTransport(httpx.BaseTransport):
    def __init__(self, json_body: dict | None = None, status: int = 200) -> None:
        self.json_body = json_body or {"elements": []}
        self.status = status

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(self.status, json=self.json_body, request=request)


def test_overpass_query_requests_way_geom_separately() -> None:
    query = _build_query(12.97, 77.59, 15000, 25)
    assert "way.all out geom center tags;" in query
    assert "node.all; rel.all;" in query
    assert "out center tags;" in query


def test_way_linestring_geometry_extraction_and_geojson_order() -> None:
    # Way coordinates in Overpass format: [{"lat": y, "lon": x}, ...]
    raw_geom = [
        {"lat": 12.971, "lon": 77.591},
        {"lat": 12.973, "lon": 77.593},
        {"lat": 12.975, "lon": 77.595},
    ]
    center = {"lat": 12.973, "lon": 77.593}
    tags = {"power": "line", "voltage": "66000", "name": "Test 66kV Line"}

    body = {
        "elements": [
            {
                "type": "way",
                "id": 12345,
                "center": center,
                "geometry": raw_geom,
                "tags": tags,
            }
        ]
    }

    site_lat, site_lon = 12.970, 77.590
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    assert res["available"] is True
    assert len(res["features"]) == 1
    feat = res["features"][0]

    # Primary distance invariance
    expected_primary_m = geodesic_distance_m(site_lat, site_lon, center["lat"], center["lon"])
    assert abs(feat["distance_m"] - expected_primary_m) < 1.0
    assert feat["distance_basis"] == "overpass_bbox_center"
    assert feat["distance_type"] == "straight_line_geodesic"

    # Supplementary geometry fields
    assert feat["geometry"] is not None
    assert feat["geometry"]["type"] == "LineString"
    # RFC 7946: [lon, lat] ordering
    assert feat["geometry"]["coordinates"] == [
        [77.591, 12.971],
        [77.593, 12.973],
        [77.595, 12.975],
    ]
    assert feat["geometry_validation_status"] == "valid"
    assert feat["geometry_distance_m"] is not None
    # Nearest point on segment (12.971, 77.591) is closer than center (12.973, 77.593)
    assert feat["geometry_distance_m"] < feat["distance_m"]
    assert "local WGS84 AEQD projection" in feat["geometry_distance_basis"]
    assert feat["geometry_is_contained"] is None
    assert feat["geometry_fallback_reason"] is None


def test_unclosed_way_polygon_fails_without_repair() -> None:
    # Substation area with unclosed 4 vertices must NOT be silently repaired in automatic OSM ingestion
    raw_geom = [
        {"lat": 12.970, "lon": 77.590},
        {"lat": 12.972, "lon": 77.590},
        {"lat": 12.972, "lon": 77.592},
        {"lat": 12.970, "lon": 77.592},
    ]
    center = {"lat": 12.971, "lon": 77.591}
    tags = {"power": "substation", "name": "Unclosed Substation"}

    body = {
        "elements": [
            {
                "type": "way",
                "id": 23456,
                "center": center,
                "geometry": raw_geom,
                "tags": tags,
            }
        ]
    }

    site_lat, site_lon = 12.965, 77.591
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    # Geometry must NOT be silently repaired into a closed polygon
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "invalid"
    assert feat["geometry_distance_m"] is None
    # Original raw coordinate array must be preserved
    assert feat["raw_geometry"] == raw_geom
    assert "Polygon validation failed (linear_ring_0_not_closed)" in feat["geometry_fallback_reason"]
    assert "bounding-box center geodesic distance is preserved" in feat["geometry_fallback_reason"]
    # Primary bbox center geodesic distance is preserved
    expected_primary = geodesic_distance_m(site_lat, site_lon, center["lat"], center["lon"])
    assert abs(feat["distance_m"] - expected_primary) < 1.0
    assert feat["distance_basis"] == "overpass_bbox_center"


def test_valid_closed_way_polygon_geometry_extraction() -> None:
    # Properly closed substation polygon (first and last vertex match, 5 vertices)
    raw_geom = [
        {"lat": 12.970, "lon": 77.590},
        {"lat": 12.972, "lon": 77.590},
        {"lat": 12.972, "lon": 77.592},
        {"lat": 12.970, "lon": 77.592},
        {"lat": 12.970, "lon": 77.590},
    ]
    center = {"lat": 12.971, "lon": 77.591}
    tags = {"power": "substation", "name": "Valid Closed Substation"}

    body = {
        "elements": [
            {
                "type": "way",
                "id": 23457,
                "center": center,
                "geometry": raw_geom,
                "tags": tags,
            }
        ]
    }

    site_lat, site_lon = 12.965, 77.591
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is not None
    assert feat["geometry"]["type"] == "Polygon"
    coords = feat["geometry"]["coordinates"][0]
    assert len(coords) == 5
    assert coords[0] == coords[-1]
    assert feat["geometry_validation_status"] == "valid"
    assert feat["geometry_is_contained"] is False
    assert feat["geometry_distance_m"] is not None
    assert feat["geometry_distance_m"] < feat["distance_m"]
    assert feat["geometry_fallback_reason"] is None


def test_closed_way_with_power_line_remains_linestring() -> None:
    # Closed loop with power=line must NOT be converted to Polygon
    raw_geom = [
        {"lat": 12.970, "lon": 77.590},
        {"lat": 12.972, "lon": 77.590},
        {"lat": 12.972, "lon": 77.592},
        {"lat": 12.970, "lon": 77.592},
        {"lat": 12.970, "lon": 77.590},
    ]
    center = {"lat": 12.971, "lon": 77.591}
    tags = {"power": "line", "name": "Loop Transmission Line"}

    body = {
        "elements": [
            {
                "type": "way",
                "id": 34567,
                "center": center,
                "geometry": raw_geom,
                "tags": tags,
            }
        ]
    }

    site_lat, site_lon = 12.971, 77.591
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is not None
    assert feat["geometry"]["type"] == "LineString"
    assert feat["geometry_validation_status"] == "valid"
    assert feat["geometry_is_contained"] is None


def test_site_contained_in_polygon_substation() -> None:
    # Site is strictly inside the substation polygon
    raw_geom = [
        {"lat": 12.970, "lon": 77.590},
        {"lat": 12.974, "lon": 77.590},
        {"lat": 12.974, "lon": 77.594},
        {"lat": 12.970, "lon": 77.594},
        {"lat": 12.970, "lon": 77.590},
    ]
    center = {"lat": 12.972, "lon": 77.592}
    tags = {"power": "substation", "name": "Enclosing Substation"}

    body = {
        "elements": [
            {
                "type": "way",
                "id": 45678,
                "center": center,
                "geometry": raw_geom,
                "tags": tags,
            }
        ]
    }

    # Site inside: (12.972, 77.5925)
    site_lat, site_lon = 12.972, 77.5925
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry_is_contained"] is True
    assert feat["geometry_distance_m"] == 0.0
    assert feat["geometry_distance_to_boundary_m"] is not None
    assert feat["geometry_distance_to_boundary_m"] > 0.0
    # Primary distance to bbox center is non-zero
    assert feat["distance_m"] > 0.0


def test_node_supplementary_point_geometry() -> None:
    body = {
        "elements": [
            {
                "type": "node",
                "id": 56789,
                "lat": 12.975,
                "lon": 77.595,
                "tags": {"power": "substation", "name": "Node Substation"},
            }
        ]
    }

    site_lat, site_lon = 12.970, 77.590
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry"] == {"type": "Point", "coordinates": [77.595, 12.975]}
    assert feat["geometry_validation_status"] == "valid"
    assert abs(feat["geometry_distance_m"] - feat["distance_m"]) < 0.01
    assert "geodesic" in feat["geometry_distance_basis"].lower()
    assert feat["geometry_fallback_reason"] is None


def test_relation_fallback_with_explicit_reason() -> None:
    center = {"lat": 12.980, "lon": 77.600}
    body = {
        "elements": [
            {
                "type": "relation",
                "id": 67890,
                "center": center,
                "tags": {"power": "substation", "name": "Complex Relation Substation"},
            }
        ]
    }

    site_lat, site_lon = 12.970, 77.590
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "unavailable"
    assert feat["geometry_distance_m"] is None
    assert "Relation geometry is not assembled in Phase 10 P3.2.1" in feat["geometry_fallback_reason"]
    # Primary bbox center distance preserved
    assert feat["distance_m"] is not None
    assert feat["distance_basis"] == "overpass_bbox_center"


def test_way_vertex_limit_triggers_safe_fallback() -> None:
    # 2001 vertices exceeds limit of 2000
    raw_geom = [{"lat": 12.970 + i * 0.0001, "lon": 77.590} for i in range(2001)]
    center = {"lat": 12.975, "lon": 77.590}
    body = {
        "elements": [
            {
                "type": "way",
                "id": 78901,
                "center": center,
                "geometry": raw_geom,
                "tags": {"power": "line", "name": "Giant Line"},
            }
        ]
    }

    site_lat, site_lon = 12.970, 77.590
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(site_lat, site_lon, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "unavailable"
    assert feat["geometry_distance_m"] is None
    assert "exceeds configured limit" in feat["geometry_fallback_reason"]
    # Primary bbox center distance preserved
    assert feat["distance_m"] is not None


def test_malformed_coordinates_trigger_safe_fallback() -> None:
    # Way with only 1 vertex (invalid linestring)
    raw_geom = [{"lat": 12.970, "lon": 77.590}]
    center = {"lat": 12.970, "lon": 77.590}
    body = {
        "elements": [
            {
                "type": "way",
                "id": 89012,
                "center": center,
                "geometry": raw_geom,
                "tags": {"power": "line"},
            }
        ]
    }

    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(12.970, 77.590, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "invalid"
    assert feat["geometry_distance_m"] is None
    assert "bounding-box center geodesic distance is preserved" in feat["geometry_fallback_reason"]
    assert feat["distance_m"] is not None


def test_screening_invariance_boundary_closer_than_threshold() -> None:
    """CRITICAL SCREENING INVARIANT:

    A substation way whose bounding-box center is at 10.2 km (> 10 km threshold),
    but whose geometry boundary is at 9.8 km (<= 10 km threshold).

    Screening MUST evaluate based strictly on primary distance_m (10.2 km),
    so the nearest_substation rule fails and produces a negative signal.
    The supplementary geometry distance (9.8 km) must NOT flip the rule.
    """
    feature = {
        "osm_type": "way",
        "osm_id": 99999,
        "power_tag": "substation",
        "category": "substation",
        "name": "Borderline Substation",
        # Primary distance: 10.2 km (exceeds 10 km threshold)
        "distance_m": 10200.0,
        "distance_basis": "overpass_bbox_center",
        # Supplementary geometry distance: 9.8 km (inside 10 km threshold)
        "geometry_distance_m": 9800.0,
        "geometry_distance_basis": "Minimum straight-line distance to polygon boundary in local WGS84 AEQD projection",
        "geometry_validation_status": "valid",
    }

    # Test direct unit rule
    rule_res = _rule_nearest_substation({"features": [feature]})
    assert rule_res["status"] == "failed"
    assert rule_res["positive"] is False
    assert "10.20 km" in rule_res["summary"]

    # Test full screening workflow
    screening_res = run_screening(
        facility={"latitude": 12.97, "longitude": 77.59, "name": "Facility A"},
        energy={"available": True, "method": "user_provided_monthly_energy", "monthly_energy_mwh": 100, "peak": {}},
        infrastructure={"available": True, "features": [feature]},
        grid_context={"available": False},
    )
    # The substation rule was not positive, so category cannot be positive_preliminary_indicators
    assert screening_res["category"] != "positive_preliminary_indicators"
    assert screening_res["category"] == "further_technical_investigation_required"


def test_historical_assessment_snapshot_and_schema_compatibility() -> None:
    """Historical assessment snapshots created before P3.2.1 have no geometry fields.

    They must parse cleanly into OSMInfrastructureFeature and OSMInfrastructureObservations
    with all geometry fields defaulting to None.
    """
    legacy_feature_dict = {
        "osm_type": "node",
        "osm_id": 111,
        "power_tag": "substation",
        "category": "substation",
        "name": "Legacy Substation",
        "distance_m": 1500.0,
        "distance_type": "straight_line_geodesic",
        "distance_basis": "osm_node_coordinate",
        "tags": {"power": "substation"},
        "quality_flags": [],
    }

    parsed = OSMInfrastructureFeature.model_validate(legacy_feature_dict)
    assert parsed.geometry is None
    assert parsed.geometry_validation_status is None
    assert parsed.geometry_distance_m is None
    assert parsed.geometry_fallback_reason is None

    # Modern feature with geometry
    modern_feature_dict = {
        **legacy_feature_dict,
        "geometry": {"type": "Point", "coordinates": [77.59, 12.97]},
        "geometry_validation_status": "valid",
        "geometry_distance_m": 1500.0,
        "geometry_distance_basis": "WGS84 ellipsoidal geodesic point-to-point distance",
    }
    modern_parsed = OSMInfrastructureFeature.model_validate(modern_feature_dict)
    assert modern_parsed.geometry == {"type": "Point", "coordinates": [77.59, 12.97]}
    assert modern_parsed.geometry_validation_status == "valid"
    assert modern_parsed.geometry_distance_m == 1500.0

    # Snapshot container
    obs = OSMInfrastructureObservations.model_validate({
        "status": "available",
        "features": [legacy_feature_dict, modern_feature_dict],
    })
    assert len(obs.features) == 2
    assert obs.features[0].geometry is None
    assert obs.features[1].geometry is not None


def test_oversized_response_payload_triggers_safe_fallback() -> None:
    settings = Settings(overpass_max_response_bytes=1024)  # Minimum allowed is 1024 bytes
    # Build payload with long tags so raw JSON string exceeds 1024 bytes
    raw_geom = [
        {"lat": 12.971, "lon": 77.591},
        {"lat": 12.973, "lon": 77.593},
    ]
    center = {"lat": 12.972, "lon": 77.592}
    body = {
        "elements": [
            {
                "type": "way",
                "id": 991122,
                "center": center,
                "geometry": raw_geom,
                "tags": {f"dummy_key_{i}": f"dummy_value_padding_{i}" * 10 for i in range(25)},
            }
        ]
    }
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    client._settings = settings
    res = client.nearby_power_features(12.970, 77.590, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "unavailable"
    assert "exceeded configured size limit" in feat["geometry_fallback_reason"]
    assert feat["distance_m"] is not None
    assert feat["distance_basis"] == "overpass_bbox_center"


def test_way_missing_geometry_triggers_safe_fallback() -> None:
    center = {"lat": 12.972, "lon": 77.592}
    body = {
        "elements": [
            {
                "type": "way",
                "id": 991133,
                "center": center,
                # No "geometry" field returned by Overpass
                "tags": {"power": "line"},
            }
        ]
    }
    client = OverpassClient(client=httpx.Client(transport=_MockTransport(body)))
    res = client.nearby_power_features(12.970, 77.590, 15000)

    feat = res["features"][0]
    assert feat["geometry"] is None
    assert feat["geometry_validation_status"] == "unavailable"
    assert "No geometry coordinates returned for way" in feat["geometry_fallback_reason"]
    assert feat["distance_m"] is not None
    assert feat["distance_basis"] == "overpass_bbox_center"


def test_pdf_report_rendering_with_osm_geometry_states() -> None:
    import json
    from app.services.report import build_feasibility_report
    from app.services.report_pdf import render_feasibility_report_pdf
    from tests.test_report import GENERATED_AT, _complete_assessment

    assessment = _complete_assessment()
    # Populate infrastructure_json with features in various geometry states
    infra = json.loads(assessment.infrastructure_json)
    infra["features"] = [
        # 1. Valid Polygon
        {
            "osm_type": "way",
            "osm_id": 101,
            "name": "Valid Substation Area",
            "category": "substation",
            "power_tag": "substation",
            "distance_m": 2200.0,
            "distance_basis": "overpass_bbox_center",
            "geometry": {"type": "Polygon", "coordinates": [[[77.59, 12.97], [77.59, 12.98], [77.60, 12.98], [77.60, 12.97], [77.59, 12.97]]]},
            "geometry_validation_status": "valid",
            "geometry_distance_m": 1200.0,
            "geometry_distance_basis": "Minimum straight-line distance to polygon boundary in local WGS84 AEQD projection",
            "geometry_is_contained": False,
            "tags": {"power": "substation"},
            "quality_flags": [],
        },
        # 2. Invalid Geometry
        {
            "osm_type": "way",
            "osm_id": 102,
            "name": "Invalid Geometry Way",
            "category": "substation",
            "power_tag": "substation",
            "distance_m": 3500.0,
            "distance_basis": "overpass_bbox_center",
            "geometry": None,
            "geometry_validation_status": "invalid",
            "geometry_distance_m": None,
            "geometry_fallback_reason": "Polygon validation failed (linear_ring_0_not_closed); bounding-box center geodesic distance is preserved.",
            "tags": {"power": "substation"},
            "quality_flags": [],
        },
        # 3. Unavailable / Fallback
        {
            "osm_type": "way",
            "osm_id": 103,
            "name": "Oversized Way",
            "category": "line",
            "power_tag": "line",
            "distance_m": 1100.0,
            "distance_basis": "overpass_bbox_center",
            "geometry": None,
            "geometry_validation_status": "unavailable",
            "geometry_fallback_reason": "Way vertex count (2500) exceeds configured limit (2000); bounding-box center geodesic distance is preserved.",
            "tags": {"power": "line"},
            "quality_flags": [],
        },
        # 4. Legacy feature without geometry fields
        {
            "osm_type": "node",
            "osm_id": 104,
            "name": "Legacy Node",
            "category": "transformer",
            "power_tag": "transformer",
            "distance_m": 800.0,
            "distance_basis": "osm_node_coordinate",
            "tags": {"power": "transformer"},
            "quality_flags": [],
        },
    ]
    assessment.infrastructure_json = json.dumps(infra)

    report = build_feasibility_report(assessment, report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000
