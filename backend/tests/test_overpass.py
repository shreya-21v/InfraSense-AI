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
