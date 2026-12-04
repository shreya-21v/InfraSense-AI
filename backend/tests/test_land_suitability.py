from typing import Any

import pytest
from pyproj import Geod

from app.services.land_suitability import analyze_land_suitability


class FakeSiteContextProvider:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result
        self.calls: list[tuple[float, float, int]] = []

    def site_land_context(self, latitude: float, longitude: float, road_radius_m: int) -> dict[str, Any]:
        self.calls.append((latitude, longitude, road_radius_m))
        return self.result


def _context(
    *,
    areas: list[dict[str, Any]] | None = None,
    roads: list[dict[str, Any]] | None = None,
    status: str = "success",
    available: bool = True,
    diagnostics: dict[str, Any] | None = None,
    upstream_remark: str | None = None,
) -> dict[str, Any]:
    return {
        "available": available,
        "lookup_status": status,
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass.example/interpreter",
        "source_data_timestamp": "2026-10-31T09:45:00Z",
        "retrieved_at": "2026-10-31T10:00:00+00:00" if available else None,
        "landuse_areas": areas or [],
        "road_ways": roads or [],
        "diagnostics": diagnostics,
        "upstream_remark": upstream_remark,
        "error": "Overpass timed out" if not available else None,
    }


def _road(osm_id: int, geometry: list[dict[str, float]], highway: str = "primary") -> dict[str, Any]:
    return {
        "type": "way",
        "id": osm_id,
        "tags": {"highway": highway, "name": f"Road {osm_id}"},
        "geometry": geometry,
    }


def test_valid_site_reports_osm_land_tags_road_distance_and_provenance() -> None:
    provider = FakeSiteContextProvider(_context(
        areas=[{"type": "area", "id": 711, "tags": {"landuse": "industrial", "name": "Mapped estate"}}],
        roads=[_road(812, [{"lat": 0.01, "lon": -0.01}, {"lat": 0.01, "lon": 0.01}])],
    ))

    result = analyze_land_suitability(0, 0, site_context_provider=provider, road_radius_m=5000)

    land = result["indicators"]["land_use"]
    road = result["indicators"]["road_proximity"]
    assert land["status"] == "evaluated"
    assert land["value"]["mapped_areas"][0]["tags"] == {"landuse": "industrial"}
    assert road["status"] == "evaluated"
    assert road["value"]["nearest_road"]["osm_id"] == 812
    assert 1100 < road["value"]["nearest_road"]["distance_m"] < 1125
    assert road["distance_type"] == "straight_line_to_road_geometry"
    assert road["source_data_timestamp"] == "2026-10-31T09:45:00Z"
    assert road["retrieved_at"] is not None
    assert road["spatial_resolution"] is None
    assert provider.calls == [(0, 0, 5000)]
    assert result["summary"]["scored"] is False
    assert result["summary"]["status_counts"]["data_unavailable"] == 2


@pytest.mark.parametrize("latitude,longitude", [(91, 0), (0, 181), (float("nan"), 0), (True, 0)])
def test_invalid_coordinates_are_rejected(latitude: float, longitude: float) -> None:
    provider = FakeSiteContextProvider(_context())
    with pytest.raises(ValueError):
        analyze_land_suitability(latitude, longitude, site_context_provider=provider)
    assert provider.calls == []


@pytest.mark.parametrize("radius", [499, 15001, True])
def test_invalid_road_search_radius_is_rejected(radius: int) -> None:
    with pytest.raises(ValueError):
        analyze_land_suitability(0, 0, site_context_provider=FakeSiteContextProvider(_context()), road_radius_m=radius)


def test_empty_success_is_distinct_from_lookup_failure() -> None:
    empty = analyze_land_suitability(0, 0, site_context_provider=FakeSiteContextProvider(_context()))
    failed = analyze_land_suitability(
        0,
        0,
        site_context_provider=FakeSiteContextProvider(_context(available=False, status="unavailable")),
    )

    assert empty["indicators"]["land_use"]["status"] == "no_feature_found"
    assert empty["indicators"]["road_proximity"]["status"] == "no_feature_found"
    assert failed["indicators"]["land_use"]["status"] == "lookup_failed"
    assert failed["indicators"]["road_proximity"]["status"] == "lookup_failed"
    assert "Overpass timed out" in failed["indicators"]["road_proximity"]["message"]


def test_conflicting_landuse_tags_and_partial_upstream_are_inconclusive() -> None:
    conflicting = _context(areas=[
        {"type": "area", "id": 1, "tags": {"landuse": "industrial"}},
        {"type": "area", "id": 2, "tags": {"landuse": "residential"}},
    ])
    partial = _context(status="partial", upstream_remark="Some data could not be returned")

    result = analyze_land_suitability(0, 0, site_context_provider=FakeSiteContextProvider(conflicting))
    partial_result = analyze_land_suitability(0, 0, site_context_provider=FakeSiteContextProvider(partial))

    assert result["indicators"]["land_use"]["status"] == "inconclusive"
    assert len(result["indicators"]["land_use"]["value"]["mapped_areas"]) == 2
    assert partial_result["indicators"]["land_use"]["status"] == "inconclusive"
    assert partial_result["indicators"]["road_proximity"]["status"] == "inconclusive"


def test_malformed_road_geometry_does_not_become_no_feature_found() -> None:
    context = _context(roads=[_road(44, [{"lat": 95, "lon": 0}, {"lat": 95, "lon": 1}])])

    result = analyze_land_suitability(0, 0, site_context_provider=FakeSiteContextProvider(context))

    assert result["indicators"]["road_proximity"]["status"] == "inconclusive"
    assert result["indicators"]["road_proximity"]["value"]["nearest_road"] is None


def test_road_search_radius_includes_boundary_but_excludes_outside_geometry() -> None:
    geod = Geod(ellps="WGS84")
    _lon_on_boundary, lat_on_boundary, _ = geod.fwd(0, 0, 0, 5000)
    _lon_outside, lat_outside, _ = geod.fwd(0, 0, 0, 5000.5)
    roads = [
        _road(1, [{"lat": lat_on_boundary, "lon": -0.001}, {"lat": lat_on_boundary, "lon": 0.001}]),
        _road(2, [{"lat": lat_outside, "lon": -0.001}, {"lat": lat_outside, "lon": 0.001}]),
    ]

    result = analyze_land_suitability(
        0,
        0,
        site_context_provider=FakeSiteContextProvider(_context(roads=roads)),
        road_radius_m=5000,
    )
    road = result["indicators"]["road_proximity"]

    assert road["status"] == "evaluated"
    assert road["value"]["nearest_road"]["osm_id"] == 1
    assert road["value"]["nearest_road"]["distance_m"] <= 5000.01
