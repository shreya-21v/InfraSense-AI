from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import Date, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GridAsset(Base):
    """Normalized, source-independent record for an electrical grid asset."""

    __tablename__ = "grid_assets"
    __table_args__ = (
        Index("ix_grid_assets_state_category", "state", "category"),
        Index("ix_grid_assets_verification_status", "verification_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    external_asset_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    owner_utility: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Soft reference avoids a cyclic FK between normalized assets and observations in SQLite.
    # Writers must validate it through app.services.grid_asset_coordinates; readers resolve it defensively.
    coordinate_source_observation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    # Soft reference to canonical observation geometry. Resolved through app.services.grid_asset_geometry.
    geometry_source_observation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    voltage_level: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Transformer nameplate rating only. This is not loading or available capacity.
    transformer_rating_mva: Mapped[float | None] = mapped_column(Float, nullable=True)
    operational_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    source_provider: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_publication_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending_verification")
    data_quality_notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    observations: Mapped[list["GridAssetObservation"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
        order_by="GridAssetObservation.retrieved_at",
        foreign_keys="GridAssetObservation.asset_id",
    )


class GridAssetObservation(Base):
    """A provider-specific observation retained independently from normalized values."""

    __tablename__ = "grid_asset_observations"
    __table_args__ = (
        Index("ix_grid_asset_observations_asset_retrieved", "asset_id", "retrieved_at"),
        Index("ix_grid_asset_observations_provider_external", "source_provider", "external_asset_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    # Null asset_id supports unlinked provider records until a human reconciles them.
    asset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("grid_assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_provider: Mapped[str] = mapped_column(String(160), nullable=False)
    external_asset_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_publication_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    observed_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    observed_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    observed_state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    observed_district: Mapped[str | None] = mapped_column(String(120), nullable=True)
    observed_city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    observed_owner_utility: Mapped[str | None] = mapped_column(String(200), nullable=True)
    observed_latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    coordinate_origin: Mapped[str | None] = mapped_column(String(40), nullable=True)
    coordinate_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    coordinate_crs: Mapped[str | None] = mapped_column(String(100), nullable=True)
    coordinate_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    coordinate_accuracy_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    coordinate_verification_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    coordinate_verification_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    coordinate_verification_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    coordinate_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Geometry evidence, provenance, and validation fields
    source_geometry_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    geometry_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    geometry_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    geometry_origin: Mapped[str | None] = mapped_column(String(40), nullable=True)
    geometry_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    geometry_source_crs: Mapped[str | None] = mapped_column(String(100), nullable=True)
    geometry_crs: Mapped[str | None] = mapped_column(String(100), nullable=True)
    geometry_transformation_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    geometry_validation_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    geometry_validation_issues: Mapped[str | None] = mapped_column(Text, nullable=True)
    geometry_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    geometry_accuracy_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    geometry_verification_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    geometry_verification_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    geometry_verification_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    geometry_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observed_voltage_level: Mapped[str | None] = mapped_column(String(120), nullable=True)
    observed_transformer_rating_mva: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_operational_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending_verification")
    data_quality_notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    # Exact provider payload may contain restricted or irrelevant fields; never expose via API.
    raw_record_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    asset: Mapped[GridAsset | None] = relationship(
        back_populates="observations", foreign_keys=[asset_id]
    )
