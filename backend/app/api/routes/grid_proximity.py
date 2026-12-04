from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas.grid_proximity import GridProximityResponse
from app.services.grid_proximity import analyze_grid_proximity

router = APIRouter(prefix="/api/grid", tags=["grid asset proximity screening"])


@router.get("/proximity", response_model=GridProximityResponse)
def grid_proximity(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float | None = Query(default=None, ge=1, le=100),
    db: Session = Depends(get_db),
) -> GridProximityResponse:
    radius = radius_km if radius_km is not None else get_settings().grid_asset_search_radius_km
    try:
        return analyze_grid_proximity(db, latitude, longitude, radius)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
