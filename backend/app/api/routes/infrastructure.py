from fastapi import APIRouter, Query

from app.clients.overpass import OverpassClient
from app.config import get_settings

router = APIRouter(prefix="/api/infrastructure", tags=["infrastructure"])


@router.get("/nearby")
def nearby_infrastructure(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_m: int | None = Query(default=None, ge=500, le=50000),
) -> dict:
    settings = get_settings()
    client = OverpassClient()
    return client.nearby_power_features(
        latitude, longitude, radius_m or settings.overpass_default_radius_m
    )
