import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.schemas.report import FeasibilityReport, OSMEvidencePage
from app.schemas.energy_forecast import EnergyForecastRequest, EnergyForecastResponse
from app.services.assessment import assessment_to_response, create_assessment
from app.services.energy_forecasting import predict_monthly_energy
from app.services.report import build_feasibility_report, get_osm_evidence_page
from app.services.report_pdf import render_feasibility_report_pdf
from app.schemas.phase8 import InfrastructureCostInput, Phase8AssessmentOutput, SolarScreenInput

router = APIRouter(tags=["assessments"])


@router.post("/api/energy/forecast", response_model=EnergyForecastResponse)
def post_energy_forecast(payload: EnergyForecastRequest) -> dict:
    """Return a trained-model result or an explicit unavailable status; no formula fallback."""
    return predict_monthly_energy(payload.model_dump(mode="json"))


class AssessmentCreate(BaseModel):
    facility_id: str
    radius_m: int | None = Field(default=None, ge=500, le=50000)
    infrastructure_cost: InfrastructureCostInput = Field(default_factory=InfrastructureCostInput)
    renewable_screen: SolarScreenInput = Field(default_factory=SolarScreenInput)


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
    record = create_assessment(
        db, facility, radius_m=payload.radius_m,
        infrastructure_cost_input=payload.infrastructure_cost,
        solar_screen_input=payload.renewable_screen,
    )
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


@router.get("/api/assessments/{assessment_id}/phase8", response_model=Phase8AssessmentOutput)
def get_phase8_assessment(assessment_id: str, db: Session = Depends(get_db)) -> dict:
    """Return typed saved cost and renewable snapshots without recalculation."""
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    body = assessment_to_response(record)
    return {
        "assessment_id": record.id,
        "infrastructure_cost": body["infrastructure_cost"],
        "renewable_assessment": body["renewable_assessment"],
    }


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
    # Historical response data comes from saved assessment snapshots. A missing
    # parent facility must not make an otherwise persisted assessment vanish.
    body = assessment_to_response(record)
    body["report_format"] = "json"
    body["limitations"] = [
        "Preliminary decision-support only. Not official engineering, grid, or legal approval.",
        "PDF download is not implemented in Phase 1.",
        "Unavailable sections are marked unavailable rather than filled with invented values.",
        "Land indicators are descriptive; no combined suitability score or land-use approval is produced.",
    ]
    return body


@router.get(
    "/api/v2/assessments/{assessment_id}/report",
    response_model=FeasibilityReport,
)
def get_unified_report(
    assessment_id: str,
    db: Session = Depends(get_db),
    osm_limit: Annotated[int | None, Query(ge=0, le=500)] = None,
) -> FeasibilityReport:
    """Return the versioned report built only from saved assessment-time snapshots."""
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return build_feasibility_report(record, osm_evidence_limit=osm_limit)


def _safe_pdf_filename(assessment_id: str) -> str:
    safe_id = re.sub(r"[^a-zA-Z0-9_\-]+", "_", assessment_id).strip("_")[:64] or "report"
    return f"infrasense-feasibility-report-{safe_id}.pdf"


@router.get(
    "/api/v2/assessments/{assessment_id}/report/pdf",
    response_class=Response,
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "Generated feasibility report PDF.",
        }
    },
)
def get_unified_report_pdf(
    assessment_id: str,
    db: Session = Depends(get_db),
) -> Response:
    """Render and download an in-memory PDF built from saved assessment-time snapshots."""
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    report = build_feasibility_report(record)
    pdf_bytes = render_feasibility_report_pdf(report)
    filename = _safe_pdf_filename(assessment_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/api/v2/assessments/{assessment_id}/report/osm-evidence",
    response_model=OSMEvidencePage,
)
def get_unified_report_osm_evidence(
    assessment_id: str,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int | None, Query(ge=1)] = None,
    evidence_id: Annotated[str | None, Query()] = None,
    db: Session = Depends(get_db),
) -> OSMEvidencePage:
    """Read a page from the assessment's saved OSM snapshot; no source refresh occurs."""
    max_page_limit = get_settings().report_osm_page_limit
    effective_limit = min(50, max_page_limit) if limit is None else limit
    if effective_limit > max_page_limit:
        raise HTTPException(
            status_code=422,
            detail=f"OSM evidence page limit must be between 1 and {max_page_limit}.",
        )
    record = db.get(Assessment, assessment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return get_osm_evidence_page(
        record,
        offset=offset,
        limit=effective_limit,
        evidence_id=evidence_id,
    )
