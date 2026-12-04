from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.schemas.facility import FacilityCreate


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


def test_facility_floor_area_is_optional_and_round_trips_with_supported_units(client: TestClient) -> None:
    minimal = client.post("/api/facilities", json=_facility_payload())
    assert minimal.status_code == 201
    assert minimal.json()["area_value"] is None
    assert minimal.json()["area_unit"] is None

    with_area = client.post(
        "/api/facilities",
        json=_facility_payload(area_value=2000, area_unit="sqft"),
    )
    assert with_area.status_code == 201
    assert with_area.json()["area_value"] == 2000
    assert with_area.json()["area_unit"] == "sqft"


@pytest.mark.parametrize(
    "area_value,area_unit",
    [
        (0, "sqm"),
        (-1, "sqm"),
        (100, None),
        (1_000_001, "sqm"),
        (10_763_911, "sqft"),
    ],
)
def test_rejects_invalid_or_out_of_policy_floor_area(client: TestClient, area_value, area_unit) -> None:
    response = client.post(
        "/api/facilities",
        json=_facility_payload(area_value=area_value, area_unit=area_unit),
    )
    assert response.status_code == 422


@pytest.mark.parametrize("area_value", [float("nan"), float("inf"), float("-inf")])
def test_facility_schema_rejects_nonfinite_floor_area(area_value) -> None:
    with pytest.raises(ValidationError):
        FacilityCreate.model_validate(_facility_payload(area_value=area_value, area_unit="sqm"))


def _facility_payload(**overrides: object) -> dict:
    return {
        "name": "Peak power test",
        "facility_type": "manufacturing",
        "latitude": 13.08,
        "longitude": 80.27,
        **overrides,
    }


def test_accepts_peak_power_in_mw(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json=_facility_payload(known_peak_power=1.2, known_peak_power_unit="MW"),
    )

    assert response.status_code == 201
    assert response.json()["known_peak_power_unit"] == "MW"


def test_accepts_peak_power_in_kw(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json=_facility_payload(known_peak_power=1200, known_peak_power_unit="kW"),
    )

    assert response.status_code == 201
    assert response.json()["known_peak_power_unit"] == "kW"


def test_rejects_peak_power_without_unit(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json=_facility_payload(known_peak_power=1.2),
    )

    assert response.status_code == 422


def test_rejects_peak_power_with_invalid_unit(client: TestClient) -> None:
    response = client.post(
        "/api/facilities",
        json=_facility_payload(known_peak_power=1.2, known_peak_power_unit="GW"),
    )

    assert response.status_code == 422


def test_accepts_empty_optional_peak_power_without_unit(client: TestClient) -> None:
    response = client.post("/api/facilities", json=_facility_payload())

    assert response.status_code == 201
    assert response.json()["known_peak_power"] is None
    assert response.json()["known_peak_power_unit"] is None


def test_peak_power_schema_accepts_mw_and_kw() -> None:
    for value, unit in ((1.2, "MW"), (1200, "kW")):
        facility = FacilityCreate.model_validate(
            _facility_payload(known_peak_power=value, known_peak_power_unit=unit)
        )
        assert facility.known_peak_power_unit == unit


def test_peak_power_schema_rejects_missing_or_invalid_unit() -> None:
    with pytest.raises(ValidationError):
        FacilityCreate.model_validate(_facility_payload(known_peak_power=1.2))
    with pytest.raises(ValidationError):
        FacilityCreate.model_validate(
            _facility_payload(known_peak_power=1.2, known_peak_power_unit="GW")
        )


def test_peak_power_schema_accepts_empty_optional_value() -> None:
    facility = FacilityCreate.model_validate(_facility_payload())

    assert facility.known_peak_power is None
    assert facility.known_peak_power_unit is None
