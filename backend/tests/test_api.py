from fastapi.testclient import TestClient

from app.clients.overpass import OverpassClient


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


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_assessment_flow(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.services.assessment.OverpassClient", FakeOverpass)
    created = client.post(
        "/api/facilities",
        json={
            "name": "Chennai warehouse",
            "facility_type": "warehouse",
            "state": "Tamil Nadu",
            "latitude": 13.0827,
            "longitude": 80.2707,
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
    assert body["energy"]["available"] is True
    assert body["energy"]["monthly_energy_mwh"] == 80
    assert body["screening"]["site_specific_capacity"]["confirmed_spare_capacity"] is False
    assert body["screening"]["category"] in {
        "positive_preliminary_indicators",
        "further_technical_investigation_required",
        "insufficient_data",
    }
    fetched = client.get(f"/api/assessments/{body['id']}")
    assert fetched.status_code == 200
    listed = client.get(f"/api/facilities/{facility_id}/assessments")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    report = client.get(f"/api/assessments/{body['id']}/report")
    assert report.status_code == 200
    assert report.json()["energy"]["monthly_energy_mwh"] == 80


def test_assessment_unknown_facility(client: TestClient) -> None:
    response = client.post("/api/assessments", json={"facility_id": "00000000-0000-0000-0000-000000000000"})
    assert response.status_code == 404


def test_grid_summary_without_key(client: TestClient) -> None:
    response = client.get("/api/grid/summary")
    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["configured"] is False
