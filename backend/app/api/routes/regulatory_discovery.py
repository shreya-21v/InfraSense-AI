"""Read-only endpoints for exploratory regulatory clause discovery."""

from fastapi import APIRouter, HTTPException, Query

from app.schemas.regulatory_search import RegulatoryDiscoveryStatus, RegulatorySearchResponse
from app.services.regulatory_search import get_regulatory_discovery_status, search_regulatory_clauses


router = APIRouter(prefix="/api/regulatory", tags=["regulatory discovery"])


@router.get("/discovery/status", response_model=RegulatoryDiscoveryStatus)
def regulatory_discovery_status() -> RegulatoryDiscoveryStatus:
    """Return local corpus coverage without opening the application database."""
    return get_regulatory_discovery_status()


@router.get("/search", response_model=RegulatorySearchResponse)
def search_regulatory_documents(
    query: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=20, ge=1, le=50),
) -> RegulatorySearchResponse:
    cleaned_query = " ".join(query.split())
    if not cleaned_query:
        raise HTTPException(status_code=422, detail="query must contain at least one searchable word or number")
    try:
        return search_regulatory_clauses(cleaned_query, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
