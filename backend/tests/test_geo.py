from app.services.geo import geodesic_distance_m, parse_osm_voltage_kv


def test_delhi_mumbai_distance_reasonable() -> None:
    # Approximate geodesic distance Delhi–Mumbai is about 1148–1160 km.
    metres = geodesic_distance_m(28.6139, 77.2090, 19.0760, 72.8777)
    km = metres / 1000.0
    assert 1100 < km < 1250


def test_one_degree_longitude_at_equator() -> None:
    metres = geodesic_distance_m(0.0, 0.0, 0.0, 1.0)
    km = metres / 1000.0
    assert 110.5 < km < 112.0


def test_does_not_use_degree_subtraction() -> None:
    degree_delta = ((28.6139 - 19.0760) ** 2 + (77.2090 - 72.8777) ** 2) ** 0.5
    metres = geodesic_distance_m(28.6139, 77.2090, 19.0760, 72.8777)
    assert abs(metres / 1000.0 - degree_delta) > 100


def test_rejects_non_finite_or_out_of_range_coordinates() -> None:
    for coordinates in (
        (float("nan"), 0.0, 0.0, 0.0),
        (0.0, float("inf"), 0.0, 0.0),
        (91.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, 0.0, 181.0),
    ):
        try:
            geodesic_distance_m(*coordinates)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected invalid WGS84 coordinates to be rejected")


def test_voltage_volts() -> None:
    values, flags = parse_osm_voltage_kv("220000")
    assert values == [220.0]
    assert "missing_voltage" not in flags


def test_voltage_kv_text() -> None:
    values, _flags = parse_osm_voltage_kv("220 kV;110kV")
    assert values == [220.0, 110.0]


def test_missing_voltage() -> None:
    values, flags = parse_osm_voltage_kv(None)
    assert values is None
    assert "missing_voltage" in flags
