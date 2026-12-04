from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.cea_context import CEARegionalObservation
from app.schemas.cea_context import CEARegionalObservationRead, CEAReportingPeriod

router = APIRouter(prefix="/api/cea-context", tags=["CEA regional electricity context"])


@router.get("/periods", response_model=list[CEAReportingPeriod])
def list_periods(db: Session = Depends(get_db)) -> list[CEAReportingPeriod]:
    rows = db.query(CEARegionalObservation.reporting_month, CEARegionalObservation.reporting_year,
                    func.min(CEARegionalObservation.source_reporting_month), CEARegionalObservation.revision_status).group_by(
                        CEARegionalObservation.reporting_month, CEARegionalObservation.reporting_year, CEARegionalObservation.revision_status).order_by(
                        CEARegionalObservation.reporting_year.desc(), CEARegionalObservation.reporting_month.desc(),
                        CEARegionalObservation.revision_status).all()
    return [CEAReportingPeriod(reporting_month=row[0], reporting_year=row[1], source_reporting_month=row[2], revision_status=row[3]) for row in rows]


def _observations(metric: str, geography_name: str | None, geography_type: str | None,
                  reporting_month: int | None, reporting_year: int | None, revision_status: str | None,
                  limit: int, offset: int, db: Session) -> list[CEARegionalObservationRead]:
    query = db.query(CEARegionalObservation).filter(CEARegionalObservation.metric_type == metric)
    if geography_name:
        query = query.filter(func.lower(CEARegionalObservation.geography_name) == geography_name.strip().lower())
    if geography_type:
        query = query.filter(CEARegionalObservation.geography_type == geography_type)
    if reporting_month is not None:
        query = query.filter(CEARegionalObservation.reporting_month == reporting_month)
    if reporting_year is not None:
        query = query.filter(CEARegionalObservation.reporting_year == reporting_year)
    if revision_status:
        query = query.filter(CEARegionalObservation.revision_status == revision_status)
    rows = query.order_by(CEARegionalObservation.reporting_year.desc(), CEARegionalObservation.reporting_month.desc(),
                          CEARegionalObservation.geography_type, CEARegionalObservation.geography_name,
                          CEARegionalObservation.retrieved_at.desc()).offset(offset).limit(limit).all()
    return [CEARegionalObservationRead.model_validate(row) for row in rows]


def _filters(geography_name: str | None, geography_type: str | None, reporting_month: int | None,
             reporting_year: int | None, revision_status: str | None, limit: int, offset: int, db: Session,
             metric: str) -> list[CEARegionalObservationRead]:
    return _observations(metric, geography_name, geography_type, reporting_month, reporting_year, revision_status, limit, offset, db)


@router.get("/energy", response_model=list[CEARegionalObservationRead])
def list_energy(geography_name: str | None = Query(None, min_length=1), geography_type: str | None = Query(None, pattern="^(state|region|national|system)$"),
                reporting_month: int | None = Query(None, ge=1, le=12), reporting_year: int | None = Query(None, ge=2000, le=2100),
                revision_status: str | None = Query(None, pattern="^(provisional|revised|unknown)$"), limit: int = Query(500, ge=1, le=2000),
                offset: int = Query(0, ge=0), db: Session = Depends(get_db)) -> list[CEARegionalObservationRead]:
    return _filters(geography_name, geography_type, reporting_month, reporting_year, revision_status, limit, offset, db, "energy")


@router.get("/peak", response_model=list[CEARegionalObservationRead])
def list_peak(geography_name: str | None = Query(None, min_length=1), geography_type: str | None = Query(None, pattern="^(state|region|national|system)$"),
              reporting_month: int | None = Query(None, ge=1, le=12), reporting_year: int | None = Query(None, ge=2000, le=2100),
              revision_status: str | None = Query(None, pattern="^(provisional|revised|unknown)$"), limit: int = Query(500, ge=1, le=2000),
              offset: int = Query(0, ge=0), db: Session = Depends(get_db)) -> list[CEARegionalObservationRead]:
    return _filters(geography_name, geography_type, reporting_month, reporting_year, revision_status, limit, offset, db, "peak")
