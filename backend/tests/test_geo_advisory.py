"""Unit tests for Phase 6.5.2 geospatial consistency advisory."""

from __future__ import annotations

import pytest
from app.api.routes.geo_advisory import get_location_advisory
from app.services.geo_advisory import (
    INDUSTRIAL_REFERENCE_ANCHORS,
    evaluate_location_advisory,
    find_matching_anchor,
)


def test_wgs84_coordinate_bounds_enforcement() -> None:
    """Invalid coordinates outside WGS84 limits must raise ValueError."""
    with pytest.raises(ValueError, match="WGS84 latitude and longitude ranges"):
        evaluate_location_advisory(95.0, 77.0)

    with pytest.raises(ValueError, match="WGS84 latitude and longitude ranges"):
        evaluate_location_advisory(13.0, 195.0)

    with pytest.raises(ValueError, match="Coordinates must be finite numbers"):
        evaluate_location_advisory(float("nan"), 77.0)


def test_documented_anchors_have_required_metadata() -> None:
    """Every reference anchor must define coordinates, scope, source, and threshold."""
    assert len(INDUSTRIAL_REFERENCE_ANCHORS) >= 5
    for anchor_id, anchor in INDUSTRIAL_REFERENCE_ANCHORS.items():
        assert -90 <= anchor["latitude"] <= 90
        assert -180 <= anchor["longitude"] <= 180
        assert anchor["threshold_km"] > 0
        assert len(anchor["source"]) > 10
        assert len(anchor["geographic_scope"]) > 10


def test_find_matching_anchor_by_city_or_state() -> None:
    """Matches anchors case-insensitively by city, state, or corridor name."""
    peenya = find_matching_anchor(state="Karnataka", city="Bengaluru")
    assert peenya is not None
    assert peenya["anchor_id"] == "peenya_bengaluru"

    okhla = find_matching_anchor(state="Delhi", city="South Delhi")
    assert okhla is not None
    assert okhla["anchor_id"] == "okhla_delhi"

    pune = find_matching_anchor(state="Maharashtra", city="Pune")
    assert pune is not None
    assert pune["anchor_id"] == "chakan_pune"

    unmatched = find_matching_anchor(state="Alaska", city="Anchorage")
    assert unmatched is None


def test_bengaluru_mismatch_advisory_for_gulf_of_aden_coordinates() -> None:
    """Assessment a07c0e94 coordinates (13.098, 49.52) in Gulf of Aden trigger advisory warning."""
    result = evaluate_location_advisory(
        latitude=13.098,
        longitude=49.52,
        state="Karnataka",
        city="Bengaluru",
    )
    assert result["status"] == "mismatch_advisory"
    assert result["warning"] is True
    assert result["is_blocking"] is False  # Non-blocking advisory
    assert result["straight_line_distance_km"] > 2500  # ~3,035 km away
    assert "approximately" in result["advisory_message"]
    assert "straight-line geodesic distance" in result["advisory_message"]
    assert "Bangalore / Peenya" in result["advisory_message"]


def test_bengaluru_consistent_coordinates_within_threshold() -> None:
    """Valid coordinates in Peenya Industrial Estate show consistent status without warning."""
    result = evaluate_location_advisory(
        latitude=13.028,
        longitude=77.518,
        state="Karnataka",
        city="Bengaluru",
    )
    assert result["status"] == "consistent"
    assert result["warning"] is False
    assert result["is_blocking"] is False
    assert result["straight_line_distance_km"] < 5.0
    assert "within" in result["advisory_message"]


def test_unmatched_anchor_returns_valid_status_without_warning() -> None:
    """Valid coordinates without a matching industrial corridor anchor remain valid and non-blocking."""
    result = evaluate_location_advisory(
        latitude=25.0,
        longitude=85.0,
        state="Bihar",
        city="Patna",
    )
    assert result["status"] == "no_anchor"
    assert result["warning"] is False
    assert result["is_blocking"] is False


def test_location_advisory_api_endpoint() -> None:
    """API endpoint function get_location_advisory returns structured advisory JSON."""
    data = get_location_advisory(
        latitude=13.098,
        longitude=49.52,
        state="Karnataka",
        city="Bengaluru",
    )
    assert data["status"] == "mismatch_advisory"
    assert data["warning"] is True
    assert data["is_blocking"] is False
    assert data["straight_line_distance_km"] > 2500

    # Also test error handling branch
    invalid_data = get_location_advisory(
        latitude=130.0,
        longitude=49.52,
    )
    assert invalid_data["status"] == "invalid_coordinates"
    assert invalid_data["warning"] is True
    assert invalid_data["is_blocking"] is True
