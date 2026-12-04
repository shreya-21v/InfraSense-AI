"""Build an explainable report from persisted assessment snapshots only."""

from collections import Counter
import math
import re
import json
from datetime import date, datetime, timezone
from typing import Any

from pydantic import ValidationError

from app.config import get_settings
from app.models.assessment import Assessment
from app.schemas.report import (
    ExecutiveSummary,
    FacilityProfile,
    FacilityProfileSection,
    FeasibilityReport,
    OSMEvidencePage,
    OSMEvidenceSummary,
    ReportAction,
    ReportEvidence,
    ReportFinding,
    ReportIssue,
    ReportQualitySummary,
    ReportSection,
)
from app.services.assessment import assessment_to_response


GRID_DETERMINATION = "Site-specific grid feasibility has not been determined."
REGULATORY_NOT_IMPLEMENTED = (
    "Regulatory document ingestion, retrieval, and citation are not implemented; no regulatory conclusion is available."
)
LAND_COVERAGE_NON_UNSUITABILITY_NOTE = (
    "Unavailable, failed, inconclusive, or no-mapped-feature indicator states describe data coverage only and are not evidence of unsuitable land."
)
REPORT_LIMITATIONS = [
    "This report uses only evidence persisted with the assessment; it does not retrieve newer source data.",
    GRID_DETERMINATION,
    "Regional electricity observations do not establish local substation or transformer capacity.",
    "A transformer nameplate rating does not establish current loading or available spare capacity.",
    "OpenStreetMap observations are community-mapped and unverified; proximity does not establish electrical connectivity.",
]
CONFLICTING_EVIDENCE_NOTE = (
    "Conflicting saved content shares this evidence ID; retained as a separate variant for review."
)


class EvidenceRegister:
    """Canonical evidence registry that deduplicates exact matches and preserves ID conflicts."""

    def __init__(self) -> None:
        self.evidence_by_id: dict[str, ReportEvidence] = {}
        self._signatures_by_id: dict[str, str] = {}
        self.conflicts: dict[str, list[str]] = {}
        self.exact_duplicate_count: int = 0

    def add_evidence(
        self,
        evidence_id: str,
        evidence_type: str,
        source_name: str,
        *,
        source_record_id: Any = None,
        source_document_name: Any = None,
        source_reference: Any = None,
        source_publication_date: Any = None,
        retrieved_at: Any = None,
        reporting_period_or_vintage: Any = None,
        unit: Any = None,
        revision_status: Any = None,
        verification_status: Any = None,
        quality_notes: Any = None,
        details: Any = None,
    ) -> str:
        candidate = ReportEvidence(
            evidence_id=evidence_id,
            evidence_type=evidence_type,  # type: ignore[arg-type]
            source_name=source_name,
            source_record_id=_string(source_record_id),
            source_document_name=_string(source_document_name),
            source_reference=_string(source_reference),
            source_publication_date=_date_text(source_publication_date),
            retrieved_at=_date_text(retrieved_at),
            reporting_period_or_vintage=_string(reporting_period_or_vintage),
            unit=_string(unit),
            revision_status=_string(revision_status),
            verification_status=_string(verification_status),
            quality_notes=_strings(quality_notes),
            details=details if isinstance(details, dict) else {},
        )
        candidate_signature = _evidence_content(candidate)
        existing_ids = self.conflicts.get(evidence_id, [evidence_id])
        for existing_id in existing_ids:
            if self._signatures_by_id.get(existing_id) == candidate_signature:
                self.exact_duplicate_count += 1
                return existing_id

        if evidence_id not in self.evidence_by_id:
            self.evidence_by_id[evidence_id] = candidate
            self._signatures_by_id[evidence_id] = candidate_signature
            return evidence_id

        variants = self.conflicts.setdefault(evidence_id, [evidence_id])
        variant_id = f"{evidence_id}#conflict-{len(variants) + 1}"
        candidate.evidence_id = variant_id
        candidate.quality_notes = _unique(candidate.quality_notes + [CONFLICTING_EVIDENCE_NOTE])
        for prior_id in variants:
            prior = self.evidence_by_id.get(prior_id)
            if prior is not None:
                prior.quality_notes = _unique(prior.quality_notes + [CONFLICTING_EVIDENCE_NOTE])
        self.evidence_by_id[variant_id] = candidate
        self._signatures_by_id[variant_id] = candidate_signature
        variants.append(variant_id)
        return variant_id


def build_feasibility_report(
    record: Assessment,
    *,
    report_generated_at: datetime | None = None,
    osm_evidence_limit: int | None = None,
) -> FeasibilityReport:
    """Compose a report from the assessment serializer without recalculation or external calls."""
    if record.created_at is None:
        raise ValueError("An assessment creation timestamp is required to build its report.")

    settings = get_settings()
    effective_osm_limit = (
        settings.report_osm_evidence_limit if osm_evidence_limit is None else osm_evidence_limit
    )
    if effective_osm_limit < 0 or effective_osm_limit > 500:
        raise ValueError("OSM evidence detail limit must be between 0 and 500.")

    payload = assessment_to_response(record)
    generated_at = report_generated_at or datetime.now(timezone.utc)
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("Report generation timestamp must be timezone-aware.")
    generated_at = generated_at.astimezone(timezone.utc)
    created_at_timezone = "UTC" if record.created_at.tzinfo and record.created_at.utcoffset() is not None else "unknown"
    assessment_created_at = (
        record.created_at.astimezone(timezone.utc)
        if created_at_timezone == "UTC"
        else record.created_at
    )
    register = EvidenceRegister()
    evidence_by_id = register.evidence_by_id
    evidence_conflicts = register.conflicts
    add_evidence = register.add_evidence

    def make_finding(
        finding_id: str,
        evidence_type: str,
        title: str,
        statement: str,
        *,
        evidence_ids: list[str] | None = None,
        source_name: Any = None,
        source_record_id: Any = None,
        source_document_name: Any = None,
        source_reference: Any = None,
        source_publication_date: Any = None,
        retrieved_at: Any = None,
        reporting_period_or_vintage: Any = None,
        unit: Any = None,
        revision_status: Any = None,
        verification_status: Any = None,
        quality_notes: Any = None,
        assumptions: Any = None,
        limitations: Any = None,
        recommended_next_action: Any = None,
        details: Any = None,
    ) -> ReportFinding:
        return ReportFinding(
            finding_id=finding_id,
            evidence_type=evidence_type,  # type: ignore[arg-type]
            title=title,
            statement=statement,
            evidence_ids=evidence_ids or [],
            source_name=_string(source_name),
            source_record_id=_string(source_record_id),
            source_document_name=_string(source_document_name),
            source_reference=_string(source_reference),
            source_publication_date=_date_text(source_publication_date),
            retrieved_at=_date_text(retrieved_at),
            reporting_period_or_vintage=_string(reporting_period_or_vintage),
            unit=_string(unit),
            revision_status=_string(revision_status),
            verification_status=_string(verification_status),
            quality_notes=_strings(quality_notes),
            assumptions=_strings(assumptions),
            limitations=_strings(limitations),
            recommended_next_action=_string(recommended_next_action),
            details=details if isinstance(details, dict) else {},
        )

    snapshot = payload.get("facility_snapshot") or {}
    raw_profile = snapshot.get("profile") if isinstance(snapshot, dict) else None
    facility_status = snapshot.get("status", "not_recorded") if isinstance(snapshot, dict) else "not_recorded"
    facility_captured_at = snapshot.get("captured_at") if isinstance(snapshot, dict) else None
    facility_message = snapshot.get("message") if isinstance(snapshot, dict) else None
    facility_profile = None
    facility_findings: list[ReportFinding] = []
    if facility_status == "recorded" and isinstance(raw_profile, dict):
        try:
            facility_profile = FacilityProfile.model_validate(raw_profile)
            evidence_id = add_evidence(
                f"facility-profile:{raw_profile.get('id') or record.facility_id}",
                "user_input",
                "User-provided facility profile snapshot",
                source_record_id=raw_profile.get("id") or record.facility_id,
                retrieved_at=facility_captured_at,
                quality_notes=["Values are preserved as recorded at assessment creation; they are not independently verified."],
                details=raw_profile,
            )
            facility_findings.append(
                make_finding(
                    "facility-profile-snapshot",
                    "user_input",
                    "Assessment-time facility profile",
                    "The facility profile below is the snapshot saved when this assessment was created.",
                    evidence_ids=[evidence_id],
                    source_name="User-provided facility profile snapshot",
                    source_record_id=raw_profile.get("id") or record.facility_id,
                    retrieved_at=facility_captured_at,
                    quality_notes=["User-submitted values; no independent validation is implied."],
                )
            )
        except ValidationError:
            facility_status = "unavailable"
            facility_message = "The stored facility profile snapshot could not be validated; current facility data was not substituted."
            facility_profile = None
    elif facility_status == "recorded":
        facility_status = "unavailable"
        facility_message = "The stored facility profile snapshot is missing its profile object; current facility data was not substituted."

    facility_section = FacilityProfileSection(
        coverage_status=(
            "available" if facility_status == "recorded" else
            facility_status if facility_status in {"not_recorded", "unavailable"} else "unavailable"
        ),
        captured_at=_date_text(facility_captured_at),
        profile=facility_profile,
        message=facility_message,
    )

    energy = _dict(payload.get("energy"))
    infrastructure_cost = _dict(payload.get("infrastructure_cost"))
    renewable_assessment = _dict(payload.get("renewable_assessment"))
    energy_findings: list[ReportFinding] = []
    energy_evidence_ids: list[str] = []
    energy_inputs_evidence_id: str | None = None
    energy_inputs = _dict(energy.get("inputs_used"))
    if energy_inputs:
        energy_inputs_evidence_id = add_evidence(
            "facility-energy-inputs",
            "user_input",
            "User-provided facility energy and operating inputs",
            source_record_id=record.facility_id,
            retrieved_at=facility_captured_at,
            quality_notes=["Input values and original units are preserved; no independent demand validation is implied."],
            details=energy_inputs,
        )
        energy_evidence_ids.append(energy_inputs_evidence_id)
        energy_findings.append(
            make_finding(
                "facility-energy-inputs",
                "user_input",
                "Recorded demand-related inputs",
                f"The assessment stored these inputs for its energy calculation: {_key_value_summary(energy_inputs)}",
                evidence_ids=[energy_inputs_evidence_id],
                source_name="User-provided facility inputs",
                source_record_id=record.facility_id,
                retrieved_at=facility_captured_at,
                quality_notes=["Inputs are user-declared and are not independently validated demand forecasts."],
            )
        )

    energy_available = bool(energy.get("available"))
    energy_values_present = any(
        energy.get(key) is not None
        for key in ("monthly_energy_mwh", "average_operating_power_mw", "peak_demand_mw")
    )
    if energy_available or energy_values_present:
        ml_forecast = energy.get("ml_forecast")
        ml_limitations = _strings(ml_forecast.get("limitations")) if isinstance(ml_forecast, dict) else []
        energy_limitations = _unique(_strings(energy.get("limitations")) + ml_limitations)
        energy_evidence_id = add_evidence(
            f"saved-energy-assessment:{record.id}",
            "calculation",
            "InfraSense AI energy assessment snapshot",
            source_record_id=record.id,
            retrieved_at=assessment_created_at,
            unit="monthly energy: MWh; average operating power: MW; peak demand: MW",
            quality_notes=energy_limitations,
            details=energy,
        )
        energy_evidence_ids.append(energy_evidence_id)
        energy_findings.append(
            make_finding(
                "saved-energy-result",
                "calculation",
                "Saved energy assessment result",
                _energy_result_summary(energy),
                evidence_ids=_unique(
                    [energy_evidence_id]
                    + ([energy_inputs_evidence_id] if energy_inputs_evidence_id else [])
                ),
                source_name="InfraSense AI energy assessment snapshot",
                source_record_id=record.id,
                retrieved_at=assessment_created_at,
                unit="monthly energy: MWh; average operating power: MW; peak demand: MW",
                quality_notes=energy_limitations,
                assumptions=_strings(energy.get("assumptions")),
                limitations=energy_limitations,
                details={"ml_forecast": ml_forecast} if isinstance(ml_forecast, dict) else {},
            )
        )
    else:
        ml_forecast = energy.get("ml_forecast")
        unavailable_energy_limitations = _strings(energy.get("limitations"))
        unavailable_energy_finding_limitations = _unique(
            unavailable_energy_limitations
            + (_strings(ml_forecast.get("limitations")) if isinstance(ml_forecast, dict) else [])
        )
        energy_evidence_id = add_evidence(
            f"saved-energy-assessment:{record.id}",
            "unavailable",
            "InfraSense AI energy assessment snapshot",
            source_record_id=record.id,
            retrieved_at=assessment_created_at,
            quality_notes=unavailable_energy_limitations,
            details=energy,
        )
        energy_evidence_ids.append(energy_evidence_id)
        energy_findings.append(
            make_finding(
                "energy-result-unavailable",
                "unavailable",
                "Energy result unavailable",
                _string(energy.get("explanation")) or "The saved assessment does not contain an available energy result.",
                evidence_ids=_unique(
                    [energy_evidence_id]
                    + ([energy_inputs_evidence_id] if energy_inputs_evidence_id else [])
                ),
                quality_notes=unavailable_energy_limitations,
                limitations=unavailable_energy_finding_limitations,
                details={"ml_forecast": ml_forecast} if isinstance(ml_forecast, dict) else {},
            )
        )

    assumptions = _strings(energy.get("assumptions"))
    for index, assumption in enumerate(assumptions):
        energy_findings.append(
            make_finding(
                f"energy-assumption-{index + 1}",
                "assumption",
                "Energy assessment assumption",
                assumption,
                evidence_ids=list(energy_evidence_ids),
                source_name="InfraSense AI energy assessment snapshot",
                source_record_id=record.id,
                retrieved_at=assessment_created_at,
                limitations=_strings(energy.get("limitations")),
            )
        )

    infrastructure = _dict(payload.get("infrastructure"))
    osm_features = _dicts(infrastructure.get("features"))
    osm_findings: list[ReportFinding] = []
    osm_evidence_ids: list[str] = []
    osm_status = _osm_section_status(infrastructure, osm_features)
    osm_source_name = infrastructure.get("source_name") or "OpenStreetMap via Overpass"
    osm_records, osm_duplicate_count, osm_conflicting_identity_count, osm_conflict_ids = _build_osm_evidence_records(
        infrastructure,
        osm_features,
        str(osm_source_name),
    )
    osm_conflict_ids = _unique(osm_conflict_ids)
    osm_included_records = osm_records[:effective_osm_limit]
    osm_query_evidence = None
    if osm_features or osm_status in {"successful_empty", "failed", "unavailable"}:
        osm_query_evidence = add_evidence(
            "osm-assessment-query",
            "source_observation" if osm_status != "failed" else "unavailable",
            str(osm_source_name),
            source_reference=infrastructure.get("source_url"),
            retrieved_at=infrastructure.get("retrieved_at"),
            reporting_period_or_vintage=infrastructure.get("source_data_timestamp"),
            quality_notes=_strings(infrastructure.get("warnings")) + _strings(infrastructure.get("quality_flags")),
            details={key: infrastructure.get(key) for key in (
                "lookup_status", "available", "search_radius_m", "distance_type", "distance_basis", "distance_basis_note", "error"
            )},
        )
        osm_evidence_ids.append(osm_query_evidence)

    for osm_record in osm_included_records:
        evidence_id = add_evidence(
            osm_record.evidence_id,
            osm_record.evidence_type,
            osm_record.source_name,
            source_record_id=osm_record.source_record_id,
            source_document_name=osm_record.source_document_name,
            source_reference=osm_record.source_reference,
            source_publication_date=osm_record.source_publication_date,
            retrieved_at=osm_record.retrieved_at,
            reporting_period_or_vintage=osm_record.reporting_period_or_vintage,
            unit=osm_record.unit,
            revision_status=osm_record.revision_status,
            verification_status=osm_record.verification_status,
            quality_notes=osm_record.quality_notes,
            details=osm_record.details,
        )
        osm_evidence_ids.append(evidence_id)
    if osm_records:
        category_counts = dict(
            sorted(
                Counter(
                    _string(item.details.get("category")) or _string(item.details.get("power_tag")) or "other"
                    for item in osm_records
                ).items()
            )
        )
        nearest_record = min(
            (item for item in osm_records if isinstance(item.details.get("distance_m"), (int, float))),
            key=lambda item: float(item.details["distance_m"]),
            default=osm_records[0],
        )
        nearest_preview = {
            "evidence_id": nearest_record.evidence_id,
            "name": nearest_record.details.get("name"),
            "category": nearest_record.details.get("category"),
            "distance_m": nearest_record.details.get("distance_m"),
            "distance_basis": nearest_record.details.get("distance_basis"),
            "latitude": nearest_record.details.get("latitude"),
            "longitude": nearest_record.details.get("longitude"),
        }
        osm_findings.append(
            make_finding(
                "osm-feature-summary",
                "source_observation",
                "Saved OSM infrastructure observations",
                f"The saved assessment contains {len(osm_records)} distinct OSM observation record(s); {len(osm_included_records)} are included in the default report. Detailed records, original tags, coordinates, distances, and quality flags are available through the paginated evidence view.",
                evidence_ids=list(osm_evidence_ids),
                source_name=str(osm_source_name),
                source_reference=infrastructure.get("source_url"),
                retrieved_at=infrastructure.get("retrieved_at"),
                reporting_period_or_vintage=infrastructure.get("source_data_timestamp"),
                verification_status="community_mapped_unverified",
                quality_notes=["Community-mapped observations; not independently verified."],
                limitations=[
                    _string(infrastructure.get("distance_basis_note")) or "Straight-line geodesic distance to the Overpass bounding-box center.",
                    "Mapped-feature distance does not establish electrical connectivity.",
                ],
                recommended_next_action="Inspect detailed OSM records and independently verify any candidate before registry review.",
                details={
                    "source_feature_count": len(osm_features),
                    "distinct_record_count": len(osm_records),
                    "included_in_default_report": len(osm_included_records),
                    "omitted_from_default_report": max(0, len(osm_records) - len(osm_included_records)),
                    "default_detail_limit": effective_osm_limit,
                    "detail_endpoint": f"/api/v2/assessments/{record.id}/report/osm-evidence",
                    "category_counts": category_counts,
                    "nearest_mapped_feature": nearest_preview,
                },
            )
        )
    if not osm_features and osm_query_evidence:
        if osm_status == "successful_empty":
            osm_statement = "The saved OSM lookup succeeded and returned no mapped power features. This does not prove that infrastructure is absent."
            osm_finding_type = "source_observation"
        else:
            osm_statement = _string(infrastructure.get("error")) or "The saved OSM lookup was unavailable or failed."
            osm_finding_type = "unavailable"
        osm_findings.append(
            make_finding(
                "osm-query-status",
                osm_finding_type,
                "Saved OSM lookup status",
                osm_statement,
                evidence_ids=[osm_query_evidence],
                source_name=osm_source_name,
                source_reference=infrastructure.get("source_url"),
                retrieved_at=infrastructure.get("retrieved_at"),
                quality_notes=_strings(infrastructure.get("warnings")) + _strings(infrastructure.get("quality_flags")),
                details={"lookup_status": infrastructure.get("lookup_status")},
            )
        )
    if osm_conflicting_identity_count:
        osm_findings.append(
            make_finding(
                "osm-conflicting-identities",
                "unavailable",
                "Conflicting OSM records share an element identity",
                f"{osm_conflicting_identity_count} OSM element identity group(s) have materially different saved content. Their records are retained as separate variants for review.",
                evidence_ids=osm_conflict_ids[:max(effective_osm_limit, 2)],
                source_name=str(osm_source_name),
                source_reference=infrastructure.get("source_url"),
                retrieved_at=infrastructure.get("retrieved_at"),
                verification_status="community_mapped_unverified",
                quality_notes=["Conflicting saved OSM records are not reconciled automatically."],
                limitations=["OSM observations remain community-mapped and unverified."],
                recommended_next_action="Review the retained records and source snapshot before using an OSM candidate.",
                details={
                    "conflicting_identity_count": osm_conflicting_identity_count,
                    "conflicting_evidence_ids": osm_conflict_ids[:max(effective_osm_limit, 2)],
                },
            )
        )

    proximity = _dict(payload.get("grid_proximity"))
    proximity_findings: list[ReportFinding] = []
    proximity_evidence_ids: list[str] = []
    asset_evidence_map: dict[str, list[str]] = {}
    assets = _flatten_assets(proximity.get("assets_by_category"))
    for asset in assets:
        asset_id = _string(asset.get("asset_id")) or "unknown"
        asset_evidence_id = add_evidence(
            f"grid-asset:{asset_id}",
            "source_observation",
            "Registered Grid Asset Registry assessment snapshot",
            source_record_id=asset_id,
            source_reference=asset.get("source_reference"),
            source_publication_date=asset.get("source_publication_date"),
            retrieved_at=asset.get("last_observation_at") or asset.get("imported_at"),
            unit="km" if asset.get("distance_km") is not None else None,
            verification_status=asset.get("verification_status"),
            quality_notes=_strings(asset.get("data_quality_notes")) + (
                ["Conflicting source observations are preserved; no source is selected as authoritative."]
                if asset.get("observation_conflict_detected") else []
            ),
            details={key: value for key, value in asset.items() if key != "source_observations"},
        )
        observation_evidence_ids: list[str] = []
        for observation in _dicts(asset.get("source_observations")):
            observation_id = _string(observation.get("id")) or "unknown"
            observation_evidence_id = add_evidence(
                f"grid-observation:{observation_id}",
                "source_observation",
                _string(observation.get("source_provider")) or "Registered grid asset observation",
                source_record_id=observation_id,
                source_reference=observation.get("source_reference"),
                source_document_name=observation.get("source_document_name"),
                source_publication_date=observation.get("source_publication_date"),
                retrieved_at=observation.get("retrieved_at"),
                verification_status=observation.get("verification_status"),
                quality_notes=_strings(observation.get("data_quality_notes")),
                details=observation,
            )
            observation_evidence_ids.append(observation_evidence_id)
        linked_ids = _unique([asset_evidence_id, *observation_evidence_ids])
        asset_evidence_map[asset_id] = linked_ids
        proximity_evidence_ids.extend(linked_ids)
        asset_name = _string(asset.get("name")) or asset_id
        conflict_text = (
            f" Conflicting observations are present ({len(observation_evidence_ids)} observation record(s) retained without selecting an authoritative source)."
            if asset.get("observation_conflict_detected") else ""
        )
        rating_note = (
            " A stored transformer rating is nameplate information only; it is not loading or available spare capacity."
            if asset.get("transformer_rating_mva") is not None else ""
        )
        proximity_findings.append(
            make_finding(
                f"registered-asset-{asset_id}",
                "source_observation",
                f"Registered grid asset: {asset_name}",
                f"The stored proximity snapshot records this asset at {asset.get('distance_km')} km with verification status {asset.get('verification_status')}.{conflict_text}{rating_note}",
                evidence_ids=linked_ids,
                source_name=asset.get("source_provider") or "Registered Grid Asset Registry",
                source_record_id=asset_id,
                source_reference=asset.get("source_reference"),
                source_publication_date=asset.get("source_publication_date"),
                retrieved_at=asset.get("last_observation_at") or asset.get("imported_at"),
                unit="km",
                verification_status=asset.get("verification_status"),
                quality_notes=_strings(asset.get("data_quality_notes")) + (
                    ["Conflicting source observations are preserved and not silently reconciled."]
                    if asset.get("observation_conflict_detected") else []
                ),
                limitations=_strings(proximity.get("limitations")),
                details={
                    "asset_id": asset_id,
                    "category": asset.get("category"),
                    "distance_km": asset.get("distance_km"),
                    "voltage_level": asset.get("voltage_level"),
                    "transformer_rating_mva": asset.get("transformer_rating_mva"),
                    "observation_conflict_detected": bool(asset.get("observation_conflict_detected")),
                    "observation_count": len(observation_evidence_ids),
                    "observation_evidence_ids": observation_evidence_ids,
                },
            )
        )

    if not assets and proximity.get("status") in {"insufficient_data", "not_recorded"}:
        status_text = (
            "No coordinate-valid registered assets were available in the saved proximity snapshot."
            if proximity.get("status") == "insufficient_data"
            else "Registered-grid proximity was not recorded for this historical assessment."
        )
        proximity_findings.append(
            make_finding(
                "registered-assets-unavailable",
                "unavailable",
                "Registered grid asset proximity unavailable",
                status_text,
                limitations=_strings(proximity.get("limitations")),
                details={"status": proximity.get("status")},
            )
        )

    grid_screening = _dict(payload.get("grid_screening"))
    regional_context = _dict(grid_screening.get("regional_electricity_context"))
    cea_findings: list[ReportFinding] = []
    cea_evidence_ids: list[str] = []
    cea_observations = [
        ("energy", item) for item in _dicts(regional_context.get("energy_observations"))
    ] + [
        ("peak", item) for item in _dicts(regional_context.get("peak_observations"))
    ]
    for metric, observation in cea_observations:
        observation_id = _string(observation.get("id")) or f"{metric}-unknown"
        evidence_id = add_evidence(
            f"cea:{observation_id}",
            "source_observation",
            _string(observation.get("source_provider")) or "Central Electricity Authority",
            source_record_id=observation_id,
            source_document_name=observation.get("source_document_name"),
            source_reference=observation.get("source_reference"),
            source_publication_date=observation.get("source_publication_date"),
            retrieved_at=observation.get("retrieved_at"),
            reporting_period_or_vintage=_cea_period(observation),
            unit=observation.get("unit"),
            revision_status=observation.get("revision_status"),
            quality_notes=[_string(observation.get("quality_notes"))] if observation.get("quality_notes") else [],
            details=observation,
        )
        cea_evidence_ids.append(evidence_id)
        name = _string(observation.get("geography_name")) or "geography unspecified"
        geography_type = _string(observation.get("geography_type")) or "geography type unspecified"
        cea_findings.append(
            make_finding(
                f"cea-{metric}-{observation_id}",
                "source_observation",
                f"CEA {metric.title()} context: {name}",
                _cea_statement(metric, observation, geography_type, name),
                evidence_ids=[evidence_id],
                source_name=_string(observation.get("source_provider")) or "Central Electricity Authority",
                source_record_id=observation_id,
                source_document_name=observation.get("source_document_name"),
                source_reference=observation.get("source_reference"),
                source_publication_date=observation.get("source_publication_date"),
                retrieved_at=observation.get("retrieved_at"),
                reporting_period_or_vintage=_cea_period(observation),
                unit=observation.get("unit"),
                revision_status=observation.get("revision_status"),
                quality_notes=[_string(observation.get("quality_notes"))] if observation.get("quality_notes") else [],
                limitations=["State, region, national, or system context does not establish local grid capacity."],
            )
        )

    grid_finding_outputs: list[ReportFinding] = []
    grid_finding_non_osm_evidence_ids: list[str] = []
    for saved_finding in _dicts(grid_screening.get("findings")):
        linked: list[str] = []
        omitted_osm_source_refs = 0
        for source in _dicts(saved_finding.get("source_information")):
            source_type_name = _string(source.get("source_type"))
            record_id = _string(source.get("source_record_id"))
            source_id = _grid_source_evidence_id(source, record.id, record.facility_id)

            # Reuse canonical evidence records already built from the saved snapshots above
            # so summary source descriptors do not duplicate payloads or trigger false conflicts.
            if source_type_name == "facility_input" and source_id in evidence_by_id:
                linked.append(source_id)
                if energy_inputs_evidence_id and energy_inputs_evidence_id in evidence_by_id:
                    linked.append(energy_inputs_evidence_id)
                continue
            if source_type_name == "energy_assessment" and source_id in evidence_by_id:
                linked.append(source_id)
                continue
            if source_type_name == "cea_regional_context" and source_id in evidence_by_id:
                linked.append(source_id)
                continue
            if source_type_name == "registered_grid_asset":
                if source_id in evidence_by_id:
                    linked.append(source_id)
                    continue
                if record_id and f"grid-observation:{record_id}" in evidence_by_id:
                    linked.append(f"grid-observation:{record_id}")
                    continue
            if source_type_name == "openstreetmap":
                if record_id is None:
                    if osm_query_evidence and osm_query_evidence in evidence_by_id:
                        linked.append(osm_query_evidence)
                        continue
                else:
                    if source_id in evidence_by_id:
                        linked.append(source_id)
                    else:
                        omitted_osm_source_refs += 1
                        if osm_query_evidence and osm_query_evidence in evidence_by_id:
                            linked.append(osm_query_evidence)
                    continue

            source_type = _grid_source_evidence_type(source.get("source_type"))
            linked.append(add_evidence(
                source_id,
                source_type,
                _string(source.get("source_name")) or "Assessment source",
                source_record_id=source.get("source_record_id"),
                source_document_name=source.get("source_document_name"),
                source_reference=source.get("source_reference"),
                source_publication_date=source.get("source_publication_date"),
                retrieved_at=source.get("retrieved_at"),
                reporting_period_or_vintage=source.get("reporting_period_or_vintage"),
                revision_status=source.get("revision_status"),
                verification_status=source.get("verification_status"),
                quality_notes=source.get("quality_notes"),
                details=source,
            ))
        linked = _unique(linked)
        grid_finding_non_osm_evidence_ids.extend(
            item for item in linked if not item.startswith("osm:")
        )
        outcome = saved_finding.get("outcome")
        evidence_type = "unavailable" if outcome in {"unavailable", "not_established"} else "calculation"
        finding_details: dict[str, Any] = {}
        if outcome is not None:
            finding_details["outcome"] = outcome
        if omitted_osm_source_refs > 0:
            finding_details["omitted_osm_source_references"] = omitted_osm_source_refs
            finding_details["detail_endpoint"] = f"/api/v2/assessments/{record.id}/report/osm-evidence"
        grid_finding_outputs.append(
            make_finding(
                f"grid-screening-{_string(saved_finding.get('code')) or len(grid_finding_outputs)}",
                evidence_type,
                _string(saved_finding.get("title")) or "Saved Grid Evidence Screening finding",
                _string(saved_finding.get("summary")) or "Saved Grid Evidence Screening finding.",
                evidence_ids=linked,
                reporting_period_or_vintage=saved_finding.get("reporting_period_or_vintage"),
                quality_notes=[_string(saved_finding.get("quality_explanation"))] if saved_finding.get("quality_explanation") else [],
                limitations=saved_finding.get("limitations"),
                recommended_next_action=saved_finding.get("next_action"),
                details=finding_details,
            )
        )

    saved_power_context = _dict(grid_screening.get("facility_power_context"))
    if saved_power_context and grid_screening.get("status") != "not_evaluated":
        power_context_evidence_id = add_evidence(
            f"saved-grid-facility-power-context:{record.id}",
            "calculation",
            "Saved Grid Evidence Screening facility power context",
            source_record_id=record.id,
            retrieved_at=grid_screening.get("evaluated_at") or assessment_created_at,
            unit="monthly energy: MWh; average operating power: MW; peak demand: MW",
            details=saved_power_context,
        )
        grid_finding_non_osm_evidence_ids.append(power_context_evidence_id)
        grid_finding_outputs.append(
            make_finding(
                "grid-screening-facility-power-context",
                "calculation",
                "Saved facility power context",
                _string(saved_power_context.get("quality_note")) or "Facility power context is reproduced from the saved Grid Evidence Screening snapshot.",
                evidence_ids=_unique([power_context_evidence_id, *energy_evidence_ids]),
                source_name="Saved Grid Evidence Screening snapshot",
                source_record_id=record.id,
                retrieved_at=grid_screening.get("evaluated_at") or assessment_created_at,
                unit="monthly energy: MWh; average operating power: MW; peak demand: MW",
            )
        )

    land = _dict(payload.get("land_suitability"))
    land_indicators = _dict(land.get("indicators"))
    land_findings: list[ReportFinding] = []
    land_evidence_ids: list[str] = []
    land_evidence_by_indicator: dict[str, str] = {}
    for indicator_name, indicator in land_indicators.items():
        if not isinstance(indicator, dict):
            continue
        indicator_status = indicator.get("status")
        is_unavailable = indicator_status in {"data_unavailable", "lookup_failed", "inconclusive"}
        source_name = _string(indicator.get("source_name")) or f"Saved land-context indicator: {indicator_name}"
        evidence_id = add_evidence(
            f"land:{indicator_name}",
            "unavailable" if is_unavailable else "source_observation",
            source_name,
            source_reference=indicator.get("source_url"),
            source_publication_date=indicator.get("source_publication_date"),
            retrieved_at=indicator.get("retrieved_at"),
            reporting_period_or_vintage=indicator.get("source_data_timestamp"),
            quality_notes=_strings(indicator.get("quality_flags")),
            details=indicator,
        )
        land_evidence_ids.append(evidence_id)
        land_evidence_by_indicator[indicator_name] = evidence_id
        statement = (
            _string(indicator.get("message"))
            or _string(indicator.get("summary"))
            or f"The saved {indicator_name} indicator has status {indicator_status or 'unknown'}."
        )
        land_findings.append(
            make_finding(
                f"land-{indicator_name}",
                "unavailable" if is_unavailable else "source_observation",
                f"Land-context indicator: {indicator_name.replace('_', ' ').title()}",
                statement,
                evidence_ids=[evidence_id] if evidence_id else [],
                source_name=source_name,
                source_reference=indicator.get("source_url"),
                source_publication_date=indicator.get("source_publication_date"),
                retrieved_at=indicator.get("retrieved_at"),
                reporting_period_or_vintage=indicator.get("source_data_timestamp"),
                quality_notes=_strings(indicator.get("quality_flags")),
                limitations=_strings(indicator.get("limitations")),
                recommended_next_action=indicator.get("recommended_next_action") or indicator.get("next_action"),
                details={"status": indicator_status},
            )
        )

    grid_screening_findings = _dicts(grid_screening.get("findings"))
    if grid_screening.get("status") == "not_evaluated" and not grid_screening_findings:
        grid_finding_outputs.append(
            make_finding(
                "grid-screening-not-recorded",
                "unavailable",
                "Grid Evidence Screening not recorded",
                "Grid Evidence Screening was not recorded for this historical assessment; no historical context was reconstructed.",
                limitations=_strings(grid_screening.get("limitations")),
                details={"status": grid_screening.get("status")},
            )
        )

    screening = _dict(payload.get("screening"))
    general_screening_finding = None
    general_screening_evidence_id = None
    if screening:
        general_screening_evidence_id = add_evidence(
            "general-screening-result",
            "calculation",
            "InfraSense AI general preliminary screening snapshot",
            source_record_id=record.id,
            retrieved_at=assessment_created_at,
            quality_notes=_strings(screening.get("risks_and_uncertainties")),
            details=screening,
        )
        general_screening_finding = make_finding(
            "general-screening-result",
            "calculation",
            "Saved general preliminary screening result",
            f"{screening.get('category_label') or screening.get('category') or 'Screening result'}: {screening.get('category_reason') or 'No reason was saved.'}",
            evidence_ids=[general_screening_evidence_id],
            source_name="InfraSense AI general preliminary screening snapshot",
            source_record_id=record.id,
            retrieved_at=assessment_created_at,
            quality_notes=_strings(screening.get("risks_and_uncertainties")),
            limitations=[_string(screening.get("disclaimer"))] if screening.get("disclaimer") else [],
            recommended_next_action=(_strings(screening.get("recommended_next_steps")) or [None])[0],
        )

    energy_status = _energy_section_status(energy)
    sections: list[ReportSection] = []
    summary_findings = [general_screening_finding] if general_screening_finding else []
    summary_status = "available" if general_screening_finding else "not_recorded"
    screening_label = _string(screening.get("category_label")) or _string(screening.get("category"))
    preliminary_summary = (
        f"Saved general screening label: {screening_label}. " if screening_label else
        "No general screening category was recorded. "
    )
    preliminary_summary += (
        f"Assessment-time coverage — facility profile: {facility_section.coverage_status}; "
        f"energy: {energy_status}; "
        f"OSM: {osm_status}; registered asset proximity: {proximity.get('status', 'not_recorded')}; "
        f"CEA regional context: {regional_context.get('status', 'unavailable')}; regulatory intelligence: not implemented. "
        f"{GRID_DETERMINATION}"
    )
    sections.append(ReportSection(
        section_id="executive_summary",
        title="Executive summary",
        coverage_status=summary_status,
        summary=preliminary_summary,
        findings=summary_findings,
        missing_information=[] if general_screening_finding else ["No general screening snapshot was recorded."],
        limitations=[],
        recommendations=[],
    ))
    sections.append(ReportSection(
        section_id="facility_profile",
        title="Facility profile",
        coverage_status=facility_section.coverage_status,
        summary=facility_message or "Assessment-time facility profile snapshot.",
        findings=facility_findings,
        missing_information=[] if facility_profile else [facility_message or "Historical facility profile was not recorded."],
        limitations=["Facility profile values are user-submitted and are not independently verified."],
        recommendations=[],
    ))

    sections.append(ReportSection(
        section_id="energy_demand",
        title="Energy demand assessment",
        coverage_status=energy_status,
        summary=_string(energy.get("explanation")) or "Stored energy result and its original assumptions are reproduced without recalculation.",
        findings=energy_findings,
        missing_information=_energy_missing(energy),
        limitations=_strings(energy.get("limitations")),
        recommendations=[],
    ))

    cost_status = "unavailable" if infrastructure_cost.get("status") in {None, "unavailable", "not_recorded"} else "partially_available"
    cost_finding_id = add_evidence(
        f"saved-infrastructure-cost:{record.id}", "calculation",
        "Saved preliminary infrastructure cost estimate", unit="INR",
        quality_notes=_strings(infrastructure_cost.get("limitations")),
        details=infrastructure_cost,
    )
    sections.append(ReportSection(
        section_id="infrastructure_cost_estimation", title="Infrastructure cost estimation",
        coverage_status=cost_status,
        summary=(f"Saved estimate status: {infrastructure_cost.get('status', 'not_recorded')}; "
                 f"total: {infrastructure_cost.get('total_estimated_cost_inr') if infrastructure_cost.get('total_estimated_cost_inr') is not None else 'unavailable'} INR. "
                 "This is preliminary and is not a utility quotation."),
        findings=[make_finding("saved-infrastructure-cost", "calculation", "Assessment-time cost estimate",
                               "Component values and provenance below are reproduced from the assessment snapshot without recalculation.",
                               evidence_ids=[cost_finding_id], details=infrastructure_cost,
                               limitations=_strings(infrastructure_cost.get("limitations")))],
        missing_information=_strings(infrastructure_cost.get("missing_information")),
        limitations=_strings(infrastructure_cost.get("limitations")), recommendations=[],
    ))

    renewable_status = "partially_available" if renewable_assessment.get("status") == "scenario" else "unavailable"
    renewable_evidence_id = add_evidence(
        f"saved-renewable-screen:{record.id}", "calculation",
        "Saved renewable screening scenario", unit="kWp; kWh/month; kWh/year",
        quality_notes=_strings(renewable_assessment.get("limitations")), details=renewable_assessment,
    )
    sections.append(ReportSection(
        section_id="renewable_energy_screening", title="Renewable energy screening",
        coverage_status=renewable_status,
        summary=f"Saved renewable screening status: {renewable_assessment.get('status', 'not_recorded')}; values are snapshot-only scenarios.",
        findings=[make_finding("saved-renewable-screen", "calculation", "Assessment-time renewable screen",
                               "Solar values, assumptions, and provenance below are reproduced from the assessment snapshot without recalculation.",
                               evidence_ids=[renewable_evidence_id], details=renewable_assessment,
                               assumptions=_strings(renewable_assessment.get("assumptions")),
                               limitations=_strings(renewable_assessment.get("limitations")))],
        missing_information=_strings(renewable_assessment.get("missing_information")),
        limitations=_strings(renewable_assessment.get("limitations")),
        recommendations=[str(item.get("message")) for item in _dicts(renewable_assessment.get("recommendations"))],
    ))

    infra_missing = []
    if osm_status == "successful_empty":
        infra_missing.append("The OSM lookup returned no mapped power features; that does not prove infrastructure is absent.")
    elif osm_status in {"failed", "unavailable", "not_recorded"}:
        infra_missing.append(_string(infrastructure.get("error")) or "Usable OSM infrastructure observations were not available in the saved snapshot.")
    sections.append(ReportSection(
        section_id="geographic_infrastructure",
        title="Geographic infrastructure",
        coverage_status=osm_status,
        summary=f"Saved OSM lookup status: {infrastructure.get('lookup_status') or 'not recorded'}; {len(osm_features)} mapped feature(s) in the assessment snapshot.",
        findings=osm_findings,
        missing_information=infra_missing,
        limitations=[
            _string(infrastructure.get("distance_basis_note")) or "Mapped-feature distances do not establish nearest-boundary distance or electrical connectivity.",
            "OSM features are community-mapped and unverified.",
        ],
        recommendations=[],
    ))

    land_status = _land_section_status(land)
    land_missing = _land_missing(land, land_indicators)
    sections.append(ReportSection(
        section_id="land_context",
        title="Land-context assessment",
        coverage_status=land_status,
        summary=_string(_dict(land.get("summary")).get("message")) or "Stored descriptive land-context indicators; no combined suitability score is produced.",
        findings=land_findings,
        missing_information=land_missing,
        limitations=_unique(_strings(land.get("limitations")) + [LAND_COVERAGE_NON_UNSUITABILITY_NOTE]),
        recommendations=[],
    ))

    grid_status = _grid_screening_status(grid_screening)
    sections.append(ReportSection(
        section_id="grid_evidence_screening",
        title="Grid Evidence Screening",
        coverage_status=grid_status,
        summary=_string(grid_screening.get("determination")) or GRID_DETERMINATION,
        findings=grid_finding_outputs + proximity_findings,
        missing_information=_strings(grid_screening.get("missing_information")) + _proximity_missing(proximity),
        limitations=_unique_limitations(_strings(grid_screening.get("limitations")) + _strings(proximity.get("limitations"))),
        recommendations=_strings(grid_screening.get("recommended_next_actions")),
    ))

    regional_status = _regional_status(regional_context)
    regional_missing = []
    if not cea_observations:
        regional_missing.append(_string(regional_context.get("unavailable_reason")) or "No CEA regional observations were stored in this assessment snapshot.")
    sections.append(ReportSection(
        section_id="regional_electricity_context",
        title="Regional electricity context",
        coverage_status=regional_status,
        summary=_string(regional_context.get("quality_note")) or "CEA values, if present, remain state/region/system context and are not local capacity data.",
        findings=cea_findings,
        missing_information=regional_missing,
        limitations=["CEA regional statistics do not establish local transformer loading, spare capacity, or connection availability."],
        recommendations=[],
    ))

    regulatory_section = ReportSection(
        section_id="regulatory_intelligence",
        title="Regulatory intelligence",
        coverage_status="not_implemented",
        summary=REGULATORY_NOT_IMPLEMENTED,
        findings=[],
        missing_information=["No regulatory documents, structured rules, or citation-backed regulatory results are available in the application."],
        limitations=["No legal compliance, tariff eligibility, open-access determination, or regulatory approval conclusion is produced."],
        recommendations=["Have applicable current regulations and utility requirements reviewed by a qualified professional."],
    )
    sections.append(regulatory_section)

    osm_summary_refs = [osm_query_evidence] if osm_query_evidence else []
    grid_summary_refs = _unique(grid_finding_non_osm_evidence_ids + proximity_evidence_ids)
    technical_issues = _technical_issues(
        screening=screening,
        energy=energy,
        infrastructure=infrastructure,
        grid_screening=grid_screening,
        proximity=proximity,
        land=land,
        assets=assets,
        asset_evidence_map=asset_evidence_map,
        evidence_conflicts=evidence_conflicts,
        osm_conflicting_identity_count=osm_conflicting_identity_count,
        osm_conflict_ids=osm_conflict_ids[:max(effective_osm_limit, 2)],
        evidence_ids={
            "general": [general_screening_evidence_id] if general_screening_evidence_id else [],
            "energy": energy_evidence_ids,
            "osm": osm_summary_refs,
            "grid": grid_summary_refs,
            "land": land_evidence_ids,
            "cea": cea_evidence_ids,
        },
    )
    technical_findings = [
        make_finding(
            f"technical-issue-{index + 1}",
            "unavailable" if issue.issue_type == "technical_gap" else "calculation",
            issue.issue_type.replace("_", " ").title(),
            issue.description,
            evidence_ids=issue.evidence_ids,
        )
        for index, issue in enumerate(technical_issues)
    ]
    sections.append(ReportSection(
        section_id="technical_gaps_and_risks",
        title="Technical gaps and risks",
        coverage_status="available" if technical_issues else "evaluated",
        summary="This section aggregates gaps and risks explicitly recorded by existing assessment modules.",
        findings=technical_findings,
        missing_information=[issue.description for issue in technical_issues if issue.issue_type == "technical_gap"],
        limitations=[],
        recommendations=[],
    ))

    actions = _recommended_actions(
        screening,
        grid_screening,
        grid_finding_outputs,
        land_indicators,
        regulatory_section,
        land_evidence_by_indicator=land_evidence_by_indicator,
        renewable_assessment=renewable_assessment,
        renewable_evidence_id=renewable_evidence_id,
    )
    sections.append(ReportSection(
        section_id="recommended_next_actions",
        title="Recommended next actions",
        coverage_status="available" if actions else "evaluated",
        summary="Actions are drawn from persisted assessment recommendations and the unimplemented regulatory capability notice.",
        findings=[],
        missing_information=[],
        limitations=[],
        recommendations=[action.action for action in actions],
    ))

    evidence_list = list(evidence_by_id.values())
    evidence_conflict_findings = [
        make_finding(
            f"report-evidence-id-conflict-{index + 1}",
            "unavailable",
            "Conflicting evidence records retained",
            f"The same evidence ID ({base_id}) was encountered with materially different saved content. The variants are retained separately and neither was silently selected.",
            evidence_ids=variant_ids,
            quality_notes=["Review the linked saved source records before relying on this evidence."],
            details={"original_evidence_id": base_id, "variant_count": len(variant_ids)},
        )
        for index, (base_id, variant_ids) in enumerate(evidence_conflicts.items())
    ]
    total_exact_duplicates = register.exact_duplicate_count + osm_duplicate_count
    all_conflict_ids = _unique(
        [variant_id for variant_ids in evidence_conflicts.values() for variant_id in variant_ids]
        + osm_conflict_ids
    )
    total_conflict_groups = len(evidence_conflicts) + osm_conflicting_identity_count
    sections.append(ReportSection(
        section_id="evidence_source_register",
        title="Evidence and source register",
        coverage_status="available" if evidence_list else "unavailable",
        summary=(
            f"{len(evidence_list)} evidence record(s) are included. {total_exact_duplicates} exact duplicate reference(s) were de-duplicated; "
            f"{total_conflict_groups} evidence ID conflict group(s) were retained as separate variants."
        ),
        findings=evidence_conflict_findings,
        missing_information=[] if evidence_list else ["No evidence references were available in the persisted assessment snapshots."],
        limitations=["Only references captured with the assessment are included; sources are not refreshed during report generation."],
        recommendations=[],
    ))

    methodology_notes = _methodology_notes(
        energy=energy,
        infrastructure=infrastructure,
        grid_screening=grid_screening,
        proximity=proximity,
        land=land,
    )
    sections.append(ReportSection(
        section_id="methodology_and_limitations",
        title="Methodology and limitations",
        coverage_status="evaluated",
        summary="The report serializes persisted assessment snapshots; it does not rerun assessment calculations or source retrieval.",
        findings=[],
        missing_information=[],
        limitations=methodology_notes,
        recommendations=[],
    ))

    # Deduplicate only within each section so source-specific caveats are not
    # removed because similar wording appeared in a different section.
    _deduplicate_section_limitations(sections)
    methodology_notes = next(
        section.limitations for section in sections
        if section.section_id == "methodology_and_limitations"
    )

    summary_key_findings = [finding.finding_id for finding in summary_findings]
    executive_summary = ExecutiveSummary(
        coverage_status=summary_status,
        summary=preliminary_summary,
        general_screening_label=screening_label,
        key_finding_ids=summary_key_findings,
    )

    return FeasibilityReport(
        assessment_id=record.id,
        assessment_created_at=assessment_created_at,
        assessment_created_at_timezone=created_at_timezone,
        report_generated_at=generated_at,
        report_generated_at_timezone="UTC",
        executive_summary=executive_summary,
        facility_profile=facility_section,
        osm_evidence_summary=OSMEvidenceSummary(
            source_feature_count=len(osm_features),
            total_records=len(osm_records),
            included_in_report=len(osm_included_records),
            omitted_from_report=max(0, len(osm_records) - len(osm_included_records)),
            exact_duplicates_deduplicated=osm_duplicate_count,
            conflicting_identity_count=osm_conflicting_identity_count,
            default_detail_limit=effective_osm_limit,
            detail_endpoint=f"/api/v2/assessments/{record.id}/report/osm-evidence",
        ),
        report_quality=ReportQualitySummary(
            exact_duplicates_deduplicated=total_exact_duplicates,
            conflicting_evidence_id_count=total_conflict_groups,
            conflicting_evidence_ids=all_conflict_ids[:max(effective_osm_limit, 20)],
        ),
        sections=sections,
        infrastructure_cost=infrastructure_cost,
        renewable_assessment=renewable_assessment,
        evidence_register=evidence_list,
        technical_gaps_and_risks=technical_issues,
        recommended_next_actions=actions,
        methodology_and_limitations=methodology_notes,
    )


def get_osm_evidence_page(
    record: Assessment,
    *,
    offset: int = 0,
    limit: int = 50,
    evidence_id: str | None = None,
) -> OSMEvidencePage:
    """Return a page of detailed OSM records from this assessment's saved snapshot."""
    max_page_limit = get_settings().report_osm_page_limit
    if offset < 0:
        raise ValueError("OSM evidence offset must be zero or greater.")
    if limit < 1 or limit > max_page_limit:
        raise ValueError(f"OSM evidence page limit must be between 1 and {max_page_limit}.")
    payload = assessment_to_response(record)
    infrastructure = _dict(payload.get("infrastructure"))
    features = _dicts(infrastructure.get("features"))
    source_name = _string(infrastructure.get("source_name")) or "OpenStreetMap via Overpass"
    evidence, _, _, _ = _build_osm_evidence_records(infrastructure, features, source_name)
    cleaned_evidence_id = _string(evidence_id)
    if cleaned_evidence_id is not None:
        match_index = next(
            (idx for idx, item in enumerate(evidence) if item.evidence_id == cleaned_evidence_id),
            None,
        )
        if match_index is None:
            return OSMEvidencePage(
                assessment_id=record.id,
                total=len(evidence),
                offset=0,
                limit=limit,
                records=[],
            )
        page_offset = (match_index // limit) * limit
        return OSMEvidencePage(
            assessment_id=record.id,
            total=len(evidence),
            offset=page_offset,
            limit=limit,
            records=evidence[page_offset : page_offset + limit],
        )
    return OSMEvidencePage(
        assessment_id=record.id,
        total=len(evidence),
        offset=offset,
        limit=limit,
        records=evidence[offset : offset + limit],
    )


def _build_osm_evidence_records(
    infrastructure: dict[str, Any],
    features: list[dict[str, Any]],
    source_name: str,
) -> tuple[list[ReportEvidence], int, int, list[str]]:
    """Create one canonical evidence record per distinct saved OSM observation."""
    records: list[ReportEvidence] = []
    signatures_by_identity: dict[str, list[str]] = {}
    variants_by_identity: dict[str, list[ReportEvidence]] = {}
    exact_duplicates = 0
    conflict_ids: list[str] = []
    distance_note = _string(infrastructure.get("distance_basis_note")) or (
        "Straight-line geodesic distance to the Overpass bounding-box center."
    )

    for feature in features:
        osm_type = _string(feature.get("osm_type")) or "unknown"
        osm_id = _string(feature.get("osm_id")) or "unknown"
        source_record_id = f"{osm_type}/{osm_id}"
        identity = f"osm:{source_record_id}"
        details = dict(feature)
        details["distance_methodology"] = distance_note
        candidate = ReportEvidence(
            evidence_id=identity,
            evidence_type="source_observation",
            source_name=_string(feature.get("source_name")) or source_name,
            source_record_id=source_record_id,
            source_reference=_string(infrastructure.get("source_url")),
            retrieved_at=_date_text(feature.get("retrieved_at") or infrastructure.get("retrieved_at")),
            reporting_period_or_vintage=_string(infrastructure.get("source_data_timestamp")),
            unit="m" if feature.get("distance_m") is not None else None,
            verification_status="community_mapped_unverified",
            quality_notes=_unique(
                _strings(feature.get("quality_flags"))
                + ["Community-mapped observation; not independently verified."]
            ),
            details=details,
        )
        signature = _evidence_content(candidate)
        prior_signatures = signatures_by_identity.setdefault(identity, [])
        prior_records = variants_by_identity.setdefault(identity, [])
        if signature in prior_signatures:
            exact_duplicates += 1
            continue

        if prior_records:
            candidate.evidence_id = f"{identity}#conflict-{len(prior_records) + 1}"
            conflict_note = "Conflicting saved content shares this OSM element identity; retained as a separate observation."
            candidate.quality_notes = _unique(candidate.quality_notes + [conflict_note])
            for previous in prior_records:
                previous.quality_notes = _unique(previous.quality_notes + [conflict_note])
            conflict_ids.extend([prior_records[0].evidence_id, candidate.evidence_id])
        prior_signatures.append(signature)
        prior_records.append(candidate)
        records.append(candidate)

    conflicting_identity_count = sum(len(items) > 1 for items in variants_by_identity.values())
    return records, exact_duplicates, conflicting_identity_count, conflict_ids


def _evidence_content(evidence: ReportEvidence) -> str:
    payload = evidence.model_dump(mode="json", exclude={"evidence_id"})
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _key_value_summary(values: dict[str, Any]) -> str:
    parts = [f"{key.replace('_', ' ')}: {_display_scalar(value)}" for key, value in values.items() if value is not None]
    return "; ".join(parts) if parts else "no non-missing input values were recorded"


def _energy_result_summary(energy: dict[str, Any]) -> str:
    values = []
    for key, unit in (
        ("monthly_energy_mwh", "MWh"),
        ("average_operating_power_mw", "MW"),
        ("peak_demand_mw", "MW"),
    ):
        value = energy.get(key)
        if value is not None:
            values.append(f"{key.replace('_', ' ')}: {_display_scalar(value)} {unit}")
    method = _string(energy.get("method"))
    formula = _string(energy.get("formula"))
    explanation = _string(energy.get("explanation"))
    parts = ["Saved calculation values: " + ("; ".join(values) if values else "no numeric result values recorded")]
    if method:
        parts.append(f"saved method: {method}")
    if formula:
        parts.append(f"formula: {formula}")
    if explanation:
        parts.append(explanation)
    forecast = energy.get("ml_forecast")
    if isinstance(forecast, dict) and forecast.get("available") is True:
        prediction = forecast.get("prediction_kwh_per_month")
        model = forecast.get("model") if isinstance(forecast.get("model"), dict) else {}
        dataset = model.get("training_dataset") if isinstance(model.get("training_dataset"), dict) else {}
        metrics = model.get("heldout_metrics") if isinstance(model.get("heldout_metrics"), dict) else {}
        api_metrics = model.get("heldout_api_average_metrics") if isinstance(model.get("heldout_api_average_metrics"), dict) else {}
        api_baselines = model.get("heldout_api_average_baselines") if isinstance(model.get("heldout_api_average_baselines"), dict) else {}
        global_baseline = api_baselines.get("training_global_mean") if isinstance(api_baselines.get("training_global_mean"), dict) else {}
        category_baseline = api_baselines.get("training_category_mean") if isinstance(api_baselines.get("training_category_mean"), dict) else {}
        all_complete_diagnostic = model.get("heldout_all_complete_average_diagnostic") if isinstance(model.get("heldout_all_complete_average_diagnostic"), dict) else {}
        diagnostic_baselines = all_complete_diagnostic.get("baselines") if isinstance(all_complete_diagnostic.get("baselines"), dict) else {}
        comparison = model.get("heldout_model_comparison") if isinstance(model.get("heldout_model_comparison"), dict) else {}
        baseline = comparison.get("linear_regression") if isinstance(comparison.get("linear_regression"), dict) else {}
        forest = comparison.get("random_forest") if isinstance(comparison.get("random_forest"), dict) else {}
        forecast_parts = [
            f"{_display_scalar(prediction)} {forecast.get('unit') or 'kWh/month'}"
            if prediction is not None else "prediction unavailable",
        ]
        model_label = _string(model.get("model_name") or model.get("algorithm"))
        model_version = _string(model.get("model_version"))
        trained_at = _string(model.get("trained_at"))
        if model_label:
            forecast_parts.append(f"model {model_label}" + (f" v{model_version}" if model_version else ""))
        if trained_at:
            forecast_parts.append(f"trained {trained_at}")
        dataset_label = _string(dataset.get("dataset_name"))
        dataset_version = _string(dataset.get("dataset_version"))
        if dataset_label:
            forecast_parts.append(f"dataset {dataset_label}" + (f" ({dataset_version})" if dataset_version else ""))
        for label, raw_value in (
            ("license", dataset.get("dataset_license")),
            ("source SHA-256", dataset.get("source_sha256")),
            ("target", model.get("target_definition")),
        ):
            value = _string(raw_value)
            if value:
                forecast_parts.append(f"{label} {value}")
        sample_counts = []
        for key, label in (("usable_month_records", "month records"), ("training_building_count", "training buildings"), ("heldout_building_count", "held-out buildings")):
            value = model.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                sample_counts.append(f"{value} {label}")
        if sample_counts:
            forecast_parts.append("sample: " + ", ".join(sample_counts))

        def append_metrics(label: str, metric_values: dict[str, Any], *, count_text: str | None = None) -> None:
            available_metrics = []
            for key, metric_label in (("mae_kwh_per_month", "MAE"), ("rmse_kwh_per_month", "RMSE"), ("r2", "R²")):
                value = metric_values.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                    available_metrics.append(f"{metric_label} {_display_scalar(value)}" + (" kWh/month" if key != "r2" else ""))
            if available_metrics:
                scope = f" ({count_text})" if count_text else ""
                forecast_parts.append(f"{label}{scope}: " + ", ".join(available_metrics))

        append_metrics("held-out building-month row metrics; months are clustered within buildings", metrics)
        api_count = api_metrics.get("independent_building_count")
        api_total = api_metrics.get("heldout_building_count")
        count_text = None
        if isinstance(api_count, int) and isinstance(api_total, int):
            out_of_range = api_metrics.get("unavailable_outside_training_support_count")
            incomplete_actual = api_metrics.get("unavailable_actual_incomplete_count")
            count_text = f"{api_count} of {api_total} held-out buildings with complete targets and in-range inputs"
            if isinstance(out_of_range, int) or isinstance(incomplete_actual, int):
                count_text += (
                    f"; {out_of_range if isinstance(out_of_range, int) else 0} outside area support"
                    f"; {incomplete_actual if isinstance(incomplete_actual, int) else 0} missing complete 12-month actuals"
                )
        append_metrics("API-aligned average-month metrics", api_metrics, count_text=count_text)
        append_metrics("training-only global-mean baseline", global_baseline)
        append_metrics("training-only category-mean baseline", category_baseline)
        diagnostic_count = all_complete_diagnostic.get("complete_actual_building_count")
        diagnostic_count_text = f"{diagnostic_count} complete held-out actual targets; raw model diagnostics include unsupported areas" if isinstance(diagnostic_count, int) else None
        append_metrics("All complete-target held-out average diagnostic model", all_complete_diagnostic.get("model") if isinstance(all_complete_diagnostic.get("model"), dict) else {}, count_text=diagnostic_count_text)
        append_metrics("All complete-target training global-mean baseline", diagnostic_baselines.get("training_global_mean") if isinstance(diagnostic_baselines.get("training_global_mean"), dict) else {})
        append_metrics("All complete-target training category-mean baseline", diagnostic_baselines.get("training_category_mean") if isinstance(diagnostic_baselines.get("training_category_mean"), dict) else {})
        append_metrics("held-out linear regression building-month comparison", baseline)
        append_metrics("held-out random forest building-month comparison", forest)
        parts.append("Saved ML academic prototype forecast: " + "; ".join(forecast_parts) + ".")
        limitations = _strings(forecast.get("limitations"))
        if limitations:
            parts.append("ML prototype limitations: " + "; ".join(limitations))
    return ". ".join(parts)


def _cea_statement(metric: str, observation: dict[str, Any], geography_type: str, geography_name: str) -> str:
    unit = _string(observation.get("unit")) or "unit not recorded"
    if metric == "energy":
        groups = [
            ("Monthly", (
                ("monthly_energy_requirement_mu", "Energy Requirement"),
                ("monthly_energy_supplied_mu", "Energy Supplied"),
                ("monthly_energy_not_supplied_mu", "Energy not Supplied"),
                ("monthly_energy_not_supplied_percent", "Energy not Supplied percentage"),
            )),
            ("Cumulative", (
                ("cumulative_energy_requirement_mu", "Energy Requirement"),
                ("cumulative_energy_supplied_mu", "Energy Supplied"),
                ("cumulative_energy_not_supplied_mu", "Energy not Supplied"),
                ("cumulative_energy_not_supplied_percent", "Energy not Supplied percentage"),
            )),
        ]
    else:
        groups = [
            ("Monthly", (
                ("monthly_peak_demand_mw", "Peak Demand"),
                ("monthly_peak_met_mw", "Peak Met"),
                ("monthly_demand_not_met_mw", "Demand not Met"),
                ("monthly_demand_not_met_percent", "Demand not Met percentage"),
            )),
            ("Cumulative", (
                ("cumulative_peak_demand_mw", "Peak Demand"),
                ("cumulative_peak_met_mw", "Peak Met"),
                ("cumulative_demand_not_met_mw", "Demand not Met"),
                ("cumulative_demand_not_met_percent", "Demand not Met percentage"),
            )),
        ]
    periods = _cea_period(observation)
    value_groups = []
    for group_name, fields in groups:
        items = [
            f"{label}: {_display_scalar(observation[key])} {'%' if 'percent' in key else unit}"
            for key, label in fields
            if observation.get(key) is not None
        ]
        if items:
            value_groups.append(f"{group_name} — " + "; ".join(items))
    values_text = ". ".join(value_groups) if value_groups else "No numeric values were recorded in this observation."
    return f"Saved CEA {metric.title()} observation for {geography_type} {geography_name}; {periods}. {values_text}"


def _display_scalar(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _technical_issues(
    *,
    screening: dict[str, Any],
    energy: dict[str, Any],
    infrastructure: dict[str, Any],
    grid_screening: dict[str, Any],
    proximity: dict[str, Any],
    land: dict[str, Any],
    assets: list[dict[str, Any]],
    asset_evidence_map: dict[str, list[str]],
    evidence_conflicts: dict[str, list[str]],
    osm_conflicting_identity_count: int,
    osm_conflict_ids: list[str],
    evidence_ids: dict[str, list[str]],
) -> list[ReportIssue]:
    output: list[ReportIssue] = []
    seen: set[tuple[str, str]] = set()

    def add(issue_type: str, values: Any, references: list[str]) -> None:
        for text in _strings(values):
            key = (issue_type, text)
            if key in seen:
                continue
            seen.add(key)
            output.append(ReportIssue(
                issue_type=issue_type,  # type: ignore[arg-type]
                description=text,
                evidence_ids=_unique(references),
            ))

    add("technical_gap", screening.get("missing_information"), evidence_ids["general"])
    add("risk", screening.get("risks_and_uncertainties"), evidence_ids["general"])
    add("technical_gap", grid_screening.get("missing_information"), _unique(evidence_ids["grid"] + evidence_ids["cea"] + evidence_ids["osm"]))
    add("risk", energy.get("limitations"), evidence_ids["energy"])
    add("risk", infrastructure.get("warnings"), evidence_ids["osm"])
    add("risk", grid_screening.get("limitations"), evidence_ids["grid"])
    add("technical_gap", _proximity_missing(proximity), evidence_ids["grid"])
    add("risk", proximity.get("limitations"), evidence_ids["grid"])
    add("risk", land.get("limitations"), evidence_ids["land"])
    for asset in assets:
        if asset.get("observation_conflict_detected"):
            asset_id = _string(asset.get("asset_id")) or "unknown"
            name = _string(asset.get("name")) or asset_id or "A registered grid asset"
            refs = asset_evidence_map.get(asset_id) or evidence_ids["grid"]
            add("risk", [f"{name} has conflicting source observations; the conflict remains unresolved."], refs)
    for base_id, variant_ids in evidence_conflicts.items():
        add(
            "risk",
            [f"Conflicting saved evidence content shares evidence ID {base_id}; {len(variant_ids)} variant(s) were retained for review."],
            variant_ids,
        )
    if osm_conflicting_identity_count:
        add(
            "risk",
            [f"{osm_conflicting_identity_count} OSM element identity group(s) contain conflicting saved content; variants were retained for review."],
            osm_conflict_ids or evidence_ids["osm"],
        )
    return output


def _recommended_actions(
    screening: dict[str, Any],
    grid_screening: dict[str, Any],
    grid_findings: list[ReportFinding],
    land_indicators: dict[str, Any],
    regulatory_section: ReportSection,
    *,
    land_evidence_by_indicator: dict[str, str],
    renewable_assessment: dict[str, Any],
    renewable_evidence_id: str,
) -> list[ReportAction]:
    actions: list[ReportAction] = []
    evidence_for_action: dict[str, list[str]] = {}
    for finding in grid_findings:
        action = finding.recommended_next_action
        if action:
            evidence_for_action[_recommendation_key(action)] = _unique(finding.evidence_ids)

    for indicator_name, indicator in land_indicators.items():
        if isinstance(indicator, dict):
            action = _string(indicator.get("recommended_next_action") or indicator.get("next_action"))
            evidence_id = land_evidence_by_indicator.get(indicator_name)
            if action and evidence_id:
                evidence_for_action[_recommendation_key(action)] = [evidence_id]

    def add_action(
        action: str, *, origin: str, candidate_refs: list[str], rationale: str,
        provenance: dict[str, Any] | None = None,
    ) -> None:
        key = _recommendation_key(action)
        supported_refs = _unique(candidate_refs)
        if origin == "Grid Evidence Screening":
            matching_refs = []
            for finding_action, finding_refs in evidence_for_action.items():
                if finding_action == key or _recommendations_overlap(finding_action, key):
                    matching_refs.extend(finding_refs)
            if _is_site_capacity_recommendation(action):
                # CEA observations describe regional/system context, not
                # site-specific utility capacity or transformer headroom.
                matching_refs = [evidence_id for evidence_id in matching_refs if not evidence_id.startswith("cea:")]
            supported_refs = _unique(matching_refs)
        elif origin.startswith("land-context"):
            supported_refs = evidence_for_action.get(key, [])
        elif origin == "Regulatory intelligence":
            supported_refs = []

        existing = next((item for item in actions if _recommendations_overlap(item.action, action)), None)
        if existing:
            existing.evidence_ids = _unique(existing.evidence_ids + supported_refs)
            existing_origins = [part.strip() for part in (existing.origin or "").split(";") if part.strip()]
            existing.origin = "; ".join(_unique(existing_origins + [origin]))
            if provenance:
                if existing.provenance is None:
                    existing.provenance = provenance
                elif existing.provenance != provenance:
                    prior = existing.provenance.get("additional_provenance", [])
                    existing.provenance["additional_provenance"] = prior + [provenance]
            if _recommendation_specificity(action) > _recommendation_specificity(existing.action):
                existing.action = action
            if supported_refs and (not existing.rationale or "general advisory" in existing.rationale.lower()):
                existing.rationale = rationale
            return

        support_note = rationale if supported_refs else f"General advisory recommendation recorded by {origin}; no specific supporting finding was linked."
        actions.append(ReportAction(action=action, rationale=support_note, evidence_ids=supported_refs,
                                    origin=origin, provenance=provenance))

    for action in _strings(screening.get("recommended_next_steps")):
        add_action(
            action,
            origin="general screening",
            candidate_refs=[],
            rationale="General advisory recommendation recorded by the general screening snapshot; it is not a confirmed feasibility conclusion.",
        )
    for action in _strings(grid_screening.get("recommended_next_actions")):
        add_action(
            action,
            origin="Grid Evidence Screening",
            candidate_refs=[],
            rationale="Recorded by Grid Evidence Screening and linked to its supporting finding.",
        )
    for indicator_name, indicator in land_indicators.items():
        if not isinstance(indicator, dict):
            continue
        action = _string(indicator.get("recommended_next_action") or indicator.get("next_action"))
        if action:
            add_action(
                action,
                origin=f"land-context indicator ({indicator_name.replace('_', ' ')})",
                candidate_refs=[land_evidence_by_indicator[indicator_name]] if indicator_name in land_evidence_by_indicator else [],
                rationale=f"Recorded by land-context indicator ({indicator_name.replace('_', ' ')}).",
            )
    for action in regulatory_section.recommendations:
        add_action(
            action,
            origin="Regulatory intelligence",
            candidate_refs=[],
            rationale="General advisory: regulatory intelligence is not implemented; a qualified professional should review applicable requirements.",
        )
    eligible_statuses = {"screened", "potential_option", "scenario_only"}
    rooftop = _dict(renewable_assessment.get("rooftop_solar"))
    resource_provenance = _dict(rooftop.get("resource_provenance"))
    for recommendation in _dicts(renewable_assessment.get("recommendations")):
        if recommendation.get("status") not in eligible_statuses:
            continue
        text = _string(recommendation.get("message"))
        if not text:
            continue
        provenance = {
            "snapshot_evidence_id": renewable_evidence_id,
            "option": recommendation.get("option"),
            "status": recommendation.get("status"),
            "resource_provenance": resource_provenance or None,
        }
        add_action(
            text,
            origin="Renewable energy screening",
            candidate_refs=[renewable_evidence_id],
            rationale=_string(recommendation.get("rationale")) or "Eligible recommendation from the saved renewable screening snapshot.",
            provenance=provenance,
        )
    return actions


def _recommendation_key(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", value.casefold())).strip()


def _recommendations_overlap(first: str, second: str) -> bool:
    first_words = _recommendation_intent_words(first)
    second_words = _recommendation_intent_words(second)
    stop_words = {"a", "an", "and", "for", "from", "in", "of", "on", "or", "the", "to", "with"}
    first_words -= stop_words
    second_words -= stop_words
    if not first_words or not second_words:
        return False
    return first_words == second_words or len(first_words & second_words) / min(len(first_words), len(second_words)) >= 0.8


def _recommendation_intent_words(value: str) -> set[str]:
    aliases = {
        "ask": "request",
        "seek": "request",
        "check": "verify",
        "confirm": "verify",
        "study": "assessment",
        "analysis": "assessment",
        "evaluation": "assessment",
        "interconnection": "connection",
        "connectivity": "connection",
        "headroom": "capacity",
    }
    return {aliases.get(word, word) for word in _recommendation_key(value).split()}


def _recommendation_specificity(value: str) -> int:
    words = _recommendation_intent_words(value)
    high_value = {"transformer", "feeder", "substation", "voltage", "kv", "kva", "mva", "mw"}
    engineering = {"capacity", "headroom", "load", "connection", "site", "facility", "grid"}
    return 3 * len(words & high_value) + 2 * len(words & engineering)


def _is_site_capacity_recommendation(value: str) -> bool:
    words = _recommendation_intent_words(value)
    return bool(words & {"capacity", "headroom", "spare"})


def _unique_limitations(values: list[str]) -> list[str]:
    kept: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = " ".join(
            "".join(char.casefold() if char.isalnum() else " " for char in value).split()
        )
        if key and key not in seen:
            kept.append(value)
            seen.add(key)
    return kept


def _deduplicate_section_limitations(sections: list[ReportSection]) -> None:
    for section in sections:
        section.limitations = _unique_limitations(section.limitations)


def _methodology_notes(
    *,
    energy: dict[str, Any],
    infrastructure: dict[str, Any],
    grid_screening: dict[str, Any],
    proximity: dict[str, Any],
    land: dict[str, Any],
) -> list[str]:
    notes = list(REPORT_LIMITATIONS)
    notes.extend(_strings(energy.get("limitations")))
    notes.extend(_strings(infrastructure.get("distance_basis_note")))
    notes.extend(_strings(grid_screening.get("limitations")))
    notes.extend(_strings(proximity.get("limitations")))
    notes.extend(_strings(land.get("limitations")))
    notes.append(LAND_COVERAGE_NON_UNSUITABILITY_NOTE)
    return _unique(notes)


def _energy_section_status(energy: dict[str, Any]) -> str:
    has_energy = energy.get("monthly_energy_mwh") is not None
    has_peak = energy.get("peak_demand_mw") is not None
    if has_energy and has_peak:
        return "available"
    if has_energy or has_peak or energy.get("available"):
        return "partially_available"
    return "unavailable"


def _energy_missing(energy: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    if energy.get("monthly_energy_mwh") is None:
        missing.append(_string(energy.get("explanation")) or "A stored monthly energy result is unavailable.")
    if energy.get("peak_demand_mw") is None:
        missing.append("No peak-demand value was stored for this assessment.")
    return _unique(missing)


def _osm_section_status(infrastructure: dict[str, Any], features: list[dict[str, Any]]) -> str:
    lookup = infrastructure.get("lookup_status")
    if lookup == "failed":
        return "failed"
    if lookup == "partial":
        return "partial"
    if features:
        return "available" if lookup in {"success", None} else "partial"
    if infrastructure.get("available") and lookup in {"success", "successful_empty"}:
        return "successful_empty"
    if lookup in {"unavailable", "not_recorded"} or not infrastructure:
        return "unavailable" if infrastructure else "not_recorded"
    if infrastructure.get("error"):
        return "failed"
    return "unavailable"


def _land_section_status(land: dict[str, Any]) -> str:
    if land.get("analysis_version") is None:
        return "not_recorded"
    indicators = land.get("indicators")
    statuses = [
        indicator.get("status")
        for indicator in indicators.values()
        if isinstance(indicator, dict)
    ] if isinstance(indicators, dict) else []
    if not statuses:
        return "unavailable"
    evaluated = sum(status == "evaluated" for status in statuses)
    no_feature = sum(status == "no_feature_found" for status in statuses)
    failed = sum(status == "lookup_failed" for status in statuses)
    inconclusive = sum(status == "inconclusive" for status in statuses)
    usable = evaluated + no_feature
    if usable == 0:
        if failed == len(statuses):
            return "failed"
        if inconclusive > 0:
            return "insufficient_data"
        return "unavailable"
    if usable < len(statuses):
        return "partially_available"
    if evaluated == 0 and no_feature == len(statuses):
        return "successful_empty"
    return "available"


def _land_missing(land: dict[str, Any], indicators: dict[str, Any]) -> list[str]:
    if land.get("analysis_version") is None:
        message = _string(_dict(land.get("summary")).get("message"))
        return [message] if message else ["Land-context analysis was not recorded for this assessment."]
    missing = []
    for name, indicator in indicators.items():
        if isinstance(indicator, dict) and indicator.get("status") in {"data_unavailable", "lookup_failed", "inconclusive"}:
            missing.append(_string(indicator.get("message")) or f"{name.replace('_', ' ')} evidence is unavailable or inconclusive.")
    return _unique(missing)


def _grid_screening_status(grid_screening: dict[str, Any]) -> str:
    status = grid_screening.get("status")
    if status in {"not_evaluated", "insufficient_data", "partially_evaluated", "evaluated"}:
        return status
    return "not_recorded"


def _regional_status(context: dict[str, Any]) -> str:
    status = context.get("status")
    if status in {"available", "partially_available", "unavailable"}:
        return status
    return "unavailable"


def _proximity_missing(proximity: dict[str, Any]) -> list[str]:
    if proximity.get("status") == "not_recorded":
        return ["Registered-grid proximity was not recorded for this historical assessment."]
    if proximity.get("status") == "insufficient_data" or not _flatten_assets(proximity.get("assets_by_category")):
        return ["No coordinate-valid registered grid assets were available in the saved proximity snapshot."]
    return []


def _flatten_assets(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        return []
    output: list[dict[str, Any]] = []
    for rows in value.values():
        output.extend(_dicts(rows))
    return output


def _cea_period(observation: dict[str, Any]) -> str:
    monthly_start = _date_text(observation.get("reporting_period_start"))
    monthly_end = _date_text(observation.get("reporting_period_end"))
    cumulative_start = _date_text(observation.get("cumulative_period_start"))
    cumulative_end = _date_text(observation.get("cumulative_period_end"))
    pieces = []
    if monthly_start or monthly_end:
        pieces.append(f"monthly {monthly_start or 'unknown'} to {monthly_end or 'unknown'}")
    if cumulative_start or cumulative_end:
        pieces.append(f"cumulative {cumulative_start or 'unknown'} to {cumulative_end or 'unknown'}")
    vintage_month = observation.get("actual_data_vintage_month")
    vintage_year = observation.get("actual_data_vintage_year")
    vintage_status = observation.get("actual_data_vintage_status")
    if vintage_month is not None or vintage_year is not None or vintage_status:
        pieces.append(f"actual data vintage {vintage_month or '?'}-{vintage_year or '?'} ({vintage_status or 'status unknown'})")
    source_month = observation.get("source_reporting_month")
    if source_month:
        pieces.append(f"source reporting month {source_month}")
    return "; ".join(pieces) or _string(observation.get("source_vintage")) or "Reporting period unavailable"


def _grid_source_evidence_type(source_type: Any) -> str:
    return {
        "facility_input": "user_input",
        "energy_assessment": "calculation",
        "cea_regional_context": "source_observation",
        "registered_grid_asset": "source_observation",
        "openstreetmap": "source_observation",
    }.get(_string(source_type) or "", "unavailable")


def _grid_source_evidence_id(source: dict[str, Any], assessment_id: str, facility_id: str) -> str:
    source_type = _string(source.get("source_type")) or "source"
    record_id = _string(source.get("source_record_id"))
    if source_type == "cea_regional_context" and record_id:
        return f"cea:{record_id}"
    if source_type == "registered_grid_asset" and record_id:
        return f"grid-asset:{record_id}"
    if source_type == "openstreetmap" and record_id:
        return f"osm:{record_id}"
    if source_type == "facility_input":
        return f"facility-profile:{record_id or facility_id}"
    if source_type == "energy_assessment":
        return f"saved-energy-assessment:{record_id or assessment_id}"
    return f"grid-screening-source:{source_type}:{record_id or source.get('source_name') or 'unknown'}"


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, dict)]


def _string(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, datetime):
        if value.tzinfo is not None and value.utcoffset() is not None:
            return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _date_text(value: Any) -> str | None:
    return _string(value)


def _strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if item is not None and str(item).strip()]
    return []


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))
