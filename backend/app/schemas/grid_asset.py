from datetime import date, datetime
from enum import Enum
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


_SENSITIVE_QUERY_KEYS = {"key", "api_key", "apikey", "token", "access_token", "secret", "password", "credential", "authorization", "signature", "sig"}


def _safe_source_reference(value: str | None) -> str | None:
    """Keep a traceable source URL while removing common embedded credentials."""
    if value is None:
        return None
    value = value.strip()
    try:
        parsed = urlsplit(value)
    except ValueError:
        return value
    if not parsed.scheme or not parsed.netloc:
        return value
    hostname = parsed.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    netloc = hostname
    try:
        if parsed.port is not None:
            netloc += f":{parsed.port}"
    except ValueError:
        netloc = hostname
    safe_query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in _SENSITIVE_QUERY_KEYS
    ]
    return urlunsplit((parsed.scheme, netloc, parsed.path, urlencode(safe_query), ""))


class GridAssetCategory(str, Enum):
    substation = "substation"
    power_transformer = "power_transformer"
    transmission_line = "transmission_line"
    distribution_feeder = "distribution_feeder"
    other_grid_asset = "other_grid_asset"


class GridAssetOperationalStatus(str, Enum):
    operational = "operational"
    under_construction = "under_construction"
    planned = "planned"
    retired = "retired"
    decommissioned = "decommissioned"
    unknown = "unknown"


class GridAssetVerificationStatus(str, Enum):
    verified_official = "verified_official"
    authorized_unverified = "authorized_unverified"
    community_mapped_unverified = "community_mapped_unverified"
    pending_verification = "pending_verification"
    conflicting_records = "conflicting_records"
    missing_information = "missing_information"


class GridCoordinateOrigin(str, Enum):
    source_reported = "source_reported"
    manually_surveyed = "manually_surveyed"
    geocoded = "geocoded"
    user_supplied = "user_supplied"
    derived = "derived"
    unknown = "unknown"


class GridCoordinateRole(str, Enum):
    asset_point = "asset_point"
    representative_point = "representative_point"
    site_point = "site_point"
    locality_point = "locality_point"
    mapped_point = "mapped_point"
    unknown = "unknown"


class GridCoordinateVerificationStatus(str, Enum):
    pending_review = "pending_review"
    unverified = "unverified"
    partially_supported = "partially_supported"
    verified_exact = "verified_exact"
    verified_approximate = "verified_approximate"
    conflicting_evidence = "conflicting_evidence"
    insufficient_location_evidence = "insufficient_location_evidence"


class GridGeometryOrigin(str, Enum):
    source_reported = "source_reported"
    manually_surveyed = "manually_surveyed"
    digitized_aerial = "digitized_aerial"
    geocoded = "geocoded"
    user_supplied = "user_supplied"
    derived = "derived"
    unknown = "unknown"


class GridGeometryRole(str, Enum):
    exact_boundary = "exact_boundary"
    approximate_boundary = "approximate_boundary"
    centerline = "centerline"
    envelope = "envelope"
    site_perimeter = "site_perimeter"
    service_area = "service_area"
    representative_geometry = "representative_geometry"
    unknown = "unknown"


class GridGeometryValidationStatus(str, Enum):
    valid = "valid"
    invalid = "invalid"
    unavailable = "unavailable"
    not_validated = "not_validated"


class GridGeometryVerificationStatus(str, Enum):
    unverified = "unverified"
    pending_review = "pending_review"
    partially_supported = "partially_supported"
    verified_exact = "verified_exact"
    verified_approximate = "verified_approximate"
    conflicting_evidence = "conflicting_evidence"
    insufficient_evidence = "insufficient_evidence"


class GridAssetObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    asset_id: str | None = None
    source_provider: str
    external_asset_id: str | None
    source_reference: str | None
    source_publication_date: datetime | None
    source_as_of_date: date | None = None
    retrieved_at: datetime
    coordinate_origin: str | None = None
    coordinate_role: str | None = None
    coordinate_crs: str | None = None
    coordinate_accuracy_m: float | None = None
    coordinate_accuracy_method: str | None = None
    coordinate_verification_status: str | None = None
    coordinate_verification_method: str | None = None
    coordinate_verification_reference: str | None = None
    coordinate_verified_at: datetime | None = None
    source_geometry_json: str | None = None
    geometry_json: str | None = None
    geometry_type: str | None = None
    geometry_origin: str | None = None
    geometry_role: str | None = None
    geometry_source_crs: str | None = None
    geometry_crs: str | None = None
    geometry_transformation_method: str | None = None
    geometry_validation_status: str | None = None
    geometry_validation_issues: list[str] = Field(default_factory=list)
    geometry_accuracy_m: float | None = None
    geometry_accuracy_method: str | None = None
    geometry_verification_status: str | None = None
    geometry_verification_method: str | None = None
    geometry_verification_reference: str | None = None
    geometry_verified_at: datetime | None = None
    observed_name: str | None
    observed_category: str | None
    observed_state: str | None
    observed_district: str | None
    observed_city: str | None
    observed_owner_utility: str | None
    observed_latitude: float | None
    observed_longitude: float | None
    observed_voltage_level: str | None
    observed_transformer_rating_mva: float | None
    observed_operational_status: str | None
    verification_status: GridAssetVerificationStatus
    data_quality_notes: list[str]

    @field_validator("source_reference", mode="before")
    @classmethod
    def redact_source_credentials(cls, value):
        return _safe_source_reference(value)

    @field_validator("coordinate_verification_reference", "geometry_verification_reference", mode="before")
    @classmethod
    def redact_verification_references(cls, value):
        return _safe_source_reference(value)

    @model_validator(mode="before")
    @classmethod
    def normalize_orm(cls, value):
        if isinstance(value, dict):
            return value
        import json

        data = {
            field: getattr(value, field)
            for field in cls.model_fields
            if field not in {"data_quality_notes", "geometry_validation_issues"}
        }
        data["data_quality_notes"] = json.loads(value.data_quality_notes_json or "[]")
        raw_issues = getattr(value, "geometry_validation_issues", None)
        if isinstance(raw_issues, str):
            try:
                parsed_issues = json.loads(raw_issues)
                data["geometry_validation_issues"] = parsed_issues if isinstance(parsed_issues, list) else [raw_issues]
            except Exception:
                data["geometry_validation_issues"] = [raw_issues] if raw_issues.strip() else []
        elif isinstance(raw_issues, (list, tuple)):
            data["geometry_validation_issues"] = list(raw_issues)
        else:
            data["geometry_validation_issues"] = []
        return data


class GridAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    external_asset_id: str | None
    name: str | None
    category: GridAssetCategory
    state: str | None
    district: str | None
    city: str | None
    owner_utility: str | None
    latitude: float | None
    longitude: float | None
    voltage_level: str | None
    transformer_rating_mva: float | None
    operational_status: GridAssetOperationalStatus
    source_provider: str | None
    source_reference: str | None
    source_publication_date: datetime | None
    source_as_of_date: date | None = None
    coordinate_source_observation_id: str | None = None
    geometry_source_observation_id: str | None = None
    geometry_lineage_status: str | None = None
    imported_at: datetime
    verification_status: GridAssetVerificationStatus
    data_quality_notes: list[str]
    observations: list[GridAssetObservationRead] = Field(default_factory=list)

    @field_validator("source_reference", mode="before")
    @classmethod
    def redact_source_credentials(cls, value):
        return _safe_source_reference(value)

    @model_validator(mode="before")
    @classmethod
    def normalize_orm(cls, value):
        if isinstance(value, dict):
            return value
        import json

        data = {
            field: getattr(value, field)
            for field in cls.model_fields
            if field not in {"data_quality_notes", "observations", "geometry_lineage_status"}
        }
        data["data_quality_notes"] = json.loads(value.data_quality_notes_json or "[]")
        data["observations"] = list(value.observations or [])
        try:
            from app.services.grid_asset_geometry import resolve_grid_asset_geometry
            status, _, _, _ = resolve_grid_asset_geometry(value)
            data["geometry_lineage_status"] = status
        except Exception:
            data["geometry_lineage_status"] = "not_recorded"
        return data

    @field_validator("data_quality_notes", mode="before")
    @classmethod
    def decode_notes(cls, value):
        import json

        if isinstance(value, str):
            return json.loads(value or "[]")
        return value

class GridAssetCreate(BaseModel):
    """Validation schema for trusted internal registry writers/import pipelines."""

    external_asset_id: str | None = Field(default=None, max_length=200)
    name: str | None = Field(default=None, max_length=300)
    category: GridAssetCategory
    state: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    owner_utility: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, allow_inf_nan=False, ge=-90, le=90)
    longitude: float | None = Field(default=None, allow_inf_nan=False, ge=-180, le=180)
    coordinate_source_observation_id: str | None = Field(default=None, max_length=36)
    geometry_source_observation_id: str | None = Field(default=None, max_length=36)
    voltage_level: str | None = Field(default=None, max_length=120)
    transformer_rating_mva: float | None = Field(default=None, allow_inf_nan=False, gt=0)
    operational_status: GridAssetOperationalStatus = GridAssetOperationalStatus.unknown
    source_provider: str | None = Field(default=None, max_length=160)
    source_reference: str | None = None
    source_publication_date: datetime | None = None
    source_as_of_date: date | None = None
    verification_status: GridAssetVerificationStatus = GridAssetVerificationStatus.pending_verification
    data_quality_notes: list[str] = Field(default_factory=list)

    @field_validator("source_reference")
    @classmethod
    def redact_source_credentials(cls, value):
        return _safe_source_reference(value)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must either both be provided or both be omitted.")
        return self


class GridAssetObservationCreate(BaseModel):
    """Validation schema for explicitly sourced observation coordinates and geometry."""

    asset_id: str | None = None
    source_provider: str = Field(min_length=1, max_length=160)
    external_asset_id: str | None = Field(default=None, max_length=200)
    source_reference: str | None = None
    observed_latitude: float | None = Field(default=None, allow_inf_nan=False, ge=-90, le=90)
    observed_longitude: float | None = Field(default=None, allow_inf_nan=False, ge=-180, le=180)
    coordinate_origin: GridCoordinateOrigin | None = None
    coordinate_role: GridCoordinateRole | None = None
    coordinate_crs: str | None = Field(default=None, max_length=100)
    coordinate_accuracy_m: float | None = Field(default=None, allow_inf_nan=False, gt=0)
    coordinate_accuracy_method: str | None = Field(default=None, max_length=120)
    coordinate_verification_status: GridCoordinateVerificationStatus | None = None
    coordinate_verification_method: str | None = Field(default=None, max_length=120)
    coordinate_verification_reference: str | None = None
    coordinate_verified_at: datetime | None = None

    source_geometry_json: str | None = None
    geometry_json: str | None = None
    geometry_type: str | None = Field(default=None, max_length=40)
    geometry_origin: GridGeometryOrigin | None = None
    geometry_role: GridGeometryRole | None = None
    geometry_source_crs: str | None = Field(default=None, max_length=100)
    geometry_crs: str | None = Field(default=None, max_length=100)
    geometry_transformation_method: str | None = Field(default=None, max_length=120)
    geometry_validation_status: GridGeometryValidationStatus | None = None
    geometry_validation_issues: list[str] = Field(default_factory=list)
    geometry_accuracy_m: float | None = Field(default=None, allow_inf_nan=False, gt=0)
    geometry_accuracy_method: str | None = Field(default=None, max_length=120)
    geometry_verification_status: GridGeometryVerificationStatus | None = None
    geometry_verification_method: str | None = Field(default=None, max_length=120)
    geometry_verification_reference: str | None = None
    geometry_verified_at: datetime | None = None

    @field_validator("source_reference", "coordinate_verification_reference", "geometry_verification_reference")
    @classmethod
    def redact_references(cls, value):
        return _safe_source_reference(value)

    @field_validator("coordinate_crs")
    @classmethod
    def validate_coordinate_crs(cls, value):
        if value is None:
            return None
        if value.strip().upper() != "EPSG:4326":
            raise ValueError(
                "Latitude/longitude observations used by grid proximity must declare EPSG:4326; "
                "transform other CRSs explicitly before creating this observation."
            )
        return "EPSG:4326"

    @field_validator("geometry_crs")
    @classmethod
    def validate_geometry_crs(cls, value):
        if value is None:
            return None
        if value.strip().upper() != "EPSG:4326":
            raise ValueError(
                "Normalized geometry observations must declare EPSG:4326; "
                "transform other CRSs explicitly before creating this observation."
            )
        return "EPSG:4326"

    @model_validator(mode="after")
    def validate_evidence(self):
        if (self.observed_latitude is None) != (self.observed_longitude is None):
            raise ValueError("Observed latitude and longitude must either both be provided or both be omitted.")
        verified_statuses = {
            GridCoordinateVerificationStatus.verified_exact,
            GridCoordinateVerificationStatus.verified_approximate,
        }
        if self.coordinate_verification_status in verified_statuses:
            if self.observed_latitude is None:
                raise ValueError("Coordinate verification requires an observed coordinate pair.")
            if not self.coordinate_verification_method or not self.coordinate_verification_reference:
                raise ValueError("Verified coordinates require a verification method and evidence reference.")
            if (
                self.coordinate_verification_status == GridCoordinateVerificationStatus.verified_exact
                and self.coordinate_role != GridCoordinateRole.asset_point
            ):
                raise ValueError("verified_exact coordinates must have the asset_point role.")

        verified_geom_statuses = {
            GridGeometryVerificationStatus.verified_exact,
            GridGeometryVerificationStatus.verified_approximate,
        }
        if self.geometry_verification_status in verified_geom_statuses:
            if not self.geometry_json:
                raise ValueError("Geometry verification requires a normalized geometry payload.")
            if not self.geometry_verification_method or not self.geometry_verification_reference:
                raise ValueError("Verified geometry requires a verification method and evidence reference.")

        if self.geometry_json:
            import json
            from app.services.geo import validate_geometry

            try:
                geom_dict = json.loads(self.geometry_json)
            except Exception as exc:
                raise ValueError(f"Normalized geometry_json is not valid JSON: {exc}") from exc
            if not isinstance(geom_dict, dict):
                raise ValueError("Normalized geometry_json must be a GeoJSON object.")
            val_res, clean_geom = validate_geometry(
                geom_dict, expected_type=self.geometry_type, allow_repair=False
            )
            if not val_res.is_valid:
                if self.geometry_validation_status == GridGeometryValidationStatus.valid:
                    raise ValueError(
                        f"Geometry cannot be marked 'valid' when structural validation fails: {'; '.join(val_res.issues)}"
                    )
                if self.geometry_validation_status is None:
                    self.geometry_validation_status = GridGeometryValidationStatus.invalid
                self.geometry_validation_issues = list(set(self.geometry_validation_issues + val_res.issues))
            else:
                if self.geometry_validation_status is None:
                    self.geometry_validation_status = GridGeometryValidationStatus.valid
                if self.geometry_type is None:
                    self.geometry_type = val_res.geometry_type.value

        return self
