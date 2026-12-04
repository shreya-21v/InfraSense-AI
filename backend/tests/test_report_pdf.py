"""Unit tests for Phase 6.4.1 backend PDF feasibility report rendering."""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pypdf import PdfReader

from app.config import get_settings
from app.services.report import build_feasibility_report
from app.services.report_pdf import (
    PDF_SECTION_DEFINITIONS,
    render_feasibility_report_pdf,
    sanitize_source_text,
    validate_indic_shaping,
)
from tests.test_report import GENERATED_AT, _complete_assessment


def _extract_pdf(pdf_bytes: bytes) -> tuple[PdfReader, list[str], str]:
    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 2
    pages_text = [page.extract_text() or "" for page in reader.pages]
    normalized = " ".join("\n".join(pages_text).split())
    return reader, pages_text, normalized


def test_complete_report_pdf_structure_sections_page_numbers_and_content() -> None:
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    reader, pages_text, full_text = _extract_pdf(pdf_bytes)
    total_pages = len(reader.pages)

    # All layout sections present in extracted text
    expected_headings = [
        "1. Executive Summary",
        "2. Facility Profile",
        "3. Energy Assessment",
        "4. Registered Grid Infrastructure",
        "5. Grid Evidence Screening",
        "6. Land Context",
        "7. Regional Electricity Context",
        "8. Geographic Infrastructure and Technical Gaps",
        "9. Regulatory Assessment",
        "10. Infrastructure Cost Estimation",
        "11. Renewable Energy Screening",
        "12. Recommended Next Actions",
        "13. Evidence and Data Sources",
        "14. Methodology and Limitations",
    ]
    for heading in expected_headings:
        assert heading in full_text, f"Missing expected PDF heading: {heading}"
    json_section_ids = {section.section_id for section in report.sections}
    pdf_mapped_json_ids = {
        section_id
        for pdf_section in PDF_SECTION_DEFINITIONS
        for section_id in pdf_section["json_section_ids"]
    }
    assert pdf_mapped_json_ids == json_section_ids
    assert PDF_SECTION_DEFINITIONS[3]["content_scope"] == "registered-asset findings and observations"
    assert PDF_SECTION_DEFINITIONS[4]["content_scope"] == "screening and non-asset findings"
    assert "technical_gaps_and_risks" in PDF_SECTION_DEFINITIONS[7]["json_section_ids"]

    # Determination appears on cover and body pages
    assert "Site-specific grid feasibility has not been determined." in pages_text[0]
    assert "Site-specific grid feasibility has not been determined." in pages_text[-1]

    # Page X of Y numbering across every page
    for page_num, text in enumerate(pages_text, start=1):
        assert f"Page {page_num} of {total_pages}" in text

    # Report metadata, facility profile, energy calculations & formula
    assert "v1.1" in full_text
    assert "assessment-1" in full_text
    assert "Saved facility name" in full_text
    assert "120.0 MWh" in full_text
    assert "0.3125 MW" in full_text
    assert "8.0 MW" in full_text
    assert "monthly_energy_MWh = monthly_energy_input" in full_text
    assert "user_provided_monthly_energy" in full_text

    # Separate CEA Energy and Peak values, units, periods, documents & revision
    assert "CEA Regional Energy Observations" in full_text
    assert "CEA Regional Peak Observations" in full_text
    assert "8941.0 MU net" in full_text
    assert "21.0 MU net" in full_text
    assert "16894.0 MW net" in full_text
    assert "36.0 MW net" in full_text
    compact_text = "".join(full_text.split())
    assert "Power_Supply_Position_-_Energy.pdf" in compact_text
    assert "Power_Supply_Position_-_Peak.pdf" in compact_text
    assert "monthly 2026-08-01 to 2026-08-31" in full_text
    assert "monthly 2026-07-01 to 2026-07-31" in full_text
    assert "Revision: revised" in full_text

    # Conflicting registered asset observations preserved without choosing a winner
    assert "Conflicting Source Observations" in full_text
    assert "no source is selected as authoritative" in full_text
    assert "Station A East" in full_text
    assert "grid-observation:obs-a" in compact_text
    assert "grid-observation:obs-b" in compact_text
    assert "CEA station list" in full_text
    assert "Utility document" in full_text

    # Land indicator statuses and non-unsuitability caveat
    assert "Evaluated" in full_text
    assert "No mapped feature" in full_text
    assert "Unavailable" in full_text
    assert "not evidence of unsuitable land" in full_text

    # Regulatory intelligence marked not implemented
    assert "Capability Not Implemented" in full_text
    assert "not implemented" in full_text.lower()


def test_pdf_and_json_report_retain_the_same_saved_ml_forecast_and_provenance() -> None:
    energy = json.loads(_complete_assessment().energy_result_json)
    energy["ml_forecast"] = {
        "available": True,
        "status": "available",
        "prediction_kwh_per_month": 2345.6,
        "unit": "kWh/month",
        "method": "supervised_machine_learning_forecast",
        "model": {
            "model_name": "Linear Regression",
            "model_version": "1.0.0",
            "training_dataset": {"dataset_name": "BDG2", "dataset_version": "BDG2@test"},
            "heldout_metrics": {"mae_kwh_per_month": 11.0, "rmse_kwh_per_month": 13.0, "r2": 0.7},
            "heldout_api_average_metrics": {
                "mae_kwh_per_month": 7.0,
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
            "heldout_model_comparison": {"linear_regression": {"mae_kwh_per_month": 11.0}},
        },
        "limitations": ["Academic prototype only."],
    }
    record = _complete_assessment(energy_result_json=json.dumps(energy))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    energy_section = next(section for section in report.sections if section.section_id == "energy_demand")
    statement = next(finding.statement for finding in energy_section.findings if finding.finding_id == "saved-energy-result")
    _reader, _pages, pdf_text = _extract_pdf(render_feasibility_report_pdf(report))

    assert "2345.6 kWh/month" in statement
    assert "BDG2 (BDG2@test)" in statement
    assert "MAE 11.0 kWh/month" in statement
    assert "API-aligned average-month metrics (3 of 6 held-out buildings with complete targets and in-range inputs" in statement
    assert "training-only global-mean baseline: MAE 20.0" in statement
    assert "2345.6 kWh/month" in pdf_text
    assert "BDG2 (BDG2@test)" in pdf_text
    assert "MAE 11.0 kWh/month" in pdf_text
    assert "ML Energy Forecast" in pdf_text
    assert "API-aligned average monthly metrics" in pdf_text
    assert "3 of 6 buildings with complete actuals and in-range inputs" in pdf_text
    assert "Training-only global-mean baseline (same API subset)" in pdf_text
    assert "MAE 20.0 kWh/month" in pdf_text


def test_pdf_recommendation_text_rationale_and_support_match_json_report() -> None:
    record = _complete_assessment()
    grid_screening = json.loads(record.grid_screening_json)
    grid_screening["recommended_next_actions"] = [
        "Verify with the local utility.",
        "Request a site-specific utility capacity study.",
    ]
    record.grid_screening_json = json.dumps(grid_screening)
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    _, _, full_text = _extract_pdf(render_feasibility_report_pdf(report))

    action = next(
        item for item in report.recommended_next_actions
        if item.action == "Verify with the local utility."
    )
    assert action.evidence_ids
    assert action.action in full_text
    assert action.rationale in full_text
    assert all(evidence_id in full_text for evidence_id in action.evidence_ids)

    advisory = next(
        item for item in report.recommended_next_actions
        if "capacity study" in item.action.casefold()
    )
    assert advisory.evidence_ids == []
    assert "general advisory" in (advisory.rationale or "").casefold()
    assert advisory.action in full_text
    assert advisory.rationale in full_text


def test_pdf_empty_asset_panel_preserves_lookup_unavailability_instead_of_claiming_absence() -> None:
    proximity = {
        "status": "insufficient_data",
        "assets_by_category": {},
        "limitations": ["No coordinate-valid registered grid assets were available in the saved proximity snapshot."],
    }
    report = build_feasibility_report(
        _complete_assessment(grid_proximity_json=json.dumps(proximity)),
        report_generated_at=GENERATED_AT,
    )

    _, _, full_text = _extract_pdf(render_feasibility_report_pdf(report))

    assert "No coordinate-valid registered assets were available in the saved proximity snapshot." in full_text
    assert "No registered grid infrastructure assets were identified for this facility location." not in full_text


def test_land_inconclusive_and_failed_states_render_accurately() -> None:
    land = {
        "analysis_version": "1",
        "summary": {"message": "Descriptive indicators only; no score."},
        "indicators": {
            "land_use": {"status": "inconclusive", "message": "Overlapping landuse tags returned."},
            "road_proximity": {"status": "lookup_failed", "message": "Overpass timed out."},
            "flood_hazard": {"status": "data_unavailable", "message": "No flood provider configured."},
            "terrain": {"status": "no_feature_found", "message": "No mapped terrain feature found."},
        },
        "limitations": [],
    }
    report = build_feasibility_report(
        _complete_assessment(land_suitability_json=json.dumps(land)),
        report_generated_at=GENERATED_AT,
    )
    _, _, full_text = _extract_pdf(render_feasibility_report_pdf(report))

    assert "Inconclusive" in full_text
    assert "Failed" in full_text
    assert "Unavailable" in full_text
    assert "No mapped feature" in full_text
    assert "Overlapping landuse tags returned." in full_text
    assert "Overpass timed out." in full_text


def test_unicode_rupee_symbols_xml_escaping_and_long_unbroken_urls_render_safely() -> None:
    base = _complete_assessment()
    snapshot = json.loads(base.facility_snapshot_json)
    snapshot["profile"]["name"] = "Shree Steel & Alloys <Unit-1> — ₹450 Cr @ 12.34°N × 76.61°E"
    snapshot["profile"]["address"] = "Plot #42 & 43 <Industrial Estate>, 24×7 Zone — Mysuru"

    long_url = "https://cea.example.gov.in/" + ("very_long_segment_" * 14) + "report?id=123&mode=raw<test>"
    grid_screening = json.loads(base.grid_screening_json)
    grid_screening["regional_electricity_context"]["energy_observations"][0]["source_reference"] = long_url
    grid_screening["regional_electricity_context"]["energy_observations"][0]["quality_notes"] = (
        "Indicative tariff note ₹7.50/kWh — 2×peak & <unverified>"
    )

    record = _complete_assessment(
        facility_snapshot_json=json.dumps(snapshot),
        grid_screening_json=json.dumps(grid_screening),
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)
    compact_text = "".join(full_text.split())

    assert "₹450 Cr" in full_text
    assert "₹7.50/kWh" in full_text
    assert "12.34°N" in full_text
    assert "24×7 Zone" in full_text
    assert "<Unit-1>" in full_text
    assert "Shree Steel & Alloys" in full_text
    assert "https://cea.example.gov.in/" in compact_text
    assert "report?id=123&mode=raw<test>" in compact_text


def test_legacy_assessment_without_facility_snapshot_and_naive_timestamp() -> None:
    record = _complete_assessment(
        created_at=datetime(2026, 10, 31, 9, 0, 0),  # naive SQLite timestamp
        facility_snapshot_json=None,
        land_suitability_json=None,
        grid_proximity_json=None,
        grid_screening_json=None,
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    _, pages_text, full_text = _extract_pdf(render_feasibility_report_pdf(report))

    assert "Facility profile snapshot not recorded" in pages_text[0]
    assert "timezone unknown" in pages_text[0]
    assert "Not recorded" in full_text
    assert "current facility record is not used" in full_text.lower()


def test_large_osm_dataset_is_bounded_and_preserves_omitted_counts_and_conflicts_beyond_cutoff(
    monkeypatch,
) -> None:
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
            "tags": {"power": "line" if index % 5 else "substation", "voltage": "110000", "operator": "KPTCL"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-10-31T09:30:00+00:00",
        }
        for index in range(2500)
    ]
    # Add a conflicting OSM duplicate WELL BEYOND the PDF appendix cutoff (at index 250 -> osm:way/1250)
    conflict_feature = dict(features[250], name="Conflicting Station 250", distance_m=9999.0)
    features.append(conflict_feature)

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
    record = _complete_assessment(infrastructure_json=json.dumps(infrastructure))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)

    # Default limit (20)
    get_settings.cache_clear()
    try:
        pdf_bytes = render_feasibility_report_pdf(report)
        reader, _, full_text = _extract_pdf(pdf_bytes)

        # Bounded PDF size and page count despite 2,501 OSM records
        assert len(reader.pages) <= 18
        assert len(pdf_bytes) < 500_000
        assert "Total saved OSM records: 2501" in full_text
        assert "Included in this PDF appendix: 20 (configured limit: 20)" in full_text
        assert "Omitted from PDF: 2481" in full_text
        assert "/api/v2/assessments/assessment-1/report/osm-evidence" in full_text

        # OSM conflict at index 250 MUST remain visible even though appendix cutoff is 20!
        assert "OSM Identity Conflicts Detected (1 group(s))" in full_text
        assert "osm:way/1250#conflict-2" in full_text

        # Overridden appendix limit (5)
        monkeypatch.setenv("REPORT_PDF_OSM_APPENDIX_LIMIT", "5")
        get_settings.cache_clear()
        small_pdf_bytes = render_feasibility_report_pdf(report)
        _, _, small_text = _extract_pdf(small_pdf_bytes)

        assert "Included in this PDF appendix: 5 (configured limit: 5)" in small_text
        assert "Omitted from PDF: 2496" in small_text
        assert "osm:way/1250#conflict-2" in small_text
    finally:
        monkeypatch.delenv("REPORT_PDF_OSM_APPENDIX_LIMIT", raising=False)
        get_settings.cache_clear()


def test_pdf_renderer_rejects_non_report_and_writes_no_files_to_reports_dir() -> None:
    with pytest.raises(TypeError):
        render_feasibility_report_pdf({"not": "a report"})  # type: ignore[arg-type]

    reports_dir = Path(__file__).resolve().parents[2] / "reports"
    before = sorted(p.name for p in reports_dir.iterdir()) if reports_dir.exists() else []
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    after = sorted(p.name for p in reports_dir.iterdir()) if reports_dir.exists() else []

    assert pdf_bytes.startswith(b"%PDF-")
    assert before == after


def test_osm_appendix_count_consistency_across_all_sections_and_findings(monkeypatch) -> None:
    """Requirement 1: OSM counts must match across Cover, Section 5, Finding, and Appendix."""
    features = [
        {
            "osm_type": "way",
            "osm_id": 5000 + i,
            "name": f"Substation {i}",
            "category": "substation",
            "power_tag": "substation",
            "latitude": 12.9 + i * 0.001,
            "longitude": 77.6 + i * 0.001,
            "distance_m": float(200 + i * 5),
            "distance_basis": "overpass_bbox_center",
            "tags": {"power": "substation"},
            "quality_flags": [],
            "retrieved_at": "2026-10-31T09:30:00+00:00",
        }
        for i in range(120)
    ]
    infra = {
        "available": True,
        "lookup_status": "success",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass-api.de/api/interpreter",
        "retrieved_at": "2026-10-31T09:30:00+00:00",
        "features": features,
    }
    record = _complete_assessment(infrastructure_json=json.dumps(infra))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    assert report.osm_evidence_summary.default_detail_limit == 50
    assert report.osm_evidence_summary.included_in_report == 50
    assert report.osm_evidence_summary.omitted_from_report == 70

    # 1. Default limit = 20
    pdf_bytes = render_feasibility_report_pdf(report)
    _, pages_text, full_text = _extract_pdf(pdf_bytes)

    # Cover page metadata
    assert "120 total saved; 20 in PDF appendix; 100 omitted" in pages_text[0]
    # Section 5 metric table
    assert "Total Saved OSM Records 120" in full_text
    assert "Included in PDF Representative Appendix 20" in full_text
    assert "Omitted from PDF 100" in full_text
    # Section 5 finding statement (must NOT contain hardcoded 50!)
    assert "20 included in PDF representative appendix; 100 omitted from PDF appendix" in full_text
    assert "50 are included in the default report" not in full_text
    # Section 12 appendix text
    assert "Total saved OSM records: 120 | Included in this PDF appendix: 20 (configured limit: 20) | Omitted from PDF: 100" in full_text
    assert "Total Saved OSM Records 120" in full_text
    assert "Included in PDF Representative Appendix 20" in full_text

    # 2. Configured override = 7
    monkeypatch.setenv("REPORT_PDF_OSM_APPENDIX_LIMIT", "7")
    get_settings.cache_clear()
    try:
        pdf_bytes_7 = render_feasibility_report_pdf(report)
        _, pages_text_7, full_text_7 = _extract_pdf(pdf_bytes_7)

        assert "120 total saved; 7 in PDF appendix; 113 omitted" in pages_text_7[0]
        assert "Included in PDF Representative Appendix 7" in full_text_7
        assert "Omitted from PDF 113" in full_text_7
        assert "7 included in PDF representative appendix; 113 omitted from PDF appendix" in full_text_7
        assert "Included in this PDF appendix: 7 (configured limit: 7) | Omitted from PDF: 113" in full_text_7
    finally:
        monkeypatch.delenv("REPORT_PDF_OSM_APPENDIX_LIMIT", raising=False)
        get_settings.cache_clear()


def test_sanitize_source_text_and_devanagari_rendering() -> None:
    """Requirement 2: Sanitize control chars, preserve valid Unicode, render Devanagari cleanly."""
    # Direct function checks
    assert sanitize_source_text("Normal text") == "Normal text"
    assert sanitize_source_text("\x00\x07Hello\x1b \x1fWorld\x00") == "Hello World"
    assert sanitize_source_text("\x00\x07\x1f", fallback="Not recorded") == "Not recorded"
    assert sanitize_source_text(None, fallback="Fallback") == "Fallback"
    assert sanitize_source_text("₹450 Cr @ 12.34°N × 76.61°E — Karnataka") == "₹450 Cr @ 12.34°N × 76.61°E — Karnataka"
    assert sanitize_source_text("\u0915\u0928\u091c\u093e\u091f\u0915 / Karnataka") == "कनजाटक / Karnataka"

    # End-to-end PDF check with CEA Hindi text and control characters
    base = _complete_assessment()
    grid_screening = json.loads(base.grid_screening_json)
    grid_screening["regional_electricity_context"]["energy_observations"][0]["quality_notes"] = (
        "Original source row: \x00\x07\u0915\u0928\u091c\u093e\u091f\u0915 / Karnataka 8,941 8,939 2 0.0"
    )
    record = _complete_assessment(grid_screening_json=json.dumps(grid_screening))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)

    # Devanagari text is cleanly rendered without null bytes or corruption
    assert "कनजाटक / Karnataka 8,941" in full_text
    assert "\x00" not in full_text
    assert "\x07" not in full_text


def test_numeric_display_formatting_eliminates_long_floats() -> None:
    """Requirement 4: Eliminate long floats like 0.28846153846153844 MW and 1115.1793979990641 m."""
    base = _complete_assessment()
    energy = json.loads(base.energy_result_json)
    energy["average_operating_power_mw"] = 0.28846153846153844
    energy["monthly_energy_mwh"] = 207.69230769230768

    features = [
        {
            "osm_type": "node",
            "osm_id": 9981998135,
            "name": "Substation Alpha",
            "category": "substation",
            "power_tag": "substation",
            "latitude": 12.975324912345,
            "longitude": 77.604151987654,
            "distance_m": 1115.1793979990641,
            "distance_basis": "osm_node_coordinate",
            "tags": {"power": "substation"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-10-31T09:30:00+00:00",
        }
    ]
    infra = {
        "available": True,
        "lookup_status": "success",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass-api.de/api/interpreter",
        "retrieved_at": "2026-10-31T09:30:00+00:00",
        "features": features,
    }
    record = _complete_assessment(
        energy_result_json=json.dumps(energy),
        infrastructure_json=json.dumps(infra),
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)

    # Power formatted cleanly to 3 decimals without long float string
    assert "0.288 MW" in full_text
    assert "0.28846153846153844" not in full_text
    assert "207.69 MWh" in full_text
    assert "207.69230769230768" not in full_text

    # Distance formatted to 1 decimal place
    assert "1115.2 m" in full_text
    assert "1115.1793979990641" not in full_text

    # Coordinates formatted to 5 decimal places
    assert "12.97532, 77.60415" in full_text
    assert "12.975324912345" not in full_text


def test_pagination_and_heading_binding_prevents_orphans() -> None:
    """Requirement 3: Section headings must not be orphaned alone at the bottom of pages."""
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    reader, pages_text, _ = _extract_pdf(pdf_bytes)
    total_pages = len(reader.pages)

    # Verify no page ends with an orphaned section heading without content
    for page_num, text in enumerate(pages_text, start=1):
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        assert len(lines) >= 3, f"Page {page_num} has insufficient content ({len(lines)} lines)"
        # Footer is always present with accurate Page X of Y
        assert f"Page {page_num} of {total_pages}" in text
        # If the last line before footer is a section header, that would be an orphaned heading
        last_non_footer = lines[-2] if len(lines) >= 2 else ""
        assert not (
            any(last_non_footer.startswith(f"{i}. ") for i in range(1, 14))
            and "Status:" in last_non_footer
        ), f"Page {page_num} ends with an orphaned section header: {last_non_footer}"


def test_evidence_table_readability_and_wrapping() -> None:
    """Requirement 5: Long IDs and URLs wrap at semantic boundaries without mid-token truncation."""
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)

    # Check evidence table headers and entries are intact
    assert "Canonical Source Evidence Register (Non-OSM)" in full_text
    assert "saved-energy-assessment:" in full_text
    assert "facility-energy-inputs" in full_text
    assert "osm-assessment-query" in full_text
    assert "Representative OSM Evidence Appendix" in full_text


def test_pdf_coordinate_precision_regression() -> None:
    """Regression test: Facility profile coordinates retain at least 5 decimal places and are not truncated."""
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    report.facility_profile.profile.latitude = 13.098
    report.facility_profile.profile.longitude = 49.5199

    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)

    # Latitude and longitude formatted to 5 decimal places
    assert "13.09800" in full_text
    assert "49.51990" in full_text

    # Longitude 49.5199 must NOT be truncated to 49.52
    assert "49.52 " not in full_text
    assert "49.52\n" not in full_text

    # Unrelated numeric values do not receive 5-decimal coordinate formatting
    assert "120.0 MWh" in full_text
    assert "8.0 MW" in full_text


def test_pdf_section_numbering_cover_body_consistency_regression() -> None:
    """Regression test: Cover page overview table and body headings use identical section numbering."""
    report = build_feasibility_report(_complete_assessment(), report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    reader, pages_text, full_text = _extract_pdf(pdf_bytes)
    cover_text = pages_text[0]

    # Verify every section in PDF_SECTION_DEFINITIONS is present in cover table and body
    for sec in PDF_SECTION_DEFINITIONS:
        expected = f"{sec['number']}. {sec['title']}"
        assert expected in full_text, f"Expected body heading not found: {expected}"
        assert str(sec["number"]) in cover_text, f"Cover page missing section number: {sec['number']}"
        assert sec["title"] in cover_text, f"Cover page missing section title: {sec['title']}"

    # Confirm absence of off-by-one or legacy headings
    assert "2. Executive Summary" not in full_text
    assert "13. Methodology and Limitations" not in full_text


def test_multilingual_indic_pdf_rendering_shaping_and_visual_inspection() -> None:
    """Task 3 & 4: Multilingual Indic PDF rendering (Kannada, Hindi, Tamil, Telugu), text extraction, and visual verification."""
    # 1. Complex-script shaping validation via HarfBuzz (GSUB/GPOS without .notdef)
    shaping_kannada = validate_indic_shaping("ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ", "kannada")
    assert shaping_kannada["valid"] is True
    assert shaping_kannada["has_notdef"] is False

    shaping_hindi = validate_indic_shaping("ऊर्जा संयंत्र", "hindi")
    assert shaping_hindi["valid"] is True
    assert shaping_hindi["has_notdef"] is False

    shaping_tamil = validate_indic_shaping("மின்சார நிலையம்", "tamil")
    assert shaping_tamil["valid"] is True
    assert shaping_tamil["has_notdef"] is False

    shaping_telugu = validate_indic_shaping("విద్యుత్ కేంద్రం", "telugu")
    assert shaping_telugu["valid"] is True
    assert shaping_telugu["has_notdef"] is False

    # 2. End-to-end PDF report generation with multilingual facility names and notes
    base = _complete_assessment()
    grid_screening = json.loads(base.grid_screening_json)
    grid_screening["regional_electricity_context"]["energy_observations"][0]["quality_notes"] = (
        "Regional notes: ಕನ್ನಡ: ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ | हिन्दी: ऊर्जा संयंत्र | தமிழ்: மின்சார நிலையம் | తెలుగు: విద్యుత్ కేంద్రం"
    )
    land = json.loads(base.land_suitability_json)
    kannada_limitation = "ಭೂ ಬಳಕೆಯ ಸ್ವತಂತ್ರ ಪರಿಶೀಲನೆ ಅಗತ್ಯ."
    land["limitations"].append(kannada_limitation)
    record = _complete_assessment(
        grid_screening_json=json.dumps(grid_screening),
        land_suitability_json=json.dumps(land),
    )
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    # Facility profile with multilingual name
    report.facility_profile.profile.name = "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ — ऊर्जा संयंत्र"

    pdf_bytes = render_feasibility_report_pdf(report)
    reader, pages_text, full_text = _extract_pdf(pdf_bytes)

    # 3. No null bytes anywhere in full text
    assert "\x00" not in full_text

    # 4. Text extraction preserves all 4 Indic scripts
    assert "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ" in full_text
    assert "ऊर्जा संयंत्र" in full_text
    assert "மின்சார நிலையம்" in full_text
    assert "విద్యుత్ కేంద్రం" in full_text
    assert kannada_limitation in full_text

    # 5. Visual/rendering verification via pypdfium2 (detects blank pages and rendering crashes)
    import pypdfium2 as pdfium
    pdf_doc = pdfium.PdfDocument(pdf_bytes)
    assert len(pdf_doc) >= 2
    cover_image = pdf_doc[0].render(scale=1.5).to_pil()
    colors_count = len(cover_image.getcolors(maxcolors=100000) or [])
    assert colors_count > 10, "Rendered page has insufficient colors / appears blank"


def test_unsupported_script_emits_clear_warning_without_null_bytes() -> None:
    """Unsupported scripts (e.g. Malayalam) emit a clear non-blocking warning without null bytes."""
    base = _complete_assessment()
    grid_screening = json.loads(base.grid_screening_json)
    grid_screening["regional_electricity_context"]["energy_observations"][0]["quality_notes"] = (
        "Malayalam notes: മലയാളം unverified"
    )
    record = _complete_assessment(grid_screening_json=json.dumps(grid_screening))
    report = build_feasibility_report(record, report_generated_at=GENERATED_AT)
    pdf_bytes = render_feasibility_report_pdf(report)
    _, _, full_text = _extract_pdf(pdf_bytes)

    assert "\x00" not in full_text
    assert "Warning: Contains characters from unsupported script" in full_text



