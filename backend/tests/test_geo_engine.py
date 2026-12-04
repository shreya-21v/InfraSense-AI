import math
import pytest

from app.services.geo import (
    GeometryType,
    GeometryValidationResult,
    SpatialDistanceResult,
    calculate_geometry_distance,
    classify_geometry,
    geodesic_distance_m,
    local_distance_transformer,
    local_inverse_transformer,
    normalize_geometry_type,
    point_to_linestring_distance_m,
    validate_geometry,
)


# ==============================================================================
# 1. Geometry Type Normalization and Classification
# ==============================================================================

def test_normalize_geometry_type() -> None:
    assert normalize_geometry_type("Point") == GeometryType.point
    assert normalize_geometry_type("point") == GeometryType.point
    assert normalize_geometry_type("LineString") == GeometryType.linestring
    assert normalize_geometry_type("line") == GeometryType.linestring
    assert normalize_geometry_type("polyline") == GeometryType.linestring
    assert normalize_geometry_type("Polygon") == GeometryType.polygon
    assert normalize_geometry_type("MultiLineString") == GeometryType.multilinestring
    assert normalize_geometry_type("MultiPolygon") == GeometryType.multipolygon
    assert normalize_geometry_type("unknown_type") == GeometryType.unknown
    assert normalize_geometry_type(None) == GeometryType.unknown


def test_classify_geometry_from_geojson_dict() -> None:
    assert classify_geometry({"type": "Point", "coordinates": [77.59, 12.97]}) == GeometryType.point
    assert classify_geometry({"type": "LineString", "coordinates": [[77.1, 12.1], [77.2, 12.2]]}) == GeometryType.linestring
    assert classify_geometry({
        "type": "Polygon",
        "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
    }) == GeometryType.polygon
    assert classify_geometry({
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
    }) == GeometryType.linestring


def test_classify_geometry_from_coordinate_depth() -> None:
    assert classify_geometry([77.59, 12.97]) == GeometryType.point
    assert classify_geometry([[77.1, 12.1], [77.2, 12.2]]) == GeometryType.linestring
    assert classify_geometry([[[0, 0], [1, 0], [1, 1], [0, 0]]]) == GeometryType.polygon
    assert classify_geometry([[[[0, 0], [1, 0], [1, 1], [0, 0]]]]) == GeometryType.multipolygon
    assert classify_geometry([]) == GeometryType.unknown
    assert classify_geometry("invalid") == GeometryType.unknown


# ==============================================================================
# 2. Validation: Points, Lines, Polygons, and Multipolygons
# ==============================================================================

def test_validate_valid_point() -> None:
    val, clean = validate_geometry({"type": "Point", "coordinates": [77.59, 12.97]})
    assert val.is_valid is True
    assert val.geometry_type == GeometryType.point
    assert val.vertex_count == 1
    assert clean == {"type": "Point", "coordinates": [77.59, 12.97]}


@pytest.mark.parametrize(
    "bad_coords",
    [
        [77.59, 91.0],         # latitude out of range (> 90)
        [77.59, -91.0],        # latitude out of range (< -90)
        [181.0, 12.97],        # longitude out of range (> 180)
        [-181.0, 12.97],       # longitude out of range (< -180)
        [float("nan"), 12.97], # NaN
        [77.59, float("inf")], # Inf
        [True, 12.97],         # boolean
        [77.59],               # only 1 coordinate
        "not-a-list",
    ],
)
def test_validate_invalid_point(bad_coords) -> None:
    val, clean = validate_geometry({"type": "Point", "coordinates": bad_coords})
    assert val.is_valid is False
    assert clean is None
    assert val.issues


def test_validate_valid_linestring() -> None:
    coords = [[77.1, 12.1], [77.2, 12.2], [77.3, 12.3]]
    val, clean = validate_geometry({"type": "LineString", "coordinates": coords})
    assert val.is_valid is True
    assert val.geometry_type == GeometryType.linestring
    assert val.vertex_count == 3
    assert clean["coordinates"] == coords


def test_validate_invalid_linestring_insufficient_coords() -> None:
    val, clean = validate_geometry({"type": "LineString", "coordinates": [[77.1, 12.1]]})
    assert val.is_valid is False
    assert "insufficient_coordinates_for_linestring" in val.issues
    assert clean is None


def test_validate_linestring_with_nan_vertex() -> None:
    val, _ = validate_geometry({
        "type": "LineString",
        "coordinates": [[77.1, 12.1], [float("nan"), 12.2]],
    })
    assert val.is_valid is False
    assert any("nan" in issue for issue in val.issues)


def test_validate_polygon_ring_closure_strict() -> None:
    unclosed = [[[0, 0], [1, 0], [1, 1], [0, 1]]]  # missing [0, 0] closure
    val, clean = validate_geometry({"type": "Polygon", "coordinates": unclosed}, allow_repair=False)
    assert val.is_valid is False
    assert "linear_ring_0_not_closed" in val.issues
    assert val.repaired is False
    assert clean is None


def test_validate_polygon_ring_closure_repair() -> None:
    unclosed = [[[0, 0], [1, 0], [1, 1], [0, 1]]]
    val, clean = validate_geometry({"type": "Polygon", "coordinates": unclosed}, allow_repair=True)
    assert val.is_valid is True
    assert val.repaired is True
    assert "closed_unclosed_linear_ring_0" in val.repair_notes
    assert clean["coordinates"][0][0] == clean["coordinates"][0][-1]  # Closed!
    assert len(clean["coordinates"][0]) == 5


def test_validate_polygon_with_holes() -> None:
    ext = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole1 = [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]]
    hole2 = [[6, 6], [8, 6], [8, 8], [6, 8], [6, 6]]
    val, clean = validate_geometry({"type": "Polygon", "coordinates": [ext, hole1, hole2]})
    assert val.is_valid is True
    assert val.ring_count == 3
    assert val.hole_count == 2
    assert val.vertex_count == 15
    assert len(clean["coordinates"]) == 3


def test_validate_multilinestring() -> None:
    line1 = [[0, 0], [1, 1]]
    line2 = [[2, 2], [3, 3], [4, 4]]
    val, clean = validate_geometry({"type": "MultiLineString", "coordinates": [line1, line2]})
    assert val.is_valid is True
    assert val.geometry_type == GeometryType.multilinestring
    assert val.vertex_count == 5


def test_validate_multipolygon() -> None:
    poly1 = [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]
    poly2 = [[[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]]
    val, clean = validate_geometry({"type": "MultiPolygon", "coordinates": [poly1, poly2]})
    assert val.is_valid is True
    assert val.geometry_type == GeometryType.multipolygon
    assert val.ring_count == 2
    assert val.hole_count == 0


def test_validation_result_to_dict() -> None:
    res = GeometryValidationResult(is_valid=True, geometry_type=GeometryType.point, vertex_count=1)
    d = res.to_dict()
    assert d["is_valid"] is True
    assert d["geometry_type"] == "Point"
    assert d["vertex_count"] == 1


# ==============================================================================
# 3. Distance Calculations: Point
# ==============================================================================

def test_calculate_geometry_distance_point() -> None:
    res = calculate_geometry_distance(12.97, 77.59, {"type": "Point", "coordinates": [77.60, 12.97]})
    assert res.is_valid is True
    assert res.geometry_type == "Point"
    assert res.distance_m is not None
    assert 1070 < res.distance_m < 1095  # ~1.08 km along parallel
    assert res.nearest_point == (12.97, 77.60)
    assert res.is_contained is None
    assert res.distance_to_boundary_m is None
    assert "geodesic" in res.distance_methodology.lower()


# ==============================================================================
# 4. Distance Calculations: LineString (Horizontal, Vertical, Hairpin, Endpoints)
# ==============================================================================

def test_calculate_geometry_distance_horizontal_line() -> None:
    site_lat, site_lon = 13.0, 80.0
    # Line 1000m north, spanning west to east
    inv = local_inverse_transformer(site_lat, site_lon)
    lon_w, lat_w = inv.transform(-500.0, 1000.0)
    lon_e, lat_e = inv.transform(500.0, 1000.0)

    line = {"type": "LineString", "coordinates": [[lon_w, lat_w], [lon_e, lat_e]]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    assert res.is_valid is True
    assert res.geometry_type == "LineString"
    assert res.distance_m is not None
    assert abs(res.distance_m - 1000.0) < 0.5
    # Nearest point should be at (x=0, y=1000)
    expected_lon, expected_lat = inv.transform(0.0, 1000.0)
    assert abs(res.nearest_point[0] - expected_lat) < 1e-5
    assert abs(res.nearest_point[1] - expected_lon) < 1e-5


def test_calculate_geometry_distance_vertical_line() -> None:
    site_lat, site_lon = 13.0, 80.0
    # Line 500m east, spanning south to north
    inv = local_inverse_transformer(site_lat, site_lon)
    lon_s, lat_s = inv.transform(500.0, -1000.0)
    lon_n, lat_n = inv.transform(500.0, 1000.0)

    line = {"type": "LineString", "coordinates": [[lon_s, lat_s], [lon_n, lat_n]]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    assert res.is_valid is True
    assert abs(res.distance_m - 500.0) < 0.5


def test_calculate_geometry_distance_endpoint_clamping() -> None:
    site_lat, site_lon = 13.0, 80.0
    # Segment from (500, 500) to (1000, 500); site is at (0, 0), so closest is start vertex (500, 500)
    inv = local_inverse_transformer(site_lat, site_lon)
    p1_lon, p1_lat = inv.transform(500.0, 500.0)
    p2_lon, p2_lat = inv.transform(1000.0, 500.0)

    line = {"type": "LineString", "coordinates": [[p1_lon, p1_lat], [p2_lon, p2_lat]]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    expected_dist = math.hypot(500.0, 500.0)  # ~707.1m
    assert abs(res.distance_m - expected_dist) < 0.5
    assert abs(res.nearest_point[0] - p1_lat) < 1e-5
    assert abs(res.nearest_point[1] - p1_lon) < 1e-5


def test_calculate_geometry_distance_hairpin_u_shape() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # U-shape: (-200, 500) -> (-200, 100) -> (200, 100) -> (200, 500)
    # Closest segment to (0,0) is (-200, 100) -> (200, 100), distance 100m!
    c1 = inv.transform(-200.0, 500.0)
    c2 = inv.transform(-200.0, 100.0)
    c3 = inv.transform(200.0, 100.0)
    c4 = inv.transform(200.0, 500.0)

    line = {"type": "LineString", "coordinates": [c1, c2, c3, c4]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    assert abs(res.distance_m - 100.0) < 0.5


def test_calculate_geometry_distance_zero_length_segments() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    c1 = inv.transform(0.0, 200.0)
    c2 = inv.transform(0.0, 200.0)  # duplicate vertex (zero-length segment)
    c3 = inv.transform(0.0, 400.0)

    line = {"type": "LineString", "coordinates": [c1, c2, c3]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    assert abs(res.distance_m - 200.0) < 0.5


# ==============================================================================
# 5. Distance Calculations: MultiLineString
# ==============================================================================

def test_calculate_geometry_distance_multilinestring() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Line 1 at y = 1000m, Line 2 at y = 300m
    l1_a, l1_b = inv.transform(-500.0, 1000.0), inv.transform(500.0, 1000.0)
    l2_a, l2_b = inv.transform(-200.0, 300.0), inv.transform(200.0, 300.0)

    mls = {"type": "MultiLineString", "coordinates": [[l1_a, l1_b], [l2_a, l2_b]]}
    res = calculate_geometry_distance(site_lat, site_lon, mls)

    assert res.is_valid is True
    assert res.geometry_type == "MultiLineString"
    assert abs(res.distance_m - 300.0) < 0.5


# ==============================================================================
# 6. Distance Calculations: Polygon (Inside, Outside, Boundary, Holes)
# ==============================================================================

def test_calculate_geometry_distance_polygon_outside() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Polygon 500m north, box from (-100, 500) to (100, 700)
    r = [
        inv.transform(-100.0, 500.0),
        inv.transform(100.0, 500.0),
        inv.transform(100.0, 700.0),
        inv.transform(-100.0, 700.0),
        inv.transform(-100.0, 500.0),
    ]
    poly = {"type": "Polygon", "coordinates": [r]}
    res = calculate_geometry_distance(site_lat, site_lon, poly)

    assert res.is_valid is True
    assert res.geometry_type == "Polygon"
    assert res.is_contained is False
    assert abs(res.distance_m - 500.0) < 0.5
    assert abs(res.distance_to_boundary_m - 500.0) < 0.5


def test_calculate_geometry_distance_polygon_inside_interior() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Box from (-200, -200) to (200, 200); site (0,0) is right in the center!
    r = [
        inv.transform(-200.0, -200.0),
        inv.transform(200.0, -200.0),
        inv.transform(200.0, 200.0),
        inv.transform(-200.0, 200.0),
        inv.transform(-200.0, -200.0),
    ]
    poly = {"type": "Polygon", "coordinates": [r]}
    res = calculate_geometry_distance(site_lat, site_lon, poly)

    assert res.is_valid is True
    assert res.is_contained is True
    assert res.distance_m == 0.0
    assert abs(res.distance_to_boundary_m - 200.0) < 0.5
    assert "inside polygon interior" in res.distance_methodology.lower()


def test_calculate_geometry_distance_polygon_inside_hole() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Exterior box from -200 to +200; Hole from -50 to +50.
    # Site is at (0,0) -> INSIDE THE HOLE, which means OUTSIDE THE POLYGON!
    ext = [
        inv.transform(-200.0, -200.0),
        inv.transform(200.0, -200.0),
        inv.transform(200.0, 200.0),
        inv.transform(-200.0, 200.0),
        inv.transform(-200.0, -200.0),
    ]
    hole = [
        inv.transform(-50.0, -50.0),
        inv.transform(50.0, -50.0),
        inv.transform(50.0, 50.0),
        inv.transform(-50.0, 50.0),
        inv.transform(-50.0, -50.0),
    ]
    poly = {"type": "Polygon", "coordinates": [ext, hole]}
    res = calculate_geometry_distance(site_lat, site_lon, poly)

    assert res.is_valid is True
    assert res.is_contained is False  # In the hole = outside the polygon
    # Distance to polygon boundary is distance to hole edge (50m)!
    assert abs(res.distance_m - 50.0) < 0.5
    assert abs(res.distance_to_boundary_m - 50.0) < 0.5
    assert "inside polygon hole" in res.distance_methodology.lower()


def test_calculate_geometry_distance_polygon_between_hole_and_exterior() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Exterior from -200 to 200; Hole from 50 to 100 in y.
    # Site at (0,0) is inside exterior and NOT in the hole -> IN POLYGON!
    ext = [
        inv.transform(-200.0, -200.0),
        inv.transform(200.0, -200.0),
        inv.transform(200.0, 200.0),
        inv.transform(-200.0, 200.0),
        inv.transform(-200.0, -200.0),
    ]
    hole = [
        inv.transform(-50.0, 50.0),
        inv.transform(50.0, 50.0),
        inv.transform(50.0, 100.0),
        inv.transform(-50.0, 100.0),
        inv.transform(-50.0, 50.0),
    ]
    poly = {"type": "Polygon", "coordinates": [ext, hole]}
    res = calculate_geometry_distance(site_lat, site_lon, poly)

    assert res.is_valid is True
    assert res.is_contained is True
    assert res.distance_m == 0.0
    # Closest boundary from (0,0) is the bottom of the hole at y=50m!
    assert abs(res.distance_to_boundary_m - 50.0) < 0.5


# ==============================================================================
# 7. Distance Calculations: MultiPolygon
# ==============================================================================

def test_calculate_geometry_distance_multipolygon() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Poly 1 at y = 1000m, Poly 2 at y = 300m
    poly1_r = [
        inv.transform(-100.0, 1000.0),
        inv.transform(100.0, 1000.0),
        inv.transform(100.0, 1200.0),
        inv.transform(-100.0, 1200.0),
        inv.transform(-100.0, 1000.0),
    ]
    poly2_r = [
        inv.transform(-100.0, 300.0),
        inv.transform(100.0, 300.0),
        inv.transform(100.0, 500.0),
        inv.transform(-100.0, 500.0),
        inv.transform(-100.0, 300.0),
    ]
    mp = {"type": "MultiPolygon", "coordinates": [[poly1_r], [poly2_r]]}
    res = calculate_geometry_distance(site_lat, site_lon, mp)

    assert res.is_valid is True
    assert res.geometry_type == "MultiPolygon"
    assert res.is_contained is False
    assert abs(res.distance_m - 300.0) < 0.5


def test_calculate_geometry_distance_multipolygon_inside_one_component() -> None:
    site_lat, site_lon = 13.0, 80.0
    inv = local_inverse_transformer(site_lat, site_lon)
    # Poly 1 contains site (0,0) (-100 to 100); Poly 2 is far away (1000 to 1200)
    poly1_r = [
        inv.transform(-100.0, -100.0),
        inv.transform(100.0, -100.0),
        inv.transform(100.0, 100.0),
        inv.transform(-100.0, 100.0),
        inv.transform(-100.0, -100.0),
    ]
    poly2_r = [
        inv.transform(1000.0, 1000.0),
        inv.transform(1200.0, 1000.0),
        inv.transform(1200.0, 1200.0),
        inv.transform(1000.0, 1200.0),
        inv.transform(1000.0, 1000.0),
    ]
    mp = {"type": "MultiPolygon", "coordinates": [[poly1_r], [poly2_r]]}
    res = calculate_geometry_distance(site_lat, site_lon, mp)

    assert res.is_valid is True
    assert res.is_contained is True
    assert res.distance_m == 0.0
    assert abs(res.distance_to_boundary_m - 100.0) < 0.5


# ==============================================================================
# 8. Edge Cases: Invalid Site, Antimeridian, High-Latitude, NaN Coordinates
# ==============================================================================

def test_calculate_distance_rejects_invalid_site_coordinates() -> None:
    geom = {"type": "Point", "coordinates": [0.0, 0.0]}
    res_nan = calculate_geometry_distance(float("nan"), 0.0, geom)
    assert res_nan.is_valid is False
    assert "Invalid site coordinates" in res_nan.unavailable_reason

    res_range = calculate_geometry_distance(95.0, 0.0, geom)
    assert res_range.is_valid is False

    res_bool = calculate_geometry_distance(True, 0.0, geom)
    assert res_bool.is_valid is False


def test_calculate_distance_handles_antimeridian_crossing() -> None:
    # Site at lon 179.9, lat 0.0
    # Line crossing antimeridian from [179.8, 0.0] to [-179.8, 0.0] (0.4 deg span)
    site_lat, site_lon = 0.0, 179.9
    line = {"type": "LineString", "coordinates": [[179.8, 0.0], [-179.8, 0.0]]}
    res = calculate_geometry_distance(site_lat, site_lon, line)

    assert res.is_valid is True
    # Site is on the line segment!
    assert res.distance_m is not None
    assert res.distance_m < 10.0  # sub-meter / exact segment collision


def test_calculate_distance_handles_high_latitude() -> None:
    # Site at 88.0 N, 0.0 E
    site_lat, site_lon = 88.0, 0.0
    pt = {"type": "Point", "coordinates": [0.0, 88.01]}  # ~1.1 km north
    res = calculate_geometry_distance(site_lat, site_lon, pt)
    assert res.is_valid is True
    assert 1100 < res.distance_m < 1120


def test_calculate_distance_invalid_geometry() -> None:
    res = calculate_geometry_distance(0.0, 0.0, {"type": "Unknown", "coordinates": []})
    assert res.is_valid is False
    assert res.distance_m is None
    assert res.unavailable_reason is not None


# ==============================================================================
# 9. Backward Compatibility
# ==============================================================================

def test_backward_compatibility_geodesic_distance_m() -> None:
    d = geodesic_distance_m(0.0, 0.0, 0.0, 1.0)
    assert 110000 < d < 112000


def test_backward_compatibility_local_distance_transformer() -> None:
    t = local_distance_transformer(12.97, 77.59)
    x, y = t.transform(77.59, 12.97)
    assert abs(x) < 1e-4 and abs(y) < 1e-4


def test_backward_compatibility_point_to_linestring_distance_m() -> None:
    # Note: point_to_linestring_distance_m expects (lat, lon) tuples
    t = local_distance_transformer(0.0, 0.0)
    d = point_to_linestring_distance_m([(1.0, -1.0), (1.0, 1.0)], t)
    assert d is not None
    assert 110000 < d < 112000
