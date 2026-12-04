import math
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _trim_nonblank(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            raise ValueError("Value must contain non-whitespace text.")
    return value


class CostRateAssumption(BaseModel):
    component: Literal[
        "grid_connection", "line_extension", "transformer", "substation",
        "connection_bay", "switching_equipment", "civil_installation", "land_site_preparation",
        "other_allowance",
    ]
    quantity: float = Field(ge=0, le=1e12, allow_inf_nan=False,
                            description="Application numeric-safety ceiling; not a project design norm.")
    unit: str = Field(min_length=1, max_length=80)
    rate_unit: str = Field(min_length=1, max_length=80, description="Denominator unit for rate_inr")
    rate_inr: float = Field(ge=0, le=1e15, allow_inf_nan=False,
                            description="INR per rate_unit; application numeric-safety ceiling, not an industry rate.")
    rate_basis: Literal["official_rate", "sourced_benchmark", "user_assumption"]
    source_name: str = Field(min_length=1, max_length=240)
    source_document: str | None = Field(default=None, max_length=300)
    source_url: str | None = Field(default=None, max_length=1000)
    publication_or_effective_date: str | None = Field(default=None, max_length=80)
    geographic_applicability: str = Field(min_length=1, max_length=240)
    scope_note: str = Field(min_length=1, max_length=500)

    @field_validator(
        "unit", "rate_unit", "source_name", "source_document", "source_url",
        "publication_or_effective_date", "geographic_applicability", "scope_note",
        mode="before",
    )
    @classmethod
    def trim_text_fields(cls, value: Any) -> Any:
        return _trim_nonblank(value)

    @model_validator(mode="after")
    def sourced_rates_need_citation(self):
        if self.rate_basis in {"official_rate", "sourced_benchmark"} and not all([
            self.source_document, self.source_url, self.publication_or_effective_date,
        ]):
            raise ValueError("Official and sourced benchmark rates require document, URL, and publication/effective date.")
        factor = quantity_to_rate_unit_multiplier(self.component, self.unit, self.rate_unit)
        component_amount = (self.quantity * factor) * self.rate_inr
        if not math.isfinite(component_amount):
            raise ValueError("Calculated component amount must be finite.")
        return self


class InfrastructureCostInput(BaseModel):
    rates: list[CostRateAssumption] = Field(default_factory=list, max_length=30)
    contingency_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    contingency_basis: str | None = Field(default=None, max_length=300)

    @field_validator("contingency_basis", mode="before")
    @classmethod
    def trim_contingency_basis(cls, value: Any) -> Any:
        return _trim_nonblank(value)

    @model_validator(mode="after")
    def contingency_has_basis(self):
        if self.contingency_percent is not None and self.contingency_basis is None:
            raise ValueError("A contingency percentage requires an explicit user-provided basis.")
        if self.contingency_percent is not None and not self.rates:
            raise ValueError("Contingency cannot be estimated without at least one cost component.")
        subtotal = sum(
            item.quantity * quantity_to_rate_unit_multiplier(item.component, item.unit, item.rate_unit) * item.rate_inr
            for item in self.rates
        )
        if not math.isfinite(subtotal):
            raise ValueError("Cost subtotal must be finite.")
        if self.contingency_percent is not None and not math.isfinite(
            subtotal * self.contingency_percent / 100
        ):
            raise ValueError("Contingency amount must be finite.")
        return self


class SolarScreenInput(BaseModel):
    usable_rooftop_area_sqm: float | None = Field(
        default=None, ge=0, le=1e9, allow_inf_nan=False,
        description="Application input-safety ceiling of 1,000 km²; not a roof-size norm.",
    )
    capacity_density_kwp_per_sqm: float | None = Field(
        default=None, ge=0, le=1, allow_inf_nan=False,
        description="Application physical ceiling 1 kWp/m²; not a practical roof packing assumption.",
    )
    annual_yield_kwh_per_kwp: float | None = Field(
        default=None, ge=0, le=8760, allow_inf_nan=False,
        description="Application input-policy ceiling of rated kWp × 8,760 hours/year; not a yield benchmark.",
    )
    solar_resource_source_name: str | None = Field(default=None, max_length=240)
    solar_resource_source_url: str | None = Field(default=None, max_length=1000)
    solar_resource_publication_date: str | None = Field(default=None, max_length=80)
    solar_resource_geographic_applicability: str | None = Field(default=None, max_length=240)
    capacity_density_basis: str | None = Field(default=None, max_length=300)

    @field_validator(
        "solar_resource_source_name", "solar_resource_source_url",
        "solar_resource_publication_date", "solar_resource_geographic_applicability",
        "capacity_density_basis", mode="before",
    )
    @classmethod
    def trim_text_fields(cls, value: Any) -> Any:
        return _trim_nonblank(value)

    @model_validator(mode="after")
    def assumptions_are_labeled(self):
        if self.annual_yield_kwh_per_kwp is not None and not self.solar_resource_source_name:
            raise ValueError("Annual solar yield requires a named source or explicitly labeled user assumption.")
        if self.capacity_density_kwp_per_sqm is not None and not self.capacity_density_basis:
            raise ValueError("Capacity density requires an explicit assumption basis.")
        capacity = None
        if self.usable_rooftop_area_sqm is not None and self.capacity_density_kwp_per_sqm is not None:
            capacity = self.usable_rooftop_area_sqm * self.capacity_density_kwp_per_sqm
            if not math.isfinite(capacity):
                raise ValueError("Indicative installed capacity must be finite.")
        if capacity is not None and self.annual_yield_kwh_per_kwp is not None:
            if not math.isfinite(capacity * self.annual_yield_kwh_per_kwp):
                raise ValueError("Indicative annual generation must be finite.")
        return self


def quantity_to_rate_unit_multiplier(component: str, quantity_unit: str, rate_unit: str) -> float:
    """Return quantity-unit to rate-unit multiplier; conversions are intentionally narrow."""
    quantity = quantity_unit.strip().lower()
    rate = rate_unit.strip().lower()
    if quantity == rate:
        return 1.0
    if component == "line_extension" and (quantity, rate) in {("m", "km"), ("km", "m")}:
        return 0.001 if quantity == "m" else 1000.0
    raise ValueError(
        f"Incompatible quantity unit '{quantity_unit}' and rate unit '{rate_unit}' for {component}; "
        "use matching units, or m/km conversion for line_extension."
    )


class CostComponentOutput(BaseModel):
    component: str
    quantity: float | None = None
    unit: str | None = None
    rate_unit: str | None = None
    rate_inr: float | None = None
    amount_inr: float | None = None
    currency: str = "INR"
    rate_basis: str | None = None
    source_name: str | None = None
    source_document: str | None = None
    source_url: str | None = None
    publication_or_effective_date: str | None = None
    geographic_applicability: str | None = None
    scope_note: str | None = None
    formula: str | None = None
    estimate_status: str | None = None


class InfrastructureCostOutput(BaseModel):
    schema_version: str
    status: str
    available: bool
    currency: str = "INR"
    unit: str = "INR"
    component_costs: list[CostComponentOutput] = Field(default_factory=list)
    subtotal_inr: float | None = None
    total_estimated_cost_inr: float | None = None
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    uncertainty_explanation: str | None = None


class RenewableOptionOutput(BaseModel):
    option: str
    status: str
    message: str
    rationale: str | None = None
    provenance: dict[str, Any] | None = None


class RenewableScreenOutput(BaseModel):
    schema_version: str
    status: str
    available: bool
    estimate_type: str | None = None
    rooftop_solar: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[RenewableOptionOutput] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class Phase8AssessmentOutput(BaseModel):
    assessment_id: str
    infrastructure_cost: InfrastructureCostOutput
    renewable_assessment: RenewableScreenOutput

