import logging
import math
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings
from app.services.geo import (
    INFRASTRUCTURE_CATEGORIES,
    GeometryType,
    calculate_geometry_distance,
    classify_power_tag,
    geodesic_distance_m,
    parse_osm_voltage_kv,
    validate_geometry,
)

logger = logging.getLogger(__name__)

OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL). Features are mapped geography, not proof of electrical connectivity."
OSM_DISTANCE_BASIS = "node_coordinate_or_overpass_bbox_center"
OSM_DISTANCE_BASIS_NOTE = (
    "Straight-line geodesic distance to the Overpass bounding-box center. This applies to ways and relations; "
    "nodes use the OSM node coordinate. This is not a nearest-boundary or "
    "electrical-equipment distance, a road distance, an electrical path, or a measure of electrical connectivity."
)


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
        geodesic_distance_m(latitude, longitude, latitude, longitude)
        if type(radius_m) is not int or not 500 <= radius_m <= 50000:
            raise ValueError("Search radius must be an integer between 500 and 50000 metres.")
        timeout_s = int(self._settings.overpass_timeout_seconds)
        query = _build_query(latitude, longitude, radius_m, timeout_s)
        response = self._execute_query(query)
        requested_at = response["requested_at"]
        payload = response["payload"]
        successful_endpoint = response["source_url"]
        upstream_remark = response["upstream_remark"]
        attempts_diagnostics = response["attempts"]
        if payload is None:
            return _unavailable(
                requested_at,
                radius_m,
                response["error"],
                source_url=successful_endpoint,
                diagnostics=response["diagnostics"],
            )

        elements = payload["elements"]
        if upstream_remark and not elements:
            return _unavailable(
                requested_at,
                radius_m,
                f"Overpass returned a remark without usable elements: {upstream_remark}",
                source_url=successful_endpoint,
                diagnostics={
                    "attempts": attempts_diagnostics,
                    "successful_endpoint": successful_endpoint,
                    "used_fallback": bool(attempts_diagnostics),
                    "upstream_remark": upstream_remark,
                },
            )

        retrieved_at = response["retrieved_at"]
        payload_exceeded_limit = bool(response.get("payload_exceeded_limit"))
        max_way_vertices = int(self._settings.overpass_max_way_vertices)
        features: list[dict[str, Any]] = []
        seen: set[tuple[str, int]] = set()
        skipped_elements = 0
        for element in elements:
            shaped = _shape_element(
                element,
                latitude,
                longitude,
                retrieved_at,
                payload_exceeded_limit=payload_exceeded_limit,
                max_way_vertices=max_way_vertices,
            )
            if shaped is None:
                skipped_elements += 1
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
        if skipped_elements:
            flags.append("some_elements_skipped")
        if upstream_remark:
            flags.append("upstream_remark")

        diagnostics = {
            "attempts": attempts_diagnostics,
            "successful_endpoint": successful_endpoint,
            "used_fallback": bool(attempts_diagnostics),
            "skipped_elements": skipped_elements,
            "upstream_remark": upstream_remark,
        } if attempts_diagnostics or skipped_elements or upstream_remark else None

        return {
            "available": True,
            "lookup_status": "partial" if skipped_elements or upstream_remark else "success",
            "source_name": "OpenStreetMap via Overpass API",
            "source_url": successful_endpoint,
            "data_classification": "derived",
            "license_attribution": OSM_ATTRIBUTION,
            "retrieved_at": retrieved_at,
            "requested_at": requested_at,
            "source_data_timestamp": _source_data_timestamp(payload),
            "search_radius_m": radius_m,
            "query_center": {"latitude": latitude, "longitude": longitude},
            "distance_type": "straight_line_geodesic",
            "distance_basis": OSM_DISTANCE_BASIS,
            "distance_basis_note": OSM_DISTANCE_BASIS_NOTE,
            "features": features,
            "nearest_by_category": _nearest_by_category(features),
            "warnings": [upstream_remark] if upstream_remark else [],
            "error": None,
            "quality_summary": {"flags": flags, "feature_count": len(features)},
            "diagnostics": diagnostics,
        }

    def site_land_context(self, latitude: float, longitude: float, road_radius_m: int) -> dict[str, Any]:
        """Fetch OSM land-use areas covering a point and nearby mapped road geometry."""
        geodesic_distance_m(latitude, longitude, latitude, longitude)
        if type(road_radius_m) is not int or not 500 <= road_radius_m <= 15000:
            raise ValueError("Road search radius must be an integer between 500 and 15000 metres.")

        timeout_s = max(1, min(15, int(self._settings.overpass_timeout_seconds)))
        query = _build_site_land_context_query(latitude, longitude, road_radius_m, timeout_s)
        response = self._execute_query(query, timeout_seconds=timeout_s)
        payload = response["payload"]
        if payload is None:
            return {
                "available": False,
                "lookup_status": "unavailable",
                "source_name": "OpenStreetMap via Overpass API",
                "source_url": response["source_url"],
                "retrieved_at": None,
                "requested_at": response["requested_at"],
                "source_data_timestamp": None,
                "query_center": {"latitude": latitude, "longitude": longitude},
                "road_search_radius_m": road_radius_m,
                "landuse_areas": [],
                "road_ways": [],
                "error": response["error"],
                "diagnostics": response["diagnostics"],
            }

        areas: list[dict[str, Any]] = []
        roads: list[dict[str, Any]] = []
        skipped_landuse = 0
        skipped_roads = 0
        skipped_unclassified = 0
        for element in payload["elements"]:
            if not isinstance(element, dict):
                skipped_unclassified += 1
                continue
            if element.get("type") == "area":
                if isinstance(element.get("tags"), dict):
                    areas.append(element)
                else:
                    skipped_landuse += 1
            elif element.get("type") == "way":
                if isinstance(element.get("tags"), dict):
                    roads.append(element)
                else:
                    skipped_roads += 1
            else:
                skipped_unclassified += 1

        remark = response["upstream_remark"]
        if remark and not payload["elements"]:
            return {
                "available": False,
                "lookup_status": "unavailable",
                "source_name": "OpenStreetMap via Overpass API",
                "source_url": response["source_url"],
                "retrieved_at": None,
                "requested_at": response["requested_at"],
                "source_data_timestamp": None,
                "query_center": {"latitude": latitude, "longitude": longitude},
                "road_search_radius_m": road_radius_m,
                "landuse_areas": [],
                "road_ways": [],
                "error": f"Overpass returned a remark without usable land/road results: {remark}",
                "diagnostics": response["diagnostics"],
            }
        skipped_elements = skipped_landuse + skipped_roads + skipped_unclassified
        status = "partial" if remark or skipped_elements else "success"
        diagnostics = response["diagnostics"]
        if skipped_elements:
            diagnostics = dict(diagnostics or {})
            diagnostics["skipped_elements"] = skipped_elements
            diagnostics["skipped_landuse_elements"] = skipped_landuse
            diagnostics["skipped_road_elements"] = skipped_roads
            diagnostics["skipped_unclassified_elements"] = skipped_unclassified

        return {
            "available": True,
            "lookup_status": status,
            "source_name": "OpenStreetMap via Overpass API",
            "source_url": response["source_url"],
            "retrieved_at": response["retrieved_at"],
            "requested_at": response["requested_at"],
            "source_data_timestamp": _source_data_timestamp(payload),
            "query_center": {"latitude": latitude, "longitude": longitude},
            "road_search_radius_m": road_radius_m,
            "landuse_areas": areas,
            "road_ways": roads,
            "upstream_remark": remark,
            "error": None,
            "warnings": [remark] if remark else [],
            "diagnostics": diagnostics,
        }

    def _execute_query(self, query: str, timeout_seconds: int | None = None) -> dict[str, Any]:
        requested_at = datetime.now(timezone.utc).isoformat()
        timeout_s = timeout_seconds or int(self._settings.overpass_timeout_seconds)
        own_client = self._client is None
        client = self._client or httpx.Client(
            timeout=timeout_s + 5,
            headers={"User-Agent": self._settings.http_user_agent},
        )
        attempts: list[dict[str, Any]] = []
        payload: dict[str, Any] | None = None
        successful_endpoint: str | None = None
        upstream_remark: str | None = None
        payload_exceeded_limit = False

        try:
            for endpoint in self._endpoints:
                response: httpx.Response | None = None
                try:
                    response = client.post(
                        endpoint,
                        data={"data": query},
                        headers={"Accept": "application/json"},
                    )
                    response.raise_for_status()
                    max_bytes = int(self._settings.overpass_max_response_bytes)
                    if response.content and len(response.content) > max_bytes:
                        payload_exceeded_limit = True
                        logger.warning(
                            "Overpass response payload (%d bytes) exceeded configured limit (%d bytes)",
                            len(response.content),
                            max_bytes,
                        )
                    data = response.json()
                    if isinstance(data, dict) and isinstance(data.get("elements"), list):
                        payload = data
                        successful_endpoint = endpoint
                        remark = data.get("remark")
                        upstream_remark = remark.strip() if isinstance(remark, str) and remark.strip() else None
                        break
                    attempts.append({
                        "endpoint": endpoint,
                        "status_code": response.status_code,
                        "error_type": "invalid_payload",
                        "message": "Overpass response must be an object containing an elements list.",
                    })
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    if status_code == 429:
                        message = "Rate limit reached (HTTP 429)"
                    elif status_code in (502, 503, 504):
                        message = f"Server temporarily unavailable / worker capacity reached (HTTP {status_code})"
                    else:
                        message = f"HTTP status error {status_code}"
                    logger.warning("Overpass endpoint %s failed: %s", endpoint, message)
                    attempts.append({
                        "endpoint": endpoint,
                        "status_code": status_code,
                        "error_type": "http_status_error",
                        "timed_out": False,
                        "message": message,
                    })
                except httpx.TimeoutException:
                    logger.warning("Overpass endpoint %s timed out after %ss", endpoint, timeout_s)
                    attempts.append({
                        "endpoint": endpoint,
                        "status_code": None,
                        "error_type": "timeout",
                        "timed_out": True,
                        "message": f"Request timed out after {timeout_s}s.",
                    })
                except httpx.HTTPError as exc:
                    logger.warning("Overpass endpoint %s network error: %s", endpoint, exc.__class__.__name__)
                    attempts.append({
                        "endpoint": endpoint,
                        "status_code": None,
                        "error_type": exc.__class__.__name__,
                        "timed_out": False,
                        "message": f"Connection error: {exc.__class__.__name__}.",
                    })
                except ValueError:
                    logger.warning("Overpass endpoint %s returned non-JSON payload", endpoint)
                    attempts.append({
                        "endpoint": endpoint,
                        "status_code": response.status_code if response is not None else None,
                        "error_type": "non_json_response",
                        "timed_out": False,
                        "message": "Non-JSON response body received.",
                    })

                if len(self._endpoints) <= 1:
                    break
        finally:
            if own_client:
                client.close()

        if payload is None:
            parts = []
            for attempt in attempts:
                code = f"HTTP {attempt['status_code']}" if attempt.get("status_code") else attempt["error_type"]
                parts.append(f"{attempt['endpoint']} ({code}: {attempt['message']})")
            error = (
                "Overpass request failed across attempted endpoints: "
                f"{'; '.join(parts) if parts else 'No response'}. No substitute results were invented."
            )
            last = attempts[-1] if attempts else {}
            diagnostics = {
                "attempts": attempts,
                "last_status_code": last.get("status_code"),
                "last_endpoint": last.get("endpoint"),
                "last_error_type": last.get("error_type"),
            }
            return {
                "payload": None,
                "source_url": last.get("endpoint"),
                "requested_at": requested_at,
                "retrieved_at": None,
                "upstream_remark": None,
                "attempts": attempts,
                "diagnostics": diagnostics,
                "error": error,
            }

        diagnostics = {
            "attempts": attempts,
            "successful_endpoint": successful_endpoint,
            "used_fallback": bool(attempts),
            "upstream_remark": upstream_remark,
        } if attempts or upstream_remark else None
        return {
            "payload": payload,
            "source_url": successful_endpoint,
            "requested_at": requested_at,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "upstream_remark": upstream_remark,
            "attempts": attempts,
            "diagnostics": diagnostics,
            "payload_exceeded_limit": payload_exceeded_limit,
            "error": None,
        }


def _unavailable(
    requested_at: str,
    radius_m: int,
    message: str,
    source_url: str | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "available": False,
        "lookup_status": "unavailable",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": source_url or get_settings().overpass_url,
        "data_classification": "unavailable",
        "license_attribution": OSM_ATTRIBUTION,
        "retrieved_at": None,
        "requested_at": requested_at,
        "source_data_timestamp": None,
        "search_radius_m": radius_m,
        "features": [],
        "nearest_by_category": _nearest_by_category([]),
        "warnings": [],
        "error": message,
        "quality_summary": {"flags": ["service_unavailable"], "feature_count": 0},
        "distance_type": "straight_line_geodesic",
        "distance_basis": OSM_DISTANCE_BASIS,
        "distance_basis_note": OSM_DISTANCE_BASIS_NOTE,
        "diagnostics": diagnostics,
    }


def _build_query(lat: float, lon: float, radius_m: int, timeout_s: int) -> str:
    return f"""
[out:json][timeout:{timeout_s}];
(
  nwr["power"="substation"](around:{radius_m},{lat},{lon});
  way["power"="line"](around:{radius_m},{lat},{lon});
  way["power"="minor_line"](around:{radius_m},{lat},{lon});
  way["power"="cable"](around:{radius_m},{lat},{lon});
  nwr["power"="tower"](around:{radius_m},{lat},{lon});
  nwr["power"="plant"](around:{radius_m},{lat},{lon});
  nwr["power"="generator"](around:{radius_m},{lat},{lon});
  nwr["power"="transformer"](around:{radius_m},{lat},{lon});
)->.all;
(node.all; rel.all;);
out center tags;
way.all out geom center tags;
""".strip()


def _build_site_land_context_query(lat: float, lon: float, road_radius_m: int, timeout_s: int) -> str:
    return f"""
[out:json][timeout:{timeout_s}];
way["highway"~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential|living_street|service|road)$"](around:{road_radius_m},{lat},{lon})->.roads;
is_in({lat},{lon})->.containing;
(
  area.containing["landuse"];
  area.containing["landcover"];
  area.containing["natural"];
)->.land_context;
.roads out geom tags;
.land_context out tags;
""".strip()


def _extract_geojson_coordinates(raw_geometry: list[Any]) -> tuple[list[list[float]] | None, str | None]:
    coords: list[list[float]] = []
    for idx, vertex in enumerate(raw_geometry):
        if not isinstance(vertex, dict):
            return None, f"vertex_{idx}_is_not_an_object"
        lat_val = vertex.get("lat")
        lon_val = vertex.get("lon")
        if isinstance(lat_val, bool) or isinstance(lon_val, bool):
            return None, f"vertex_{idx}_has_boolean_coordinates"
        if lat_val is None or lon_val is None:
            return None, f"vertex_{idx}_is_missing_lat_or_lon"
        try:
            lat = float(lat_val)
            lon = float(lon_val)
            if not (math.isfinite(lat) and math.isfinite(lon)):
                return None, f"vertex_{idx}_has_non_finite_coordinates"
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                return None, f"vertex_{idx}_coordinates_out_of_wgs84_range"
        except (TypeError, ValueError, OverflowError):
            return None, f"vertex_{idx}_coordinates_unparseable"
        coords.append([lon, lat])
    return coords, None


def _shape_element(
    element: dict[str, Any],
    orig_lat: float,
    orig_lon: float,
    retrieved_at: str,
    *,
    payload_exceeded_limit: bool = False,
    max_way_vertices: int = 2000,
) -> dict[str, Any] | None:
    if not isinstance(element, dict):
        return None
    osm_type = element.get("type")
    osm_id = element.get("id")
    if osm_type not in {"node", "way", "relation"} or type(osm_id) is not int or osm_id < 0:
        return None
    tags = element.get("tags")
    if tags is None:
        tags = {}
    if not isinstance(tags, dict):
        return None
    lat, lon, geometry_type = _distance_coordinate(element)
    distance_basis = "osm_node_coordinate" if osm_type == "node" else "overpass_bbox_center"
    coordinate_origin = "source_reported" if osm_type == "node" else "derived"
    coordinate_role = "mapped_point" if osm_type == "node" else "representative_point"
    quality: list[str] = []
    quality.append(
        "osm_mapped_point_not_independently_verified"
        if osm_type == "node"
        else "overpass_bbox_center_is_representative_not_exact_asset_location"
    )
    name = _tag_string(tags, "name")
    operator = _tag_string(tags, "operator")
    voltage_raw = _tag_string(tags, "voltage")
    power_tag = _tag_string(tags, "power")
    if not name:
        quality.append("missing_name")
    voltage_kv, vflags = parse_osm_voltage_kv(voltage_raw)
    quality.extend(vflags)
    if lat is None or lon is None:
        quality.append("missing_coordinates")
        lat = None
        lon = None
        distance = None
    else:
        try:
            lat = float(lat)
            lon = float(lon)
            distance = geodesic_distance_m(orig_lat, orig_lon, lat, lon)
        except (TypeError, ValueError, OverflowError):
            lat = None
            lon = None
            distance = None
            quality.append("invalid_coordinates")

    if power_tag != "substation" and "substation" in tags:
        quality.append("not_necessarily_industrial_connection_substation")
    if power_tag == "substation":
        quality.append("mapped_substation_not_proof_of_connection")

    # --------------------------------------------------------------------------
    # Phase 10 P3.2.1: Supplementary Geometry Extraction & Distance
    # --------------------------------------------------------------------------
    final_geom: dict[str, Any] | None = None
    val_status: str = "unavailable"
    geom_distance_m: float | None = None
    geom_distance_basis: str | None = None
    geom_nearest_pt: list[float] | None = None
    geom_is_contained: bool | None = None
    geom_dist_to_boundary_m: float | None = None
    geom_fallback_reason: str | None = None
    raw_geom_saved: list[dict[str, Any]] | None = None

    if osm_type == "node":
        if lat is not None and lon is not None:
            clean_pt = {"type": "Point", "coordinates": [lon, lat]}
            pt_val, validated_pt = validate_geometry(clean_pt, expected_type=GeometryType.point)
            if pt_val.is_valid and validated_pt is not None:
                dist_res = calculate_geometry_distance(orig_lat, orig_lon, validated_pt)
                final_geom = validated_pt
                val_status = "valid"
                geom_distance_m = dist_res.distance_m
                geom_distance_basis = dist_res.distance_methodology
                geom_nearest_pt = [lon, lat]
                geom_is_contained = None
                geom_dist_to_boundary_m = None
                geom_fallback_reason = None
            else:
                val_status = "invalid"
                geom_fallback_reason = "Node coordinate validation failed."
        else:
            val_status = "unavailable"
            geom_fallback_reason = "Node coordinates are missing."

    elif osm_type == "relation":
        final_geom = None
        val_status = "unavailable"
        geom_distance_m = None
        geom_distance_basis = None
        geom_nearest_pt = None
        geom_is_contained = None
        geom_dist_to_boundary_m = None
        geom_fallback_reason = (
            "Relation geometry is not assembled in Phase 10 P3.2.1; "
            "bounding-box center geodesic distance is preserved."
        )

    elif osm_type == "way":
        raw_geom = element.get("geometry")
        if payload_exceeded_limit:
            val_status = "unavailable"
            geom_fallback_reason = (
                "Overpass response payload exceeded configured size limit; "
                "bounding-box center geodesic distance is preserved."
            )
            raw_geom_saved = raw_geom if isinstance(raw_geom, list) else None
        elif not isinstance(raw_geom, list) or not raw_geom:
            val_status = "unavailable"
            geom_fallback_reason = (
                "No geometry coordinates returned for way; "
                "bounding-box center geodesic distance is preserved."
            )
        elif len(raw_geom) > max_way_vertices:
            val_status = "unavailable"
            geom_fallback_reason = (
                f"Way vertex count ({len(raw_geom)}) exceeds configured limit ({max_way_vertices}); "
                "bounding-box center geodesic distance is preserved."
            )
            raw_geom_saved = raw_geom
        else:
            raw_geom_saved = raw_geom
            clean_coords, coord_issue = _extract_geojson_coordinates(raw_geom)
            if coord_issue:
                val_status = "invalid"
                geom_fallback_reason = (
                    f"Way coordinates invalid ({coord_issue}); "
                    "bounding-box center geodesic distance is preserved."
                )
            else:
                is_area = (tags.get("area") == "yes") or (
                    tags.get("area") != "no" and tags.get("power") in {"substation", "plant", "generator"}
                )
                if is_area:
                    poly_candidate = {"type": "Polygon", "coordinates": [clean_coords]}
                    val_res, clean_poly = validate_geometry(poly_candidate, expected_type=GeometryType.polygon, allow_repair=False)
                    if not val_res.is_valid or clean_poly is None:
                        val_status = "invalid"
                        geom_fallback_reason = (
                            f"Polygon validation failed ({'; '.join(val_res.issues)}); "
                            "bounding-box center geodesic distance is preserved."
                        )
                    else:
                        val_status = "valid"
                        dist_res = calculate_geometry_distance(orig_lat, orig_lon, clean_poly, allow_repair=False)
                        if dist_res.is_valid and dist_res.distance_m is not None:
                            final_geom = clean_poly
                            geom_distance_m = dist_res.distance_m
                            geom_distance_basis = dist_res.distance_methodology
                            geom_nearest_pt = (
                                list(dist_res.details["nearest_point_geojson"])
                                if dist_res.details.get("nearest_point_geojson")
                                else ([dist_res.nearest_point[1], dist_res.nearest_point[0]] if dist_res.nearest_point else None)
                            )
                            geom_is_contained = dist_res.is_contained
                            geom_dist_to_boundary_m = dist_res.distance_to_boundary_m
                            geom_fallback_reason = None
                        else:
                            val_status = "invalid"
                            geom_fallback_reason = (
                                f"Distance calculation failed: {dist_res.unavailable_reason}; "
                                "bounding-box center geodesic distance is preserved."
                            )
                else:
                    line_candidate = {"type": "LineString", "coordinates": clean_coords}
                    val_res, clean_line = validate_geometry(line_candidate, expected_type=GeometryType.linestring, allow_repair=False)
                    if not val_res.is_valid or clean_line is None:
                        val_status = "invalid"
                        geom_fallback_reason = (
                            f"LineString validation failed ({'; '.join(val_res.issues)}); "
                            "bounding-box center geodesic distance is preserved."
                        )
                    else:
                        val_status = "valid"
                        dist_res = calculate_geometry_distance(orig_lat, orig_lon, clean_line, allow_repair=False)
                        if dist_res.is_valid and dist_res.distance_m is not None:
                            final_geom = clean_line
                            geom_distance_m = dist_res.distance_m
                            geom_distance_basis = dist_res.distance_methodology
                            geom_nearest_pt = (
                                list(dist_res.details["nearest_point_geojson"])
                                if dist_res.details.get("nearest_point_geojson")
                                else ([dist_res.nearest_point[1], dist_res.nearest_point[0]] if dist_res.nearest_point else None)
                            )
                            geom_is_contained = None
                            geom_dist_to_boundary_m = None
                            geom_fallback_reason = None
                        else:
                            val_status = "invalid"
                            geom_fallback_reason = (
                                f"Distance calculation failed: {dist_res.unavailable_reason}; "
                                "bounding-box center geodesic distance is preserved."
                            )

    return {
        "osm_type": osm_type,
        "osm_id": osm_id,
        "power_tag": power_tag,
        "category": classify_power_tag(power_tag),
        "name": name,
        "operator": operator,
        "voltage_raw": voltage_raw,
        "voltage_kv": voltage_kv,
        "geometry_type": geometry_type,
        "latitude": lat,
        "longitude": lon,
        "distance_m": distance,
        "distance_type": "straight_line_geodesic",
        "distance_basis": distance_basis,
        "coordinate_origin": coordinate_origin,
        "coordinate_role": coordinate_role,
        # Overpass coordinates are geographic latitude/longitude in WGS84.
        "coordinate_crs": "EPSG:4326",
        "coordinate_accuracy_m": None,
        "coordinate_accuracy_method": None,
        "coordinate_verification_status": "unverified",
        "coordinate_verification_method": None,
        "coordinate_verification_reference": None,
        "coordinate_verified_at": None,
        "tags": tags,
        "quality_flags": quality,
        "retrieved_at": retrieved_at,
        "source_name": "OpenStreetMap",
        "source_identifier": f"{osm_type}/{osm_id}",
        # Supplementary geometry fields (Phase 10 P3.2.1)
        "geometry": final_geom,
        "geometry_validation_status": val_status,
        "geometry_distance_m": geom_distance_m,
        "geometry_distance_basis": geom_distance_basis,
        "geometry_nearest_point": geom_nearest_pt,
        "geometry_is_contained": geom_is_contained,
        "geometry_distance_to_boundary_m": geom_dist_to_boundary_m,
        "geometry_fallback_reason": geom_fallback_reason,
        "raw_geometry": raw_geom_saved,
    }


def _distance_coordinate(element: dict[str, Any]) -> tuple[float | None, float | None, str]:
    etype = element.get("type")
    if etype == "node":
        return element.get("lat"), element.get("lon"), "point"
    center = element.get("center") or {}
    if not isinstance(center, dict):
        center = {}
    lat, lon = center.get("lat"), center.get("lon")
    if etype == "way":
        # Overpass "out center" supplies the bounding-box center used as the distance coordinate.
        tags = element.get("tags")
        tags = tags if isinstance(tags, dict) else {}
        is_area = tags.get("area") == "yes" or tags.get("power") in {
            "substation",
            "plant",
        }
        return lat, lon, "polygon" if is_area else "linestring"
    if etype == "relation":
        # Overpass "out center" supplies the bounding-box center for relations as well.
        # Relation type alone does not establish polygonal geometry.
        return lat, lon, "unknown"
    return None, None, "unknown"


def _tag_string(tags: dict[str, Any], key: str) -> str | None:
    value = tags.get(key)
    return value if isinstance(value, str) else None


def _source_data_timestamp(payload: dict[str, Any]) -> str | None:
    osm3s = payload.get("osm3s")
    if not isinstance(osm3s, dict):
        return None
    value = osm3s.get("timestamp_osm_base")
    return value if isinstance(value, str) and value.strip() else None


def _nearest_by_category(features: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    nearest: dict[str, dict[str, Any] | None] = {
        category: None for category in INFRASTRUCTURE_CATEGORIES
    }
    for feature in features:
        category = feature.get("category")
        distance = feature.get("distance_m")
        if category not in nearest or distance is None:
            continue
        current = nearest[category]
        if current is None or distance < current["distance_m"]:
            nearest[category] = feature
    return nearest
