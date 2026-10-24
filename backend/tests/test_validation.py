from fastapi.testclient import TestClient


def test_rejects_invalid_latitude(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json={
            "name": "Bad coords",
            "facility_type": "warehouse",
            "latitude": 99,
            "longitude": 77.2,
        },
    )
    assert response.status_code == 422


def test_rejects_unknown_production_unit(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json={
            "name": "Unit guess",
            "facility_type": "textile",
            "latitude": 19.07,
            "longitude": 72.87,
            "production_quantity": 10,
            "production_unit": "widgets",
        },
    )
    assert response.status_code == 422
    assert "unknown production unit" in response.text.lower()


def test_rejects_negative_energy(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json={
            "name": "Neg energy",
            "facility_type": "other",
            "latitude": 12.9,
            "longitude": 77.6,
            "known_monthly_energy": -1,
            "known_monthly_energy_unit": "MWh",
        },
    )
    assert response.status_code == 422


def test_accepts_minimal_facility(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json={
            "name": "Minimal plant",
            "facility_type": "manufacturing",
            "latitude": 13.0827,
            "longitude": 80.2707,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"]
    assert body["name"] == "Minimal plant"
