import math
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Literal

from pyproj import CRS, Geod, Transformer

WGS84 = Geod(ellps="WGS84")

INFRASTRUCTURE_CATEGORIES = ("substation", "line", "plant", "transformer")
_CATEGORY_BY_POWER_TAG = {
    "substation": "substation",
    "transformer": "transformer",
    "line": "line",
    "minor_line": "line",
    "cable": "line",
    "plant": "plant",
    "generator": "plant",
}


def classify_power_tag(power_tag: str | None) -> str:
    """Return a stable display category while preserving the source OSM tag separately."""
    return _CATEGORY_BY_POWER_TAG.get((power_tag or "").strip().lower(), "other")

# OSM voltage tags appear as volts ("220000"), kV ("220 kV"), or semicolon lists.
_VOLTAGE_TOKEN = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(kV|kv|KV)?")


def geodesic_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """WGS84 geodesic distance in metres between valid latitude/longitude pairs."""
    if any(isinstance(value, bool) for value in (lat1, lon1, lat2, lon2)):
        raise ValueError("Coordinates must be finite numbers.")
    try:
        lat1, lon1, lat2, lon2 = (float(value) for value in (lat1, lon1, lat2, lon2))
        finite = all(math.isfinite(value) for value in (lat1, lon1, lat2, lon2))
    except (TypeError, ValueError, OverflowError):
        finite = False
    if not finite:
        raise ValueError("Coordinates must be finite numbers.")
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90 and -180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        raise ValueError("Coordinates must be within WGS84 latitude and longitude ranges.")
    _az12, _az21, distance = WGS84.inv(lon1, lat1, lon2, lat2)
    return float(distance)


def local_distance_transformer(latitude: float, longitude: float) -> Transformer:
    """Build a local WGS84 azimuthal-equidistant projection centered on a valid site."""
    geodesic_distance_m(latitude, longitude, latitude, longitude)
    local_crs = CRS.from_proj4(
        f"+proj=aeqd +lat_0={float(latitude):.12g} +lon_0={float(longitude):.12g} "
        "+datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs(CRS.from_epsg(4326), local_crs, always_xy=True)


def point_to_linestring_distance_m(
    coordinates: Sequence[tuple[float, float]],
    transformer: Transformer,
) -> float | None:
    """Return site-to-polyline straight-line distance in a local metric projection.

    Coordinates use (latitude, longitude) order. Invalid vertices break a segment;
    the function never bridges across missing geometry.
    """
    projected: list[tuple[float, float] | None] = []
    for point in coordinates:
        try:
            latitude, longitude = point
        except (TypeError, ValueError):
            projected.append(None)
            continue
        try:
            if isinstance(latitude, bool) or isinstance(longitude, bool):
                projected.append(None)
                continue
            latitude = float(latitude)
            longitude = float(longitude)
            geodesic_distance_m(latitude, longitude, latitude, longitude)
            x, y = transformer.transform(longitude, latitude, errcheck=True)
            if not math.isfinite(x) or not math.isfinite(y):
                projected.append(None)
            else:
                projected.append((float(x), float(y)))
        except (TypeError, ValueError, OverflowError):
            projected.append(None)

    if len(projected) == 1 and projected[0] is not None:
        return math.hypot(*projected[0])

    nearest: float | None = None
    for start, end in zip(projected, projected[1:]):
        if start is None or end is None:
            continue
        ax, ay = start
        bx, by = end
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        fraction = 0.0 if length_squared == 0 else max(
            0.0, min(1.0, -(ax * dx + ay * dy) / length_squared)
        )
        distance = math.hypot(ax + fraction * dx, ay + fraction * dy)
        nearest = distance if nearest is None else min(nearest, distance)
    return nearest


def parse_osm_voltage_kv(raw: str | None) -> tuple[list[float] | None, list[str]]:
    flags: list[str] = []
    if raw is None or str(raw).strip() == "":
        flags.append("missing_voltage")
        return None, flags

    text = str(raw).strip()
    values_kv: list[float] = []
    for token in re.split(r"[;/,&]+", text):
        token = token.strip()
        if not token:
            continue
        match = _VOLTAGE_TOKEN.search(token.replace(",", ""))
        if not match:
            flags.append("unparseable_voltage_token")
            continue
        number = float(match.group(1))
        unit = match.group(2)
        if unit:
            values_kv.append(number)
        elif number >= 1000:
            values_kv.append(number / 1000.0)
        elif number > 0:
            # Ambiguous small numbers: keep as kV only if already typical kV magnitude
            values_kv.append(number)
            flags.append("voltage_unit_assumed_kv")
    if not values_kv:
        flags.append("unparseable_voltage")
        return None, flags
    return values_kv, flags


# ==============================================================================
# Phase 10 P3.1: Core Geospatial Geometry Engine
# GeoJSON-compatible EPSG:4326 geometry validation, classification & distances
# ==============================================================================

class GeometryType(str, Enum):
    point = "Point"
    linestring = "LineString"
    polygon = "Polygon"
    multilinestring = "MultiLineString"
    multipolygon = "MultiPolygon"
    unknown = "Unknown"


def normalize_geometry_type(val: Any) -> GeometryType:
    """Normalize common geometry type strings to GeometryType enum."""
    if isinstance(val, GeometryType):
        return val
    text = str(val or "").strip().lower().replace("_", "").replace("-", "")
    mapping = {
        "point": GeometryType.point,
        "linestring": GeometryType.linestring,
        "line": GeometryType.linestring,
        "polyline": GeometryType.linestring,
        "polygon": GeometryType.polygon,
        "multilinestring": GeometryType.multilinestring,
        "multiline": GeometryType.multilinestring,
        "multipolygon": GeometryType.multipolygon,
    }
    return mapping.get(text, GeometryType.unknown)


@dataclass
class GeometryValidationResult:
    """Detailed structural validation result for GeoJSON EPSG:4326 geometries.

    Syntactic validation verifies coordinate ranges and topology conventions;
    it does not certify real-world physical accuracy or utility asset correctness.
    """
    is_valid: bool
    geometry_type: GeometryType
    issues: list[str] = field(default_factory=list)
    repaired: bool = False
    repair_notes: list[str] = field(default_factory=list)
    vertex_count: int = 0
    ring_count: int = 0
    hole_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        res = asdict(self)
        res["geometry_type"] = self.geometry_type.value
        return res


@dataclass
class SpatialDistanceResult:
    """Result of site-to-geometry distance and containment calculations.

    Distances are measured straight-line in metric units; they do not establish
    electrical connectivity, circuit capacity, or utility approval.
    """
    geometry_type: str
    is_valid: bool
    distance_m: float | None
    distance_methodology: str
    nearest_point: tuple[float, float] | None = None  # (latitude, longitude) on geometry in EPSG:4326
    nearest_site_point: tuple[float, float] | None = None  # (latitude, longitude) of query site
    is_contained: bool | None = None  # True if site is strictly inside polygon/multipolygon interior
    distance_to_boundary_m: float | None = None  # Boundary distance in metres (reported even when contained)
    validation_issues: list[str] = field(default_factory=list)
    unavailable_reason: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def local_inverse_transformer(latitude: float, longitude: float) -> Transformer:
    """Build an inverse transformer from local WGS84 AEQD back to EPSG:4326."""
    geodesic_distance_m(latitude, longitude, latitude, longitude)
    local_crs = CRS.from_proj4(
        f"+proj=aeqd +lat_0={float(latitude):.12g} +lon_0={float(longitude):.12g} "
        "+datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs(local_crs, CRS.from_epsg(4326), always_xy=True)


def _is_coord_num(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(float(val))


def _validate_lon_lat(pair: Any) -> tuple[float, float, list[str]]:
    """Validate a [longitude, latitude] GeoJSON coordinate pair.

    Returns (lon, lat, issues).
    """
    if not isinstance(pair, (list, tuple)) or len(pair) < 2:
        return 0.0, 0.0, ["coordinate_pair_must_have_at_least_two_elements"]
    lon_raw, lat_raw = pair[0], pair[1]
    if not _is_coord_num(lon_raw) or not _is_coord_num(lat_raw):
        return 0.0, 0.0, ["non_finite_or_nan_coordinate"]
    lon, lat = float(lon_raw), float(lat_raw)
    issues: list[str] = []
    if not (-180.0 <= lon <= 180.0):
        issues.append(f"longitude_out_of_range_{lon}")
    if not (-90.0 <= lat <= 90.0):
        issues.append(f"latitude_out_of_range_{lat}")
    return lon, lat, issues


def _unwrap_lon(lon: float, site_lon: float) -> float:
    """Unwrap longitude relative to site longitude to handle antimeridian crossings."""
    diff = (lon - site_lon) % 360.0
    if diff > 180.0:
        diff -= 360.0
    return site_lon + diff


def classify_geometry(geometry: Any) -> GeometryType:
    """Classify geometry type from a GeoJSON dict, object, or coordinate array."""
    if isinstance(geometry, dict):
        if "geometry" in geometry and isinstance(geometry["geometry"], dict):
            geometry = geometry["geometry"]
        if "type" in geometry:
            return normalize_geometry_type(geometry["type"])
    if hasattr(geometry, "type") and hasattr(geometry, "coordinates"):
        return normalize_geometry_type(getattr(geometry, "type"))
    return _infer_geometry_type(geometry)


def _infer_geometry_type(val: Any) -> GeometryType:
    if not isinstance(val, (list, tuple)) or not val:
        return GeometryType.unknown
    if len(val) == 2 and _is_coord_num(val[0]) and _is_coord_num(val[1]):
        return GeometryType.point
    first = val[0]
    if isinstance(first, (list, tuple)) and first:
        if len(first) == 2 and _is_coord_num(first[0]) and _is_coord_num(first[1]):
            return GeometryType.linestring
        first_child = first[0]
        if isinstance(first_child, (list, tuple)) and first_child:
            if len(first_child) == 2 and _is_coord_num(first_child[0]) and _is_coord_num(first_child[1]):
                return GeometryType.polygon
            first_grandchild = first_child[0]
            if isinstance(first_grandchild, (list, tuple)) and first_grandchild:
                if len(first_grandchild) == 2 and _is_coord_num(first_grandchild[0]) and _is_coord_num(first_grandchild[1]):
                    return GeometryType.multipolygon
    return GeometryType.unknown


def validate_geometry(
    geometry: Any,
    expected_type: GeometryType | str | None = None,
    *,
    allow_repair: bool = False,
) -> tuple[GeometryValidationResult, Any]:
    """Validate GeoJSON-compatible EPSG:4326 geometry and return structured result.

    Never silently repairs invalid geometry; if allow_repair=True causes a repair
    (e.g., closing an unclosed linear ring), repaired=True and repair_notes are recorded.
    """
    raw_type: Any = None
    coords: Any = None
    if isinstance(geometry, dict):
        if "geometry" in geometry and isinstance(geometry["geometry"], dict):
            geometry = geometry["geometry"]
        raw_type = geometry.get("type")
        coords = geometry.get("coordinates")
    elif hasattr(geometry, "type") and hasattr(geometry, "coordinates"):
        raw_type = getattr(geometry, "type")
        coords = getattr(geometry, "coordinates")
    else:
        coords = geometry

    if expected_type is not None:
        target_type = normalize_geometry_type(expected_type)
    elif raw_type is not None:
        target_type = normalize_geometry_type(raw_type)
    else:
        target_type = _infer_geometry_type(coords)

    if target_type == GeometryType.unknown:
        return (
            GeometryValidationResult(
                is_valid=False,
                geometry_type=GeometryType.unknown,
                issues=["unknown_or_unsupported_geometry_type"],
            ),
            None,
        )

    if coords is None:
        return (
            GeometryValidationResult(
                is_valid=False,
                geometry_type=target_type,
                issues=["empty_coordinates"],
            ),
            None,
        )

    issues: list[str] = []
    repair_notes: list[str] = []
    repaired = False

    if target_type == GeometryType.point:
        lon, lat, pt_issues = _validate_lon_lat(coords)
        if pt_issues:
            issues.extend(pt_issues)
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=issues), None
        cleaned_point = [lon, lat]
        return (
            GeometryValidationResult(
                is_valid=True,
                geometry_type=target_type,
                vertex_count=1,
            ),
            {"type": "Point", "coordinates": cleaned_point},
        )

    elif target_type == GeometryType.linestring:
        if not isinstance(coords, (list, tuple)):
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=["coordinates_must_be_a_list"]), None
        if len(coords) < 2:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=["insufficient_coordinates_for_linestring"]), None
        cleaned_line: list[list[float]] = []
        for pair in coords:
            lon, lat, pair_issues = _validate_lon_lat(pair)
            if pair_issues:
                issues.extend(pair_issues)
            cleaned_line.append([lon, lat])
        if issues:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=issues), None
        return (
            GeometryValidationResult(
                is_valid=True,
                geometry_type=target_type,
                vertex_count=len(cleaned_line),
            ),
            {"type": "LineString", "coordinates": cleaned_line},
        )

    elif target_type == GeometryType.polygon:
        if not isinstance(coords, (list, tuple)) or not coords:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=["polygon_must_have_at_least_one_ring"]), None
        cleaned_polygon: list[list[list[float]]] = []
        total_vertices = 0
        ring_count = len(coords)
        hole_count = max(0, ring_count - 1)

        for ring_idx, ring in enumerate(coords):
            if not isinstance(ring, (list, tuple)):
                issues.append(f"ring_{ring_idx}_must_be_a_list")
                continue
            cleaned_ring: list[list[float]] = []
            for pair in ring:
                lon, lat, pair_issues = _validate_lon_lat(pair)
                if pair_issues:
                    issues.extend(pair_issues)
                cleaned_ring.append([lon, lat])
            if len(cleaned_ring) < 3:
                issues.append(f"ring_{ring_idx}_insufficient_coordinates_minimum_3")
                continue
            is_closed = (
                len(cleaned_ring) >= 4
                and cleaned_ring[0][0] == cleaned_ring[-1][0]
                and cleaned_ring[0][1] == cleaned_ring[-1][1]
            )
            if not is_closed:
                if allow_repair and len(cleaned_ring) >= 3:
                    cleaned_ring.append([cleaned_ring[0][0], cleaned_ring[0][1]])
                    repaired = True
                    repair_notes.append(f"closed_unclosed_linear_ring_{ring_idx}")
                else:
                    issues.append(f"linear_ring_{ring_idx}_not_closed")
            if len(cleaned_ring) < 4:
                issues.append(f"linear_ring_{ring_idx}_insufficient_coordinates_minimum_4")
            total_vertices += len(cleaned_ring)
            cleaned_polygon.append(cleaned_ring)

        if issues:
            return (
                GeometryValidationResult(
                    is_valid=False,
                    geometry_type=target_type,
                    issues=issues,
                    repaired=repaired,
                    repair_notes=repair_notes,
                    ring_count=ring_count,
                    hole_count=hole_count,
                ),
                None,
            )
        return (
            GeometryValidationResult(
                is_valid=True,
                geometry_type=target_type,
                repaired=repaired,
                repair_notes=repair_notes,
                vertex_count=total_vertices,
                ring_count=ring_count,
                hole_count=hole_count,
            ),
            {"type": "Polygon", "coordinates": cleaned_polygon},
        )

    elif target_type == GeometryType.multilinestring:
        if not isinstance(coords, (list, tuple)) or not coords:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=["multilinestring_must_have_at_least_one_linestring"]), None
        cleaned_mls: list[list[list[float]]] = []
        total_vertices = 0
        for line_idx, line in enumerate(coords):
            if not isinstance(line, (list, tuple)) or len(line) < 2:
                issues.append(f"linestring_{line_idx}_insufficient_coordinates")
                continue
            cleaned_line = []
            for pair in line:
                lon, lat, pair_issues = _validate_lon_lat(pair)
                if pair_issues:
                    issues.extend(pair_issues)
                cleaned_line.append([lon, lat])
            total_vertices += len(cleaned_line)
            cleaned_mls.append(cleaned_line)
        if issues:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=issues), None
        return (
            GeometryValidationResult(
                is_valid=True,
                geometry_type=target_type,
                vertex_count=total_vertices,
            ),
            {"type": "MultiLineString", "coordinates": cleaned_mls},
        )

    elif target_type == GeometryType.multipolygon:
        if not isinstance(coords, (list, tuple)) or not coords:
            return GeometryValidationResult(is_valid=False, geometry_type=target_type, issues=["multipolygon_must_have_at_least_one_polygon"]), None
        cleaned_mp: list[list[list[list[float]]]] = []
        total_vertices = 0
        total_rings = 0
        total_holes = 0
        for poly_idx, poly in enumerate(coords):
            poly_val, poly_clean = validate_geometry(
                {"type": "Polygon", "coordinates": poly},
                GeometryType.polygon,
                allow_repair=allow_repair,
            )
            if not poly_val.is_valid:
                for issue in poly_val.issues:
                    issues.append(f"polygon_{poly_idx}_{issue}")
            if poly_val.repaired:
                repaired = True
                repair_notes.extend([f"polygon_{poly_idx}_{note}" for note in poly_val.repair_notes])
            if poly_clean and "coordinates" in poly_clean:
                cleaned_mp.append(poly_clean["coordinates"])
                total_vertices += poly_val.vertex_count
                total_rings += poly_val.ring_count
                total_holes += poly_val.hole_count
        if issues:
            return (
                GeometryValidationResult(
                    is_valid=False,
                    geometry_type=target_type,
                    issues=issues,
                    repaired=repaired,
                    repair_notes=repair_notes,
                ),
                None,
            )
        return (
            GeometryValidationResult(
                is_valid=True,
                geometry_type=target_type,
                repaired=repaired,
                repair_notes=repair_notes,
                vertex_count=total_vertices,
                ring_count=total_rings,
                hole_count=total_holes,
            ),
            {"type": "MultiPolygon", "coordinates": cleaned_mp},
        )

    return GeometryValidationResult(is_valid=False, geometry_type=GeometryType.unknown, issues=["unhandled_geometry_type"]), None


def _project_ring(
    ring_coords: list[list[float]],
    site_lon: float,
    transformer: Transformer,
) -> list[tuple[float, float]] | None:
    projected: list[tuple[float, float]] = []
    for pair in ring_coords:
        unwrapped_lon = _unwrap_lon(pair[0], site_lon)
        lat = pair[1]
        try:
            x, y = transformer.transform(unwrapped_lon, lat, errcheck=True)
            if not math.isfinite(x) or not math.isfinite(y):
                return None
            projected.append((float(x), float(y)))
        except (TypeError, ValueError, OverflowError):
            return None
    return projected


def _point_to_projected_segments(
    projected_coords: list[tuple[float, float]],
) -> tuple[float | None, tuple[float, float] | None]:
    """Compute distance and closest point (x, y) from origin (0, 0) to projected vertices."""
    if not projected_coords:
        return None, None
    if len(projected_coords) == 1:
        x, y = projected_coords[0]
        return math.hypot(x, y), (x, y)

    min_dist: float | None = None
    nearest_xy: tuple[float, float] | None = None

    for (x1, y1), (x2, y2) in zip(projected_coords, projected_coords[1:]):
        dx = x2 - x1
        dy = y2 - y1
        length_squared = dx * dx + dy * dy
        if length_squared == 0.0:
            px, py = x1, y1
        else:
            t = -(x1 * dx + y1 * dy) / length_squared
            t_clamped = max(0.0, min(1.0, t))
            px = x1 + t_clamped * dx
            py = y1 + t_clamped * dy

        dist = math.hypot(px, py)
        if min_dist is None or dist < min_dist:
            min_dist = dist
            nearest_xy = (px, py)

    return min_dist, nearest_xy


def _point_in_projected_ring(px: float, py: float, ring: list[tuple[float, float]]) -> bool:
    """Ray casting algorithm to determine if point (px, py) is strictly inside a closed ring."""
    inside = False
    n = len(ring)
    if n < 4:
        return False
    for i in range(n - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        if (y1 > py) != (y2 > py):
            denom = y2 - y1
            if denom != 0.0:
                x_intersect = x1 + (py - y1) * (x2 - x1) / denom
                if px < x_intersect:
                    inside = not inside
    return inside


def _unproject_point(
    x: float,
    y: float,
    inverse_transformer: Transformer,
) -> tuple[float, float]:
    """Transform (x, y) in local AEQD back to (latitude, longitude) in EPSG:4326."""
    lon, lat = inverse_transformer.transform(x, y, errcheck=True)
    wrapped_lon = ((lon + 180.0) % 360.0) - 180.0
    clamped_lat = max(-90.0, min(90.0, lat))
    return float(clamped_lat), float(wrapped_lon)


def calculate_geometry_distance(
    site_latitude: float,
    site_longitude: float,
    geometry: Any,
    expected_type: GeometryType | str | None = None,
    *,
    allow_repair: bool = False,
) -> SpatialDistanceResult:
    """Calculate distance, nearest point, and containment from site to GeoJSON geometry.

    Calculations use WGS84 geodesic point inversion or local Azimuthal Equidistant (AEQD)
    metric projection centered on the site. Spatial distance is a geographic screening
    metric and does not establish electrical connectivity, circuit capacity, or utility approval.
    """
    if any(isinstance(val, bool) for val in (site_latitude, site_longitude)):
        return SpatialDistanceResult(
            geometry_type="Unknown",
            is_valid=False,
            distance_m=None,
            distance_methodology="Unavailable",
            unavailable_reason="Site coordinates must be numbers, not booleans.",
            validation_issues=["invalid_site_coordinates"],
        )
    try:
        site_lat = float(site_latitude)
        site_lon = float(site_longitude)
        if not (math.isfinite(site_lat) and math.isfinite(site_lon)):
            raise ValueError("Non-finite site coordinates.")
        if not (-90.0 <= site_lat <= 90.0 and -180.0 <= site_lon <= 180.0):
            raise ValueError("Site coordinates out of WGS84 range.")
    except (TypeError, ValueError, OverflowError) as exc:
        return SpatialDistanceResult(
            geometry_type="Unknown",
            is_valid=False,
            distance_m=None,
            distance_methodology="Unavailable",
            unavailable_reason=f"Invalid site coordinates: {exc}",
            validation_issues=["invalid_site_coordinates"],
        )

    val_res, clean_geom = validate_geometry(geometry, expected_type, allow_repair=allow_repair)
    if not val_res.is_valid or clean_geom is None:
        return SpatialDistanceResult(
            geometry_type=val_res.geometry_type.value,
            is_valid=False,
            distance_m=None,
            distance_methodology="Unavailable",
            unavailable_reason="Geometry validation failed: " + "; ".join(val_res.issues),
            validation_issues=val_res.issues,
            details={"repair_notes": val_res.repair_notes, "repaired": val_res.repaired},
        )

    geom_type = val_res.geometry_type
    coords = clean_geom["coordinates"]
    site_point = (site_lat, site_lon)

    # 1. Point
    if geom_type == GeometryType.point:
        pt_lon, pt_lat = coords[0], coords[1]
        dist = geodesic_distance_m(site_lat, site_lon, pt_lat, pt_lon)
        return SpatialDistanceResult(
            geometry_type=geom_type.value,
            is_valid=True,
            distance_m=round(dist, 3),
            distance_methodology="WGS84 ellipsoidal geodesic point-to-point distance",
            nearest_point=(pt_lat, pt_lon),
            nearest_site_point=site_point,
            is_contained=None,
            distance_to_boundary_m=None,
            details={"nearest_point_geojson": [pt_lon, pt_lat], "repaired": val_res.repaired},
        )

    # Setup local AEQD forward and inverse transformers for lines and polygons
    transformer = local_distance_transformer(site_lat, site_lon)
    inv_transformer = local_inverse_transformer(site_lat, site_lon)

    # 2. LineString
    if geom_type == GeometryType.linestring:
        projected = _project_ring(coords, site_lon, transformer)
        if projected is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="Failed to project linestring coordinates to local AEQD.",
            )
        dist, nearest_xy = _point_to_projected_segments(projected)
        if dist is None or nearest_xy is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="Degenerate linestring with no calculable segments.",
            )
        n_lat, n_lon = _unproject_point(nearest_xy[0], nearest_xy[1], inv_transformer)
        return SpatialDistanceResult(
            geometry_type=geom_type.value,
            is_valid=True,
            distance_m=round(dist, 3),
            distance_methodology="Minimum straight-line distance to linestring in local WGS84 AEQD projection",
            nearest_point=(n_lat, n_lon),
            nearest_site_point=site_point,
            is_contained=None,
            distance_to_boundary_m=None,
            details={
                "nearest_point_geojson": [n_lon, n_lat],
                "projected_nearest_xy": nearest_xy,
                "repaired": val_res.repaired,
            },
        )

    # 3. MultiLineString
    if geom_type == GeometryType.multilinestring:
        min_dist: float | None = None
        best_xy: tuple[float, float] | None = None
        for line_coords in coords:
            proj = _project_ring(line_coords, site_lon, transformer)
            if proj is None:
                continue
            d, xy = _point_to_projected_segments(proj)
            if d is not None and xy is not None:
                if min_dist is None or d < min_dist:
                    min_dist = d
                    best_xy = xy
        if min_dist is None or best_xy is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="MultiLineString components produced no calculable segments.",
            )
        n_lat, n_lon = _unproject_point(best_xy[0], best_xy[1], inv_transformer)
        return SpatialDistanceResult(
            geometry_type=geom_type.value,
            is_valid=True,
            distance_m=round(min_dist, 3),
            distance_methodology="Minimum straight-line distance to multilinestring in local WGS84 AEQD projection",
            nearest_point=(n_lat, n_lon),
            nearest_site_point=site_point,
            is_contained=None,
            distance_to_boundary_m=None,
            details={"nearest_point_geojson": [n_lon, n_lat], "repaired": val_res.repaired},
        )

    # 4. Polygon
    if geom_type == GeometryType.polygon:
        exterior_ring = coords[0]
        holes = coords[1:] if len(coords) > 1 else []

        proj_ext = _project_ring(exterior_ring, site_lon, transformer)
        if proj_ext is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="Failed to project polygon exterior ring to local AEQD.",
            )
        proj_holes: list[list[tuple[float, float]]] = []
        for h in holes:
            ph = _project_ring(h, site_lon, transformer)
            if ph is not None:
                proj_holes.append(ph)

        min_boundary_dist, best_boundary_xy = _point_to_projected_segments(proj_ext)
        for ph in proj_holes:
            h_dist, h_xy = _point_to_projected_segments(ph)
            if h_dist is not None and h_xy is not None:
                if min_boundary_dist is None or h_dist < min_boundary_dist:
                    min_boundary_dist = h_dist
                    best_boundary_xy = h_xy

        if min_boundary_dist is None or best_boundary_xy is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="Polygon rings produced no calculable segments.",
            )

        n_lat, n_lon = _unproject_point(best_boundary_xy[0], best_boundary_xy[1], inv_transformer)

        is_on_boundary = min_boundary_dist <= 1e-6
        inside_ext = _point_in_projected_ring(0.0, 0.0, proj_ext)
        inside_hole = any(_point_in_projected_ring(0.0, 0.0, ph) for ph in proj_holes)
        is_contained = is_on_boundary or (inside_ext and not inside_hole)

        if is_contained:
            dist_m = 0.0
            method = "Site is inside polygon interior; boundary distance reported separately in local WGS84 AEQD projection"
        elif inside_hole:
            dist_m = min_boundary_dist
            method = "Site is inside polygon hole (exterior to polygon); minimum distance to hole boundary in local WGS84 AEQD projection"
        else:
            dist_m = min_boundary_dist
            method = "Minimum straight-line distance to polygon boundary in local WGS84 AEQD projection"

        return SpatialDistanceResult(
            geometry_type=geom_type.value,
            is_valid=True,
            distance_m=round(dist_m, 3),
            distance_methodology=method,
            nearest_point=(n_lat, n_lon),
            nearest_site_point=site_point,
            is_contained=is_contained,
            distance_to_boundary_m=round(min_boundary_dist, 3),
            details={
                "nearest_point_geojson": [n_lon, n_lat],
                "inside_exterior_ring": inside_ext,
                "inside_interior_hole": inside_hole,
                "repaired": val_res.repaired,
            },
        )

    # 5. MultiPolygon
    if geom_type == GeometryType.multipolygon:
        min_boundary_dist: float | None = None
        best_boundary_xy: tuple[float, float] | None = None
        any_contained = False
        containing_poly_boundary_dist: float | None = None

        for poly_coords in coords:
            ext = poly_coords[0]
            holes = poly_coords[1:] if len(poly_coords) > 1 else []
            pext = _project_ring(ext, site_lon, transformer)
            if pext is None:
                continue
            pholes = [ph for h in holes if (ph := _project_ring(h, site_lon, transformer)) is not None]

            d_p, xy_p = _point_to_projected_segments(pext)
            for ph in pholes:
                hd, hxy = _point_to_projected_segments(ph)
                if hd is not None and hxy is not None:
                    if d_p is None or hd < d_p:
                        d_p, xy_p = hd, hxy

            if d_p is not None and xy_p is not None:
                if min_boundary_dist is None or d_p < min_boundary_dist:
                    min_boundary_dist = d_p
                    best_boundary_xy = xy_p

            is_on_boundary = d_p is not None and d_p <= 1e-6
            inside_ext = _point_in_projected_ring(0.0, 0.0, pext)
            inside_hole = any(_point_in_projected_ring(0.0, 0.0, ph) for ph in pholes)
            contained_here = is_on_boundary or (inside_ext and not inside_hole)
            if contained_here:
                any_contained = True
                if containing_poly_boundary_dist is None or (d_p is not None and d_p < containing_poly_boundary_dist):
                    containing_poly_boundary_dist = d_p

        if min_boundary_dist is None or best_boundary_xy is None:
            return SpatialDistanceResult(
                geometry_type=geom_type.value,
                is_valid=False,
                distance_m=None,
                distance_methodology="Unavailable",
                unavailable_reason="MultiPolygon components produced no calculable segments.",
            )

        n_lat, n_lon = _unproject_point(best_boundary_xy[0], best_boundary_xy[1], inv_transformer)
        if any_contained:
            dist_m = 0.0
            boundary_dist = containing_poly_boundary_dist or min_boundary_dist
            method = "Site is inside multipolygon component interior; boundary distance reported separately in local WGS84 AEQD projection"
        else:
            dist_m = min_boundary_dist
            boundary_dist = min_boundary_dist
            method = "Minimum straight-line distance to multipolygon boundary in local WGS84 AEQD projection"

        return SpatialDistanceResult(
            geometry_type=geom_type.value,
            is_valid=True,
            distance_m=round(dist_m, 3),
            distance_methodology=method,
            nearest_point=(n_lat, n_lon),
            nearest_site_point=site_point,
            is_contained=any_contained,
            distance_to_boundary_m=round(boundary_dist, 3),
            details={"nearest_point_geojson": [n_lon, n_lat], "repaired": val_res.repaired},
        )

    return SpatialDistanceResult(
        geometry_type="Unknown",
        is_valid=False,
        distance_m=None,
        distance_methodology="Unavailable",
        unavailable_reason=f"Unsupported geometry type: {geom_type.value}",
    )

