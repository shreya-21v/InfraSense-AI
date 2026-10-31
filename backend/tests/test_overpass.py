import httpx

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


def test_failure_does_not_invent_features() -> None:
    client = OverpassClient(client=httpx.Client(transport=_Transport(fail=True)))
    result = client.nearby_power_features(28.61, 77.21, 15000)
    assert result["available"] is False
    assert result["features"] == []
    assert result["error"]
    assert "simulated failure" in result["error"] or "ConnectError" in result["error"]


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

