from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(64), nullable=False)
    industrial_sector: Mapped[str | None] = mapped_column(String(200), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    area_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    area_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    number_of_machines: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operating_hours_per_day: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_days_per_month: Mapped[float | None] = mapped_column(Float, nullable=True)
    production_quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    production_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    known_monthly_energy: Mapped[float | None] = mapped_column(Float, nullable=True)
    known_monthly_energy_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    monthly_energy_classification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    known_annual_energy: Mapped[float | None] = mapped_column(Float, nullable=True)
    known_annual_energy_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    annual_energy_classification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    known_peak_power: Mapped[float | None] = mapped_column(Float, nullable=True)
    known_peak_power_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    user_sec_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    user_sec_basis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_sec_energy_unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    assessments = relationship("Assessment", back_populates="facility")
