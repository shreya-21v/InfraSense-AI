from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.cea_context import CEARegionalObservationRead
from app.schemas.grid_asset import GridAssetVerificationStatus
from app.schemas.grid_proximity import GridProximityResponse


GridScreeningStatus = Literal[
    "not_evaluated",
    "insufficient_data",
    "partially_evaluated",
    "evaluated",
]


class FacilityPowerContext(BaseModel):
    status: Literal["available", "partially_available", "unavailable", "zero_recorded"]
    energy_status: Literal["available", "zero_recorded", "unavailable"]
    peak_status: Literal["available", "zero_recorded", "unavailable"]
    monthly_energy_mwh: float | None = None
    average_operating_power_mw: float | None = None
    peak_demand_mw: float | None = None
    user_declared_peak_value: float | None = None
    user_declared_peak_unit: str | None = None
    energy_method: str | None = None
    energy_data_classification: str | None = None
    energy_provenance: dict[str, Any] = Field(default_factory=dict)
    inputs_used: dict[str, Any] = Field(default_factory=dict)
    quality_note: str


class RegionalElectricityContext(BaseModel):
    status: Literal["available", "partially_available", "unavailable"]
    requested_state: str | None = None
    matched_state: str | None = None
    energy_observations: list[CEARegionalObservationRead] = Field(default_factory=list)
    peak_observations: list[CEARegionalObservationRead] = Field(default_factory=list)
    unavailable_reason: str | None = None
    quality_note: str


class RegisteredAssetProximity(BaseModel):
    status: Literal["evaluated", "insufficient_data", "not_recorded"]
    snapshot: GridProximityResponse
    quality_note: str


class OSMInfrastructureFeature(BaseModel):
    osm_type: str
    osm_id: int = Field(ge=0)
    power_tag: str | None = None
    category: str | None = None
    name: str | None = None
    operator: str | None = None
    voltage_raw: str | None = None
    voltage_kv: list[float] | None = None
    geometry_type: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    distance_m: float | None = Field(default=None, ge=0)
    distance_type: str | None = None
    distance_basis: Literal["osm_node_coordinate", "overpass_bbox_center"] | None = None
    coordinate_origin: str | None = None
    coordinate_role: str | None = None
    coordinate_crs: str | None = None
    coordinate_accuracy_m: float | None = None
    coordinate_accuracy_method: str | None = None
    coordinate_verification_status: str | None = None
    coordinate_verification_method: str | None = None
    coordinate_verification_reference: str | None = None
    coordinate_verified_at: str | None = None
    tags: dict[str, Any] = Field(default_factory=dict)
    quality_flags: list[str] = Field(default_factory=list)
    retrieved_at: str | None = None
    source_name: str | None = None
    source_identifier: str | None = None
    geometry: dict[str, Any] | None = None
    geometry_validation_status: str | None = None
    geometry_distance_m: float | None = None
    geometry_distance_basis: str | None = None
    geometry_nearest_point: list[float] | None = None
    geometry_is_contained: bool | None = None
    geometry_distance_to_boundary_m: float | None = None
    geometry_fallback_reason: str | None = None
    raw_geometry: list[dict[str, Any]] | None = None


class OSMInfrastructureObservations(BaseModel):
    status: Literal[
        "not_recorded",
        "failed",
        "successful_empty",
        "available",
        "partial",
    ]
    source_name: str | None = None
    source_url: str | None = None
    data_classification: str | None = None
    lookup_status: str | None = None
    retrieved_at: str | None = None
    requested_at: str | None = None
    source_data_timestamp: str | None = None
    search_radius_m: int | None = None
    distance_type: str | None = None
    distance_basis: str | None = None
    distance_basis_note: str | None = None
    features: list[OSMInfrastructureFeature] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    quality_flags: list[str] = Field(default_factory=list)


class GridScreeningSource(BaseModel):
    source_type: Literal[
        "facility_input",
        "energy_assessment",
        "cea_regional_context",
        "registered_grid_asset",
        "openstreetmap",
    ]
    source_name: str
    source_record_id: str | None = None
    source_document_name: str | None = None
    source_reference: str | None = None
    reporting_period_or_vintage: str | None = None
    source_publication_date: str | None = None
    source_as_of_date: str | None = None
    retrieved_at: str | None = None
    coordinate_origin: str | None = None
    coordinate_role: str | None = None
    coordinate_crs: str | None = None
    coordinate_accuracy_m: float | None = None
    coordinate_accuracy_method: str | None = None
    coordinate_verification_status: str | None = None
    coordinate_verification_method: str | None = None
    coordinate_verification_reference: str | None = None
    coordinate_verified_at: str | None = None
    revision_status: str | None = None
    verification_status: GridAssetVerificationStatus | None = None
    quality_notes: list[str] = Field(default_factory=list)


class GridScreeningFinding(BaseModel):
    code: str
    title: str
    outcome: Literal[
        "observed",
        "context_only",
        "unavailable",
        "conflicting",
        "not_established",
    ]
    summary: str
    supporting_evidence: list[str] = Field(default_factory=list)
    source_information: list[GridScreeningSource] = Field(default_factory=list)
    reporting_period_or_vintage: str | None = None
    quality_explanation: str
    limitations: list[str] = Field(default_factory=list)
    next_action: str | None = None


class GridScreeningResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    status: GridScreeningStatus
    evaluated_at: datetime | None = None
    determination: Literal["Site-specific grid feasibility has not been determined."] = (
        "Site-specific grid feasibility has not been determined."
    )
    facility_power_context: FacilityPowerContext
    regional_electricity_context: RegionalElectricityContext
    registered_asset_proximity: RegisteredAssetProximity
    osm_infrastructure_observations: OSMInfrastructureObservations
    findings: list[GridScreeningFinding] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_next_actions: list[str] = Field(default_factory=list)
