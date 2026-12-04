from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


ReportEvidenceType = Literal[
    "user_input",
    "source_observation",
    "calculation",
    "assumption",
    "unavailable",
]

ReportCoverageStatus = Literal[
    "available",
    "partially_available",
    "unavailable",
    "not_recorded",
    "not_implemented",
    "failed",
    "successful_empty",
    "partial",
    "evaluated",
    "insufficient_data",
    "not_evaluated",
    "partially_evaluated",
]


class ReportFinding(BaseModel):
    finding_id: str
    evidence_type: ReportEvidenceType
    title: str
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)
    source_name: str | None = None
    source_record_id: str | None = None
    source_document_name: str | None = None
    source_reference: str | None = None
    source_publication_date: str | None = None
    retrieved_at: str | None = None
    reporting_period_or_vintage: str | None = None
    unit: str | None = None
    revision_status: str | None = None
    verification_status: str | None = None
    quality_notes: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_next_action: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ReportSection(BaseModel):
    section_id: str
    title: str
    coverage_status: ReportCoverageStatus
    summary: str
    findings: list[ReportFinding] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class ReportEvidence(BaseModel):
    evidence_id: str
    evidence_type: ReportEvidenceType
    source_name: str
    source_record_id: str | None = None
    source_document_name: str | None = None
    source_reference: str | None = None
    source_publication_date: str | None = None
    retrieved_at: str | None = None
    reporting_period_or_vintage: str | None = None
    unit: str | None = None
    revision_status: str | None = None
    verification_status: str | None = None
    quality_notes: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class OSMEvidenceSummary(BaseModel):
    source_feature_count: int = 0
    total_records: int = 0
    included_in_report: int = 0
    omitted_from_report: int = 0
    exact_duplicates_deduplicated: int = 0
    conflicting_identity_count: int = 0
    default_detail_limit: int
    detail_endpoint: str


class OSMEvidencePage(BaseModel):
    assessment_id: str
    total: int
    offset: int
    limit: int
    records: list[ReportEvidence] = Field(default_factory=list)


class ExecutiveSummary(BaseModel):
    coverage_status: ReportCoverageStatus
    summary: str
    general_screening_label: str | None = None
    key_finding_ids: list[str] = Field(default_factory=list)
    determination: Literal["Site-specific grid feasibility has not been determined."] = (
        "Site-specific grid feasibility has not been determined."
    )


class FacilityProfile(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    name: str | None = None
    facility_type: str | None = None
    industrial_sector: str | None = None
    country: str | None = None
    state: str | None = None
    city: str | None = None
    address: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    area_value: float | None = None
    area_unit: str | None = None
    number_of_machines: int | None = None
    operating_hours_per_day: float | None = None
    operating_days_per_month: float | None = None
    production_quantity: float | None = None
    production_unit: str | None = None
    known_monthly_energy: float | None = None
    known_monthly_energy_unit: str | None = None
    monthly_energy_classification: str | None = None
    known_annual_energy: float | None = None
    known_annual_energy_unit: str | None = None
    annual_energy_classification: str | None = None
    known_peak_power: float | None = None
    known_peak_power_unit: str | None = None
    user_sec_value: float | None = None
    user_sec_basis: str | None = None
    user_sec_energy_unit: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class FacilityProfileSection(BaseModel):
    coverage_status: Literal["available", "not_recorded", "unavailable"]
    captured_at: str | None = None
    profile: FacilityProfile | None = None
    message: str | None = None


class ReportQualitySummary(BaseModel):
    exact_duplicates_deduplicated: int = 0
    conflicting_evidence_id_count: int = 0
    conflicting_evidence_ids: list[str] = Field(default_factory=list)


class ReportIssue(BaseModel):
    issue_type: Literal["technical_gap", "risk", "limitation"]
    description: str
    evidence_ids: list[str] = Field(default_factory=list)


class ReportAction(BaseModel):
    action: str
    rationale: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    origin: str | None = None
    provenance: dict[str, Any] | None = None


class FeasibilityReport(BaseModel):
    report_schema_version: Literal["1.1"] = "1.1"
    assessment_id: str
    assessment_created_at: datetime
    assessment_created_at_timezone: Literal["UTC", "unknown"]
    report_generated_at: datetime
    report_generated_at_timezone: Literal["UTC"] = "UTC"
    determination: Literal["Site-specific grid feasibility has not been determined."] = (
        "Site-specific grid feasibility has not been determined."
    )
    executive_summary: ExecutiveSummary
    facility_profile: FacilityProfileSection
    osm_evidence_summary: OSMEvidenceSummary
    report_quality: ReportQualitySummary = Field(default_factory=ReportQualitySummary)
    sections: list[ReportSection]
    evidence_register: list[ReportEvidence] = Field(default_factory=list)
    technical_gaps_and_risks: list[ReportIssue] = Field(default_factory=list)
    recommended_next_actions: list[ReportAction] = Field(default_factory=list)
    methodology_and_limitations: list[str] = Field(default_factory=list)
    infrastructure_cost: dict[str, Any] = Field(default_factory=dict)
    renewable_assessment: dict[str, Any] = Field(default_factory=dict)
