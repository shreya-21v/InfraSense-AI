import httpx
from urllib.parse import parse_qs

from app.clients.overpass import OverpassClient
from app.services.geo import geodesic_distance_m


class _Transport(httpx.BaseTransport):
    def __init__(self, json_body: dict | None = None, status: int = 200, fail: bool = False) -> None:
        self.json_body = json_body
        self.status = status
        self.fail = fail

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            raise httpx.ConnectError("simulated failure", request=request)
        return httpx.Response(self.status, json=self.json_body, request=request)


def test_shapes_node_and_distance() -> None:
    body = {
        "elements": [
            {
                "type": "node",
                "id": 11,
                "lat": 28.62,
                "lon": 77.21,
                "tags": {"power": "substation", "name": "Demo OSM node", "voltage": "220000"},
            }
        ]
    }
    client = OverpassClient(client=httpx.Client(transport=_Transport(body)))
    result = client.nearby_power_features(28.61, 77.21, 15000)
    assert result["available"] is True
    assert result["features"][0]["osm_id"] == 11
    expected = geodesic_distance_m(28.61, 77.21, 28.62, 77.21)
    assert abs(result["features"][0]["distance_m"] - expected) < 1
    assert result["distance_type"] == "straight_line_geodesic"
    assert result["distance_basis"] == "node_coordinate_or_overpass_bbox_center"
    assert result["features"][0]["distance_basis"] == "osm_node_coordinate"
    assert result["features"][0]["coordinate_origin"] == "source_reported"
    assert result["features"][0]["coordinate_role"] == "mapped_point"
    assert result["features"][0]["coordinate_crs"] == "EPSG:4326"
    assert result["features"][0]["coordinate_verification_status"] == "unverified"
    assert result["features"][0]["coordinate_accuracy_m"] is None
    assert result["features"][0]["category"] == "substation"
    assert result["nearest_by_category"]["substation"]["osm_id"] == 11


def test_way_distance_uses_overpass_bounding_box_center_and_preserves_osm_evidence() -> None:
    tags = {
        "frequency": "50",
        "location": "indoor",
        "power": "substation",
        "name": "Kanteerava Stadium",
        "operator": "KPTCL",
        "rating": "63 MVA",
        "ref": "1101014EF",
        "start_date": "2014-01-10",
        "substation": "distribution",
        "voltage": "66000;11000",
    }
    center = {"lat": 12.976, "lon": 77.599}
    body = {"elements": [{"type": "way", "id": 1097058965, "center": center, "tags": tags}]}
    client = OverpassClient(client=httpx.Client(transport=_Transport(body)))

    result = client.nearby_power_features(12.97, 77.59, 15000)
    feature = result["features"][0]

    assert feature["osm_type"] == "way"
    assert feature["osm_id"] == 1097058965
    assert feature["tags"] == tags
    assert feature["power_tag"] == "substation"
    assert feature["category"] == "substation"
    assert feature["operator"] == "KPTCL"
    assert feature["voltage_raw"] == "66000;11000"
    assert feature["distance_basis"] == "overpass_bbox_center"
    assert feature["coordinate_origin"] == "derived"
    assert feature["coordinate_role"] == "representative_point"
    assert feature["coordinate_crs"] == "EPSG:4326"
    assert feature["coordinate_verification_status"] == "unverified"
    assert feature["coordinate_accuracy_m"] is None
    assert abs(feature["distance_m"] - geodesic_distance_m(12.97, 77.59, center["lat"], center["lon"])) < 1
    assert "Straight-line geodesic distance to the Overpass bounding-box center" in result["distance_basis_note"]


def test_relation_center_is_representative_and_geometry_type_is_not_assumed_polygon() -> None:
    body = {
        "elements": [{
            "type": "relation",
            "id": 77,
            "center": {"lat": 28.62, "lon": 77.21},
            "tags": {"power": "line", "type": "route", "name": "Grid relation"},
        }]
    }
    client = OverpassClient(client=httpx.Client(transport=_Transport(body)))

    feature = client.nearby_power_features(28.61, 77.21, 15000)["features"][0]

    assert feature["geometry_type"] == "unknown"
    assert feature["coordinate_role"] == "representative_point"
    assert feature["distance_basis"] == "overpass_bbox_center"
    assert "overpass_bbox_center_is_representative_not_exact_asset_location" in feature["quality_flags"]


def test_transformer_remains_transformer_and_not_nearest_substation() -> None:
    elements = [
        {"type": "node", "id": 1, "lat": 28.6101, "lon": 77.21, "tags": {"power": "transformer"}},
        {"type": "node", "id": 2, "lat": 28.62, "lon": 77.21, "tags": {"power": "substation"}},
    ]
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": elements})))

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["nearest_by_category"]["transformer"]["osm_id"] == 1
    assert result["nearest_by_category"]["transformer"]["category"] == "transformer"
    assert result["nearest_by_category"]["substation"]["osm_id"] == 2


def test_successful_empty_lookup_is_not_service_failure() -> None:
    client = OverpassClient(
        client=httpx.Client(
            transport=_Transport(
                {"elements": [], "osm3s": {"timestamp_osm_base": "2026-10-31T09:45:00Z"}}
            )
        )
    )

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["available"] is True
    assert result["lookup_status"] == "success"
    assert result["features"] == []
    assert result["error"] is None
    assert result["retrieved_at"]
    assert result["source_data_timestamp"] == "2026-10-31T09:45:00Z"
    assert all(value is None for value in result["nearest_by_category"].values())


def test_malformed_elements_container_is_unavailable() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": {"bad": True}})))

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["available"] is False
    assert result["lookup_status"] == "unavailable"
    assert result["features"] == []
    assert result["retrieved_at"] is None
    assert result["diagnostics"]["last_error_type"] == "invalid_payload"


def test_malformed_elements_are_skipped_with_partial_status() -> None:
    client = OverpassClient(
        client=httpx.Client(
            transport=_Transport(
                {
                    "elements": [
                        "not an element object",
                        {"type": "node", "id": 7, "lat": 28.62, "lon": 77.21, "tags": {"power": "substation"}},
                    ]
                }
            )
        )
    )

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["available"] is True
    assert result["lookup_status"] == "partial"
    assert len(result["features"]) == 1
    assert result["diagnostics"]["skipped_elements"] == 1
    assert "some_elements_skipped" in result["quality_summary"]["flags"]


def test_missing_and_invalid_geometry_are_retained_without_distances() -> None:
    client = OverpassClient(
        client=httpx.Client(
            transport=_Transport(
                {
                    "elements": [
                        {"type": "node", "id": 8, "tags": {"power": "substation"}},
                        {"type": "node", "id": 9, "lat": 95, "lon": 181, "tags": {"power": "transformer"}},
                    ]
                }
            )
        )
    )

    result = client.nearby_power_features(28.61, 77.21, 15000)
    by_id = {feature["osm_id"]: feature for feature in result["features"]}

    assert by_id[8]["distance_m"] is None
    assert by_id[8]["latitude"] is None
    assert "missing_coordinates" in by_id[8]["quality_flags"]
    assert by_id[9]["distance_m"] is None
    assert by_id[9]["longitude"] is None
    assert "invalid_coordinates" in by_id[9]["quality_flags"]


def test_power_tags_keep_canonical_categories_and_nearest_by_category() -> None:
    tags = [
        ("substation", "substation"),
        ("line", "line"),
        ("minor_line", "line"),
        ("cable", "line"),
        ("tower", "other"),
        ("plant", "plant"),
        ("generator", "plant"),
        ("transformer", "transformer"),
    ]
    elements = [
        {"type": "node", "id": index, "lat": 28.61 + index / 1000, "lon": 77.21, "tags": {"power": tag}}
        for index, (tag, _category) in enumerate(tags, start=1)
    ]
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": elements})))

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert {feature["power_tag"]: feature["category"] for feature in result["features"]} == dict(tags)
    assert result["nearest_by_category"]["line"]["category"] == "line"
    assert result["nearest_by_category"]["plant"]["category"] == "plant"
    assert result["nearest_by_category"]["transformer"]["category"] == "transformer"


def test_upstream_remark_without_elements_is_unavailable() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": [], "remark": "query timed out"})))

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["available"] is False
    assert result["lookup_status"] == "unavailable"
    assert result["features"] == []
    assert "query timed out" in result["error"]


def test_client_rejects_invalid_center_and_radius_before_request() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": []})))

    for latitude, longitude, radius_m in ((float("nan"), 77.2, 15000), (28.6, 77.2, 100)):
        try:
            client.nearby_power_features(latitude, longitude, radius_m)
        except ValueError:
            pass
        else:
            raise AssertionError("Expected invalid query inputs to be rejected")


def test_failure_does_not_invent_features() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport(fail=True)))
    result = client.nearby_power_features(28.61, 77.21, 15000)
    assert result["available"] is False
    assert result["features"] == []
    assert result["error"]
    assert "simulated failure" in result["error"] or "ConnectError" in result["error"]


class _TimeoutTransport(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated Overpass timeout", request=request)


class _RecordingTransport(httpx.BaseTransport):
    def __init__(self, body: dict) -> None:
        self.body = body
        self.request: httpx.Request | None = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.request = request
        return httpx.Response(200, json=self.body, request=request)


def test_site_context_query_returns_areas_roads_and_dataset_metadata() -> None:
    transport = _RecordingTransport({
        "elements": [
            {"type": "area", "id": 1001, "tags": {"landuse": "industrial"}},
            {
                "type": "way",
                "id": 1002,
                "tags": {"highway": "primary", "name": "Sample Road"},
                "geometry": [{"lat": 28.61, "lon": 77.20}, {"lat": 28.61, "lon": 77.22}],
            },
        ],
        "osm3s": {"timestamp_osm_base": "2026-10-31T09:45:00Z"},
    })
    client = OverpassClient(client=httpx.Client(transport=transport), endpoints=["https://overpass.example/interpreter"])

    result = client.site_land_context(28.61, 77.21, 5000)

    assert result["available"] is True
    assert result["lookup_status"] == "success"
    assert result["landuse_areas"][0]["tags"]["landuse"] == "industrial"
    assert result["road_ways"][0]["geometry"][0]["lat"] == 28.61
    assert result["source_data_timestamp"] == "2026-10-31T09:45:00Z"
    query = parse_qs(transport.request.content.decode())["data"][0]
    assert "is_in(28.61,77.21)" in query
    assert "around:5000,28.61,77.21" in query
    assert ".roads out geom tags;" in query


def test_site_context_successful_empty_payload_is_not_a_lookup_failure() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport({"elements": []})), endpoints=["https://overpass.example/interpreter"])

    result = client.site_land_context(28.61, 77.21, 5000)

    assert result["available"] is True
    assert result["lookup_status"] == "success"
    assert result["landuse_areas"] == []
    assert result["road_ways"] == []
    assert result["source_data_timestamp"] is None


def test_site_context_malformed_payload_elements_are_reported_as_partial() -> None:
    client = OverpassClient(
        client=httpx.Client(transport=_Transport({"elements": ["not an element", {"type": "node", "tags": {}}]})),
        endpoints=["https://overpass.example/interpreter"],
    )

    result = client.site_land_context(28.61, 77.21, 5000)

    assert result["available"] is True
    assert result["lookup_status"] == "partial"
    assert result["diagnostics"]["skipped_unclassified_elements"] == 2


def test_site_context_timeout_is_a_lookup_failure_not_an_empty_area_result() -> None:
    client = OverpassClient(client=httpx.Client(transport=_TimeoutTransport()), endpoints=["https://overpass.example/interpreter"])

    result = client.site_land_context(28.61, 77.21, 5000)

    assert result["available"] is False
    assert result["lookup_status"] == "unavailable"
    assert result["landuse_areas"] == []
    assert result["diagnostics"]["last_error_type"] == "timeout"


def test_timeout_is_unavailable_and_has_timeout_diagnostics() -> None:
    client = OverpassClient(client=httpx.Client(transport=_TimeoutTransport()))

    result = client.nearby_power_features(28.61, 77.21, 15000)

    assert result["available"] is False
    assert result["lookup_status"] == "unavailable"
    assert result["retrieved_at"] is None
    assert result["diagnostics"]["attempts"][0]["error_type"] == "timeout"
    assert result["diagnostics"]["attempts"][0]["timed_out"] is True


class _MultiEndpointTransport(httpx.BaseTransport):
    def __init__(self, responses: dict[str, tuple[int, dict | None, bool]]) -> None:
        self.responses = responses
        self.requested_urls: list[str] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        self.requested_urls.append(url_str)
        status, json_body, should_fail = self.responses.get(
            url_str, (500, None, True)
        )
        if should_fail:
            raise httpx.ConnectError("simulated network drop", request=request)
        if status >= 400:
            return httpx.Response(status, text="Server error / worker capacity reached", request=request)
        return httpx.Response(status, json=json_body, request=request)


def test_fallback_to_secondary_on_http_502() -> None:
    primary = "https://primary.overpass.example/api/interpreter"
    fallback = "https://fallback.overpass.example/api/interpreter"
    valid_body = {
        "elements": [
            {
                "type": "node",
                "id": 999,
                "lat": 28.5,
                "lon": 77.3,
                "tags": {"power": "substation", "name": "Fallback Substation"},
            }
        ]
    }
    transport = _MultiEndpointTransport({
        primary: (502, None, False),
        fallback: (200, valid_body, False),
    })

    client = OverpassClient(
        client=httpx.Client(transport=transport),
        endpoints=[primary, fallback],
    )
    res = client.nearby_power_features(28.47, 77.33, 10000)
    assert res["available"] is True
    assert len(res["features"]) == 1
    assert res["features"][0]["name"] == "Fallback Substation"
    assert res["source_url"] == fallback
    assert res["diagnostics"] is not None
    assert res["diagnostics"]["used_fallback"] is True
    assert primary in transport.requested_urls
    assert fallback in transport.requested_urls


def test_diagnostics_when_all_endpoints_fail() -> None:
    primary = "https://primary.overpass.example/api/interpreter"
    fallback = "https://fallback.overpass.example/api/interpreter"
    transport = _MultiEndpointTransport({
        primary: (502, None, False),
        fallback: (429, None, False),
    })

    client = OverpassClient(
        client=httpx.Client(transport=transport),
        endpoints=[primary, fallback],
    )
    res = client.nearby_power_features(28.47, 77.33, 10000)
    assert res["available"] is False
    assert res["features"] == []
    assert "HTTP 502" in res["error"]
    assert "HTTP 429" in res["error"]
    assert res["diagnostics"] is not None
    assert res["diagnostics"]["last_status_code"] == 429

