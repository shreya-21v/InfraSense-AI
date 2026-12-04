"""Descriptive land-context indicators with explicit provider and coverage limits."""

from collections import Counter
from typing import Any, Protocol

from app.clients.overpass import OSM_ATTRIBUTION, OverpassClient
from app.config import get_settings
from app.services.geo import (
    geodesic_distance_m,
    local_distance_transformer,
    point_to_linestring_distance_m,
)

INDICATOR_STATUSES = (
    "evaluated",
    "no_feature_found",
    "data_unavailable",
    "lookup_failed",
    "inconclusive",
)
ROAD_HIGHWAY_TAGS = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "service",
    "road",
}
LAND_CONTEXT_TAGS = ("landuse", "landcover", "natural")
ROAD_RADIUS_BOUNDARY_TOLERANCE_M = 0.01


class SiteContextProvider(Protocol):
    """Provider interface for point land-use context and nearby road geometry."""

    def site_land_context(
        self, latitude: float, longitude: float, road_radius_m: int
    ) -> dict[str, Any]: ...


class FloodHazardProvider(Protocol):
    """Provider interface for a documented, spatially queryable flood dataset."""

    def evaluate(self, latitude: float, longitude: float) -> dict[str, Any]: ...


class TerrainProvider(Protocol):
    """Provider interface for a licensed, queryable elevation/terrain dataset."""

    def evaluate(self, latitude: float, longitude: float) -> dict[str, Any]: ...


class UnconfiguredFloodHazardProvider:
    def evaluate(self, latitude: float, longitude: float) -> dict[str, Any]:
        return _unavailable_indicator(
            "flood_hazard",
            "No licensed, programmatically queryable flood-hazard provider is configured. "
            "Flood exposure was not evaluated; absence of a mapped feature cannot establish safety.",
            "A suitable flood-hazard dataset and permitted point-query method are required.",
        )


class UnconfiguredTerrainProvider:
    def evaluate(self, latitude: float, longitude: float) -> dict[str, Any]:
        return _unavailable_indicator(
            "terrain",
            "No licensed, programmatically queryable elevation model is configured. "
            "Elevation, slope, and drainage characteristics were not evaluated.",
            "A suitable elevation raster/service and permitted point-query method are required.",
        )


def analyze_land_suitability(
    latitude: float,
    longitude: float,
    *,
    site_context_provider: SiteContextProvider | None = None,
    flood_provider: FloodHazardProvider | None = None,
    terrain_provider: TerrainProvider | None = None,
    road_radius_m: int | None = None,
) -> dict[str, Any]:
    """Return source-backed indicators without producing an overall suitability score."""
    geodesic_distance_m(latitude, longitude, latitude, longitude)
    settings = get_settings()
    if road_radius_m is None:
        road_radius_m = settings.land_suitability_road_radius_m
    if type(road_radius_m) is not int or not 500 <= road_radius_m <= 15000:
        raise ValueError("Road search radius must be an integer between 500 and 15000 metres.")

    provider = site_context_provider or OverpassClient()
    context = provider.site_land_context(latitude, longitude, road_radius_m)
    indicators = {
        "land_use": _land_use_indicator(context),
        "road_proximity": _road_proximity_indicator(
            context, latitude, longitude, road_radius_m
        ),
        "flood_hazard": (flood_provider or UnconfiguredFloodHazardProvider()).evaluate(
            latitude, longitude
        ),
        "terrain": (terrain_provider or UnconfiguredTerrainProvider()).evaluate(
            latitude, longitude
        ),
    }
    counts = Counter(indicator["status"] for indicator in indicators.values())
    summary = (
        f"{counts['evaluated']} indicators evaluated; "
        f"{counts['no_feature_found']} had no mapped feature in the query; "
        f"{counts['data_unavailable']} data sources are unavailable; "
        f"{counts['lookup_failed']} lookups failed; "
        f"{counts['inconclusive']} results are inconclusive. "
        "No combined land-suitability score or approval is produced."
    )
    return {
        "analysis_version": "1",
        "query_center": {"latitude": latitude, "longitude": longitude},
        "parameters": {"road_search_radius_m": road_radius_m},
        "indicators": indicators,
        "summary": {
            "status_counts": {status: counts[status] for status in INDICATOR_STATUSES},
            "message": summary,
            "scored": False,
        },
        "limitations": [
            "OpenStreetMap tags and geometry are crowd-sourced and may be incomplete, stale, or generalized.",
            "Mapped land-use tags do not establish ownership, zoning, permitted industrial use, or environmental clearance.",
            "A road proximity measurement is straight-line distance to mapped road geometry, not road-network distance, legal access, or proof of site ingress.",
            "No flood or terrain conclusion is available unless a suitable provider is configured.",
        ],
    }


def land_suitability_not_recorded() -> dict[str, Any]:
    """Compatibility payload for assessments saved before Phase 2."""
    message = (
        "This assessment predates land-suitability analysis. Create a new assessment to run current indicators."
    )
    indicator_messages = {
        "land_use": "No mapped land-use result was recorded for this assessment.",
        "road_proximity": "No road-proximity result was recorded for this assessment.",
        "flood_hazard": "No flood-hazard result was recorded for this assessment.",
        "terrain": "No terrain result was recorded for this assessment.",
    }
    indicators = {
        name: _unavailable_indicator(
            name, indicator_message, "No analysis was recorded for this assessment."
        )
        for name, indicator_message in indicator_messages.items()
    }
    return {
        "analysis_version": None,
        "query_center": None,
        "parameters": {},
        "indicators": indicators,
        "summary": {
            "status_counts": {status: 4 if status == "data_unavailable" else 0 for status in INDICATOR_STATUSES},
            "message": message,
            "scored": False,
        },
        "limitations": ["This assessment predates Phase 2; no land-suitability analysis was stored."],
    }


def _land_use_indicator(context: dict[str, Any]) -> dict[str, Any]:
    metadata = _source_metadata(context)
    if not context.get("available"):
        return _indicator(
            "land_use",
            "lookup_failed",
            context.get("error") or "The OSM point land-use lookup failed.",
            method="Overpass is_in(latitude, longitude) for mapped landuse, landcover, and natural areas.",
            **metadata,
        )

    areas: list[dict[str, Any]] = []
    diagnostics = context.get("diagnostics") or {}
    malformed = int(diagnostics.get("skipped_landuse_elements", 0)) + int(
        diagnostics.get("skipped_unclassified_elements", 0)
    )
    partial_response = bool(context.get("upstream_remark"))
    for element in context.get("landuse_areas") or []:
        if (
            not isinstance(element, dict)
            or element.get("type") != "area"
            or type(element.get("id")) is not int
            or not isinstance(element.get("tags"), dict)
        ):
            malformed += 1
            continue
        tags = element["tags"]
        observed_tags = {
            key: value.strip()
            for key in LAND_CONTEXT_TAGS
            if isinstance((value := tags.get(key)), str) and value.strip()
        }
        if not observed_tags:
            malformed += 1
            continue
        areas.append({
            "osm_type": "area",
            "osm_id": element["id"],
            "name": tags.get("name") if isinstance(tags.get("name"), str) else None,
            "tags": observed_tags,
        })

    if not areas and not malformed and not partial_response:
        return _indicator(
            "land_use",
            "no_feature_found",
            "No mapped OSM land-use or land-cover area was returned as containing the site point. This is not evidence of a particular land use.",
            value={"mapped_areas": []},
            method="Overpass is_in(latitude, longitude) against generated OSM areas; exact point containment, not parcel or zoning analysis.",
            **metadata,
        )
    if not areas:
        return _indicator(
            "land_use",
            "inconclusive",
            "No usable mapped area classification was returned; the upstream response was partial or contained malformed elements.",
            value={"mapped_areas": []},
            method="Overpass is_in(latitude, longitude) against generated OSM areas; exact point containment, not parcel or zoning analysis.",
            warnings=context.get("warnings") or [],
            **metadata,
        )

    distinct_landuse = {
        area["tags"].get("landuse") for area in areas if area["tags"].get("landuse")
    }
    status = "inconclusive" if malformed or partial_response or len(distinct_landuse) > 1 else "evaluated"
    message = (
        "OSM returned overlapping areas with different landuse tags; all observed tags are shown without ranking them."
        if len(distinct_landuse) > 1
        else "Mapped OSM area tags covering the site point are shown as descriptive context only."
    )
    if malformed or partial_response:
        message += " The upstream response was partial or contained unusable elements."
    return _indicator(
        "land_use",
        status,
        message,
        value={"mapped_areas": areas},
        method="Overpass is_in(latitude, longitude) against generated OSM areas; exact point containment, not parcel or zoning analysis.",
        warnings=context.get("warnings") or [],
        **metadata,
    )


def _road_proximity_indicator(
    context: dict[str, Any], latitude: float, longitude: float, radius_m: int
) -> dict[str, Any]:
    metadata = _source_metadata(context)
    method = (
        "Minimum straight-line distance from the site point to returned OSM highway way segments, "
        "computed in a local WGS84 azimuthal-equidistant projection."
    )
    if not context.get("available"):
        return _indicator(
            "road_proximity",
            "lookup_failed",
            context.get("error") or "The OSM road lookup failed.",
            method=method,
            search_radius_m=radius_m,
            distance_type="straight_line_to_road_geometry",
            **metadata,
        )

    transformer = local_distance_transformer(latitude, longitude)
    roads: list[dict[str, Any]] = []
    diagnostics = context.get("diagnostics") or {}
    malformed = int(diagnostics.get("skipped_road_elements", 0)) + int(
        diagnostics.get("skipped_unclassified_elements", 0)
    )
    partial_response = bool(context.get("upstream_remark"))
    for element in context.get("road_ways") or []:
        if (
            not isinstance(element, dict)
            or element.get("type") != "way"
            or type(element.get("id")) is not int
            or not isinstance(element.get("tags"), dict)
        ):
            malformed += 1
            continue
        tags = element["tags"]
        highway = tags.get("highway")
        if not isinstance(highway, str) or highway.strip() not in ROAD_HIGHWAY_TAGS:
            continue
        geometry = element.get("geometry")
        if not isinstance(geometry, list) or len(geometry) < 2:
            malformed += 1
            continue
        coordinates: list[tuple[Any, Any]] = []
        invalid_vertex = False
        for vertex in geometry:
            if not isinstance(vertex, dict):
                coordinates.append((float("nan"), float("nan")))
                invalid_vertex = True
                continue
            coordinates.append((vertex.get("lat"), vertex.get("lon")))
            try:
                geodesic_distance_m(vertex.get("lat"), vertex.get("lon"), vertex.get("lat"), vertex.get("lon"))
            except (TypeError, ValueError, OverflowError):
                invalid_vertex = True

        distance = point_to_linestring_distance_m(coordinates, transformer)
        if distance is None:
            malformed += 1
            continue
        if invalid_vertex:
            malformed += 1
        if distance <= radius_m + ROAD_RADIUS_BOUNDARY_TOLERANCE_M:
            roads.append({
                "osm_type": "way",
                "osm_id": element["id"],
                "highway": highway.strip(),
                "name": tags.get("name") if isinstance(tags.get("name"), str) else None,
                "distance_m": distance,
                "distance_type": "straight_line_to_road_geometry",
            })

    roads.sort(key=lambda road: road["distance_m"])
    if not roads and malformed == 0 and not partial_response:
        return _indicator(
            "road_proximity",
            "no_feature_found",
            f"No matching mapped road geometry was returned within {radius_m} m. This is not proof that no road exists.",
            value={"nearest_road": None},
            method=method,
            search_radius_m=radius_m,
            distance_type="straight_line_to_road_geometry",
            **metadata,
        )

    status = "inconclusive" if malformed or partial_response else "evaluated"
    nearest = roads[0] if roads else None
    message = (
        f"Nearest mapped road geometry is {nearest['distance_m']:.1f} m away in a straight line. "
        "This does not establish road-network distance or site access."
        if nearest
        else "The upstream road response was partial or malformed; no conclusive distance can be reported."
    )
    if status == "inconclusive":
        message += " The upstream response or road geometry was partial."
    return _indicator(
        "road_proximity",
        status,
        message,
        value={"nearest_road": nearest},
        method=method,
        search_radius_m=radius_m,
        distance_type="straight_line_to_road_geometry",
        warnings=context.get("warnings") or [],
        **metadata,
    )


def _source_metadata(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_name": context.get("source_name"),
        "source_url": context.get("source_url"),
        "source_data_timestamp": context.get("source_data_timestamp"),
        "retrieved_at": context.get("retrieved_at"),
        "license_attribution": OSM_ATTRIBUTION if context.get("source_name") else None,
        "spatial_resolution": None,
    }


def _unavailable_indicator(indicator_id: str, message: str, limitation: str) -> dict[str, Any]:
    return _indicator(
        indicator_id,
        "data_unavailable",
        message,
        method=None,
        source_name=None,
        source_url=None,
        source_data_timestamp=None,
        retrieved_at=None,
        license_attribution=None,
        spatial_resolution=None,
        warnings=[limitation],
    )


def _indicator(
    indicator_id: str,
    status: str,
    message: str,
    *,
    method: str | None,
    value: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    search_radius_m: int | None = None,
    distance_type: str | None = None,
    source_name: str | None = None,
    source_url: str | None = None,
    source_data_timestamp: str | None = None,
    retrieved_at: str | None = None,
    license_attribution: str | None = None,
    spatial_resolution: str | None = None,
) -> dict[str, Any]:
    return {
        "indicator_id": indicator_id,
        "status": status,
        "message": message,
        "value": value,
        "method": method,
        "search_radius_m": search_radius_m,
        "distance_type": distance_type,
        "source_name": source_name,
        "source_url": source_url,
        "source_data_timestamp": source_data_timestamp,
        "retrieved_at": retrieved_at,
        "license_attribution": license_attribution,
        "spatial_resolution": spatial_resolution,
        "warnings": warnings or [],
    }
