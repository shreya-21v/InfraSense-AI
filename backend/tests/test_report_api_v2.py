import io
import json
import re
from datetime import datetime, timezone

import httpx
import pypdf
import pytest
from fastapi import HTTPException

from app.api.routes import assessments as assessments_routes
from app.api.routes.assessments import (
    _safe_pdf_filename,
    get_report,
    get_unified_report,
    get_unified_report_osm_evidence,
    get_unified_report_pdf,
    router,
)
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.schemas.report import FeasibilityReport, OSMEvidencePage


REPORT_SECTIONS = [
    "executive_summary",
    "facility_profile",
    "energy_demand",
    "infrastructure_cost_estimation",
    "renewable_energy_screening",
    "geographic_infrastructure",
    "land_context",
    "grid_evidence_screening",
    "regional_electricity_context",
    "regulatory_intelligence",
    "technical_gaps_and_risks",
    "recommended_next_actions",
    "evidence_source_register",
    "methodology_and_limitations",
]


def _observation(metric: str, record_id: str, period_month: int, unit: str) -> dict:
    start = f"2026-{period_month:02d}-01"
    end = f"2026-{period_month:02d}-28"
    return {
        "id": record_id,
        "geography_type": "state",
        "geography_name": "Karnataka",
        "parent_region": "Southern Region",
        "metric_type": metric,
        "reporting_month": period_month,
        "reporting_year": 2026,
        "reporting_period_start": start,
        "reporting_period_end": end,
        "cumulative_period_start": "2026-04-01",
        "cumulative_period_end": end,
        "unit": unit,
        "revision_status": "revised",
        "source_provider": "CEA",
        "source_document_name": f"Power_Supply_Position_-_{metric.title()}.pdf",
        "source_reference": f"https://cea.example/{metric}.pdf",
        "source_publication_date": "2026-09-20",
        "source_reporting_month": "August 2026",
        "source_vintage": "2026-08-revised",
        "retrieved_at": "2026-11-01T10:00:00+00:00",
        "quality_notes": "Regional context; not local capacity.",
    }


def _seed_assessment(db, *, legacy: bool = False) -> Assessment:
    facility_id = "report-api-facility"
    facility = Facility(
        id=facility_id,
        name="Current facility row",
        facility_type="manufacturing",
        latitude=12.3,
        longitude=76.6,
        state="Karnataka",
        city="Mysuru",
    )
    db.add(facility)
    db.flush()

    created_at = datetime(2026, 11, 17, 10, 30, tzinfo=timezone.utc)
    energy = {
        "available": True,
        "monthly_energy_mwh": 120,
        "peak_demand_mw": 8,
        "limitations": ["User-declared values are not independently verified."],
    }
    infrastructure = {
        "available": True,
        "lookup_status": "success",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass-api.de/api/interpreter",
        "retrieved_at": "2026-11-01T10:00:00+00:00",
        "source_data_timestamp": "2026-11-01T09:55:00+00:00",
        "distance_basis_note": "Straight-line geodesic distance to the Overpass bounding-box center.",
        "features": [{
            "osm_type": "way",
            "osm_id": 54321,
            "name": "Mapped station candidate",
            "category": "substation",
            "power_tag": "substation",
            "voltage_raw": "110000",
            "voltage_kv": [110],
            "latitude": 12.31,
            "longitude": 76.61,
            "distance_m": 2200,
            "tags": {"power": "substation", "voltage": "110000"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-11-01T10:00:00+00:00",
        }],
        "warnings": [],
        "quality_flags": [],
    }
    grid_screening = {
        "schema_version": "1.0",
        "status": "partially_evaluated",
        "evaluated_at": "2026-11-01T10:05:00+00:00",
        "determination": "Site-specific grid feasibility has not been determined.",
        "regional_electricity_context": {
            "status": "available",
            "requested_state": "Karnataka",
            "matched_state": "Karnataka",
            "energy_observations": [_observation("energy", "cea-energy-1", 8, "MU net")],
            "peak_observations": [_observation("peak", "cea-peak-1", 7, "MW net")],
            "quality_note": "Saved CEA periods are preserved separately.",
        },
        "osm_infrastructure_observations": {
            "status": "available",
            "source_name": "OpenStreetMap via Overpass API",
            "data_classification": "community_mapped_unverified",
            "retrieved_at": "2026-11-01T10:00:00+00:00",
        },
        "findings": [],
        "missing_information": [],
        "limitations": [],
        "recommended_next_actions": [],
    }
    proximity = {
        "status": "evaluated",
        "search_radius_km": 25,
        "total_assets": 1,
        "assets_by_category": {"substation": [{
            "asset_id": "asset-conflict-1",
            "name": "Conflicting station record",
            "category": "substation",
            "distance_km": 4.8,
            "verification_status": "conflicting_records",
            "observation_conflict_detected": True,
            "data_quality_notes": ["Source names differ."],
            "source_observations": [{
                "id": "observation-a",
                "source_provider": "Utility document",
                "source_reference": "https://utility.example/report.pdf",
                "retrieved_at": "2026-10-30T10:00:00+00:00",
                "observed_name": "Station East",
                "verification_status": "authorized_unverified",
                "data_quality_notes": [],
            }],
        }]},
        "limitations": ["Proximity does not establish connectivity or available capacity."],
    }
    facility_snapshot = {
        "schema_version": "1.0",
        "captured_at": "2026-11-01T09:00:00+00:00",
        "profile": {
            "id": facility_id,
            "name": "Saved facility name",
            "facility_type": "manufacturing",
            "state": "Karnataka",
            "city": "Mysuru",
            "latitude": 12.3,
            "longitude": 76.6,
            "known_monthly_energy": 120,
            "known_monthly_energy_unit": "MWh",
        },
    }

    record = Assessment(
        id="assessment-report-api",
        facility_id=facility_id,
        created_at=created_at,
        search_radius_m=15000,
        energy_result_json=json.dumps(energy),
        screening_result_json=json.dumps({"category": "insufficient_data"}),
        infrastructure_json=json.dumps(infrastructure),
        grid_context_json=json.dumps({"available": False}),
        land_suitability_json=json.dumps({
            "analysis_version": "1",
            "summary": {"message": "Saved descriptive land context."},
            "indicators": {"flood_hazard": {"status": "data_unavailable", "message": "No provider configured."}},
            "limitations": [],
        }),
        grid_proximity_json=json.dumps(proximity),
        grid_screening_json=json.dumps(grid_screening),
        facility_snapshot_json=None if legacy else json.dumps(facility_snapshot),
    )
    if legacy:
        record.land_suitability_json = None
        record.grid_proximity_json = None
        record.grid_screening_json = None
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def test_v2_report_returns_typed_complete_report_and_saved_evidence(db) -> None:
    record = _seed_assessment(db)

    report = get_unified_report(record.id, db)
    validated = FeasibilityReport.model_validate(report.model_dump(mode="json"))
    sections = {section.section_id: section for section in validated.sections}

    assert validated.assessment_id == record.id
    assert validated.assessment_created_at.replace(tzinfo=None) == record.created_at.replace(tzinfo=None)
    assert validated.assessment_created_at_timezone == "unknown"
    assert validated.report_generated_at.tzinfo is not None
    assert validated.report_generated_at_timezone == "UTC"
    assert list(sections) == REPORT_SECTIONS
    assert validated.report_schema_version == "1.1"
    assert validated.determination == "Site-specific grid feasibility has not been determined."
    assert validated.facility_profile.profile.name == "Saved facility name"
    assert sections["regulatory_intelligence"].coverage_status == "not_implemented"

    cea = sections["regional_electricity_context"].findings
    energy_finding = next(item for item in cea if item.finding_id == "cea-energy-cea-energy-1")
    peak_finding = next(item for item in cea if item.finding_id == "cea-peak-cea-peak-1")
    assert energy_finding.unit == "MU net"
    assert energy_finding.revision_status == "revised"
    assert energy_finding.source_reference == "https://cea.example/energy.pdf"
    assert "monthly 2026-08-01" in energy_finding.reporting_period_or_vintage
    assert peak_finding.unit == "MW net"
    assert peak_finding.source_reference == "https://cea.example/peak.pdf"
    assert "monthly 2026-07-01" in peak_finding.reporting_period_or_vintage

    osm = next(item for item in sections["geographic_infrastructure"].findings if item.finding_id == "osm-feature-summary")
    assert osm.verification_status == "community_mapped_unverified"
    assert "osm:way/54321" in osm.evidence_ids
    osm_evidence = next(item for item in validated.evidence_register if item.evidence_id == "osm:way/54321")
    assert osm_evidence.details["name"] == "Mapped station candidate"
    assert osm_evidence.details["tags"]["power"] == "substation"
    assert validated.osm_evidence_summary.total_records == 1
    assert validated.osm_evidence_summary.included_in_report == 1
    assert validated.osm_evidence_summary.detail_endpoint == f"/api/v2/assessments/{record.id}/report/osm-evidence"

    conflict = next(item for item in sections["grid_evidence_screening"].findings if item.finding_id == "registered-asset-asset-conflict-1")
    assert conflict.verification_status == "conflicting_records"
    assert "Conflicting observations are present" in conflict.statement

    registered_route = next(route for route in router.routes if route.path == "/api/v2/assessments/{assessment_id}/report")
    assert registered_route.response_model is FeasibilityReport
    osm_route = next(route for route in router.routes if route.path == "/api/v2/assessments/{assessment_id}/report/osm-evidence")
    assert osm_route.response_model is OSMEvidencePage


def test_v2_report_osm_evidence_endpoint_paginates_full_saved_snapshot(db) -> None:
    record = _seed_assessment(db)
    infrastructure = json.loads(record.infrastructure_json)
    infrastructure["features"] = [
        {
            "osm_type": "way",
            "osm_id": 70000 + index,
            "name": f"Candidate {index}",
            "category": "substation",
            "power_tag": "substation",
            "latitude": 12.31,
            "longitude": 76.61,
            "distance_m": float(1000 + index * 10),
            "tags": {"power": "substation", "name": f"Candidate {index}"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-11-01T10:00:00+00:00",
        }
        for index in range(120)
    ]
    record.infrastructure_json = json.dumps(infrastructure)
    db.commit()
    db.refresh(record)

    compact_report = get_unified_report(record.id, db, osm_limit=15)
    assert compact_report.osm_evidence_summary.total_records == 120
    assert compact_report.osm_evidence_summary.included_in_report == 15
    assert compact_report.osm_evidence_summary.omitted_from_report == 105
    assert compact_report.osm_evidence_summary.default_detail_limit == 15

    page_one = get_unified_report_osm_evidence(record.id, offset=0, limit=50, db=db)
    page_three = get_unified_report_osm_evidence(record.id, offset=100, limit=50, db=db)

    assert page_one.total == 120
    assert len(page_one.records) == 50
    assert page_one.records[0].evidence_id == "osm:way/70000"
    assert page_three.total == 120
    assert len(page_three.records) == 20
    assert page_three.records[-1].evidence_id == "osm:way/70119"


def test_v2_report_returns_404_for_missing_assessment(db) -> None:
    with pytest.raises(HTTPException) as error:
        get_unified_report("missing-assessment", db)

    assert error.value.status_code == 404
    assert error.value.detail == "Assessment not found."

    with pytest.raises(HTTPException) as osm_error:
        get_unified_report_osm_evidence("missing-assessment", db=db)

    assert osm_error.value.status_code == 404
    assert osm_error.value.detail == "Assessment not found."


def test_v2_report_does_not_load_live_facility(db, monkeypatch) -> None:
    record = _seed_assessment(db)
    original_get = db.get

    def assessment_only_get(entity, identity, **kwargs):
        assert entity is Assessment, "The unified report route must not load a live Facility."
        return original_get(entity, identity, **kwargs)

    monkeypatch.setattr(db, "get", assessment_only_get)

    report = get_unified_report(record.id, db)

    assert report.assessment_id == record.id
    assert report.facility_profile.profile.name == "Saved facility name"


def test_v2_report_keeps_legacy_missing_snapshot_states_explicit(db) -> None:
    record = _seed_assessment(db, legacy=True)

    report = get_unified_report(record.id, db)
    sections = {section.section_id: section for section in report.sections}

    assert report.facility_profile.coverage_status == "not_recorded"
    assert report.facility_profile.profile is None
    assert "not used to reconstruct historical values" in report.facility_profile.message.lower()
    assert sections["grid_evidence_screening"].coverage_status == "not_evaluated"
    assert sections["land_context"].coverage_status == "not_recorded"
    assert sections["regional_electricity_context"].coverage_status == "unavailable"
    # The legacy OSM snapshot is still present in infrastructure_json; it remains available.
    assert sections["geographic_infrastructure"].coverage_status == "available"
    assert sections["regional_electricity_context"].missing_information
    assert sections["regulatory_intelligence"].coverage_status == "not_implemented"
    assert not any(evidence.evidence_id.startswith("cea:") for evidence in report.evidence_register)
    assert any(
        finding.finding_id == "registered-assets-unavailable"
        for finding in sections["grid_evidence_screening"].findings
    )


def test_legacy_report_endpoint_keeps_its_existing_shape(db) -> None:
    record = _seed_assessment(db)

    legacy = get_report(record.id, db)

    assert legacy["report_format"] == "json"
    assert isinstance(legacy["limitations"], list)
    assert legacy["id"] == record.id
    assert {"facility", "facility_snapshot", "energy", "infrastructure", "grid_context", "screening"}.issubset(legacy)
    assert "report_schema_version" not in legacy


def _seed_many_osm_features(db, count: int = 140) -> Assessment:
    record = _seed_assessment(db)
    infrastructure = json.loads(record.infrastructure_json)
    infrastructure["features"] = [
        {
            "osm_type": "way",
            "osm_id": 70000 + index,
            "name": f"Candidate {index}",
            "category": "substation",
            "power_tag": "substation",
            "latitude": 12.31,
            "longitude": 76.61,
            "distance_m": float(1000 + index * 10),
            "tags": {"power": "substation", "name": f"Candidate {index}"},
            "quality_flags": ["community_mapped_feature"],
            "retrieved_at": "2026-11-01T10:00:00+00:00",
        }
        for index in range(count)
    ]
    record.infrastructure_json = json.dumps(infrastructure)
    db.commit()
    db.refresh(record)
    return record


def test_http_osm_pagination_respects_default_and_overridden_page_limits(client, db, monkeypatch) -> None:
    from app.config import get_settings

    record = _seed_many_osm_features(db, count=140)
    base_url = f"/api/v2/assessments/{record.id}/report/osm-evidence"

    # Default maximum of 100 accepted; 101 rejected with 422; invalid offset/lower bound rejected with 422
    get_settings.cache_clear()
    try:
        res_default_max = client.get(f"{base_url}?offset=0&limit=100")
        assert res_default_max.status_code == 200
        body = OSMEvidencePage.model_validate(res_default_max.json())
        assert body.total == 140
        assert len(body.records) == 100

        assert client.get(f"{base_url}?offset=0&limit=101").status_code == 422
        assert client.get(f"{base_url}?offset=0&limit=0").status_code == 422
        assert client.get(f"{base_url}?offset=-1&limit=10").status_code == 422

        # Configured maximum below 100 (25) accepted; > 25 returns 422 (NOT 500); < 25 succeeds
        monkeypatch.setenv("REPORT_OSM_PAGE_LIMIT", "25")
        get_settings.cache_clear()

        res_exact = client.get(f"{base_url}?offset=0&limit=25")
        assert res_exact.status_code == 200
        assert len(OSMEvidencePage.model_validate(res_exact.json()).records) == 25

        res_under = client.get(f"{base_url}?offset=25&limit=10")
        assert res_under.status_code == 200
        under_body = OSMEvidencePage.model_validate(res_under.json())
        assert len(under_body.records) == 10
        assert under_body.records[0].evidence_id == "osm:way/70025"

        res_omitted_limit = client.get(base_url)
        assert res_omitted_limit.status_code == 200
        assert OSMEvidencePage.model_validate(res_omitted_limit.json()).limit == 25

        res_over = client.get(f"{base_url}?offset=0&limit=26")
        assert res_over.status_code == 422
        assert "between 1 and 25" in res_over.json()["detail"]

        res_way_over = client.get(f"{base_url}?offset=0&limit=50")
        assert res_way_over.status_code == 422

        assert client.get(f"{base_url}?offset=-5&limit=10").status_code == 422
        assert client.get(f"{base_url}?offset=0&limit=0").status_code == 422

        # Configured maximum above 100 (120) accepted; 121 returns 422
        monkeypatch.setenv("REPORT_OSM_PAGE_LIMIT", "120")
        get_settings.cache_clear()

        res_higher = client.get(f"{base_url}?offset=0&limit=120")
        assert res_higher.status_code == 200
        assert len(OSMEvidencePage.model_validate(res_higher.json()).records) == 120
        assert client.get(f"{base_url}?offset=0&limit=121").status_code == 422
    finally:
        monkeypatch.delenv("REPORT_OSM_PAGE_LIMIT", raising=False)
        get_settings.cache_clear()


def test_http_osm_evidence_deep_navigation_lookup_returns_containing_page(client, db) -> None:
    record = _seed_many_osm_features(db, count=140)
    base_url = f"/api/v2/assessments/{record.id}/report/osm-evidence"

    # Record at index 115 with page limit 25 belongs to page starting at offset 100 (indices 100..124)
    res_found = client.get(f"{base_url}?limit=25&evidence_id=osm:way/70115")
    assert res_found.status_code == 200
    page = OSMEvidencePage.model_validate(res_found.json())
    assert page.total == 140
    assert page.offset == 100
    assert page.limit == 25
    assert len(page.records) == 25
    assert any(item.evidence_id == "osm:way/70115" for item in page.records)

    # Record on page 1 (index 3) returns offset 0
    res_first = client.get(f"{base_url}?limit=25&evidence_id=osm:way/70003")
    assert res_first.status_code == 200
    first_page = OSMEvidencePage.model_validate(res_first.json())
    assert first_page.offset == 0
    assert any(item.evidence_id == "osm:way/70003" for item in first_page.records)

    # Missing evidence ID returns 200 with empty records and accurate total
    res_missing = client.get(f"{base_url}?limit=25&evidence_id=osm:way/999999")
    assert res_missing.status_code == 200
    missing_page = OSMEvidencePage.model_validate(res_missing.json())
    assert missing_page.total == 140
    assert missing_page.records == []


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def test_v2_report_pdf_endpoint_returns_valid_pdf_download(client, db) -> None:
    record = _seed_assessment(db)

    res = client.get(f"/api/v2/assessments/{record.id}/report/pdf")

    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.headers["content-disposition"] == (
        f'attachment; filename="infrasense-feasibility-report-{record.id}.pdf"'
    )
    assert res.content.startswith(b"%PDF-")

    reader = pypdf.PdfReader(io.BytesIO(res.content))
    assert len(reader.pages) >= 2
    full_text = " ".join(_extract_pdf_text(res.content).split())
    assert "Saved facility name" in full_text
    assert "Current facility row" not in full_text
    assert "Site-specific grid feasibility has not been determined." in full_text
    assert "Mapped station candidate" in full_text

    pdf_route = next(
        route for route in router.routes if route.path == "/api/v2/assessments/{assessment_id}/report/pdf"
    )
    assert pdf_route.name == "get_unified_report_pdf"


def test_v2_report_pdf_endpoint_returns_404_when_missing(client, db) -> None:
    res = client.get("/api/v2/assessments/missing-assessment/report/pdf")
    assert res.status_code == 404
    assert res.json()["detail"] == "Assessment not found."

    with pytest.raises(HTTPException) as error:
        get_unified_report_pdf("missing-assessment", db=db)

    assert error.value.status_code == 404
    assert error.value.detail == "Assessment not found."


def test_v2_report_pdf_calls_renderer_with_built_report_from_snapshot(client, db, monkeypatch) -> None:
    record = _seed_many_osm_features(db, count=140)
    real_builder = assessments_routes.build_feasibility_report
    real_renderer = assessments_routes.render_feasibility_report_pdf
    captured: dict[str, object] = {}

    def spy_builder(assessment: Assessment, *args, **kwargs) -> FeasibilityReport:
        built = real_builder(assessment, *args, **kwargs)
        captured["built_assessment_id"] = assessment.id
        captured["built_report"] = built
        return built

    def spy_renderer(report: FeasibilityReport) -> bytes:
        captured["rendered_report"] = report
        return real_renderer(report)

    monkeypatch.setattr(assessments_routes, "build_feasibility_report", spy_builder)
    monkeypatch.setattr(assessments_routes, "render_feasibility_report_pdf", spy_renderer)

    res = client.get(f"/api/v2/assessments/{record.id}/report/pdf")

    assert res.status_code == 200
    assert res.content.startswith(b"%PDF-")
    assert captured["built_assessment_id"] == record.id
    assert captured["rendered_report"] is captured["built_report"]
    built_report = captured["built_report"]
    assert isinstance(built_report, FeasibilityReport)
    assert built_report.report_schema_version == "1.1"
    assert built_report.osm_evidence_summary.total_records == 140
    assert built_report.executive_summary.determination == (
        "Site-specific grid feasibility has not been determined."
    )


def test_v2_report_pdf_legacy_assessment_keeps_not_recorded_explicit(client, db) -> None:
    record = _seed_assessment(db, legacy=True)

    res = client.get(f"/api/v2/assessments/{record.id}/report/pdf")

    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")

    normalized = " ".join(_extract_pdf_text(res.content).lower().split())
    assert "not recorded" in normalized
    assert "not used to reconstruct historical values" in normalized
    assert "current facility row" not in normalized


def test_v2_report_pdf_does_not_load_live_facility(db, monkeypatch) -> None:
    record = _seed_assessment(db)
    live_facility = db.get(Facility, record.facility_id)
    assert live_facility is not None
    live_facility.name = "Mutated Live Facility Name"
    db.commit()

    original_get = db.get

    def assessment_only_get(entity, identity, **kwargs):
        assert entity is Assessment, "The PDF report route must not load a live Facility."
        return original_get(entity, identity, **kwargs)

    monkeypatch.setattr(db, "get", assessment_only_get)

    response = get_unified_report_pdf(record.id, db=db)

    assert response.media_type == "application/pdf"
    assert response.body.startswith(b"%PDF-")
    text = _extract_pdf_text(response.body)
    assert "Saved facility name" in text
    assert "Mutated Live Facility Name" not in text


def test_v2_report_pdf_makes_no_external_http_requests(client, db, monkeypatch) -> None:
    record = _seed_assessment(db)

    def fail_external_request(self, request):
        raise AssertionError(f"Unexpected external HTTP request: {request.method} {request.url}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail_external_request)

    res = client.get(f"/api/v2/assessments/{record.id}/report/pdf")

    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")


def test_v2_report_pdf_sanitizes_unusual_and_long_assessment_ids(client, db) -> None:
    safe_pattern = re.compile(r"^infrasense-feasibility-report-[a-zA-Z0-9_\-]{1,64}\.pdf$")
    candidates = [
        "../../../etc/passwd",
        'evil-id\r\nX-Injected: yes"',
        "semi;colon name/with\\slashes",
        "...",
        "",
        "a" * 150,
    ]
    for raw_id in candidates:
        filename = _safe_pdf_filename(raw_id)
        assert safe_pattern.match(filename), f"Unsafe filename produced: {filename!r}"
        for forbidden in ("\r", "\n", '"', "/", "\\", ";", ".."):
            assert forbidden not in filename

    # Verify direct route response headers with CRLF / quote characters in stored ID
    record = _seed_assessment(db)
    malicious_id = 'bad-id\r\nX-Injected: evil"../' + ("z" * 80)
    malicious_record = Assessment(
        id=malicious_id,
        facility_id=record.facility_id,
        created_at=record.created_at,
        search_radius_m=record.search_radius_m,
        energy_result_json=record.energy_result_json,
        screening_result_json=record.screening_result_json,
        infrastructure_json=record.infrastructure_json,
        grid_context_json=record.grid_context_json,
        land_suitability_json=record.land_suitability_json,
        grid_proximity_json=record.grid_proximity_json,
        grid_screening_json=record.grid_screening_json,
        facility_snapshot_json=record.facility_snapshot_json,
    )
    db.add(malicious_record)

    # Verify HTTP call with long, semicolon/quote-containing ID
    long_unusual_id = 'long;id_"test"_' + ("x" * 90)
    long_record = Assessment(
        id=long_unusual_id,
        facility_id=record.facility_id,
        created_at=record.created_at,
        search_radius_m=record.search_radius_m,
        energy_result_json=record.energy_result_json,
        screening_result_json=record.screening_result_json,
        infrastructure_json=record.infrastructure_json,
        grid_context_json=record.grid_context_json,
        land_suitability_json=record.land_suitability_json,
        grid_proximity_json=record.grid_proximity_json,
        grid_screening_json=record.grid_screening_json,
        facility_snapshot_json=record.facility_snapshot_json,
    )
    db.add(long_record)
    db.commit()

    direct_response = get_unified_report_pdf(malicious_id, db=db)
    direct_cd = direct_response.headers["content-disposition"]
    assert direct_cd.startswith('attachment; filename="') and direct_cd.endswith('"')
    assert "x-injected" not in {k.lower() for k in direct_response.headers.keys()}
    assert "\r" not in direct_cd and "\n" not in direct_cd
    direct_filename = direct_cd.removeprefix('attachment; filename="').removesuffix('"')
    assert safe_pattern.match(direct_filename)

    http_res = client.get(f"/api/v2/assessments/{long_unusual_id}/report/pdf")
    assert http_res.status_code == 200
    assert http_res.headers["content-type"] == "application/pdf"
    http_cd = http_res.headers["content-disposition"]
    assert http_cd.startswith('attachment; filename="') and http_cd.endswith('"')
    http_filename = http_cd.removeprefix('attachment; filename="').removesuffix('"')
    assert safe_pattern.match(http_filename)


def test_v2_json_and_legacy_json_report_endpoints_unchanged_after_pdf_route(client, db) -> None:
    record = _seed_assessment(db)

    v2_json_res = client.get(f"/api/v2/assessments/{record.id}/report")
    legacy_json_res = client.get(f"/api/assessments/{record.id}/report")
    pdf_res = client.get(f"/api/v2/assessments/{record.id}/report/pdf")

    assert v2_json_res.status_code == 200
    parsed_v2 = FeasibilityReport.model_validate(v2_json_res.json())
    assert parsed_v2.report_schema_version == "1.1"
    assert parsed_v2.assessment_id == record.id

    assert legacy_json_res.status_code == 200
    legacy_body = legacy_json_res.json()
    assert legacy_body["report_format"] == "json"
    assert "report_schema_version" not in legacy_body
    assert legacy_body["id"] == record.id

    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

