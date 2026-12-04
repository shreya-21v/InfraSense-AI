"""Geospatial consistency advisory service.

Validates coordinates and provides non-blocking reference-distance advisories
against documented industrial corridor and city reference anchors.
"""

from __future__ import annotations

import logging
from typing import Any

from app.clients.overpass import OverpassClient
from app.services.geo import geodesic_distance_m

logger = logging.getLogger(__name__)

# Documented reference anchors for major industrial corridors.
# Each anchor defines documented coordinates, administrative scope, source agency,
# and advisory distance threshold in kilometres.
INDUSTRIAL_REFERENCE_ANCHORS: dict[str, dict[str, Any]] = {
    "peenya_bengaluru": {
        "anchor_id": "peenya_bengaluru",
        "name": "Bangalore / Peenya Industrial Estate",
        "state": "Karnataka",
        "city": "Bengaluru",
        "alternate_names": ["bangalore", "bengaluru", "peenya", "karnataka"],
        "latitude": 13.028,
        "longitude": 77.518,
        "source": "Karnataka Industrial Areas Development Board (KIADB) / Peenya Phase-I",
        "geographic_scope": "Bangalore Urban & Rural Metropolitan Area and KIADB Peenya industrial clusters",
        "threshold_km": 75.0,
    },
    "okhla_delhi": {
        "anchor_id": "okhla_delhi",
        "name": "NCR / Okhla Industrial Area",
        "state": "Delhi",
        "city": "South Delhi",
        "alternate_names": ["ncr", "delhi", "new delhi", "south delhi", "okhla"],
        "latitude": 28.528,
        "longitude": 77.279,
        "source": "Delhi Development Authority (DDA) / Master Plan of Delhi / Okhla Phase-I",
        "geographic_scope": "National Capital Region (NCR) industrial corridor (Delhi, Noida, Gurugram, Faridabad)",
        "threshold_km": 75.0,
    },
    "chakan_pune": {
        "anchor_id": "chakan_pune",
        "name": "Pune / Chakan MIDC Corridor",
        "state": "Maharashtra",
        "city": "Pune",
        "alternate_names": ["pune", "chakan", "midc", "maharashtra"],
        "latitude": 18.756,
        "longitude": 73.854,
        "source": "Maharashtra Industrial Development Corporation (MIDC) Chakan Phase-II",
        "geographic_scope": "Pune Metropolitan Region and Chakan-Talegaon automobile and fabrication belt",
        "threshold_km": 75.0,
    },
    "sanand_gujarat": {
        "anchor_id": "sanand_gujarat",
        "name": "Gujarat / Sanand Industrial Zone",
        "state": "Gujarat",
        "city": "Ahmedabad",
        "alternate_names": ["ahmedabad", "sanand", "gidc", "gujarat"],
        "latitude": 22.986,
        "longitude": 72.378,
        "source": "Gujarat Industrial Development Corporation (GIDC) Sanand-II",
        "geographic_scope": "Ahmedabad Metropolitan Area and Sanand GIDC engineering and automotive zone",
        "threshold_km": 75.0,
    },
    "sriperumbudur_chennai": {
        "anchor_id": "sriperumbudur_chennai",
        "name": "Chennai / Sriperumbudur Corridor",
        "state": "Tamil Nadu",
        "city": "Kanchipuram",
        "alternate_names": ["chennai", "sriperumbudur", "kanchipuram", "tamil nadu", "sipcot"],
        "latitude": 12.968,
        "longitude": 79.942,
        "source": "State Industries Promotion Corporation of Tamil Nadu (SIPCOT) Sriperumbudur Industrial Park",
        "geographic_scope": "Chennai Metropolitan Area and Sriperumbudur-Oragadam industrial cluster",
        "threshold_km": 75.0,
    },
}

_DISCLAIMER_NOTE = (
    "This location consistency check is an advisory based on straight-line geodesic distance "
    "to known reference anchors, not road distance or proof of the actual site location. "
    "Valid coordinates are not blocked merely because they are outside an arbitrary bounding box, "
    "and OpenStreetMap administrative boundaries are not authoritative legal verification."
)


def find_matching_anchor(state: str | None = None, city: str | None = None) -> dict[str, Any] | None:
    """Find a documented reference anchor matching user-entered state or city."""
    tokens: list[str] = []
    if city and city.strip():
        tokens.extend(city.strip().lower().split())
    if state and state.strip():
        tokens.extend(state.strip().lower().split())

    if not tokens:
        return None

    for anchor in INDUSTRIAL_REFERENCE_ANCHORS.values():
        alt_names = anchor["alternate_names"]
        for token in tokens:
            if token in alt_names or any(token in alt for alt in alt_names):
                return anchor
    return None


def evaluate_location_advisory(
    latitude: float,
    longitude: float,
    state: str | None = None,
    city: str | None = None,
    *,
    overpass_client: OverpassClient | None = None,
    check_boundary: bool = False,
) -> dict[str, Any]:
    """Evaluate coordinate location against global WGS84 bounds and reference anchors.

    Returns a structured, non-blocking advisory dictionary.
    """
    # 1. Global WGS84 Validation
    geodesic_distance_m(latitude, longitude, latitude, longitude)

    anchor = find_matching_anchor(state=state, city=city)

    result: dict[str, Any] = {
        "latitude": latitude,
        "longitude": longitude,
        "status": "valid",
        "warning": False,
        "advisory_message": None,
        "reference_anchor": None,
        "straight_line_distance_km": None,
        "threshold_km": None,
        "boundary_signal": None,
        "disclaimer": _DISCLAIMER_NOTE,
        "is_blocking": False,
    }

    if anchor is not None:
        anchor_lat = anchor["latitude"]
        anchor_lon = anchor["longitude"]
        dist_m = geodesic_distance_m(latitude, longitude, anchor_lat, anchor_lon)
        dist_km = round(dist_m / 1000.0, 1)
        threshold_km = anchor["threshold_km"]

        result["reference_anchor"] = {
            "anchor_id": anchor["anchor_id"],
            "name": anchor["name"],
            "state": anchor["state"],
            "city": anchor["city"],
            "latitude": anchor_lat,
            "longitude": anchor_lon,
            "source": anchor["source"],
            "geographic_scope": anchor["geographic_scope"],
        }
        result["straight_line_distance_km"] = dist_km
        result["threshold_km"] = threshold_km

        if dist_km > threshold_km:
            result["status"] = "mismatch_advisory"
            result["warning"] = True
            result["advisory_message"] = (
                f"The entered coordinates ({latitude:.4f}°N, {longitude:.4f}°E) are approximately "
                f"{dist_km:,.1f} km (straight-line geodesic distance) from the selected "
                f"{anchor['name']} reference anchor ({anchor_lat:.4f}°N, {anchor_lon:.4f}°E), "
                f"which exceeds the expected {threshold_km:.0f} km radius. Please verify your coordinates."
            )
        else:
            result["status"] = "consistent"
            result["advisory_message"] = (
                f"Coordinates are within {dist_km:.1f} km of the documented {anchor['name']} reference anchor."
            )
    else:
        result["status"] = "no_anchor"
        result["advisory_message"] = (
            "Coordinates are within valid global WGS84 bounds. No specific industrial corridor anchor matched."
        )

    # 2. Administrative Boundary Lookup (non-blocking signal via Overpass is_in)
    if check_boundary:
        client = overpass_client or OverpassClient()
        boundary_result = _lookup_administrative_boundary(client, latitude, longitude)
        result["boundary_signal"] = boundary_result
        if boundary_result.get("warning"):
            result["warning"] = True

    return result


def _lookup_administrative_boundary(
    client: OverpassClient,
    latitude: float,
    longitude: float,
) -> dict[str, Any]:
    """Non-blocking administrative boundary signal using Overpass is_in."""
    query = f"""
[out:json][timeout:10];
is_in({latitude},{longitude})->.containing;
area.containing["boundary"="administrative"]["admin_level"~"^(2|4)$"];
out tags;
""".strip()
    try:
        response = client._execute_query(query)
        payload = response.get("payload")
        if not payload or "elements" not in payload:
            return {
                "status": "unavailable",
                "message": "Administrative boundary lookup unavailable; no mismatch inferred.",
                "osm_areas": [],
            }
        elements = payload["elements"]
        areas = []
        for el in elements:
            tags = el.get("tags", {})
            name = tags.get("name") or tags.get("name:en")
            admin_level = tags.get("admin_level")
            if name:
                areas.append({"name": name, "admin_level": admin_level})

        if not areas:
            return {
                "status": "inconclusive",
                "message": "No containing administrative boundary found in OpenStreetMap.",
                "osm_areas": [],
            }

        return {
            "status": "evaluated",
            "message": f"Containing administrative boundaries found: {', '.join(a['name'] for a in areas)}.",
            "osm_areas": areas,
        }
    except Exception as exc:
        logger.warning("Overpass administrative boundary lookup error: %s", exc)
        return {
            "status": "unavailable",
            "message": "Administrative boundary lookup failed; no mismatch inferred.",
            "osm_areas": [],
        }
