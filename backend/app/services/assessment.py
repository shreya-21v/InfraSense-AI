import json
from typing import Any

from sqlalchemy.orm import Session

from app.clients.energy_atlas import EnergyAtlasClient
from app.clients.overpass import OverpassClient
from app.config import get_settings
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.services.energy import estimate_energy
from app.services.screening import run_screening


def facility_to_dict(facility: Facility) -> dict[str, Any]:
    return {
        column.name: getattr(facility, column.name) for column in facility.__table__.columns
    }


def create_assessment(
    db: Session,
    facility: Facility,
    radius_m: int | None = None,
    overpass: OverpassClient | None = None,
    atlas: EnergyAtlasClient | None = None,
) -> Assessment:
    settings = get_settings()
    radius = radius_m or settings.overpass_default_radius_m
    overpass = overpass or OverpassClient()
    atlas = atlas or EnergyAtlasClient()

    payload = facility_to_dict(facility)
    energy = estimate_energy(payload)
    infrastructure = overpass.nearby_power_features(facility.latitude, facility.longitude, radius)
    state_slug = _state_slug(facility.state)
    grid_context = atlas.summary(state_slug=state_slug)
    screening = run_screening(
        facility=payload,
        energy=energy,
        infrastructure=infrastructure,
        grid_context=grid_context,
    )

    record = Assessment(
        facility_id=facility.id,
        search_radius_m=radius,
        energy_result_json=json.dumps(energy),
        screening_result_json=json.dumps(screening),
        infrastructure_json=json.dumps(infrastructure),
        grid_context_json=json.dumps(grid_context),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def assessment_to_response(record: Assessment, facility: Facility) -> dict[str, Any]:
    return {
        "id": record.id,
        "facility_id": record.facility_id,
        "created_at": record.created_at,
        "search_radius_m": record.search_radius_m,
        "facility": facility_to_dict(facility),
        "energy": json.loads(record.energy_result_json),
        "infrastructure": json.loads(record.infrastructure_json),
        "grid_context": json.loads(record.grid_context_json),
        "screening": json.loads(record.screening_result_json),
    }


def _state_slug(state: str | None) -> str | None:
    if not state:
        return None
    return state.strip().lower().replace(" ", "-")
