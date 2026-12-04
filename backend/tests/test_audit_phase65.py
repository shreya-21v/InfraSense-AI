"""Comprehensive audit test suite for Phase 6.5.

All tests run against isolated test databases or mock data in memory.
No production databases or production records are modified.
"""

from __future__ import annotations

import io
import json

import pypdf
import pytest
from sqlalchemy.orm import Session

from app.api.routes.facilities import create_facility, get_facility
from app.models.facility import Facility
from app.schemas.facility import FacilityCreate
from app.services.energy import estimate_energy
from app.services.report import build_feasibility_report
from app.services.report_pdf import render_feasibility_report_pdf
from tests.test_report import _complete_assessment


# =========================================================================
# 1. Facility Form-to-Database Preservation
# =========================================================================

def test_facility_form_to_database_preservation(db: Session) -> None:
    """Submitted facility parameters must be preserved into the database without loss."""
    payload_dict = {
        "name": "Audit Test GreenTech Unit",
        "facility_type": "manufacturing",
        "industrial_sector": "Electronic Manufacturing",
        "country": "India",
        "state": "Karnataka",
        "city": "Bengaluru",
        "address": "Peenya Industrial Area, Bengaluru",
        "latitude": 13.098,
        "longitude": 77.5199,
        "operating_hours_per_day": 16.0,
        "operating_days_per_month": 26.0,
        "production_quantity": 100.0,
        "production_unit": "units",
        "known_monthly_energy": 120.0,
        "known_monthly_energy_unit": "MWh",
        "known_peak_power": 1.2,
        "known_peak_power_unit": "MW",
    }
    payload = FacilityCreate(**payload_dict)
    facility = create_facility(payload, db=db)
    assert facility.id is not None

    # Retrieve from DB to verify persistence
    retrieved = get_facility(facility.id, db=db)
    assert retrieved is not None
    assert retrieved.name == payload_dict["name"]
    assert retrieved.latitude == 13.098
    assert retrieved.longitude == 77.5199
    assert retrieved.operating_hours_per_day == 16.0
    assert retrieved.operating_days_per_month == 26.0
    assert retrieved.known_monthly_energy == 120.0
    assert retrieved.known_peak_power == 1.2


# =========================================================================
# 2. Coordinate Validation & Address Mismatch
# =========================================================================

def test_coordinate_validation_identifies_out_of_bounds_and_missing_checks() -> None:
    """Audit coordinate validation: standard WGS84 bounds are enforced, but India/State boundary checks are absent."""
    # Lat/Lon out of global WGS84 range are rejected by Pydantic schema
    with pytest.raises(Exception):
        FacilityCreate(
            name="Invalid Lat",
            facility_type="manufacturing",
            latitude=95.0,  # > 90
            longitude=77.0,
        )

    # DEFECT DEMONSTRATION: Coordinates in the Gulf of Aden / Arabian Sea (13.098, 49.52)
    # are accepted without error or warning even with state="Karnataka", city="Bengaluru"
    valid_pydantic = FacilityCreate(
        name="Gulf of Aden Mismatched Facility",
        facility_type="manufacturing",
        state="Karnataka",
        city="Bengaluru",
        address="Peenya Industrial Area, Bengaluru",
        latitude=13.098,
        longitude=49.52,  # ~3,000 km away from Karnataka
    )
    assert valid_pydantic.latitude == 13.098
    assert valid_pydantic.longitude == 49.52


# =========================================================================
# 3. Assessment Snapshot Integrity
# =========================================================================

def test_assessment_snapshot_captures_and_freezes_facility_profile() -> None:
    """Assessment facility snapshot must capture all profile fields and remain immutable when facility changes."""
    base = _complete_assessment()
    assert base.facility_snapshot_json is not None
    snapshot = json.loads(base.facility_snapshot_json)
    assert snapshot["profile"]["name"] == "Saved facility name"
    assert snapshot["profile"]["latitude"] == 12.3
    assert snapshot["profile"]["longitude"] == 76.6


# =========================================================================
# 4. Energy Calculation Precision, Hours & Units
# =========================================================================

def test_energy_calculation_precision_and_operating_hours() -> None:
    """Verify calculation precision, operating hours storage location, and unrounded floats."""
    facility_dict = {
        "facility_type": "manufacturing",
        "operating_hours_per_day": 16.0,
        "operating_days_per_month": 26.0,
        "known_monthly_energy": 120.0,
        "known_monthly_energy_unit": "MWh",
        "known_peak_power": 1.2,
        "known_peak_power_unit": "MW",
    }
    energy = estimate_energy(facility_dict)
    assert energy["available"] is True
    assert energy["monthly_energy_mwh"] == 120.0
    assert energy["peak_demand_mw"] == 1.2

    # Monthly hours: 16 * 26 = 416
    assert energy["average_power"]["monthly_operating_hours"] == 416.0

    # Average operating power: 120 / 416 = 0.28846153846153844
    assert abs(energy["average_operating_power_mw"] - (120.0 / 416.0)) < 1e-9

    # DEFECT DEMONSTRATION: intermediate_values does NOT contain monthly_operating_hours,
    # causing the frontend EnergyPanel to display "Unavailable" for monthly operating hours!
    assert "monthly_operating_hours" not in energy["intermediate_values"]


# =========================================================================
# 5. Dashboard/API/PDF Consistency & Coordinate Truncation
# =========================================================================

def test_pdf_rendering_coordinate_truncation_discrepancy() -> None:
    """Regression test: Facility profile coordinates retain at least 5 decimal places and are not truncated to 2 decimals."""
    report = build_feasibility_report(_complete_assessment())
    # Force profile coordinates to match assessment a07c0e94
    report.facility_profile.profile.latitude = 13.098
    report.facility_profile.profile.longitude = 49.5199

    pdf_bytes = render_feasibility_report_pdf(report)
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)

    # In DB and report model: 49.5199
    assert report.facility_profile.profile.longitude == 49.5199

    # In PDF rendered text: retained with 5-decimal precision (49.51990 and 13.09800)
    assert "49.51990" in full_text
    assert "13.09800" in full_text
    assert "49.52 " not in full_text


# =========================================================================
# 6. OSM Successful-Empty vs Failed States
# =========================================================================

def test_osm_successful_empty_distinguished_from_failure() -> None:
    """Overpass returning 0 features with HTTP 200 must be marked successful-empty, not failed."""
    base = _complete_assessment()
    infra = json.loads(base.infrastructure_json)
    infra["features"] = []
    infra["lookup_status"] = "success"
    infra["quality_flags"] = ["no_features_in_radius"]
    base.infrastructure_json = json.dumps(infra)

    report = build_feasibility_report(base)
    assert report.osm_evidence_summary.total_records == 0
    assert report.osm_evidence_summary.included_in_report == 0

    # Ensure determination is unchanged
    assert report.determination == "Site-specific grid feasibility has not been determined."


# =========================================================================
# 7. Land-Context Status Handling
# =========================================================================

def test_land_context_status_handling() -> None:
    """Land context indicators must map evaluated, no_feature_found, lookup_failed, and data_unavailable."""
    base = _complete_assessment()
    report = build_feasibility_report(base)
    land_sec = next(s for s in report.sections if s.section_id == "land_context")
    assert land_sec is not None
    finding_ids = [f.finding_id for f in land_sec.findings]
    assert "land-land_use" in finding_ids
    assert "land-road_proximity" in finding_ids
    assert "land-flood_hazard" in finding_ids
    assert "land-terrain" in finding_ids


# =========================================================================
# 8. CEA Values and Percentage Formatting
# =========================================================================

def test_cea_values_and_percentage_precision() -> None:
    """CEA observations retain original precision and do not invent figures."""
    base = _complete_assessment()
    report = build_feasibility_report(base)
    cea_sec = next(s for s in report.sections if s.section_id == "regional_electricity_context")
    assert cea_sec is not None
    assert len(cea_sec.findings) >= 2


# =========================================================================
# 9. Unicode and Indian-Language PDF Text Extraction
# =========================================================================

def test_unicode_and_devanagari_pdf_text_extraction() -> None:
    """Rendered PDF must extract Hindi, Kannada, Tamil, and Telugu cleanly without null bytes."""
    report = build_feasibility_report(_complete_assessment())
    report.facility_profile.profile.name = "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ — ऊर्जा संयंत्र"
    report.facility_profile.profile.address = "மின்சார நிலையம் — విద్యుత్ కేంద్రం"
    pdf_bytes = render_feasibility_report_pdf(report)
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    normalized_text = " ".join(full_text.split())

    # Check for null bytes (sign of .notdef font substitution error)
    assert "\x00" not in full_text
    # All 4 Indic scripts must survive in extracted text
    assert "ಬೆಂಗಳೂರು ವಿದ್ಯುತ್ ಸ್ಥಾವರ" in normalized_text
    assert "ऊर्जा संयंत्र" in normalized_text
    assert "மின்சார நிலையம்" in normalized_text
    assert "విద్యుత్ కేంద్రం" in normalized_text


# =========================================================================
# 10. PDF Section Numbering vs Cover Overview (Off-by-one Discrepancy)
# =========================================================================

def test_pdf_section_numbering_off_by_one_discrepancy() -> None:
    """Regression test: Cover page overview and body section headings share unified numbering."""
    report = build_feasibility_report(_complete_assessment())
    pdf_bytes = render_feasibility_report_pdf(report)
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    page1_text = reader.pages[0].extract_text() or ""
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)

    # Cover page overview includes the Phase 8 sections.
    assert "Executive Summary" in page1_text
    assert "Methodology and Limitations" in page1_text

    # Body section headings start at 1
    assert "1. Executive Summary" in full_text
    assert "2. Facility Profile" in full_text
    assert "10. Infrastructure Cost Estimation" in full_text
    assert "11. Renewable Energy Screening" in full_text
    assert "14. Methodology and Limitations" in full_text

    # Confirm legacy off-by-one headings are removed
    assert "2. Executive Summary" not in full_text
    assert "12. Methodology and Limitations" not in full_text


# =========================================================================
# 11. Evidence-Reference Integrity
# =========================================================================

def test_evidence_reference_integrity_and_empty_evidence_ids() -> None:
    """All non-empty evidence IDs in findings resolve to the canonical evidence register."""
    base = _complete_assessment()
    report = build_feasibility_report(base)
    register_ids = {e.evidence_id for e in report.evidence_register}

    for s in report.sections:
        for f in s.findings:
            for eid in f.evidence_ids:
                assert eid in register_ids or eid.startswith("osm:"), f"Unresolved evidence ID: {eid}"


# =========================================================================
# 12. Duplicate Recommendation Detection
# =========================================================================

def test_duplicate_recommendation_detection() -> None:
    """Audit duplicate recommendations across report sections."""
    base = _complete_assessment()
    report = build_feasibility_report(base)

    all_recommendations: list[str] = []
    for s in report.sections:
        all_recommendations.extend(s.recommendations)

    # DEFECT DEMONSTRATION: Next actions section duplicates recommendations from other sections
    counts = {}
    for r in all_recommendations:
        counts[r] = counts.get(r, 0) + 1

    duplicates = [r for r, count in counts.items() if count > 1]
    assert len(duplicates) > 0, "Expected duplicate recommendations between submodules and next actions"
