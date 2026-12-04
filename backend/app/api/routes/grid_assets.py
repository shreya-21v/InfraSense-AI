import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models.grid_asset import GridAsset
from app.schemas.grid_asset import (
    GridAssetCategory,
    GridAssetRead,
    GridAssetVerificationStatus,
)
from app.schemas.grid_proximity import GridAssetRegistrySummary
from app.services.grid_proximity import summarize_grid_assets

router = APIRouter(prefix="/api/grid/assets", tags=["grid assets"])


@router.get("", response_model=list[GridAssetRead])
def list_grid_assets(
    state: str | None = Query(default=None, min_length=1, max_length=100),
    category: GridAssetCategory | None = None,
    verification_status: GridAssetVerificationStatus | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[GridAssetRead]:
    query = db.query(GridAsset).options(selectinload(GridAsset.observations))
    if state:
        query = query.filter(func.lower(GridAsset.state) == state.strip().lower())
    if category:
        query = query.filter(GridAsset.category == category.value)
    if verification_status:
        query = query.filter(GridAsset.verification_status == verification_status.value)
    assets = query.order_by(GridAsset.id).offset(offset).limit(limit).all()
    return [GridAssetRead.model_validate(asset) for asset in assets]


@router.get("/summary", response_model=GridAssetRegistrySummary)
def grid_asset_summary(db: Session = Depends(get_db)) -> GridAssetRegistrySummary:
    return summarize_grid_assets(db)


@router.get("/{asset_id}", response_model=GridAssetRead)
def get_grid_asset(asset_id: str, db: Session = Depends(get_db)) -> GridAssetRead:
    asset = (
        db.query(GridAsset)
        .options(selectinload(GridAsset.observations))
        .filter(GridAsset.id == asset_id)
        .first()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Grid asset not found.")
    return GridAssetRead.model_validate(asset)
