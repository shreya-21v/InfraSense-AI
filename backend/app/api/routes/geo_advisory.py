"""API route for non-blocking geospatial consistency advisory."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.services.geo_advisory import evaluate_location_advisory

router = APIRouter(prefix="/api/geo", tags=["geospatial"])


@router.get("/advisory")
def get_location_advisory(
    latitude: float = Query(..., description="WGS84 latitude"),
    longitude: float = Query(..., description="WGS84 longitude"),
    state: str | None = Query(None, description="User-entered state or province"),
    city: str | None = Query(None, description="User-entered city or district"),
    check_boundary: bool = Query(False, description="Whether to query Overpass is_in administrative boundary"),
) -> dict[str, Any]:
    """Evaluate coordinate location against global WGS84 bounds and reference anchors.

    Returns a non-blocking consistency advisory.
    """
    try:
        return evaluate_location_advisory(
            latitude=latitude,
            longitude=longitude,
            state=state,
            city=city,
            check_boundary=check_boundary,
        )
    except ValueError as exc:
        return {
            "latitude": latitude,
            "longitude": longitude,
            "status": "invalid_coordinates",
            "warning": True,
            "advisory_message": str(exc),
            "reference_anchor": None,
            "straight_line_distance_km": None,
            "threshold_km": None,
            "boundary_signal": None,
            "disclaimer": "Invalid coordinates outside WGS84 bounds.",
            "is_blocking": True,
        }
