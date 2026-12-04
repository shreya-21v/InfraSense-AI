import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.assessment import Assessment
from app.schemas.report import FacilityProfile, FeasibilityReport
from app.services.report import build_feasibility_report


GENERATED_AT = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)


def _cea_observation(metric: str, observation_id: str, month: int, unit: str) -> dict:
    start = f"2026-{month:02d}-01"
    end = f"2026-{month:02d}-31"
    energy = metric == "energy"
    return {
        "id": observation_id,
        "geography_type": "state",
        "geography_name": "Karnataka",
        "parent_region": "Southern Region",
        "metric_type": metric,
        "reporting_month": month,
        "reporting_year": 2026,
        "actual_data_vintage_month": month,
        "actual_data_vintage_year": 2026,
        "actual_data_vintage_status": "as_reported",
        "reporting_period_start": start,
        "reporting_period_end": end,
        "cumulative_period_start": "2026-04-01",
        "cumulative_period_end": end,
        "monthly_energy_requirement_mu": 8941.0 if energy else None,
        "monthly_energy_supplied_mu": 8939.0 if energy else None,
        "monthly_energy_not_supplied_mu": 2.0 if energy else None,
        "monthly_energy_not_supplied_percent": 0.02 if energy else None,
        "cumulative_energy_requirement_mu": 40000.0 if energy else None,
        "cumulative_energy_supplied_mu": 39979.0 if energy else None,
        "cumulative_energy_not_supplied_mu": 21.0 if energy else None,
        "cumulative_energy_not_supplied_percent": 0.05 if energy else None,
        "monthly_peak_demand_mw": 16894.0 if not energy else None,
        "monthly_peak_met_mw": 16894.0 if not energy else None,
        "monthly_demand_not_met_mw": 0.0 if not energy else None,
        "monthly_demand_not_met_percent": 0.0 if not energy else None,
        "cumulative_peak_demand_mw": 17000.0 if not energy else None,
        "cumulative_peak_met_mw": 16964.0 if not energy else None,
        "cumulative_demand_not_met_mw": 36.0 if not energy else None,
        "cumulative_demand_not_met_percent": 0.2 if not energy else None,
        "unit": unit,
        "revision_status": "revised",
        "source_provider": "CEA",
        "source_document_name": f"Power_Supply_Position_-_{metric.title()}.pdf",
        "source_reference": f"https://cea.example/{metric}.pdf",
        "source_reporting_month": "August 2026" if month == 8 else "July 2026",
        "source_publication_date": "2026-09-20",
        "source_vintage": "2026-08-revised",
        "retrieved_at": "2026-11-01T10:00:00+00:00",
        "provenance_notes": "Source report row retained.",
        "quality_notes": "State-level context; not local capacity.",
    }


def _complete_assessment(**overrides) -> Assessment:
    facility_snapshot = {
        "schema_version": "1.0",
        "captured_at": "2026-10-31T09:00:00+00:00",
        "profile": {
            "id": "facility-1",
            "name": "Saved facility name",
            "facility_type": "manufacturing",
            "industrial_sector": "Food processing",
            "state": "Karnataka",
            "city": "Mysuru",
            "address": "Saved address",
            "latitude": 12.3,
            "longitude": 76.6,
            "operating_hours_per_day": 16,
            "operating_days_per_month": 24,
            "production_quantity": 12,
            "production_unit": "tonnes",
            "known_monthly_energy": 120,
            "known_monthly_energy_unit": "MWh",
            "known_annual_energy": None,
            "known_annual_energy_unit": None,
            "known_peak_power": 8,
            "known_peak_power_unit": "MW",
            "user_sec_value": 10,
            "user_sec_basis": "per_unit",
            "user_sec_energy_unit": "MWh",
        },
    }
    energy = {
        "available": True,
        "method": "user_provided_monthly_energy",
        "monthly_energy_mwh": 120.0,
        "average_operating_power_mw": 0.3125,
        "peak_demand_mw": 8.0,
        "inputs_used": {
            "known_monthly_energy": 120,
            "known_monthly_energy_unit": "MWh",
            "operating_hours_per_day": 16,
            "operating_days_per_month": 24,
        },
        "formula": "monthly_energy_MWh = monthly_energy_input × unit_conversion_to_MWh",
        "assumptions": ["Average operating power uses recorded monthly operating hours."],
        "limitations": ["Demand inputs are user-declared and not independently validated."],
        "explanation": "Monthly energy is taken from the saved user-provided monthly figure.",
        "provenance": {"source_name": "User-provided monthly energy", "data_classification": "user_provided"},
    }
    infrastructure = {
        "available": True,
        "lookup_status": "success",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass-api.de/api/interpreter",
        "retrieved_at": "2026-10-31T09:30:00+00:00",
        "source_data_timestamp": "2026-10-31T09:00:00Z",
        "search_radius_m": 15000,
        "distance_basis_note": "Straight-line geodesic distance to the Overpass bounding-box center.",
        "features": [{
            "osm_type": "way",
            "osm_id": 101,
            "name": "Mapped station candidate",
            "category": "substation",
            "power_tag": "substation",
            "voltage_raw": "110000",
            "voltage_kv": [110],
            "latitude": 12.31,
            "longitude": 76.61,
            "distance_m": 2200.0,
            "distance_basis": "overpass_bbox_center",
            "tags": {"power": "substation", "voltage": "110000"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-10-31T09:30:00+00:00",
        }],
        "warnings": [],
        "quality_flags": [],
    }
    observation_a = {
        "id": "obs-a", "source_provider": "CEA station list", "source_reference": "https://example.gov/a",
        "retrieved_at": "2026-10-30T10:00:00+00:00", "observed_name": "Station A",
        "observed_voltage_level": "220 kV", "verification_status": "pending_verification",
        "data_quality_notes": [],
    }
    observation_b = {
        "id": "obs-b", "source_provider": "Utility document", "source_reference": "https://example.gov/b",
        "retrieved_at": "2026-11-01T10:00:00+00:00", "observed_name": "Station A East",
        "observed_voltage_level": "220 kV", "verification_status": "authorized_unverified",
        "data_quality_notes": ["Name differs from another source."],
    }
    proximity = {
        "status": "evaluated",
        "search_radius_km": 25,
        "total_assets": 1,
        "coordinate_valid_asset_count": 1,
        "assets_by_category": {"substation": [{
            "asset_id": "asset-1",
            "name": "Station A",
            "category": "substation",
            "latitude": 12.32,
            "longitude": 76.62,
            "voltage_level": "220 kV",
            "transformer_rating_mva": None,
            "distance_km": 4.8,
            "verification_status": "conflicting_records",
            "observation_conflict_detected": True,
            "confidence_summary": "Source observations disagree.",
            "source_provider": "Multiple sources",
            "source_reference": None,
            "source_publication_date": None,
            "imported_at": "2026-10-30T10:00:00+00:00",
            "last_observation_at": "2026-11-01T10:00:00+00:00",
            "data_quality_notes": ["Conflicting name observations."],
            "source_observations": [observation_a, observation_b],
        }]},
        "limitations": ["Proximity does not establish connectivity or available capacity."],
    }
    energy_cea = _cea_observation("energy", "cea-energy-1", 8, "MU net")
    peak_cea = _cea_observation("peak", "cea-peak-1", 7, "MW net")
    grid_screening = {
        "schema_version": "1.0",
        "status": "partially_evaluated",
        "evaluated_at": "2026-10-31T09:45:00+00:00",
        "determination": "Site-specific grid feasibility has not been determined.",
        "regional_electricity_context": {
            "status": "available",
            "requested_state": "Karnataka",
            "matched_state": "Karnataka",
            "energy_observations": [energy_cea],
            "peak_observations": [peak_cea],
            "quality_note": "Energy and Peak reporting periods selected separately.",
        },
        "registered_asset_proximity": {"status": "evaluated"},
        "osm_infrastructure_observations": {
            "status": "available",
            "source_name": "OpenStreetMap via Overpass API",
            "data_classification": "community_mapped_unverified",
            "retrieved_at": "2026-10-31T09:30:00+00:00",
        },
        "findings": [{
            "code": "cea_regional_context",
            "title": "CEA context saved",
            "outcome": "context_only",
            "summary": "State-level report values are available as context.",
            "supporting_evidence": ["cea-energy-1", "cea-peak-1"],
            "source_information": [
                {"source_type": "cea_regional_context", "source_name": "CEA", "source_record_id": "cea-energy-1", "source_document_name": energy_cea["source_document_name"], "source_reference": energy_cea["source_reference"], "retrieved_at": energy_cea["retrieved_at"], "revision_status": "revised", "quality_notes": [energy_cea["quality_notes"]]},
                {"source_type": "cea_regional_context", "source_name": "CEA", "source_record_id": "cea-peak-1", "source_document_name": peak_cea["source_document_name"], "source_reference": peak_cea["source_reference"], "retrieved_at": peak_cea["retrieved_at"], "revision_status": "revised", "quality_notes": [peak_cea["quality_notes"]]},
            ],
            "quality_explanation": "Regional context only.",
            "limitations": ["Not local transformer capacity."],
            "next_action": "Verify with the local utility.",
        }],
        "missing_information": ["No site-specific utility capacity data."],
        "limitations": ["A nearby asset does not establish connection availability."],
        "recommended_next_actions": ["Request a site-specific utility capacity study."],
    }
    land = {
        "analysis_version": "1",
        "summary": {"message": "Descriptive indicators only; no score."},
        "indicators": {
            "land_use": {"status": "evaluated", "message": "Mapped land-use context was recorded.", "source_name": "OpenStreetMap", "source_url": "https://overpass.example", "retrieved_at": "2026-10-31T09:30:00+00:00", "value": {"landuse": []}},
            "road_proximity": {"status": "no_feature_found", "message": "No mapped road returned in query."},
            "flood_hazard": {"status": "data_unavailable", "message": "No flood provider is configured."},
            "terrain": {"status": "data_unavailable", "message": "No terrain provider is configured."},
        },
        "limitations": ["Land use does not establish zoning or ownership."],
    }
    screening = {
        "category": "positive_preliminary_indicators",
        "category_label": "Preliminary screening signals present",
        "category_reason": "A mapped substation and an energy figure passed preliminary checks.",
        "disclaimer": "These results indicate preliminary geographic and energy screening signals only.",
        "positive_indicators": ["Stored general screening signal."],
        "rules": [],
        "risks_and_uncertainties": ["Mapped proximity is not electrical connectivity."],
        "missing_information": [],
        "recommended_next_steps": ["Ask the utility for site-specific connection information."],
    }
    values = {
        "id": "assessment-1",
        "facility_id": "facility-1",
        "created_at": datetime(2026, 10, 31, 9, 0, tzinfo=timezone.utc),
        "search_radius_m": 15000,
        "facility_snapshot_json": json.dumps(facility_snapshot),
        "energy_result_json": json.dumps(energy),
        "screening_result_json": json.dumps(screening),
        "infrastructure_json": json.dumps(infrastructure),
        "grid_context_json": json.dumps({"available": False}),
        "land_suitability_json": json.dumps(land),
        "grid_proximity_json": json.dumps(proximity),
        "grid_screening_json": json.dumps(grid_screening),
    }
    values.update(overrides)
    return Assessment(**values)


def test_builds_typed_report_from_complete_persisted_snapshots() -> None:
    record = _complete_assessment()
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    parsed = FeasibilityReport.model_validate(report.model_dump(mode="json"))

    assert parsed.report_schema_version == "1.1"
    assert parsed.assessment_id == "assessment-1"
    assert parsed.report_generated_at == GENERATED_AT
    assert parsed.determination == "Site-specific grid feasibility has not been determined."
    assert parsed.facility_profile.coverage_status == "available"
    assert parsed.facility_profile.profile.name == "Saved facility name"
    assert parsed.facility_profile.profile.known_monthly_energy_unit == "MWh"
    assert [section.section_id for section in parsed.sections] == [
        "executive_summary", "facility_profile", "energy_demand", "infrastructure_cost_estimation",
        "renewable_energy_screening", "geographic_infrastructure",
        "land_context", "grid_evidence_screening", "regional_electricity_context",
        "regulatory_intelligence", "technical_gaps_and_risks", "recommended_next_actions",
        "evidence_source_register", "methodology_and_limitations",
    ]
    assert all(section.coverage_status is not None for section in parsed.sections)
    assert parsed.osm_evidence_summary.included_in_report == 1
    assert all(
        action.evidence_ids or "general advisory" in (action.rationale or "").casefold()
        for action in parsed.recommended_next_actions
    )


def test_preserves_cea_provenance_units_revisions_and_separate_periods() -> None:
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    cea_findings = [finding for section in report.sections for finding in section.findings if finding.finding_id.startswith("cea-")]
    energy = next(finding for finding in cea_findings if finding.finding_id.startswith("cea-energy-"))
    peak = next(finding for finding in cea_findings if finding.finding_id.startswith("cea-peak-"))

    assert energy.unit == "MU net"
    assert energy.revision_status == "revised"
    assert energy.source_document_name == "Power_Supply_Position_-_Energy.pdf"
    assert "monthly 2026-08-01 to 2026-08-31" in energy.reporting_period_or_vintage
    assert "cumulative 2026-04-01 to 2026-08-31" in energy.reporting_period_or_vintage
    assert peak.unit == "MW net"
    assert peak.source_document_name == "Power_Supply_Position_-_Peak.pdf"
    assert "monthly 2026-07-01 to 2026-07-31" in peak.reporting_period_or_vintage
    assert "monthly 2026-08-01" not in peak.reporting_period_or_vintage
    assert "https://cea.example/energy.pdf" == energy.source_reference
    assert "Energy Requirement: 8941.0 MU net" in energy.statement
    assert "Energy not Supplied: 21.0 MU net" in energy.statement
    assert "Demand not Met: 36.0 MW net" in peak.statement
    assert "Demand not Met percentage: 0.2 %" in peak.statement


def test_osm_stays_unverified_and_asset_conflicts_remain_visible() -> None:
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    osm = next(finding for section in report.sections for finding in section.findings if finding.finding_id == "osm-feature-summary")
    conflict = next(finding for section in report.sections for finding in section.findings if finding.finding_id == "registered-asset-asset-1")
    observation_evidence = [item for item in report.evidence_register if item.evidence_id in {"grid-observation:obs-a", "grid-observation:obs-b"}]

    assert osm.evidence_type == "source_observation"
    assert osm.verification_status == "community_mapped_unverified"
    assert osm.details["source_feature_count"] == 1
    osm_record = next(item for item in report.evidence_register if item.evidence_id == "osm:way/101")
    assert osm_record.details["osm_id"] == 101
    assert osm_record.details["tags"]["power"] == "substation"
    assert "Straight-line geodesic distance to the Overpass bounding-box center." in osm_record.details["distance_methodology"]
    assert "not a nearest-boundary" in osm_record.details["distance_methodology"]
    assert conflict.verification_status == "conflicting_records"
    assert "Conflicting observations are present" in conflict.statement
    assert {item.source_record_id for item in observation_evidence} == {"obs-a", "obs-b"}
    assert {item.details["observed_name"] for item in observation_evidence} == {"Station A", "Station A East"}
    assert report.determination == "Site-specific grid feasibility has not been determined."


def test_energy_calculation_details_and_source_inputs_are_traceable() -> None:
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    energy_section = next(section for section in report.sections if section.section_id == "energy_demand")
    inputs_finding = next(f for f in energy_section.findings if f.finding_id == "facility-energy-inputs")
    result_finding = next(f for f in energy_section.findings if f.finding_id == "saved-energy-result")

    assert "known monthly energy: 120" in inputs_finding.statement
    assert "known monthly energy unit: MWh" in inputs_finding.statement
    assert inputs_finding.evidence_ids == ["facility-energy-inputs"]
    assert "monthly energy mwh: 120.0 MWh" in result_finding.statement
    assert "average operating power mw: 0.3125 MW" in result_finding.statement
    assert "peak demand mw: 8.0 MW" in result_finding.statement
    assert "user_provided_monthly_energy" in result_finding.statement
    assert "monthly_energy_MWh = monthly_energy_input" in result_finding.statement
    assert "saved-energy-assessment:assessment-1" in result_finding.evidence_ids
    assert "facility-energy-inputs" in result_finding.evidence_ids


def test_saved_ml_forecast_provenance_and_metrics_are_reported_from_snapshot() -> None:
    energy = json.loads(_complete_assessment().energy_result_json)
    energy["ml_forecast"] = {
        "available": True,
        "status": "available",
        "prediction_kwh_per_month": 1234.5,
        "unit": "kWh/month",
        "method": "supervised_machine_learning_forecast",
        "target_definition": "Average monthly electricity consumption.",
        "model": {
            "model_name": "Linear Regression",
            "model_version": "1.0.0",
            "algorithm": "linear_regression",
            "training_dataset": {
                "dataset_name": "BDG2",
                "dataset_version": "BDG2@test-version",
                "source_sha256": "abc123",
            },
            "heldout_metrics": {
                "mae_kwh_per_month": 10.0,
                "rmse_kwh_per_month": 12.0,
                "r2": 0.75,
            },
            "heldout_api_average_metrics": {
                "mae_kwh_per_month": 8.0,
                "rmse_kwh_per_month": 9.0,
                "r2": 0.8,
                "independent_building_count": 3,
                "heldout_building_count": 6,
                "unavailable_outside_training_support_count": 2,
                "unavailable_actual_incomplete_count": 1,
            },
            "heldout_api_average_baselines": {
                "training_global_mean": {"mae_kwh_per_month": 20.0},
                "training_category_mean": {"mae_kwh_per_month": 18.0},
            },
            "heldout_model_comparison": {
                "linear_regression": {"mae_kwh_per_month": 10.0},
                "random_forest": {"mae_kwh_per_month": 20.0},
            },
        },
        "limitations": ["Prototype is not validated for India."],
    }
    record = _complete_assessment(energy_result_json=json.dumps(energy))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    section = next(item for item in report.sections if item.section_id == "energy_demand")
    finding = next(item for item in section.findings if item.finding_id == "saved-energy-result")
    evidence = next(item for item in report.evidence_register if item.evidence_id == "saved-energy-assessment:assessment-1")

    assert "1234.5 kWh/month" in finding.statement
    assert "BDG2 (BDG2@test-version)" in finding.statement
    assert "MAE 10.0 kWh/month" in finding.statement
    assert "building-month row metrics" in finding.statement
    assert "API-aligned average-month metrics (3 of 6 held-out buildings with complete targets and in-range inputs" in finding.statement
    assert "training-only global-mean baseline: MAE 20.0" in finding.statement
    assert "held-out linear regression building-month comparison: MAE 10.0 kWh/month" in finding.statement
    assert "Prototype is not validated for India." in finding.statement
    assert evidence.details["ml_forecast"]["prediction_kwh_per_month"] == 1234.5
    assert finding.details["ml_forecast"]["model"]["model_version"] == "1.0.0"
    assert "Prototype is not validated for India." in finding.limitations


def test_saved_ml_report_omits_unavailable_metric_placeholders() -> None:
    energy = json.loads(_complete_assessment().energy_result_json)
    energy["ml_forecast"] = {
        "available": True,
        "prediction_kwh_per_month": 12.0,
        "unit": "kWh/month",
        "model": {},
    }
    record = _complete_assessment(energy_result_json=json.dumps(energy))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    section = next(item for item in report.sections if item.section_id == "energy_demand")
    finding = next(item for item in section.findings if item.finding_id == "saved-energy-result")

    assert "None" not in finding.statement
    assert "unknown" not in finding.statement.lower()
    assert "MAE" not in finding.statement


def test_land_and_regulatory_unavailability_are_explicit_without_fabricated_findings() -> None:
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    land = next(section for section in report.sections if section.section_id == "land_context")
    regulatory = next(section for section in report.sections if section.section_id == "regulatory_intelligence")
    flood = next(finding for finding in land.findings if finding.finding_id == "land-flood_hazard")

    assert land.coverage_status == "partially_available"
    assert any("not evidence of unsuitable land" in note for note in land.limitations)
    assert flood.evidence_type == "unavailable"
    assert flood.details["status"] == "data_unavailable"
    assert flood.statement == "No flood provider is configured."
    assert regulatory.coverage_status == "not_implemented"
    assert regulatory.findings == []
    assert "not implemented" in regulatory.summary
    assert not any("citation" in (item.source_reference or "").lower() for item in report.evidence_register)


def test_recommendations_consolidate_semantic_duplicates_and_label_unsupported_advice() -> None:
    record = _complete_assessment()
    grid_screening = json.loads(record.grid_screening_json)
    grid_screening["recommended_next_actions"] = ["Request a site-specific utility capacity study."]
    screening = json.loads(record.screening_result_json)
    screening["recommended_next_steps"] = ["Ask the utility for a site-specific capacity study"]
    record.grid_screening_json = json.dumps(grid_screening)
    record.screening_result_json = json.dumps(screening)

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    matches = [
        action for action in report.recommended_next_actions
        if "capacity study" in action.action.casefold()
    ]
    evidence_ids = {item.evidence_id for item in report.evidence_register}

    assert len(matches) == 1
    assert "general advisory" in (matches[0].rationale or "").casefold()
    assert matches[0].evidence_ids == []
    assert all(evidence_id in evidence_ids for action in report.recommended_next_actions for evidence_id in action.evidence_ids)


def test_recommendation_merge_requires_shared_intent_and_excludes_cea_from_site_capacity_support() -> None:
    record = _complete_assessment()
    requested_action = "Request a site-specific utility capacity study."
    grid_screening = json.loads(record.grid_screening_json)
    grid_screening["recommended_next_actions"] = [
        requested_action,
        "Request the utility to review connection permissions.",
        "Review the conflicting Station A records with the utility.",
    ]
    grid_screening["findings"][0]["next_action"] = requested_action
    grid_screening["findings"].append({
        "code": "review_conflicting_asset_records",
        "title": "Conflicting asset observations",
        "outcome": "context_only",
        "summary": "The registered asset snapshot retains conflicting source observations.",
        "source_information": [{
            "source_type": "registered_grid_asset",
            "source_name": "Registered Grid Asset Registry",
            "source_record_id": "asset-1",
        }],
        "next_action": "Review the conflicting Station A records with the utility.",
    })
    screening = json.loads(record.screening_result_json)
    screening["recommended_next_steps"] = [requested_action]
    record.grid_screening_json = json.dumps(grid_screening)
    record.screening_result_json = json.dumps(screening)

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    merged = [action for action in report.recommended_next_actions if "capacity study" in action.action.casefold()]
    unrelated = [action for action in report.recommended_next_actions if "connection permissions" in action.action.casefold()]
    supported = [action for action in report.recommended_next_actions if "conflicting station a records" in action.action.casefold()]

    assert len(merged) == 1
    assert merged[0].evidence_ids == []
    assert "general advisory" in (merged[0].rationale or "").casefold()
    assert len(unrelated) == 1
    assert unrelated[0].evidence_ids == []
    assert "general advisory" in (unrelated[0].rationale or "").casefold()
    assert len(supported) == 1
    assert supported[0].evidence_ids == ["grid-asset:asset-1"]


def test_consolidation_keeps_concise_engineering_action_over_longer_generic_wording() -> None:
    record = _complete_assessment()
    concise = "Confirm site feeder capacity with utility."
    generic = "Verify the site's feeder capacity with the utility through a comprehensive engineering review."
    grid_screening = json.loads(record.grid_screening_json)
    grid_screening["recommended_next_actions"] = [generic]
    grid_screening["findings"][0]["next_action"] = generic
    screening = json.loads(record.screening_result_json)
    screening["recommended_next_steps"] = [concise]
    record.grid_screening_json = json.dumps(grid_screening)
    record.screening_result_json = json.dumps(screening)

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    matching = [action for action in report.recommended_next_actions if "feeder capacity" in action.action.casefold()]

    assert len(matching) == 1
    assert matching[0].action == concise
    assert matching[0].evidence_ids == []
    assert "general advisory" in (matching[0].rationale or "").casefold()


def test_limitations_are_deduplicated_within_sections_and_methodology_matches_top_level() -> None:
    record = _complete_assessment()
    grid_screening = json.loads(record.grid_screening_json)
    repeated = "Proximity does not establish connectivity or available capacity."
    section_specific = "A mapped candidate's distance does not demonstrate a usable connection route."
    grid_screening["limitations"] = [repeated, section_specific]
    proximity = json.loads(record.grid_proximity_json)
    proximity["limitations"] = [repeated]
    record.grid_screening_json = json.dumps(grid_screening)
    record.grid_proximity_json = json.dumps(proximity)

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    grid_section = next(section for section in report.sections if section.section_id == "grid_evidence_screening")
    assert section_specific in grid_section.limitations
    assert sum(item.casefold() == repeated.casefold() for item in grid_section.limitations) == 1
    methodology_section = next(section for section in report.sections if section.section_id == "methodology_and_limitations")
    assert report.methodology_and_limitations == methodology_section.limitations
    assert "Site-specific grid feasibility has not been determined." in grid_section.summary
    assert "Site-specific grid feasibility has not been determined." in methodology_section.limitations


def test_facility_profile_coordinate_ranges_are_validated_without_changing_valid_values() -> None:
    profile = FacilityProfile(latitude=-90, longitude=180)
    assert profile.latitude == -90
    assert profile.longitude == 180

    for field_name, value in (("latitude", 90.0001), ("latitude", -90.0001), ("longitude", 180.0001), ("longitude", -180.0001)):
        with pytest.raises(ValidationError):
            FacilityProfile(**{field_name: value})


def test_invalid_historical_snapshot_coordinates_are_reported_unavailable() -> None:
    record = _complete_assessment()
    snapshot = json.loads(record.facility_snapshot_json)
    snapshot["profile"]["latitude"] = 91
    record.facility_snapshot_json = json.dumps(snapshot)

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)

    assert report.facility_profile.coverage_status == "unavailable"
    assert report.facility_profile.profile is None
    assert "could not be validated" in report.facility_profile.message


def test_land_context_coverage_distinguishes_inconclusive_failed_unavailable_empty_and_evaluated() -> None:
    def _land_status(statuses: dict[str, str]) -> str:
        land = {
            "analysis_version": "1",
            "summary": {"message": "Descriptive indicators only; no score."},
            "indicators": {
                name: {"status": status, "message": f"{name} is {status}."}
                for name, status in statuses.items()
            },
            "limitations": [],
        }
        report = build_feasibility_report(
            _complete_assessment(land_suitability_json=json.dumps(land)),
            report_generated_at=GENERATED_AT,
        )
        return next(section for section in report.sections if section.section_id == "land_context").coverage_status

    assert _land_status({
        "land_use": "inconclusive",
        "road_proximity": "inconclusive",
        "flood_hazard": "inconclusive",
        "terrain": "inconclusive",
    }) == "insufficient_data"
    assert _land_status({
        "land_use": "lookup_failed",
        "road_proximity": "lookup_failed",
        "flood_hazard": "lookup_failed",
        "terrain": "lookup_failed",
    }) == "failed"
    assert _land_status({
        "land_use": "data_unavailable",
        "road_proximity": "data_unavailable",
        "flood_hazard": "data_unavailable",
        "terrain": "data_unavailable",
    }) == "unavailable"
    assert _land_status({
        "land_use": "no_feature_found",
        "road_proximity": "no_feature_found",
        "flood_hazard": "no_feature_found",
        "terrain": "no_feature_found",
    }) == "successful_empty"
    assert _land_status({
        "land_use": "evaluated",
        "road_proximity": "inconclusive",
        "flood_hazard": "data_unavailable",
        "terrain": "lookup_failed",
    }) == "partially_available"
    assert _land_status({
        "land_use": "evaluated",
        "road_proximity": "no_feature_found",
        "flood_hazard": "evaluated",
        "terrain": "evaluated",
    }) == "available"


def test_timestamps_keep_creation_and_generation_separate_and_label_naive_as_unknown() -> None:
    from datetime import timedelta
    import pytest

    ist = timezone(timedelta(hours=5, minutes=30))
    aware_created = datetime(2026, 10, 31, 14, 30, 0, tzinfo=ist)
    aware_report = build_feasibility_report(
        _complete_assessment(created_at=aware_created),
        report_generated_at=GENERATED_AT,
    )
    aware_json = aware_report.model_dump(mode="json")

    assert aware_report.assessment_created_at == datetime(2026, 10, 31, 9, 0, 0, tzinfo=timezone.utc)
    assert aware_report.assessment_created_at_timezone == "UTC"
    assert aware_report.report_generated_at == GENERATED_AT
    assert aware_report.report_generated_at_timezone == "UTC"
    assert aware_report.assessment_created_at != aware_report.report_generated_at
    assert aware_json["assessment_created_at"].endswith("Z")

    naive_created = datetime(2026, 10, 31, 9, 0, 0)
    naive_report = build_feasibility_report(
        _complete_assessment(created_at=naive_created),
        report_generated_at=GENERATED_AT,
    )
    naive_json = naive_report.model_dump(mode="json")

    assert naive_report.assessment_created_at == naive_created
    assert naive_report.assessment_created_at.tzinfo is None
    assert naive_report.assessment_created_at_timezone == "unknown"
    assert not naive_json["assessment_created_at"].endswith("Z")
    assert "+" not in naive_json["assessment_created_at"]
    assert naive_report.report_generated_at == GENERATED_AT
    assert naive_report.report_generated_at_timezone == "UTC"

    with pytest.raises(ValueError, match="timezone-aware"):
        build_feasibility_report(_complete_assessment(), report_generated_at=datetime(2026, 11, 18, 12, 0))


def test_large_osm_dataset_stays_compact_and_full_records_remain_paginated() -> None:
    from app.services.report import get_osm_evidence_page

    features = [
        {
            "osm_type": "way",
            "osm_id": 1000 + index,
            "name": f"Line Segment {index}",
            "category": "transmission_line" if index % 5 else "substation",
            "power_tag": "line" if index % 5 else "substation",
            "voltage_raw": "110000",
            "voltage_kv": [110],
            "latitude": 12.3 + (index % 100) * 0.001,
            "longitude": 76.6 + (index % 100) * 0.001,
            "distance_m": float(500 + index * 3),
            "distance_basis": "overpass_bbox_center",
            "tags": {
                "power": "line" if index % 5 else "substation",
                "voltage": "110000",
                "operator": "KPTCL",
                "name": f"Line Segment {index}",
            },
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-10-31T09:30:00+00:00",
            "source_name": "OpenStreetMap",
            "source_identifier": f"way/{1000 + index}",
        }
        for index in range(2500)
    ]
    infrastructure = {
        "available": True,
        "lookup_status": "success",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass-api.de/api/interpreter",
        "retrieved_at": "2026-10-31T09:30:00+00:00",
        "source_data_timestamp": "2026-10-31T09:00:00Z",
        "search_radius_m": 15000,
        "features": features,
        "warnings": [],
        "quality_flags": [],
    }
    grid_screening = json.loads(_complete_assessment().grid_screening_json)
    grid_screening["findings"].append({
        "code": "osm_infrastructure_observations",
        "title": "Community-mapped infrastructure observations",
        "outcome": "observed",
        "summary": "2500 OSM power feature(s) were present in the assessment snapshot.",
        "supporting_evidence": [f"way/{1000 + i}" for i in range(2500)],
        "source_information": [
            {"source_type": "openstreetmap", "source_name": "OpenStreetMap via Overpass API", "source_record_id": None}
        ] + [
            {"source_type": "openstreetmap", "source_name": "OpenStreetMap", "source_record_id": f"way/{1000 + i}"}
            for i in range(2500)
        ],
        "quality_explanation": "Community-mapped and unverified.",
        "limitations": ["Not verified."],
        "next_action": "Verify with utility.",
    })
    record = _complete_assessment(
        infrastructure_json=json.dumps(infrastructure),
        grid_screening_json=json.dumps(grid_screening),
    )

    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    serialized = report.model_dump_json()

    assert len(serialized.encode("utf-8")) < 200_000
    assert report.osm_evidence_summary.source_feature_count == 2500
    assert report.osm_evidence_summary.total_records == 2500
    assert report.osm_evidence_summary.included_in_report == 50
    assert report.osm_evidence_summary.omitted_from_report == 2450
    assert report.osm_evidence_summary.default_detail_limit == 50
    osm_in_register = [e for e in report.evidence_register if e.evidence_id.startswith("osm:")]
    assert len(osm_in_register) == 50
    assert report.report_quality.conflicting_evidence_id_count == 0

    custom_report = build_feasibility_report(record, report_generated_at=GENERATED_AT, osm_evidence_limit=10)
    assert custom_report.osm_evidence_summary.included_in_report == 10
    assert custom_report.osm_evidence_summary.omitted_from_report == 2490
    assert custom_report.osm_evidence_summary.default_detail_limit == 10

    tail_page = get_osm_evidence_page(record, offset=2450, limit=50)
    assert tail_page.total == 2500
    assert len(tail_page.records) == 50
    assert tail_page.records[-1].evidence_id == "osm:way/3499"
    assert tail_page.records[-1].details["tags"]["operator"] == "KPTCL"
    assert "Straight-line geodesic distance" in tail_page.records[-1].details["distance_methodology"]


def test_evidence_register_deduplicates_identical_and_surfaces_conflicting_duplicates() -> None:
    from app.services.report import EvidenceRegister

    register = EvidenceRegister()
    first = register.add_evidence(
        "cea:rec-1",
        "source_observation",
        "CEA",
        unit="MU net",
        details={"monthly_energy_requirement_mu": 8941.0},
    )
    identical = register.add_evidence(
        "cea:rec-1",
        "source_observation",
        "CEA",
        unit="MU net",
        details={"monthly_energy_requirement_mu": 8941.0},
    )
    conflict = register.add_evidence(
        "cea:rec-1",
        "source_observation",
        "CEA",
        unit="MU net",
        details={"monthly_energy_requirement_mu": 9100.0},
    )
    identical_after_conflict = register.add_evidence(
        "cea:rec-1",
        "source_observation",
        "CEA",
        unit="MU net",
        details={"monthly_energy_requirement_mu": 8941.0},
    )

    assert first == "cea:rec-1"
    assert identical == "cea:rec-1"
    assert conflict == "cea:rec-1#conflict-2"
    assert identical_after_conflict == "cea:rec-1"
    assert register.exact_duplicate_count == 2
    assert register.conflicts == {"cea:rec-1": ["cea:rec-1", "cea:rec-1#conflict-2"]}
    assert any("Conflicting saved content" in note for note in register.evidence_by_id["cea:rec-1"].quality_notes)
    assert any("Conflicting saved content" in note for note in register.evidence_by_id["cea:rec-1#conflict-2"].quality_notes)


def test_report_surfaces_duplicate_evidence_conflicts_for_cea_and_osm() -> None:
    base = _complete_assessment()
    grid_screening = json.loads(base.grid_screening_json)
    cea_a = _cea_observation("energy", "cea-dup", 8, "MU net")
    cea_a_exact = dict(cea_a)
    cea_a_conflict = dict(cea_a, monthly_energy_requirement_mu=9999.0)
    grid_screening["regional_electricity_context"]["energy_observations"] = [cea_a, cea_a_exact, cea_a_conflict]

    infrastructure = json.loads(base.infrastructure_json)
    feat_a = dict(infrastructure["features"][0])
    feat_exact = dict(feat_a)
    feat_conflict = dict(feat_a, name="Conflicting station name", distance_m=3300.0)
    infrastructure["features"] = [feat_a, feat_exact, feat_conflict]

    record = _complete_assessment(
        grid_screening_json=json.dumps(grid_screening),
        infrastructure_json=json.dumps(infrastructure),
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    evidence_section = next(s for s in report.sections if s.section_id == "evidence_source_register")
    geo_section = next(s for s in report.sections if s.section_id == "geographic_infrastructure")

    assert report.report_quality.exact_duplicates_deduplicated >= 2
    assert report.report_quality.conflicting_evidence_id_count == 2
    assert "cea:cea-dup" in report.report_quality.conflicting_evidence_ids
    assert "cea:cea-dup#conflict-2" in report.report_quality.conflicting_evidence_ids
    assert "osm:way/101" in report.report_quality.conflicting_evidence_ids
    assert "osm:way/101#conflict-2" in report.report_quality.conflicting_evidence_ids
    assert any(f.finding_id.startswith("report-evidence-id-conflict-") for f in evidence_section.findings)
    assert any(f.finding_id == "osm-conflicting-identities" for f in geo_section.findings)
    assert any("cea:cea-dup" in issue.description for issue in report.technical_gaps_and_risks)


def test_real_grid_screening_sources_do_not_trigger_false_evidence_conflicts(db) -> None:
    from app.models.grid_asset import GridAsset, GridAssetObservation
    from app.services.grid_proximity import analyze_grid_proximity
    from app.services.grid_screening import build_grid_screening

    asset = GridAsset(
        id="asset-real-1",
        name="Station Real",
        category="substation",
        state="Karnataka",
        latitude=12.31,
        longitude=76.61,
        voltage_level="220 kV",
        verification_status="conflicting_records",
    )
    db.add(asset)
    db.add_all([
        GridAssetObservation(
            id="obs-real-1",
            asset_id=asset.id,
            source_provider="CEA station list",
            observed_name="Station Real",
            observed_voltage_level="220 kV",
            verification_status="pending_verification",
        ),
        GridAssetObservation(
            id="obs-real-2",
            asset_id=asset.id,
            source_provider="Utility document",
            observed_name="Station Real East",
            observed_voltage_level="110 kV",
            verification_status="authorized_unverified",
        ),
    ])
    db.commit()

    base = _complete_assessment()
    snapshot = json.loads(base.facility_snapshot_json)
    energy = json.loads(base.energy_result_json)
    infrastructure = json.loads(base.infrastructure_json)
    proximity = analyze_grid_proximity(db, 12.3, 76.6, 25.0).model_dump(mode="json")
    real_grid_screening = build_grid_screening(
        db,
        snapshot["profile"],
        energy,
        infrastructure,
        proximity,
    ).model_dump(mode="json")

    record = _complete_assessment(
        grid_proximity_json=json.dumps(proximity),
        grid_screening_json=json.dumps(real_grid_screening),
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)

    assert report.report_quality.conflicting_evidence_id_count == 0
    assert report.report_quality.conflicting_evidence_ids == []
    grid_section = next(s for s in report.sections if s.section_id == "grid_evidence_screening")
    proximity_finding = next(f for f in grid_section.findings if f.finding_id == "grid-screening-registered_asset_proximity")
    assert "grid-observation:obs-real-1" in proximity_finding.evidence_ids
    assert "grid-observation:obs-real-2" in proximity_finding.evidence_ids
    assert not any(e.evidence_id == "grid-asset:obs-real-1" for e in report.evidence_register)


def test_legacy_assessment_does_not_reconstruct_facility_or_later_snapshots() -> None:
    record = _complete_assessment(
        facility_snapshot_json=None,
        land_suitability_json=None,
        grid_proximity_json=None,
        grid_screening_json=None,
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    by_id = {section.section_id: section for section in report.sections}

    assert report.facility_profile.coverage_status == "not_recorded"
    assert report.facility_profile.profile is None
    assert "current facility record is not used" in report.facility_profile.message
    assert by_id["land_context"].coverage_status == "not_recorded"
    assert by_id["grid_evidence_screening"].coverage_status == "not_evaluated"
    assert "not recorded" in by_id["grid_evidence_screening"].findings[0].statement.lower()
    assert not any(item.source_name == "Current Facility" for item in report.evidence_register)


def test_report_builder_does_not_retrieve_sources_or_repeat_assessment_calculations(monkeypatch) -> None:
    def fail_if_called(*args, **kwargs):
        raise AssertionError("Report building must use persisted assessment snapshots only.")

    monkeypatch.setattr("app.services.assessment.OverpassClient", fail_if_called)
    monkeypatch.setattr("app.services.assessment.EnergyAtlasClient", fail_if_called)
    monkeypatch.setattr("app.services.assessment.estimate_energy", fail_if_called)
    monkeypatch.setattr("app.services.assessment.analyze_grid_proximity", fail_if_called)
    monkeypatch.setattr("app.services.assessment.analyze_land_suitability", fail_if_called)
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)

    assert report.report_schema_version == "1.1"
    assert report.determination == "Site-specific grid feasibility has not been determined."
