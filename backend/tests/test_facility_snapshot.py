from sqlalchemy import delete
import pytest

from app.api.routes.assessments import get_report
from app.models.facility import Facility
from app.services.assessment import assessment_to_response, create_assessment


class StubOverpass:
    def nearby_power_features(self, latitude: float, longitude: float, radius_m: int) -> dict:
        return {
            "available": True,
            "lookup_status": "success",
            "source_name": "OpenStreetMap via Overpass API",
            "data_classification": "derived",
            "features": [],
            "quality_summary": {"flags": [], "feature_count": 0},
        }

    def site_land_context(self, latitude: float, longitude: float, road_radius_m: int) -> dict:
        return {
            "available": True,
            "lookup_status": "success",
            "landuse_areas": [],
            "road_ways": [],
            "diagnostics": None,
            "upstream_remark": None,
        }


class StubEnergyAtlas:
    def summary(self, state_slug: str | None = None) -> dict:
        return {"available": False, "configured": False, "state_slug": state_slug}


def make_facility(db) -> Facility:
    facility = Facility(
        name="Snapshot test site",
        facility_type="manufacturing",
        industrial_sector="Food processing",
        state="Karnataka",
        city="Mysuru",
        address="Original address",
        latitude=12.2958,
        longitude=76.6394,
        area_value=2500,
        area_unit="sqft",
        operating_hours_per_day=16,
        operating_days_per_month=24,
        production_quantity=12,
        production_unit="tonnes",
        known_monthly_energy=120,
        known_monthly_energy_unit="MWh",
        known_annual_energy=None,
        known_annual_energy_unit=None,
        known_peak_power=8,
        known_peak_power_unit="MW",
        user_sec_value=10,
        user_sec_basis="per_unit",
        user_sec_energy_unit="MWh",
    )
    db.add(facility)
    db.commit()
    db.refresh(facility)
    return facility


def create_test_assessment(db, facility: Facility):
    return create_assessment(
        db,
        facility,
        overpass=StubOverpass(),
        atlas=StubEnergyAtlas(),
    )


def test_new_assessment_persists_profile_values_units_and_missing_values(db) -> None:
    facility = make_facility(db)
    record = create_test_assessment(db, facility)

    response = assessment_to_response(record, facility)
    profile = response["facility"]
    assert response["facility_snapshot"]["status"] == "recorded"
    assert response["facility_snapshot"]["schema_version"] == "1.0"
    assert response["facility_snapshot"]["captured_at"]
    assert profile["id"] == facility.id
    assert profile["name"] == "Snapshot test site"
    assert profile["state"] == "Karnataka"
    assert profile["city"] == "Mysuru"
    assert profile["latitude"] == 12.2958
    assert profile["longitude"] == 76.6394
    assert profile["area_value"] == 2500
    assert profile["area_unit"] == "sqft"
    assert response["energy"]["ml_forecast"]["floor_area_sqm"] == pytest.approx(232.2576)
    assert profile["operating_hours_per_day"] == 16
    assert profile["operating_days_per_month"] == 24
    assert profile["production_quantity"] == 12
    assert profile["production_unit"] == "tonnes"
    assert profile["known_monthly_energy"] == 120
    assert profile["known_monthly_energy_unit"] == "MWh"
    assert profile["known_annual_energy"] is None
    assert profile["known_annual_energy_unit"] is None
    assert profile["known_peak_power"] == 8
    assert profile["known_peak_power_unit"] == "MW"
    assert profile["user_sec_value"] == 10
    assert profile["user_sec_basis"] == "per_unit"
    assert profile["user_sec_energy_unit"] == "MWh"


def test_retrieval_uses_snapshot_after_facility_changes_and_makes_no_external_calls(db, monkeypatch) -> None:
    facility = make_facility(db)
    record = create_test_assessment(db, facility)
    original_profile = assessment_to_response(record, facility)["facility"]

    facility.name = "Changed current name"
    facility.state = "Tamil Nadu"
    facility.city = "Chennai"
    facility.latitude = 13.0827
    facility.longitude = 80.2707
    facility.known_monthly_energy = 999
    facility.known_monthly_energy_unit = "GWh"
    facility.area_value = 5000
    facility.area_unit = "sqm"
    db.commit()

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Report retrieval must not construct an external data client.")

    monkeypatch.setattr("app.services.assessment.OverpassClient", fail_if_called)
    monkeypatch.setattr("app.services.assessment.EnergyAtlasClient", fail_if_called)

    response = get_report(record.id, db)
    assert response["facility"] == original_profile
    assert response["facility"]["name"] == "Snapshot test site"
    assert response["facility"]["state"] == "Karnataka"
    assert response["facility"]["known_monthly_energy"] == 120
    assert response["facility"]["known_monthly_energy_unit"] == "MWh"
    assert response["facility"]["area_value"] == 2500
    assert response["facility"]["area_unit"] == "sqft"
    assert response["energy"]["ml_forecast"]["floor_area_value"] == 2500
    assert response["energy"]["ml_forecast"]["floor_area_sqm"] == pytest.approx(232.2576)


def test_legacy_report_uses_saved_snapshot_when_parent_facility_is_missing(db) -> None:
    facility = make_facility(db)
    record = create_test_assessment(db, facility)
    saved_profile = assessment_to_response(record, facility)["facility"]

    # Test database is in-memory SQLite; its default FK enforcement is disabled,
    # matching the app's existing local database setup.
    db.execute(delete(Facility).where(Facility.id == facility.id))
    db.commit()
    db.expire_all()
    assert db.get(Facility, facility.id) is None

    response = get_report(record.id, db)
    assert response["id"] == record.id
    assert response["facility"] == saved_profile
    assert response["facility_snapshot"]["status"] == "recorded"
    assert response["report_format"] == "json"

    record.facility_snapshot_json = None
    db.commit()
    response_without_snapshot = get_report(record.id, db)
    assert response_without_snapshot["facility"] is None
    assert response_without_snapshot["facility_snapshot"]["status"] == "not_recorded"


def test_legacy_assessment_never_uses_current_facility_as_historical_profile(db) -> None:
    facility = make_facility(db)
    record = create_test_assessment(db, facility)
    record.facility_snapshot_json = None
    facility.name = "Current name must not leak into history"
    db.commit()

    response = assessment_to_response(record, facility)
    assert response["facility"] is None
    assert response["facility_snapshot"]["status"] == "not_recorded"
    assert response["facility_snapshot"]["profile"] is None
    assert "current facility record is not used" in response["facility_snapshot"]["message"]
