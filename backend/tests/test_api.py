from fastapi.testclient import TestClient
import io
from pypdf import PdfReader

from app.clients.overpass import OverpassClient
from app.models.assessment import Assessment
from app.models.facility import Facility


class FakeOverpass(OverpassClient):
    def __init__(self) -> None:  # noqa: D401
        pass

    def nearby_power_features(self, latitude: float, longitude: float, radius_m: int) -> dict:
        return {
            "available": True,
            "source_name": "OpenStreetMap via Overpass API",
            "data_classification": "derived",
            "features": [
                {
                    "osm_type": "node",
                    "osm_id": 42,
                    "power_tag": "substation",
                    "name": "Test mapped substation",
                    "voltage_kv": [110],
                    "tags": {"power": "substation", "name": "Test mapped substation", "voltage": "110000"},
                    "latitude": latitude + 0.01,
                    "longitude": longitude,
                    "distance_m": 1200,
                    "distance_type": "straight_line_geodesic",
                    "quality_flags": ["mapped_substation_not_proof_of_connection"],
                }
            ],
            "error": None,
            "quality_summary": {"flags": [], "feature_count": 1},
        }

    def site_land_context(self, latitude: float, longitude: float, road_radius_m: int) -> dict:
        return {
            "available": True,
            "lookup_status": "success",
            "source_name": "OpenStreetMap via Overpass API",
            "source_url": "https://overpass.example/interpreter",
            "source_data_timestamp": "2026-10-31T09:45:00Z",
            "retrieved_at": "2026-10-31T10:00:00+00:00",
            "landuse_areas": [],
            "road_ways": [],
            "diagnostics": None,
            "upstream_remark": None,
        }


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_assessment_flow(client: TestClient, db, monkeypatch) -> None:
    monkeypatch.setattr("app.services.assessment.OverpassClient", FakeOverpass)
    created = client.post(
        "/api/facilities",
        json={
            "name": "Chennai warehouse",
            "facility_type": "warehouse",
            "state": "Tamil Nadu",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "area_value": 1457,
            "area_unit": "sqm",
            "known_monthly_energy": 80,
            "known_monthly_energy_unit": "MWh",
            "monthly_energy_classification": "estimated",
            "operating_hours_per_day": 10,
            "operating_days_per_month": 26,
        },
    )
    assert created.status_code == 201
    facility_id = created.json()["id"]
    assessed = client.post("/api/assessments", json={"facility_id": facility_id})
    assert assessed.status_code == 201
    body = assessed.json()
    assert body["facility_snapshot"]["status"] == "recorded"
    assert body["facility_snapshot"]["captured_at"]
    assert body["facility_snapshot"]["profile"] == body["facility"]
    assert body["facility"]["known_monthly_energy"] == 80
    assert body["facility"]["known_monthly_energy_unit"] == "MWh"
    assert body["facility"]["known_annual_energy"] is None
    assert body["facility"]["known_peak_power"] is None
    assert body["facility"]["production_quantity"] is None
    assert body["energy"]["ml_forecast"]["facility_type"] == "warehouse"
    assert body["energy"]["ml_forecast"]["floor_area_value"] == 1457
    assert body["energy"]["ml_forecast"]["floor_area_unit"] == "sqm"
    assert body["energy"]["ml_forecast"]["floor_area_sqm"] == 1457
    assert body["energy"]["available"] is True
    assert body["energy"]["monthly_energy_mwh"] == 80
    assert body["energy"]["method"] == "user_provided_monthly_energy"
    assert body["energy"]["ml_forecast"]["available"] is True
    saved_ml_forecast = body["energy"]["ml_forecast"]
    assert body["grid_screening"]["schema_version"] == "1.0"
    assert body["grid_screening"]["determination"] == "Site-specific grid feasibility has not been determined."
    assert body["grid_screening"]["osm_infrastructure_observations"]["status"] == "available"
    assert body["infrastructure"]["features"][0]["osm_type"] == "node"
    assert body["infrastructure"]["features"][0]["osm_id"] == 42
    assert body["infrastructure"]["features"][0]["tags"]["power"] == "substation"
    assert body["infrastructure"]["features"][0]["distance_basis"] == "osm_node_coordinate"
    assert body["screening"]["site_specific_capacity"]["confirmed_spare_capacity"] is False
    assert body["screening"]["category"] in {
        "positive_preliminary_indicators",
        "further_technical_investigation_required",
        "insufficient_data",
    }
    if body["screening"]["category"] == "positive_preliminary_indicators":
        assert body["screening"]["category_label"] == "Preliminary screening signals present"
    assert body["screening"]["disclaimer"] == (
        "These results indicate preliminary geographic and energy screening signals only. "
        "They do not establish grid feasibility, electrical connectivity, spare capacity, or utility approval."
    )
    assert body["land_suitability"]["summary"]["scored"] is False
    assert body["land_suitability"]["indicators"]["land_use"]["status"] == "no_feature_found"
    assert body["land_suitability"]["indicators"]["road_proximity"]["status"] == "no_feature_found"
    assert body["land_suitability"]["indicators"]["flood_hazard"]["status"] == "data_unavailable"
    fetched = client.get(f"/api/assessments/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["energy"]["ml_forecast"] == saved_ml_forecast
    assert fetched.json()["land_suitability"]["summary"]["status_counts"]["data_unavailable"] == 2
    listed = client.get(f"/api/facilities/{facility_id}/assessments")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    report = client.get(f"/api/assessments/{body['id']}/report")
    assert report.status_code == 200
    unified = client.get(f"/api/v2/assessments/{body['id']}/report")
    assert unified.status_code == 200
    energy_finding = next(
        finding
        for section in unified.json()["sections"]
        if section["section_id"] == "energy_demand"
        for finding in section["findings"]
        if finding["finding_id"] == "saved-energy-result"
    )
    assert energy_finding["details"]["ml_forecast"]["floor_area_sqm"] == 1457
    pdf = client.get(f"/api/v2/assessments/{body['id']}/report/pdf")
    assert pdf.status_code == 200
    assert b"%PDF-" in pdf.content[:10]
    pdf_text = " ".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Building floor area" in pdf_text
    assert "1,457" in pdf_text
    assert "model input" in pdf_text.lower()

    assert report.json()["energy"]["monthly_energy_mwh"] == 80
    assert report.json()["energy"]["ml_forecast"] == saved_ml_forecast
    assert report.json()["land_suitability"]["indicators"]["terrain"]["status"] == "data_unavailable"
    assert report.json()["grid_screening"]["status"] == body["grid_screening"]["status"]
    assert report.json()["screening"]["disclaimer"] == body["screening"]["disclaimer"]
    assert report.json()["infrastructure"]["features"][0]["distance_basis"] == "osm_node_coordinate"

    # Older persisted assessments have no land-suitability JSON; keep them readable and explicit.
    record = db.get(Assessment, body["id"])
    assert record is not None
    persisted_screening = record.screening_result_json
    persisted_infrastructure = record.infrastructure_json
    record.screening_result_json = persisted_screening.replace(
        "Preliminary screening signals present", "Positive preliminary indicators"
    )
    record.land_suitability_json = None
    record.grid_screening_json = None
    record.facility_snapshot_json = None
    db.commit()
    legacy = client.get(f"/api/assessments/{body['id']}")
    assert legacy.status_code == 200
    assert legacy.json()["land_suitability"]["summary"]["status_counts"]["data_unavailable"] == 4
    assert "predates" in legacy.json()["land_suitability"]["summary"]["message"]
    assert legacy.json()["grid_screening"]["status"] == "not_evaluated"
    assert legacy.json()["grid_screening"]["evaluated_at"] is None
    assert legacy.json()["grid_screening"]["determination"] == "Site-specific grid feasibility has not been determined."
    assert legacy.json()["facility"] is None
    assert legacy.json()["facility_snapshot"]["status"] == "not_recorded"
    assert legacy.json()["facility_snapshot"]["profile"] is None
    assert "not used to reconstruct" in legacy.json()["facility_snapshot"]["message"]
    assert legacy.json()["infrastructure"]["features"][0]["distance_basis"] == "osm_node_coordinate"
    legacy_report = client.get(f"/api/assessments/{body['id']}/report")
    assert legacy_report.status_code == 200
    assert legacy_report.json()["screening"]["disclaimer"] == body["screening"]["disclaimer"]
    assert legacy_report.json()["facility"] is None
    assert legacy_report.json()["facility_snapshot"]["status"] == "not_recorded"
    assert record.screening_result_json == persisted_screening.replace(
        "Preliminary screening signals present", "Positive preliminary indicators"
    )
    assert record.infrastructure_json == persisted_infrastructure
    if legacy.json()["screening"]["category"] == "positive_preliminary_indicators":
        assert legacy.json()["screening"]["category_label"] == "Preliminary screening signals present"


def test_facility_without_floor_area_creates_assessment_with_explicit_unavailable_forecast(client, monkeypatch) -> None:
    monkeypatch.setattr("app.services.assessment.OverpassClient", FakeOverpass)
    created = client.post(
        "/api/facilities",
        json={"name": "Legacy facility", "facility_type": "warehouse", "latitude": 13.0, "longitude": 77.0},
    )
    assert created.status_code == 201
    assert created.json()["area_value"] is None

    assessment = client.post("/api/assessments", json={"facility_id": created.json()["id"]})
    assert assessment.status_code == 201
    forecast = assessment.json()["energy"]["ml_forecast"]
    assert forecast["status"] == "unavailable"
    assert forecast["prediction_kwh_per_month"] is None
    assert "floor area" in forecast["reason"].lower()
    assert forecast["floor_area_value"] is None


def test_ml_forecast_reaches_report_when_deterministic_energy_is_unavailable(client, monkeypatch) -> None:
    monkeypatch.setattr("app.services.assessment.OverpassClient", FakeOverpass)
    facility = client.post(
        "/api/facilities",
        json={
            "name": "ML-only demand scenario",
            "facility_type": "warehouse",
            "latitude": 13.028,
            "longitude": 77.518,
            "area_value": 1457,
            "area_unit": "sqm",
        },
    )
    assert facility.status_code == 201
    result = client.post("/api/assessments", json={"facility_id": facility.json()["id"]})
    assert result.status_code == 201
    body = result.json()
    assert body["energy"]["available"] is False
    assert body["energy"]["ml_forecast"]["available"] is True

    report = client.get(f"/api/v2/assessments/{body['id']}/report")
    finding = next(
        finding
        for section in report.json()["sections"]
        if section["section_id"] == "energy_demand"
        for finding in section["findings"]
        if finding["finding_id"] == "energy-result-unavailable"
    )
    assert finding["details"]["ml_forecast"] == body["energy"]["ml_forecast"]

    pdf = client.get(f"/api/v2/assessments/{body['id']}/report/pdf")
    pdf_text = " ".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "ML Energy Forecast" in pdf_text
    assert "Building floor area" in pdf_text
    assert f"{body['energy']['ml_forecast']['prediction_kwh_per_month']:,.2f}" in pdf_text


def test_assessment_and_report_use_creation_time_facility_snapshot(client: TestClient, db, monkeypatch) -> None:
    monkeypatch.setattr("app.services.assessment.OverpassClient", FakeOverpass)
    created = client.post(
        "/api/facilities",
        json={
            "name": "Snapshot site",
            "facility_type": "manufacturing",
            "industrial_sector": "Food processing",
            "state": "Karnataka",
            "city": "Mysuru",
            "address": "Original address",
            "latitude": 12.2958,
            "longitude": 76.6394,
            "area_value": 1457,
            "area_unit": "sqm",
            "operating_hours_per_day": 16,
            "operating_days_per_month": 24,
            "production_quantity": 12,
            "production_unit": "tonnes",
            "known_monthly_energy": 120,
            "known_monthly_energy_unit": "MWh",
            "known_annual_energy": 1440,
            "known_annual_energy_unit": "MWh",
            "known_peak_power": 8,
            "known_peak_power_unit": "MW",
            "user_sec_value": 10,
            "user_sec_basis": "per_unit",
            "user_sec_energy_unit": "MWh",
        },
    )
    assert created.status_code == 201
    facility_id = created.json()["id"]
    assessed = client.post("/api/assessments", json={"facility_id": facility_id})
    assert assessed.status_code == 201
    assessment_id = assessed.json()["id"]
    original_profile = assessed.json()["facility"]
    original_forecast = assessed.json()["energy"]["ml_forecast"]
    assert original_forecast["available"] is True
    assert original_forecast["floor_area_sqm"] == 1457

    facility = db.get(Facility, facility_id)
    assert facility is not None
    facility.name = "Changed after assessment"
    facility.state = "Tamil Nadu"
    facility.city = "Chennai"
    facility.address = "Changed address"
    facility.latitude = 13.0827
    facility.longitude = 80.2707
    facility.known_monthly_energy = 999
    facility.known_monthly_energy_unit = "GWh"
    facility.area_value = 5000
    facility.area_unit = "sqm"
    db.commit()

    def fail_if_external_client_is_created(*args, **kwargs):
        raise AssertionError("Assessment retrieval must not call external data clients.")

    monkeypatch.setattr("app.services.assessment.OverpassClient", fail_if_external_client_is_created)
    monkeypatch.setattr("app.services.assessment.EnergyAtlasClient", fail_if_external_client_is_created)

    fetched = client.get(f"/api/assessments/{assessment_id}")
    report = client.get(f"/api/assessments/{assessment_id}/report")
    assert fetched.status_code == 200
    assert report.status_code == 200
    for response in (fetched.json(), report.json()):
        assert response["facility"] == original_profile
        assert response["facility"]["name"] == "Snapshot site"
        assert response["facility"]["state"] == "Karnataka"
        assert response["facility"]["known_monthly_energy"] == 120
        assert response["facility"]["known_monthly_energy_unit"] == "MWh"
        assert response["facility_snapshot"]["status"] == "recorded"
        assert response["energy"]["ml_forecast"] == original_forecast


def test_assessment_unknown_facility(client: TestClient) -> None:
    response = client.post("/api/assessments", json={"facility_id": "00000000-0000-0000-0000-000000000000"})
    assert response.status_code == 404


def test_grid_summary_without_key(client: TestClient) -> None:
    response = client.get("/api/grid/summary")
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["configured"] is False
