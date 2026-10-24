from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.facility import Facility
from app.schemas.facility import FacilityCreate, FacilityRead

router = APIRouter(prefix="/api/facilities", tags=["facilities"])


@router.post("", response_model=FacilityRead, status_code=201)
def create_facility(payload: FacilityCreate, db: Session = Depends(get_db)) -> Facility:
    facility = Facility(**payload.model_dump(mode="json"))
    db.add(facility)
    db.commit()
    db.refresh(facility)
    return facility


@router.get("", response_model=list[FacilityRead])
def list_facilities(db: Session = Depends(get_db)) -> list[Facility]:
    return db.query(Facility).order_by(Facility.created_at.desc()).all()


@router.get("/{facility_id}", response_model=FacilityRead)
def get_facility(facility_id: str, db: Session = Depends(get_db)) -> Facility:
    facility = db.get(Facility, facility_id)
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    return facility
