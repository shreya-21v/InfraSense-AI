import json

import pytest
from pydantic import ValidationError

from app.models.assessment import Assessment
from app.schemas.phase8 import CostRateAssumption, InfrastructureCostInput, SolarScreenInput
from app.services.infrastructure_cost import estimate_infrastructure_cost
from app.services.renewable import screen_renewables
from app.services.report import build_feasibility_report


def test_cost_components_and_explicit_contingency_calculate_inr() -> None:
    result = estimate_infrastructure_cost({
        "rates": [{
                "component": "line_extension", "quantity": 2.5, "unit": "km", "rate_unit": "km", "rate_inr": 9020000,
            "rate_basis": "sourced_benchmark", "source_name": "CEA Concept Paper",
            "source_document": "Concept Paper on Insulated Cross Arm", "source_url": "https://cea.nic.in/example.pdf",
            "publication_or_effective_date": "May 2021", "geographic_applicability": "India; scenario design only",
            "scope_note": "Illustrative only if line scope matches the 110 kV D/C scenario.",
        }], "contingency_percent": 10, "contingency_basis": "User requested 10% scenario allowance",
    })
    assert result["subtotal_inr"] == 22_550_000
    assert result["total_estimated_cost_inr"] == 24_805_000
    assert result["component_costs"][0]["estimate_status"] == "benchmark_based"
    assert result["status"] == "partial_benchmark"
    assert any("connection" in item.lower() for item in result["missing_information"])


def test_cost_rate_provenance_is_required_for_benchmark_and_no_rate_is_unavailable() -> None:
    with pytest.raises(ValidationError):
        CostRateAssumption.model_validate({
            "component": "transformer", "quantity": 1, "unit": "MVA", "rate_unit": "MVA", "rate_inr": 1,
            "rate_basis": "official_rate", "source_name": "CEA", "geographic_applicability": "India", "scope_note": "test",
        })
    result = estimate_infrastructure_cost(None)
    assert result["status"] == "unavailable"
    assert result["total_estimated_cost_inr"] is None


def test_contingency_without_component_is_rejected_and_zero_cost_is_valid() -> None:
    with pytest.raises(ValidationError, match="without at least one cost component"):
        InfrastructureCostInput(contingency_percent=10, contingency_basis="user scenario")
    with pytest.raises(ValidationError, match="without at least one cost component"):
        estimate_infrastructure_cost({"contingency_percent": 10, "contingency_basis": "user scenario"})
    zero = InfrastructureCostInput(rates=[{
        "component": "grid_connection", "quantity": 1, "unit": "connection", "rate_unit": "connection",
        "rate_inr": 0, "rate_basis": "user_assumption", "source_name": "User input",
        "geographic_applicability": "site-specific assumption", "scope_note": "intentionally zero test",
    }])
    result = estimate_infrastructure_cost(zero)
    assert result["subtotal_inr"] == 0
    assert result["total_estimated_cost_inr"] == 0


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_cost_and_solar_schema_rejects_non_finite_numbers(value) -> None:
    cost = {
        "component": "line_extension", "quantity": value, "unit": "km", "rate_unit": "km", "rate_inr": 1,
        "rate_basis": "user_assumption", "source_name": "User assumption",
        "geographic_applicability": "site", "scope_note": "test",
    }
    with pytest.raises(ValidationError):
        CostRateAssumption.model_validate(cost)
    with pytest.raises(ValidationError):
        SolarScreenInput(usable_rooftop_area_sqm=value)


def test_schemas_reject_negative_values_and_contingency_outside_input_policy() -> None:
    with pytest.raises(ValidationError):
        CostRateAssumption.model_validate({
            "component": "line_extension", "quantity": -1, "unit": "km", "rate_unit": "km", "rate_inr": 1,
            "rate_basis": "user_assumption", "source_name": "User assumption",
            "geographic_applicability": "site", "scope_note": "test",
        })
    with pytest.raises(ValidationError):
        InfrastructureCostInput(contingency_percent=100.01, contingency_basis="test")
    with pytest.raises(ValidationError):
        SolarScreenInput(usable_rooftop_area_sqm=-1)
    with pytest.raises(ValidationError):
        SolarScreenInput(capacity_density_kwp_per_sqm=-0.1, capacity_density_basis="test")
    with pytest.raises(ValidationError):
        SolarScreenInput(capacity_density_kwp_per_sqm=1.01, capacity_density_basis="test")
    with pytest.raises(ValidationError):
        SolarScreenInput(annual_yield_kwh_per_kwp=-1, solar_resource_source_name="test")
    with pytest.raises(ValidationError):
        SolarScreenInput(annual_yield_kwh_per_kwp=8760.01, solar_resource_source_name="test")


def test_cost_units_convert_metres_to_kilometres_and_reject_mismatch() -> None:
    converted = CostRateAssumption.model_validate({
        "component": "line_extension", "quantity": 1500, "unit": "m", "rate_unit": "km", "rate_inr": 1000,
        "rate_basis": "user_assumption", "source_name": "User assumption",
        "geographic_applicability": "site", "scope_note": "1500 m at per km rate",
    })
    result = estimate_infrastructure_cost({"rates": [converted.model_dump()]})
    assert result["subtotal_inr"] == 1500
    assert result["component_costs"][0]["quantity_in_rate_units"] == 1.5
    with pytest.raises(ValidationError, match="Incompatible quantity unit"):
        CostRateAssumption.model_validate({
            "component": "transformer", "quantity": 1500, "unit": "m", "rate_unit": "km", "rate_inr": 1,
            "rate_basis": "user_assumption", "source_name": "User assumption",
            "geographic_applicability": "site", "scope_note": "mismatch",
        })


@pytest.mark.parametrize("field", [
    "unit", "rate_unit", "source_name", "source_document", "source_url",
    "publication_or_effective_date", "geographic_applicability", "scope_note",
])
def test_cost_provenance_and_unit_fields_reject_whitespace_only(field: str) -> None:
    payload = {
        "component": "line_extension", "quantity": 1, "unit": "km", "rate_unit": "km", "rate_inr": 1,
        "rate_basis": "sourced_benchmark", "source_name": "CEA", "source_document": "Concept paper",
        "source_url": "https://example.test/source", "publication_or_effective_date": "2021-05",
        "geographic_applicability": "Specified scenario", "scope_note": "Scope is scenario-specific",
    }
    payload[field] = " \t  "
    with pytest.raises(ValidationError, match="non-whitespace"):
        CostRateAssumption.model_validate(payload)


def test_optional_cost_provenance_and_solar_assumption_text_is_trimmed_or_rejected() -> None:
    with pytest.raises(ValidationError, match="non-whitespace"):
        InfrastructureCostInput(contingency_basis="   ")
    with pytest.raises(ValidationError, match="non-whitespace"):
        SolarScreenInput(solar_resource_source_url=" \t ")
    with pytest.raises(ValidationError, match="non-whitespace"):
        SolarScreenInput(capacity_density_basis="  ")
    cost = CostRateAssumption.model_validate({
        "component": "line_extension", "quantity": 1, "unit": " km ", "rate_unit": "km", "rate_inr": 1,
        "rate_basis": "user_assumption", "source_name": "  User scenario  ",
        "geographic_applicability": "  Project site ", "scope_note": "  Planning input  ",
    })
    assert cost.unit == "km"
    assert cost.source_name == "User scenario"
    assert cost.geographic_applicability == "Project site"
    assert cost.scope_note == "Planning input"
    solar = SolarScreenInput(
        capacity_density_kwp_per_sqm=0.1, capacity_density_basis=" Roof layout assumption ",
        annual_yield_kwh_per_kwp=1200, solar_resource_source_name=" User-provided scenario ",
    )
    assert solar.capacity_density_basis == "Roof layout assumption"
    assert solar.solar_resource_source_name == "User-provided scenario"


@pytest.mark.parametrize("payload,expected_capacity,expected_annual", [
    ({"usable_rooftop_area_sqm": 500, "capacity_density_kwp_per_sqm": 0.1, "capacity_density_basis": "test policy"}, 50, None),
    ({"usable_rooftop_area_sqm": 500, "capacity_density_kwp_per_sqm": 0.1, "capacity_density_basis": "test policy", "annual_yield_kwh_per_kwp": 1200, "solar_resource_source_name": "user assumption"}, 50, 60000),
])
def test_solar_capacity_is_independent_of_annual_yield(payload, expected_capacity, expected_annual) -> None:
    result = screen_renewables(payload, 10, facility_type="warehouse", latitude=0, longitude=0)["rooftop_solar"]
    assert result["capacity_kwp"] == expected_capacity
    assert result["generation_annual_kwh"] == expected_annual
    if expected_annual is None:
        assert result["generation_monthly_kwh"] is None
        assert result["demand_offset_percent"] is None
    else:
        assert result["generation_monthly_kwh"] == 5000


def test_solar_partial_inputs_do_not_fabricate_capacity_or_generation() -> None:
    result = screen_renewables({
        "usable_rooftop_area_sqm": 500,
        "annual_yield_kwh_per_kwp": 1200,
        "solar_resource_source_name": "user assumption",
    }, 10, facility_type="warehouse", latitude=None, longitude=None)["rooftop_solar"]
    assert result["capacity_kwp"] is None
    assert result["generation_annual_kwh"] is None
    assert result["demand_offset_percent"] is None


def test_solar_extreme_area_is_rejected_by_documented_input_policy() -> None:
    with pytest.raises(ValidationError, match="less than or equal to 1000000000"):
        SolarScreenInput(usable_rooftop_area_sqm=1e308)


def test_rooftop_capacity_generation_and_demand_offset() -> None:
    result = screen_renewables({
        "usable_rooftop_area_sqm": 1000, "capacity_density_kwp_per_sqm": 0.15,
        "annual_yield_kwh_per_kwp": 1400, "solar_resource_source_name": "User-provided NIWE point scenario",
        "solar_resource_source_url": "https://maps.niwe.res.in/resource_map/map/solar/",
        "solar_resource_geographic_applicability": "Coordinates supplied by user",
        "capacity_density_basis": "User design assumption",
    }, 120, facility_type="manufacturing", latitude=12.3, longitude=76.6)
    solar = result["rooftop_solar"]
    assert solar["capacity_kwp"] == 150
    assert solar["generation_annual_kwh"] == 210000
    assert solar["generation_monthly_kwh"] == 17500
    assert solar["demand_offset_percent"] == pytest.approx(14.5833333)
    assert solar["demand_basis"].endswith("ML forecast excluded")


def test_roof_area_is_not_floor_area_and_missing_inputs_stay_unavailable() -> None:
    result = screen_renewables(None, 2, facility_type="warehouse", latitude=0, longitude=0)
    assert result["available"] is False
    assert result["rooftop_solar"]["capacity_kwp"] is None
    assert any("usable rooftop area" in item for item in result["missing_information"])
    assert result["recommendations"][1]["status"] == "insufficient_data"


def test_solar_input_rejects_unlabeled_yield_and_density() -> None:
    with pytest.raises(ValidationError):
        SolarScreenInput(annual_yield_kwh_per_kwp=1200)
    with pytest.raises(ValidationError):
        SolarScreenInput(capacity_density_kwp_per_sqm=0.1)


def test_api_rejects_sourced_cost_rate_without_provenance(client) -> None:
    response = client.post("/api/assessments", json={
        "facility_id": "missing", "infrastructure_cost": {"rates": [{
            "component": "line_extension", "quantity": 1, "unit": "km", "rate_unit": "km", "rate_inr": 100,
            "rate_basis": "sourced_benchmark", "source_name": "CEA",
            "geographic_applicability": "India", "scope_note": "example",
        }]},
    })
    assert response.status_code == 422


def test_api_rejects_contingency_without_costs_and_non_finite_solar(client) -> None:
    response = client.post("/api/assessments", json={
        "facility_id": "missing", "infrastructure_cost": {
            "contingency_percent": 10, "contingency_basis": "test"
        },
    })
    assert response.status_code == 422
    response = client.post("/api/assessments", content=(
        '{"facility_id":"missing","renewable_screen":{"usable_rooftop_area_sqm":Infinity}}'
    ), headers={"Content-Type": "application/json"})
    assert response.status_code == 422


def test_legacy_snapshot_report_does_not_recalculate_phase8(db) -> None:
    record = Assessment(
        id="phase8-legacy", facility_id="deleted-facility", search_radius_m=1000,
        energy_result_json=json.dumps({"available": False}), screening_result_json=json.dumps({}),
        infrastructure_json=json.dumps({"available": False, "features": []}),
        grid_context_json=json.dumps({"available": False}),
        infrastructure_cost_json=json.dumps({"schema_version": "1.0", "status": "illustrative", "available": True,
            "total_estimated_cost_inr": 123, "component_costs": [], "missing_information": [], "limitations": []}),
        renewable_assessment_json=json.dumps({"schema_version": "1.0", "status": "scenario", "available": True,
            "rooftop_solar": {"capacity_kwp": 10}, "missing_information": [], "limitations": []}),
    )
    db.add(record)
    db.commit()
    report = build_feasibility_report(record)
    assert report.infrastructure_cost["total_estimated_cost_inr"] == 123
    assert report.renewable_assessment["rooftop_solar"]["capacity_kwp"] == 10
    assert {section.section_id for section in report.sections} >= {
        "infrastructure_cost_estimation", "renewable_energy_screening"
    }


def test_typed_phase8_api_returns_saved_results(client, db) -> None:
    record = Assessment(
        id="phase8-api", facility_id="missing-facility", search_radius_m=1000,
        energy_result_json="{}", screening_result_json="{}", infrastructure_json="{}", grid_context_json="{}",
        infrastructure_cost_json=json.dumps(estimate_infrastructure_cost(None)),
        renewable_assessment_json=json.dumps(screen_renewables(None, None, facility_type=None, latitude=None, longitude=None)),
    )
    db.add(record)
    db.commit()
    response = client.get("/api/assessments/phase8-api/phase8")
    assert response.status_code == 200
    payload = response.json()
    assert payload["infrastructure_cost"]["status"] == "unavailable"
    assert payload["renewable_assessment"]["status"] == "unavailable"


def test_phase8_pdf_null_solar_metrics_have_no_attached_units(db) -> None:
    import io

    import pypdf

    from app.services.report_pdf import render_feasibility_report_pdf

    record = Assessment(
        id="phase8-pdf-null", facility_id="missing-facility", search_radius_m=1000,
        energy_result_json="{}", screening_result_json="{}", infrastructure_json="{}", grid_context_json="{}",
        infrastructure_cost_json=json.dumps(estimate_infrastructure_cost(None)),
        renewable_assessment_json=json.dumps(screen_renewables(None, None, facility_type=None, latitude=None, longitude=None)),
    )
    db.add(record)
    db.commit()
    pdf = pypdf.PdfReader(io.BytesIO(render_feasibility_report_pdf(build_feasibility_report(record))))
    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert "Not available kWp" not in text
    assert "Not available kWh/month" not in text
    assert "Not available%" not in text
    assert "Not available" in text


def test_renewable_recommendation_reaches_json_and_pdf_actions_without_new_evidence_ids(db) -> None:
    import io

    import pypdf

    from app.services.report_pdf import render_feasibility_report_pdf

    recommendation_text = "Preserve this rooftop solar recommendation text."
    recommendation = {
        "option": "rooftop_solar", "status": "screened", "message": recommendation_text,
        "rationale": "Capacity follows the entered roof area and density.",
        "provenance": {"resource_source": "NIWE point lookup"},
    }
    record = Assessment(
        id="phase8-actions", facility_id="missing-facility", search_radius_m=1000,
        energy_result_json="{}", screening_result_json=json.dumps({"recommended_next_steps": [recommendation_text]}),
        infrastructure_json=json.dumps({"available": False, "features": []}), grid_context_json="{}",
        infrastructure_cost_json=json.dumps(estimate_infrastructure_cost(None)),
        renewable_assessment_json=json.dumps({
            "schema_version": "1.0", "status": "scenario", "available": True,
            "rooftop_solar": {"capacity_kwp": 25, "resource_provenance": {"source_name": "NIWE point lookup"}},
            "recommendations": [recommendation], "assumptions": [], "missing_information": [], "limitations": [],
        }),
    )
    db.add(record)
    db.commit()
    report = build_feasibility_report(record)
    matches = [item for item in report.recommended_next_actions if item.action == recommendation_text]
    assert len(matches) == 1
    action = matches[0]
    assert "Renewable energy screening" in (action.origin or "")
    assert action.rationale == recommendation["rationale"]
    assert action.evidence_ids == [f"saved-renewable-screen:{record.id}"]
    assert action.provenance["resource_provenance"]["source_name"] == "NIWE point lookup"
    assert report.sections[[s.section_id for s in report.sections].index("renewable_energy_screening")].findings

    pdf = pypdf.PdfReader(io.BytesIO(render_feasibility_report_pdf(report)))
    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert recommendation_text in text
    assert "Renewable energy screening" in text
    assert "Capacity follows the entered roof area and density." in " ".join(text.split())


def test_pdf_cost_breakdown_shows_normalized_units_and_provenance_without_url(db) -> None:
    import io

    import pypdf

    from app.services.report_pdf import render_feasibility_report_pdf

    cost = estimate_infrastructure_cost({
        "rates": [
            {
                "component": "line_extension", "quantity": 2500, "unit": "m", "rate_unit": "km",
                "rate_inr": 9_020_000, "rate_basis": "sourced_benchmark", "source_name": "CEA",
                "source_document": "Concept Paper on Insulated Cross Arm", "source_url": "https://example.test/cea.pdf",
                "publication_or_effective_date": "May 2021", "geographic_applicability": "110 kV D/C scenario",
                "scope_note": "Scenario benchmark; not a utility quotation",
            },
            {
                "component": "connection_bay", "quantity": 1, "unit": "bay", "rate_unit": "bay",
                "rate_inr": 500_000, "rate_basis": "user_assumption", "source_name": "Planner scenario",
                "geographic_applicability": "Proposed site", "scope_note": "Allowance supplied by planner",
            },
        ],
    })
    record = Assessment(
        id="phase8-cost-pdf", facility_id="missing-facility", search_radius_m=1000,
        energy_result_json="{}", screening_result_json="{}", infrastructure_json="{}", grid_context_json="{}",
        infrastructure_cost_json=json.dumps(cost), renewable_assessment_json=json.dumps(
            screen_renewables(None, None, facility_type=None, latitude=None, longitude=None)
        ),
    )
    db.add(record)
    db.commit()
    report = build_feasibility_report(record)
    pdf = pypdf.PdfReader(io.BytesIO(render_feasibility_report_pdf(report)))
    text = " ".join(" ".join(page.extract_text() or "" for page in pdf.pages).split())
    assert "Input: 2,500 m" in text
    assert "Normalized: 2.5 km" in text
    assert "2500 m = 2.5 km" in text
    assert "₹9,020,000 per km" in text
    assert "Scenario benchmark; not a utility quotation" in text
    assert "Sourced benchmark (submitted classification)" in text
    assert "User assumption" in text
    assert "URL: Not recorded" in text
    assert "Allowance supplied by planner" in text
    assert "not independently authenticated" in text
