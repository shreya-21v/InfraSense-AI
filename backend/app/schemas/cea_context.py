from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CEARegionalObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    geography_type: Literal["state", "region", "national", "system"]
    geography_name: str
    parent_region: str | None = None
    metric_type: Literal["energy", "peak"]
    reporting_month: int = Field(ge=1, le=12)
    reporting_year: int = Field(ge=2000, le=2100)
    actual_data_vintage_month: int | None = Field(default=None, ge=1, le=12)
    actual_data_vintage_year: int | None = Field(default=None, ge=2000, le=2100)
    actual_data_vintage_status: str | None = None
    reporting_period_start: date
    reporting_period_end: date
    cumulative_period_start: date
    cumulative_period_end: date
    monthly_energy_requirement_mu: float | None
    monthly_energy_supplied_mu: float | None
    monthly_energy_not_supplied_mu: float | None
    monthly_energy_not_supplied_percent: float | None
    cumulative_energy_requirement_mu: float | None
    cumulative_energy_supplied_mu: float | None
    cumulative_energy_not_supplied_mu: float | None
    cumulative_energy_not_supplied_percent: float | None
    monthly_peak_demand_mw: float | None
    monthly_peak_met_mw: float | None
    monthly_demand_not_met_mw: float | None
    monthly_demand_not_met_percent: float | None
    cumulative_peak_demand_mw: float | None
    cumulative_peak_met_mw: float | None
    cumulative_demand_not_met_mw: float | None
    cumulative_demand_not_met_percent: float | None
    unit: Literal["MU net", "MW net"]
    revision_status: Literal["provisional", "revised", "unknown"]
    source_provider: str
    source_document_name: str
    source_reference: str | None
    source_reporting_month: str
    source_publication_date: date | None
    source_vintage: str
    retrieved_at: datetime
    provenance_notes: str
    quality_notes: str

    @model_validator(mode="after")
    def metric_units_match(self):
        expected = "MU net" if self.metric_type == "energy" else "MW net"
        if self.unit != expected:
            raise ValueError("Energy observations must use MU net and peak observations must use MW net.")
        return self


class CEAReportingPeriod(BaseModel):
    reporting_month: int
    reporting_year: int
    source_reporting_month: str
    revision_status: str
