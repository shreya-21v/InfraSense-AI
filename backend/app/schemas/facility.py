from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import (
    ALLOWED_PRODUCTION_UNITS,
    AreaUnit,
    DataClassification,
    EnergyUnit,
    FacilityType,
    PowerUnit,
    SecBasis,
)


class FacilityCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    facility_type: FacilityType
    industrial_sector: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=1000)
    latitude: float
    longitude: float
    area_value: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    area_unit: AreaUnit | None = None
    number_of_machines: int | None = None
    operating_hours_per_day: float | None = None
    operating_days_per_month: float | None = None
    production_quantity: float | None = None
    production_unit: str | None = None
    known_monthly_energy: float | None = None
    known_monthly_energy_unit: EnergyUnit | None = None
    monthly_energy_classification: DataClassification | None = None
    known_annual_energy: float | None = None
    known_annual_energy_unit: EnergyUnit | None = None
    annual_energy_classification: DataClassification | None = None
    known_peak_power: float | None = None
    known_peak_power_unit: PowerUnit | None = None
    user_sec_value: float | None = None
    user_sec_basis: SecBasis | None = None
    user_sec_energy_unit: EnergyUnit | None = None

    @field_validator("latitude")
    @classmethod
    def lat_range(cls, value: float) -> float:
        if not -90 <= value <= 90:
            raise ValueError("Latitude must be between -90 and 90.")
        return value

    @field_validator("longitude")
    @classmethod
    def lon_range(cls, value: float) -> float:
        if not -180 <= value <= 180:
            raise ValueError("Longitude must be between -180 and 180.")
        return value

    @field_validator(
        "area_value",
        "production_quantity",
        "known_monthly_energy",
        "known_annual_energy",
        "known_peak_power",
        "user_sec_value",
    )
    @classmethod
    def non_negative_or_positive(cls, value: float | None, info) -> float | None:
        if value is None:
            return value
        if info.field_name in {"known_monthly_energy", "known_annual_energy", "known_peak_power"}:
            if value < 0:
                raise ValueError(f"{info.field_name} cannot be negative.")
        elif value <= 0:
            raise ValueError(f"{info.field_name} must be greater than zero when provided.")
        return value

    @field_validator("number_of_machines")
    @classmethod
    def machines_non_negative(cls, value: int | None) -> int | None:
        if value is not None and value < 0:
            raise ValueError("Number of machines cannot be negative.")
        return value

    @field_validator("operating_hours_per_day")
    @classmethod
    def hours_range(cls, value: float | None) -> float | None:
        if value is not None and not 0 < value <= 24:
            raise ValueError("Operating hours per day must be greater than 0 and at most 24.")
        return value

    @field_validator("operating_days_per_month")
    @classmethod
    def days_range(cls, value: float | None) -> float | None:
        if value is not None and not 0 < value <= 31:
            raise ValueError("Operating days per month must be greater than 0 and at most 31.")
        return value

    @field_validator("production_unit")
    @classmethod
    def production_unit_known(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        normalized = value.strip().lower()
        if normalized not in ALLOWED_PRODUCTION_UNITS:
            raise ValueError(
                "Unknown production unit. Use one of: "
                + ", ".join(sorted(ALLOWED_PRODUCTION_UNITS))
                + ". The application will not guess an unknown unit."
            )
        return normalized

    @model_validator(mode="after")
    def units_match_values(self) -> "FacilityCreate":
        pairs = [
            (self.area_value, self.area_unit, "area_unit is required when area_value is set"),
            (self.known_monthly_energy, self.known_monthly_energy_unit, "monthly energy unit is required when energy is set"),
            (self.known_annual_energy, self.known_annual_energy_unit, "annual energy unit is required when energy is set"),
            (self.known_peak_power, self.known_peak_power_unit, "peak power unit is required when peak power is set"),
            (self.user_sec_value, self.user_sec_basis, "SEC basis is required when a user SEC value is set"),
            (self.user_sec_value, self.user_sec_energy_unit, "SEC energy unit is required when a user SEC value is set"),
            (self.production_quantity, self.production_unit, "production unit is required when production quantity is set"),
        ]
        for value, unit, message in pairs:
            if value is not None and unit is None:
                raise ValueError(message)
        if self.area_value is not None and self.area_unit is not None:
            area_to_sqm = {
                AreaUnit.sqm: 1.0,
                AreaUnit.sqft: 0.09290304,
                AreaUnit.acre: 4046.8564224,
                AreaUnit.hectare: 10000.0,
            }[self.area_unit]
            # Application input guardrail, not a building-code or engineering limit.
            if self.area_value * area_to_sqm > 1_000_000:
                raise ValueError("Building floor area exceeds the application limit of 1,000,000 m².")
        if self.user_sec_value is not None and self.production_quantity is None:
            raise ValueError("Monthly production quantity is required when using a user-provided SEC value.")
        return self


class FacilityRead(FacilityCreate):
    id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
