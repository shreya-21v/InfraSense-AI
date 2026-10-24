from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.services.assessment import assessment_to_response, create_assessment

router = APIRouter(tags=["assessments"])


class AssessmentCreate(BaseModel):
    facility_id: str
    radius_m: int | None = Field(default=None, ge=500, le=50000)


@router.get("/api/assessments")
def list_assessments(db: Session = Depends(get_db)) -> list[dict]:
    rows = db.query(Assessment).order_by(Assessment.created_at.desc()).all()
    results: list[dict] = []
    for row in rows:
        facility = db.get(Facility, row.facility_id)
        if facility is not None:
            results.append(assessment_to_response(row, facility))
    return results


@router.post("/api/assessments", status_code=201)
def post_assessment(payload: AssessmentCreate, db: Session = Depends(get_db)) -> dict:
    facility = db.get(Facility, payload.facility_id)
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    record = create_assessment(db, facility, radius_m=payload.radius_m)
    return assessment_to_response(record, facility)


@router.get("/api/assessments/{assessment_id}")
def get_assessment(assessment_id: str, db: Session = Depends(get_db)) -> dict:
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    facility = db.get(Facility, record.facility_id)
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility for this assessment is missing.")
    return assessment_to_response(record, facility)


@router.get("/api/facilities/{facility_id}/assessments")
def list_facility_assessments(facility_id: str, db: Session = Depends(get_db)) -> list[dict]:
    facility = db.get(Facility, facility_id)
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility not found.")
    rows = (
        db.query(Assessment)
        .filter(Assessment.facility_id == facility_id)
        .order_by(Assessment.created_at.desc())
        .all()
    )
    return [assessment_to_response(row, facility) for row in rows]


@router.get("/api/assessments/{assessment_id}/report")
def get_report(assessment_id: str, db: Session = Depends(get_db)) -> dict:
    """JSON report in Phase 1. PDF generation is Phase 3."""
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    facility = db.get(Facility, record.facility_id)
    if facility is None:
        raise HTTPException(status_code=404, detail="Facility for this assessment is missing.")
    body = assessment_to_response(record, facility)
    body["report_format"] = "json"
    body["limitations"] = [
        "Preliminary decision-support only. Not official engineering, grid, or legal approval.",
        "PDF download is not implemented in Phase 1.",
        "Unavailable sections are omitted rather than filled with invented values.",
    ]
    return body
