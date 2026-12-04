from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import Date, DateTime, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CEARegionalObservation(Base):
    """Reported state/system/region electricity supply context; never a grid asset."""

    __tablename__ = "cea_regional_observations"
    __table_args__ = (
        UniqueConstraint("import_fingerprint", name="uq_cea_regional_observations_fingerprint"),
        Index("ix_cea_context_geo_period_metric", "geography_type", "geography_name", "reporting_month", "reporting_year", "metric_type"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    geography_type: Mapped[str] = mapped_column(String(20), nullable=False)
    geography_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Parent CEA region preserves the report section for repeated system labels such as Others.
    parent_region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metric_type: Mapped[str] = mapped_column(String(20), nullable=False)
    reporting_month: Mapped[int] = mapped_column(Integer, nullable=False)
    reporting_year: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_data_vintage_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_data_vintage_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_data_vintage_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reporting_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    reporting_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    cumulative_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    cumulative_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    monthly_energy_requirement_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_energy_supplied_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_energy_not_supplied_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_energy_not_supplied_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_energy_requirement_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_energy_supplied_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_energy_not_supplied_mu: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_energy_not_supplied_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_peak_demand_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_peak_met_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_demand_not_met_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    monthly_demand_not_met_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_peak_demand_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_peak_met_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_demand_not_met_mw: Mapped[float | None] = mapped_column(Float, nullable=True)
    cumulative_demand_not_met_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(12), nullable=False)
    revision_status: Mapped[str] = mapped_column(String(20), nullable=False)
    source_provider: Mapped[str] = mapped_column(String(100), nullable=False, default="Central Electricity Authority (CEA)")
    source_document_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_reporting_month: Mapped[str] = mapped_column(String(40), nullable=False)
    source_publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_vintage: Mapped[str] = mapped_column(String(200), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    provenance_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    quality_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    import_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
