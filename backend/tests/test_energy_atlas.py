import httpx

from app.clients.energy_atlas import EnergyAtlasClient
from app.config import get_settings


def test_unconfigured_atlas_is_unavailable(monkeypatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("ENERGY_ATLAS_API_KEY", "")
    get_settings.cache_clear()
    result = EnergyAtlasClient().summary()
    assert result["available"] is False
    assert result["configured"] is False
    assert result["demand_latest"] is None
    assert "not site-specific" in " ".join(result["limitations"]).lower() or "spare capacity" in str(result).lower()
    get_settings.cache_clear()


class _Transport(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/grid/demand/latest"):
            return httpx.Response(
                200,
                json={"as_of": "2026-04-20T14:30:00Z", "national": {"demand_mw": 100, "frequency_hz": 50.0}},
                request=request,
            )
        if path.endswith("/grid/frequency/latest"):
            return httpx.Response(
                200,
                json={"as_of": "2026-04-20T14:30:00Z", "frequency_hz": 50.0, "band": "normal"},
                request=request,
            )
        if path.endswith("/grid/demand/history"):
            return httpx.Response(
                200,
                json={"series": [{"ts": "2026-04-20T00:00:00Z", "demand_mw": 90}], "resolution": "hour", "count": 1},
                request=request,
            )
        return httpx.Response(404, json={"detail": "nope"}, request=request)


def test_configured_atlas_parses_documented_shape(monkeypatch) -> None:
    monkeypatch.setenv("ENERGY_ATLAS_API_KEY", "iea_live_TEST_PLACEHOLDER")
    get_settings.cache_clear()
    http_client = httpx.Client(
        base_url="https://api.energymap.in",
        transport=_Transport(),
        headers={"X-API-Key": "iea_live_TEST_PLACEHOLDER"},
    )
    result = EnergyAtlasClient(client=http_client).summary()
    assert result["available"] is True
    assert result["demand_latest"]["national"]["demand_mw"] == 100
    assert result["frequency_latest"]["band"] == "normal"
    get_settings.cache_clear()
    monkeypatch.delenv("ENERGY_ATLAS_API_KEY", raising=False)
    get_settings.cache_clear()
