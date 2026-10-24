from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import get_settings

# Endpoints documented at https://www.energymap.in/developer/endpoints/grid
DEMAND_LATEST_PATH = "/developer/v1/grid/demand/latest"
FREQUENCY_LATEST_PATH = "/developer/v1/grid/frequency/latest"
DEMAND_HISTORY_PATH = "/developer/v1/grid/demand/history"


class EnergyAtlasClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._settings = get_settings()
        self._client = client

    def configured(self) -> bool:
        return self._settings.energy_atlas_configured

    def summary(self, state_slug: str | None = None, history_hours: int = 24) -> dict[str, Any]:
        retrieved_at = datetime.now(timezone.utc).isoformat()
        if not self.configured():
            return {
                "available": False,
                "configured": False,
                "source_name": "India Energy Atlas",
                "source_url": "https://www.energymap.in/developer",
                "data_classification": "unavailable",
                "retrieved_at": retrieved_at,
                "error": (
                    "ENERGY_ATLAS_API_KEY is not set. Core facility assessment still works. "
                    "Live grid charts require a key from the Energy Atlas developer portal."
                ),
                "demand_latest": None,
                "frequency_latest": None,
                "demand_history": None,
                "limitations": [
                    "National or state demand is not site-specific spare capacity.",
                ],
            }

        headers = {
            "X-API-Key": self._settings.energy_atlas_api_key,
            "User-Agent": self._settings.http_user_agent,
        }
        own = self._client is None
        client = self._client or httpx.Client(
            base_url=self._settings.energy_atlas_base_url.rstrip("/"),
            timeout=self._settings.energy_atlas_timeout_seconds,
            headers=headers,
        )
        errors: list[str] = []
        demand_latest = None
        frequency_latest = None
        demand_history = None
        try:
            demand_latest, err = _get_json(client, DEMAND_LATEST_PATH)
            if err:
                errors.append(err)
            frequency_latest, err = _get_json(client, FREQUENCY_LATEST_PATH)
            if err:
                errors.append(err)
            params: dict[str, Any] = {"hours": history_hours}
            if state_slug:
                params["state"] = state_slug
            demand_history, err = _get_json(client, DEMAND_HISTORY_PATH, params=params)
            if err:
                errors.append(err)
        finally:
            if own:
                client.close()

        available = demand_latest is not None or frequency_latest is not None
        return {
            "available": available,
            "configured": True,
            "source_name": "India Energy Atlas",
            "source_url": "https://www.energymap.in/developer/endpoints/grid",
            "api_base": self._settings.energy_atlas_base_url,
            "data_classification": "official" if available else "unavailable",
            "retrieved_at": retrieved_at,
            "error": "; ".join(errors) if errors else None,
            "demand_latest": demand_latest,
            "frequency_latest": frequency_latest,
            "demand_history": demand_history,
            "requested_state_slug": state_slug,
            "limitations": [
                "Documented Trial/Starter keys may omit the states array on demand/latest.",
                "Regional demand and frequency are not evidence of spare capacity at a proposed site.",
                "as_of timestamps come from the API; they are not interpolated.",
            ],
        }


def _get_json(
    client: httpx.Client, path: str, params: dict[str, Any] | None = None
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        response = client.get(path, params=params)
        if response.status_code == 401:
            return None, f"{path} returned 401 (key rejected). The API key was not logged."
        if response.status_code == 429:
            return None, f"{path} returned 429 (rate limited)."
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            return None, f"{path} returned JSON that was not an object."
        return data, None
    except httpx.HTTPError as exc:
        return None, f"{path} failed: {exc.__class__.__name__}"
    except ValueError:
        return None, f"{path} returned non-JSON."
