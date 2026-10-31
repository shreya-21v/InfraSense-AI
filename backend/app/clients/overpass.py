import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.services.geo import geodesic_distance_m, parse_osm_voltage_kv

logger = logging.getLogger(__name__)

OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL). Features are mapped geography, not proof of electrical connectivity."


class OverpassClient:
    def __init__(
        self,
        client: httpx.Client | None = None,
        endpoints: list[str] | None = None,
    ) -> None:
        self._settings = get_settings()
        self._client = client
        self._endpoints = endpoints or self._settings.overpass_endpoints

    def nearby_power_features(self, latitude: float, longitude: float, radius_m: int) -> dict[str, Any]:
        retrieved_at = datetime.now(timezone.utc).isoformat()
        timeout_s = int(self._settings.overpass_timeout_seconds)
        query = _build_query(latitude, longitude, radius_m, timeout_s)
        own_client = self._client is None
        client = self._client or httpx.Client(
            timeout=self._settings.overpass_timeout_seconds + 5,
            headers={"User-Agent": self._settings.http_user_agent},
        )

        attempts_diagnostics: list[dict[str, Any]] = []
        payload: dict[str, Any] | None = None
        successful_endpoint: str | None = None

        try:
            for endpoint in self._endpoints:
                try:
                    logger.info("Querying Overpass endpoint %s for (%.6f, %.6f)", endpoint, latitude, longitude)
                    response = client.post(
                        endpoint,
                        data={"data": query},
                        headers={"Accept": "application/json"},
                    )
                    response.raise_for_status()
                    data = response.json()
                    if isinstance(data, dict) and "elements" in data:
                        payload = data
                        successful_endpoint = endpoint
                        break
                    else:
                        attempts_diagnostics.append({
                            "endpoint": endpoint,
                            "status_code": response.status_code,
                            "error_type": "invalid_payload",
                            "message": "Overpass response did not contain an elements list.",
                        })
                except httpx.HTTPStatusError as exc:
                    status = exc.response.status_code
                    if status == 429:
                        diag_msg = "Rate limit reached (HTTP 429)"
                    elif status in (502, 503, 504):
                        diag_msg = f"Server temporarily unavailable / worker capacity reached (HTTP {status})"
                    else:
                        diag_msg = f"HTTP status error {status}"
                    logger.warning("Overpass endpoint %s failed: %s", endpoint, diag_msg)
                    attempts_diagnostics.append({
                        "endpoint": endpoint,
                        "status_code": status,
                        "error_type": "http_status_error",
                        "timed_out": False,
                        "message": diag_msg,
                    })
                except httpx.TimeoutException:
                    logger.warning("Overpass endpoint %s timed out after %ss", endpoint, self._settings.overpass_timeout_seconds)
                    attempts_diagnostics.append({
                        "endpoint": endpoint,
                        "status_code": None,
                        "error_type": "timeout",
                        "timed_out": True,
                        "message": f"Request timed out after {self._settings.overpass_timeout_seconds}s.",
                    })
                except httpx.HTTPError as exc:
                    logger.warning("Overpass endpoint %s network error: %s", endpoint, exc.__class__.__name__)
                    attempts_diagnostics.append({
                        "endpoint": endpoint,
                        "status_code": None,
                        "error_type": exc.__class__.__name__,
                        "timed_out": False,
                        "message": f"Connection error: {exc.__class__.__name__}.",
                    })
                except ValueError:
                    logger.warning("Overpass endpoint %s returned non-JSON payload", endpoint)
                    attempts_diagnostics.append({
                        "endpoint": endpoint,
                        "status_code": getattr(response, "status_code", None),
                        "error_type": "non_json_response",
                        "timed_out": False,
                        "message": "Non-JSON response body received.",
                    })

                # If only 1 endpoint is configured or caller provided a custom single client in unit tests without multiple endpoints, stop
                if len(self._endpoints) <= 1:
                    break
        finally:
            if own_client:
                client.close()

        if payload is None:
            summary_parts = []
            for a in attempts_diagnostics:
                code_str = f"HTTP {a['status_code']}" if a.get("status_code") else a["error_type"]
                summary_parts.append(f"{a['endpoint']} ({code_str}: {a['message']})")
            error_msg = (
                f"Overpass request failed across attempted endpoints: {'; '.join(summary_parts) if summary_parts else 'No response'}. "
                "No substitute infrastructure was invented."
            )
            last = attempts_diagnostics[-1] if attempts_diagnostics else {}
            return _unavailable(
                retrieved_at,
                radius_m,
                error_msg,
                source_url=last.get("endpoint"),
                diagnostics={
                    "attempts": attempts_diagnostics,
                    "last_status_code": last.get("status_code"),
                    "last_endpoint": last.get("endpoint"),
                    "last_error_type": last.get("error_type"),
                },
            )

        elements = payload.get("elements", [])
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
            "source_url": successful_endpoint,
            "data_classification": "derived",
            "license_attribution": OSM_ATTRIBUTION,
            "retrieved_at": retrieved_at,
            "search_radius_m": radius_m,
            "query_center": {"latitude": latitude, "longitude": longitude},
            "distance_type": "straight_line_geodesic",
            "features": features,
            "error": None,
            "quality_summary": {"flags": flags, "feature_count": len(features)},
            "diagnostics": {
                "attempts": attempts_diagnostics,
                "successful_endpoint": successful_endpoint,
                "used_fallback": len(attempts_diagnostics) > 0,
            } if attempts_diagnostics else None,
        }


def _unavailable(
    retrieved_at: str,
    radius_m: int,
    message: str,
    source_url: str | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "available": False,
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": source_url or get_settings().overpass_url,
        "data_classification": "unavailable",
        "license_attribution": OSM_ATTRIBUTION,
        "retrieved_at": retrieved_at,
        "search_radius_m": radius_m,
        "features": [],
        "error": message,
        "quality_summary": {"flags": ["service_unavailable"], "feature_count": 0},
        "distance_type": "straight_line_geodesic",
        "diagnostics": diagnostics,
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
