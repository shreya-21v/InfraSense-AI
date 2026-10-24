from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    facility_id: Mapped[str] = mapped_column(String(36), ForeignKey("facilities.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    search_radius_m: Mapped[int] = mapped_column(Integer, nullable=False)
    energy_result_json: Mapped[str] = mapped_column(Text, nullable=False)
    screening_result_json: Mapped[str] = mapped_column(Text, nullable=False)
    infrastructure_json: Mapped[str] = mapped_column(Text, nullable=False)
    grid_context_json: Mapped[str] = mapped_column(Text, nullable=False)

    facility = relationship("Facility", back_populates="assessments")
