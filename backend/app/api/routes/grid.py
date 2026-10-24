from fastapi import APIRouter, Query

from app.clients.energy_atlas import EnergyAtlasClient

router = APIRouter(prefix="/api/grid", tags=["grid"])


@router.get("/summary")
def grid_summary(
    state: str | None = Query(default=None, description="Optional Energy Atlas state slug, e.g. maharashtra"),
    hours: int = Query(default=24, ge=1, le=168),
) -> dict:
    client = EnergyAtlasClient()
    return client.summary(state_slug=state, history_hours=hours)
