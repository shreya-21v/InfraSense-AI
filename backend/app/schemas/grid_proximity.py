from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.grid_asset import (
    GridAssetCategory,
    GridAssetObservationRead,
    GridAssetOperationalStatus,
    GridAssetVerificationStatus,
)


class GridProximityAssetRead(BaseModel):
    asset_id: str
    name: str | None
    category: GridAssetCategory
    state: str | None
    district: str | None
    city: str | None
    owner_utility: str | None
    latitude: float
    longitude: float
    voltage_level: str | None
    transformer_rating_mva: float | None
    operational_status: GridAssetOperationalStatus
    verification_status: GridAssetVerificationStatus
    observation_conflict_detected: bool
    confidence_summary: str
    source_provider: str | None
    source_reference: str | None
    source_publication_date: datetime | None
    source_as_of_date: date | None = None
    coordinate_source_observation_id: str | None = None
    coordinate_lineage_status: Literal["resolved", "not_recorded", "unresolved", "coordinates_mismatch"] = "not_recorded"
    coordinate_origin: str | None = None
    coordinate_role: str | None = None
    coordinate_crs: str | None = None
    coordinate_accuracy_m: float | None = None
    coordinate_accuracy_method: str | None = None
    coordinate_verification_status: str | None = None
    coordinate_verification_method: str | None = None
    coordinate_verification_reference: str | None = None
    coordinate_verified_at: datetime | None = None
    geometry_source_observation_id: str | None = None
    geometry_lineage_status: Literal["resolved", "not_recorded", "unresolved", "cross_asset", "invalid_geometry", "mismatch"] = "not_recorded"
    geometry_type: str | None = None
    geometry_origin: str | None = None
    geometry_role: str | None = None
    geometry_crs: str | None = None
    geometry_validation_status: str | None = None
    geometry_validation_issues: list[str] = Field(default_factory=list)
    geometry_verification_status: str | None = None
    geometry_verification_method: str | None = None
    geometry_verification_reference: str | None = None
    geometry_verified_at: datetime | None = None
    geometry_accuracy_m: float | None = None
    geometry_distance_m: float | None = None
    geometry_distance_km: float | None = None
    geometry_distance_methodology: str | None = None
    geometry_nearest_point: tuple[float, float] | None = None
    geometry_is_contained: bool | None = None
    geometry_distance_to_boundary_m: float | None = None
    geometry_unavailable_reason: str | None = None
    imported_at: datetime
    last_observation_at: datetime | None
    distance_km: float = Field(ge=0)
    data_quality_notes: list[str]
    source_observations: list[GridAssetObservationRead]


class GridProximityResponse(BaseModel):
    search_location: dict[str, float] | None = None
    search_radius_km: float | None = None
    status: Literal["evaluated", "insufficient_data", "not_recorded"]
    classification: Literal[
        "very_close", "nearby", "moderate_distance", "beyond_25_km",
        "outside_search_radius", "insufficient_data",
    ]
    classification_basis: str
    total_assets: int
    coordinate_valid_asset_count: int
    closest_asset_distance_km: float | None
    closest_asset_category: GridAssetCategory | None
    coordinate_evidence_quality: Literal[
        "no_coordinate_valid_assets",
        "verified_exact",
        "verified_approximate",
        "representative_point",
        "unverified",
        "conflicting_evidence",
        "insufficient_location_evidence",
        "not_recorded",
    ] = "not_recorded"
    nearest_coordinate_role: str | None = None
    nearest_coordinate_verification_status: str | None = None
    nearest_geometry_type: str | None = None
    nearest_geometry_distance_km: float | None = None
    nearest_geometry_is_contained: bool | None = None
    nearest_geometry_validation_status: str | None = None
    assets_by_category: dict[str, list[GridProximityAssetRead]]
    limitations: list[str]


class GridAssetFieldCoverage(BaseModel):
    present_count: int
    missing_count: int
    denominator: int = Field(description="Total normalized grid assets; zero for an empty registry.")
    percentage: float | None = Field(
        description="present_count / denominator * 100, rounded to two decimals; null when denominator is zero."
    )


class GridAssetCoordinateCoverage(BaseModel):
    valid_count: int
    missing_count: int
    invalid_count: int
    denominator: int = Field(description="Total normalized grid assets; zero for an empty registry.")
    percentage: float | None = Field(
        description="valid_count / denominator * 100, rounded to two decimals; null when denominator is zero."
    )


class GridAssetObservationCoverage(BaseModel):
    total_observations: int
    counts_by_source_provider: dict[str, int]
    assets_with_multiple_observations: int
    assets_with_conflicting_observations: int


class GridAssetMissingMetadataCounts(BaseModel):
    coordinates: int
    voltage: int
    source_provider: int
    source_reference: int
    source_information: int
    source_publication_date: int
    asset_name: int


class GridAssetRegistrySummary(BaseModel):
    total_registered_assets: int
    substation_count: int
    transformer_count: int
    assets_with_valid_coordinates: int
    verified_assets: int
    unverified_assets: int = Field(
        description="Legacy count of records not explicitly marked verified; use verification_status_counts to separate unknown statuses."
    )
    conflicting_assets: int
    incomplete_assets: int
    # Coverage describes registered normalized assets only. Percentages use
    # total_registered_assets as the denominator and are null for an empty registry.
    transmission_line_count: int = 0
    distribution_feeder_count: int = 0
    other_or_unknown_category_count: int = 0
    coordinate_coverage: GridAssetCoordinateCoverage
    voltage_coverage: GridAssetFieldCoverage
    source_provider_coverage: GridAssetFieldCoverage
    source_reference_coverage: GridAssetFieldCoverage
    source_information_coverage: GridAssetFieldCoverage = Field(
        description="An asset is present when either source_provider or source_reference is populated."
    )
    source_publication_date_coverage: GridAssetFieldCoverage
    asset_name_coverage: GridAssetFieldCoverage
    verification_status_counts: dict[str, int]
    unknown_verification_status_count: int
    observation_coverage: GridAssetObservationCoverage
    missing_metadata_counts: GridAssetMissingMetadataCounts
    assets_with_geometry: int = 0
    geometry_coverage: GridAssetFieldCoverage | None = None
    geometry_type_counts: dict[str, int] = Field(default_factory=dict)
    geometry_validation_status_counts: dict[str, int] = Field(default_factory=dict)
    geometry_verification_status_counts: dict[str, int] = Field(default_factory=dict)


class GridProximityQuery(BaseModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    radius_km: float = Field(ge=1, le=100, allow_inf_nan=False)

    model_config = ConfigDict(extra="forbid")
