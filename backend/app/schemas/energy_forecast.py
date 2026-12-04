from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import AreaUnit, FacilityType


class EnergyForecastRequest(BaseModel):
    facility_type: FacilityType
    area_value: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    area_unit: AreaUnit | None = None


class EnergyForecastResponse(BaseModel):
    status: Literal["available", "unavailable"]
    available: bool
    prediction_kwh_per_month: float | None = None
    unit: Literal["kWh/month"]
    method: str
    reason: str | None = None
    target_definition: str | None = None
    model: dict[str, Any] | None = None
    limitations: list[str] = Field(default_factory=list)
    explanation: str | None = None
    facility_type: FacilityType | None = None
    floor_area_value: float | None = None
    floor_area_unit: AreaUnit | None = None
    floor_area_sqm: float | None = None
