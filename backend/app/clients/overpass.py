from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.services.geo import geodesic_distance_m, parse_osm_voltage_kv

OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL). Features are mapped geography, not proof of electrical connectivity."


class OverpassClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def nearby_power_features(self, latitude: float, longitude: float, radius_m: int) -> dict[str, Any]:
        retrieved_at = datetime.now(timezone.utc).isoformat()
        query = _build_query(latitude, longitude, radius_m, int(self._settings.overpass_timeout_seconds))
        own_client = self._client is None
        client = self._client or httpx.Client(
            timeout=self._settings.overpass_timeout_seconds + 5,
            headers={"User-Agent": self._settings.http_user_agent},
        )
        try:
            response = client.post(
                self._settings.overpass_url,
                content=query.encode("utf-8"),
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            return _unavailable(
                retrieved_at,
                radius_m,
                f"Overpass request failed: {exc.__class__.__name__}. No substitute infrastructure was invented.",
            )
        except ValueError:
            return _unavailable(retrieved_at, radius_m, "Overpass returned a non-JSON body.")
        finally:
            if own_client:
                client.close()

        elements = payload.get("elements") if isinstance(payload, dict) else None
        if not isinstance(elements, list):
            return _unavailable(retrieved_at, radius_m, "Overpass JSON did not contain an elements list.")

        features: list[dict[str, Any]] = []
        seen: set[tuple[str, int]] = set()
        for element in elements:
            shaped = _shape_element(element, latitude, longitude, retrieved_at)
            if shaped is None:
                continue
            key = (shaped["osm_type"], shaped["osm_id"])
            if key in seen:
                continue
            seen.add(key)
            features.append(shaped)

        features.sort(key=lambda f: (f["distance_m"] is None, f["distance_m"] or 0))
        flags: list[str] = []
        if any("missing_name" in f["quality_flags"] for f in features):
            flags.append("some_features_missing_name")
        if any("missing_voltage" in f["quality_flags"] for f in features):
            flags.append("some_features_missing_voltage")
        if not features:
            flags.append("no_features_in_radius")

        return {
            "available": True,
            "source_name": "OpenStreetMap via Overpass API",
            "source_url": self._settings.overpass_url,
            "data_classification": "derived",
            "license_attribution": OSM_ATTRIBUTION,
            "retrieved_at": retrieved_at,
            "search_radius_m": radius_m,
            "query_center": {"latitude": latitude, "longitude": longitude},
            "distance_type": "straight_line_geodesic",
            "features": features,
            "error": None,
            "quality_summary": {"flags": flags, "feature_count": len(features)},
        }


def _unavailable(retrieved_at: str, radius_m: int, message: str) -> dict[str, Any]:
    return {
        "available": False,
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": get_settings().overpass_url,
        "data_classification": "unavailable",
        "license_attribution": OSM_ATTRIBUTION,
        "retrieved_at": retrieved_at,
        "search_radius_m": radius_m,
        "features": [],
        "error": message,
        "quality_summary": {"flags": ["service_unavailable"], "feature_count": 0},
        "distance_type": "straight_line_geodesic",
    }


def _build_query(lat: float, lon: float, radius_m: int, timeout_s: int) -> str:
    return f"""
[out:json][timeout:{timeout_s}];
(
  nwr["power"="substation"](around:{radius_m},{lat},{lon});
  way["power"="line"](around:{radius_m},{lat},{lon});
  nwr["power"="plant"](around:{radius_m},{lat},{lon});
  nwr["power"="transformer"](around:{radius_m},{lat},{lon});
);
out center tags;
""".strip()


def _shape_element(element: dict[str, Any], orig_lat: float, orig_lon: float, retrieved_at: str) -> dict[str, Any] | None:
    osm_type = element.get("type")
    osm_id = element.get("id")
    if osm_type not in {"node", "way", "relation"} or osm_id is None:
        return None
    tags = element.get("tags") or {}
    lat, lon, geometry_type = _representative_point(element)
    quality = []
    if not tags.get("name"):
        quality.append("missing_name")
    voltage_kv, vflags = parse_osm_voltage_kv(tags.get("voltage"))
    quality.extend(vflags)
    if lat is None or lon is None:
        quality.append("missing_coordinates")
        distance = None
    else:
        try:
            distance = geodesic_distance_m(orig_lat, orig_lon, lat, lon)
        except ValueError:
            distance = None
            quality.append("invalid_coordinates")

    power_tag = tags.get("power")
    if power_tag != "substation" and "substation" in tags:
        quality.append("not_necessarily_industrial_connection_substation")
    if power_tag == "substation":
        quality.append("mapped_substation_not_proof_of_connection")

    return {
        "osm_type": osm_type,
        "osm_id": osm_id,
        "power_tag": power_tag,
        "name": tags.get("name"),
        "operator": tags.get("operator"),
        "voltage_raw": tags.get("voltage"),
        "voltage_kv": voltage_kv,
        "geometry_type": geometry_type,
        "latitude": lat,
        "longitude": lon,
        "distance_m": distance,
        "distance_type": "straight_line_geodesic",
        "tags": tags,
        "quality_flags": quality,
        "retrieved_at": retrieved_at,
        "source_name": "OpenStreetMap",
        "source_identifier": f"{osm_type}/{osm_id}",
    }


def _representative_point(element: dict[str, Any]) -> tuple[float | None, float | None, str]:
    etype = element.get("type")
    if etype == "node":
        return element.get("lat"), element.get("lon"), "point"
    center = element.get("center") or {}
    lat, lon = center.get("lat"), center.get("lon")
    if etype == "way":
        # Overpass "out center" yields a centroid-like point for ways (lines or closed polygons).
        is_area = (element.get("tags") or {}).get("area") == "yes" or (element.get("tags") or {}).get("power") in {
            "substation",
            "plant",
        }
        return lat, lon, "polygon" if is_area else "linestring"
    return lat, lon, "polygon"
