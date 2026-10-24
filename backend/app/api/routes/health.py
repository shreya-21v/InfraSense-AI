from fastapi import APIRouter

from app.config import get_settings

router = APIRouter()


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "energy_atlas_configured": settings.energy_atlas_configured,
        "disclaimer": (
            "Preliminary decision-support only. Not an electricity utility or official approval system."
        ),
    }
