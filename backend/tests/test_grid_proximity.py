import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes.grid_assets import grid_asset_summary, list_grid_assets
from app.api.routes.grid_proximity import grid_proximity
from app.db import Base
from app.models.grid_asset import GridAsset, GridAssetObservation
from app.models.assessment import Assessment
from app.models.facility import Facility
from app.schemas.grid_proximity import GridProximityQuery, GridProximityResponse
from app.services.grid_proximity import analyze_grid_proximity
from app.services.grid_proximity import summarize_grid_assets
from app.services import assessment as assessment_service
from app.services.grid_asset_coordinates import link_coordinate_source_observation


def _engine_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[GridAsset.__table__, GridAssetObservation.__table__])
    return engine


def _asset(name, category, lat, lon, *, status="pending_verification", voltage="", notes="[]"):
    return GridAsset(
        name=name,
        category=category,
        state="Test State",
        latitude=lat,
        longitude=lon,
        voltage_level=voltage or None,
        operational_status="operational",
        source_provider="Test source",
        source_reference="https://example.test/assets",
        verification_status=status,
        data_quality_notes_json=notes,
    )


def test_valid_coordinates_radius_category_sort_and_verification_provenance():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            near = _asset("Near substation", "substation", 0.01, 0, status="verified_official", voltage="132 kV")
            far = _asset("Farther substation", "substation", 0.02, 0, voltage="220 kV")
            transformer = _asset("Transformer", "power_transformer", 0.005, 0, status="community_mapped_unverified")
            outside = _asset("Outside", "substation", 0.4, 0)
            unlocated = _asset("Unlocated", "substation", None, None)
            conflicting = _asset("Conflict", "power_transformer", 0.015, 0, notes='["rating disputed"]')
            db.add_all([near, far, transformer, outside, unlocated, conflicting])
            db.flush()
            db.add_all([
                GridAssetObservation(
                    asset_id=conflicting.id, source_provider="Provider A", verification_status="pending_verification",
                    retrieved_at=datetime.now(timezone.utc), observed_voltage_level="132/33 kV",
                ),
                GridAssetObservation(
                    asset_id=conflicting.id, source_provider="Provider B", verification_status="authorized_unverified",
                    retrieved_at=datetime.now(timezone.utc), observed_voltage_level="220/66 kV",
                ),
            ])
            db.commit()

            response = analyze_grid_proximity(db, 0, 0, 25)
            assert isinstance(response, GridProximityResponse)
            assert response.search_radius_km == 25
            assert response.status == "evaluated"
            assert response.classification == "very_close"
            assert response.total_assets == 4
            assert response.coordinate_valid_asset_count == 5
            subs = response.assets_by_category["substation"]
            assert [item.name for item in subs] == ["Near substation", "Farther substation"]
            assert subs[0].distance_km < subs[1].distance_km
            assert subs[0].verification_status == "verified_official"
            assert response.assets_by_category["power_transformer"][0].verification_status == "community_mapped_unverified"
            conflict_item = next(item for item in response.assets_by_category["power_transformer"] if item.name == "Conflict")
            assert conflict_item.observation_conflict_detected is True
            assert "without choosing an observation as authoritative" in conflict_item.confidence_summary
            assert len(conflict_item.source_observations) == 2
            assert conflict_item.transformer_rating_mva is None
            assert response.assets_by_category["substation"][0].voltage_level == "132 kV"
            assert response.limitations
    finally:
        engine.dispose()


def test_radius_outside_search_and_insufficient_coordinate_data():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            db.add(_asset("Far asset", "substation", 0.4, 0))
            db.add(_asset("No coordinates", "power_transformer", None, None))
            db.commit()
            outside = analyze_grid_proximity(db, 0, 0, 25)
            assert outside.total_assets == 0
            assert outside.classification == "outside_search_radius"
            assert outside.closest_asset_distance_km is not None and outside.closest_asset_distance_km > 25
            assert outside.coordinate_valid_asset_count == 1

            empty_engine = _engine_session()
            try:
                with Session(empty_engine) as empty_db:
                    result = analyze_grid_proximity(empty_db, 0, 0, 25)
                    assert result.status == "insufficient_data"
                    assert result.classification == "insufficient_data"
                    assert result.closest_asset_distance_km is None
            finally:
                empty_engine.dispose()
    finally:
        engine.dispose()


def test_coordinate_lineage_quality_is_exposed_without_filtering_unverified_assets():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            asset = _asset("Unverified coordinate", "substation", 0.01, 0, status="verified_official")
            db.add(asset)
            db.flush()
            observation = GridAssetObservation(
                id="coordinate-source-1",
                asset_id=asset.id,
                source_provider="Utility directory",
                observed_latitude=0.01,
                observed_longitude=0,
                coordinate_origin="source_reported",
                coordinate_role="asset_point",
                coordinate_crs="EPSG:4326",
                coordinate_verification_status="unverified",
                verification_status="verified_official",
            )
            db.add(observation)
            db.flush()
            link_coordinate_source_observation(asset, observation)
            db.commit()

            result = analyze_grid_proximity(db, 0, 0, 25)
            asset_result = result.assets_by_category["substation"][0]
            assert result.classification == "very_close"
            assert result.coordinate_evidence_quality == "unverified"
            assert result.nearest_coordinate_verification_status == "unverified"
            assert asset_result.coordinate_lineage_status == "resolved"
            assert asset_result.coordinate_origin == "source_reported"
            assert asset_result.coordinate_role == "asset_point"
            assert asset_result.verification_status == "verified_official"

            legacy_payload = result.model_dump(mode="json")
            for field in (
                "coordinate_evidence_quality", "nearest_coordinate_role",
                "nearest_coordinate_verification_status",
            ):
                legacy_payload.pop(field)
            for assets in legacy_payload["assets_by_category"].values():
                for item in assets:
                    for field in (
                        "coordinate_source_observation_id", "coordinate_lineage_status", "coordinate_origin",
                        "coordinate_role", "coordinate_crs", "coordinate_accuracy_m",
                        "coordinate_accuracy_method", "coordinate_verification_status",
                        "coordinate_verification_method", "coordinate_verification_reference",
                        "coordinate_verified_at",
                    ):
                        item.pop(field, None)
                    for observation in item["source_observations"]:
                        for field in (
                            "coordinate_origin", "coordinate_role", "coordinate_crs", "coordinate_accuracy_m",
                            "coordinate_accuracy_method", "coordinate_verification_status",
                            "coordinate_verification_method", "coordinate_verification_reference",
                            "coordinate_verified_at",
                        ):
                            observation.pop(field, None)
            legacy = GridProximityResponse.model_validate(legacy_payload)
            assert legacy.coordinate_evidence_quality == "not_recorded"
            assert legacy.assets_by_category["substation"][0].coordinate_lineage_status == "not_recorded"
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "payload",
    [
        {"latitude": 91, "longitude": 0, "radius_km": 25},
        {"latitude": 0, "longitude": 181, "radius_km": 25},
        {"latitude": 0, "longitude": 0, "radius_km": 0.9},
        {"latitude": 0, "longitude": 0, "radius_km": 100.1},
        {"latitude": float("nan"), "longitude": 0, "radius_km": 25},
    ],
)
def test_query_schema_rejects_invalid_coordinates_and_radius(payload):
    with pytest.raises(ValidationError):
        GridProximityQuery.model_validate(payload)


def test_grid_proximity_and_registry_summary_api_handlers_return_schemas():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            db.add_all([
                _asset("Substation", "substation", 0.01, 0, status="verified_official"),
                _asset("Transformer", "power_transformer", 0.02, 0, status="conflicting_records"),
                _asset("Incomplete", "substation", None, None, status="missing_information"),
            ])
            db.commit()
            proximity = grid_proximity(0, 0, 25, db)
            assert proximity.total_assets == 2
            summary = grid_asset_summary(db)
            assert summary.total_registered_assets == 3
            assert summary.substation_count == 2
            assert summary.transformer_count == 1
            assert summary.assets_with_valid_coordinates == 2
            assert summary.verified_assets == 1
            assert summary.unverified_assets == 2
            assert summary.conflicting_assets == 1
            assert summary.incomplete_assets == 1
            listed = list_grid_assets(None, None, None, 100, 0, db)
            assert len(listed) == 3
    finally:
        engine.dispose()


def test_grid_proximity_http_accepts_radius_boundaries_and_returns_scalar_distance(client, db):
    db.add(_asset("Boundary substation", "substation", 0.01, 0, status="pending_verification"))
    db.commit()

    minimum = client.get("/api/grid/proximity", params={"latitude": 0, "longitude": 0, "radius_km": 1})
    maximum = client.get("/api/grid/proximity", params={"latitude": 0, "longitude": 0, "radius_km": 100})

    assert minimum.status_code == 200
    assert minimum.json()["search_radius_km"] == 1
    assert minimum.json()["classification"] == "outside_search_radius"
    assert minimum.json()["total_assets"] == 0
    assert minimum.json()["closest_asset_distance_km"] == pytest.approx(1.106, abs=0.002)
    assert maximum.status_code == 200
    assert maximum.json()["search_radius_km"] == 100
    assert maximum.json()["classification"] == "very_close"
    assert maximum.json()["total_assets"] == 1
    item = maximum.json()["assets_by_category"]["substation"][0]
    assert item["distance_km"] == pytest.approx(1.106, abs=0.002)


@pytest.mark.parametrize(
    "params",
    [
        {"latitude": 91, "longitude": 0, "radius_km": 25},
        {"latitude": 0, "longitude": 181, "radius_km": 25},
        {"latitude": 0, "longitude": 0, "radius_km": 0.9},
        {"latitude": 0, "longitude": 0, "radius_km": 100.1},
        {"latitude": "NaN", "longitude": 0, "radius_km": 25},
    ],
)
def test_grid_proximity_http_rejects_invalid_coordinates_and_radii(client, params):
    response = client.get("/api/grid/proximity", params=params)

    assert response.status_code == 422
    assert "detail" in response.json()


def test_grid_proximity_http_empty_registry_is_explicit(client):
    response = client.get("/api/grid/proximity", params={"latitude": 0, "longitude": 0, "radius_km": 25})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_data"
    assert body["classification"] == "insufficient_data"
    assert body["coordinate_evidence_quality"] == "no_coordinate_valid_assets"
    assert body["total_assets"] == 0
    assert body["closest_asset_distance_km"] is None
    assert body["assets_by_category"] == {}


def test_grid_proximity_http_service_validation_error_is_422(client, monkeypatch):
    def reject_request(*_args, **_kwargs):
        raise ValueError("Synthetic service validation rejection")

    monkeypatch.setattr("app.api.routes.grid_proximity.analyze_grid_proximity", reject_request)
    response = client.get("/api/grid/proximity", params={"latitude": 0, "longitude": 0, "radius_km": 25})

    assert response.status_code == 422
    assert response.json()["detail"] == "Synthetic service validation rejection"


def test_registry_coverage_is_zero_safe_and_uses_null_percentages_for_empty_registry():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            summary = summarize_grid_assets(db)
            assert summary.total_registered_assets == 0
            assert summary.substation_count == 0
            assert summary.transformer_count == 0
            assert summary.transmission_line_count == 0
            assert summary.distribution_feeder_count == 0
            assert summary.other_or_unknown_category_count == 0
            assert summary.coordinate_coverage.valid_count == 0
            assert summary.coordinate_coverage.missing_count == 0
            assert summary.coordinate_coverage.invalid_count == 0
            assert summary.coordinate_coverage.denominator == 0
            assert summary.coordinate_coverage.percentage is None
            assert summary.voltage_coverage.percentage is None
            assert summary.source_information_coverage.percentage is None
            assert summary.observation_coverage.total_observations == 0
            assert summary.verification_status_counts["unknown"] == 0
    finally:
        engine.dispose()


def test_registry_coverage_counts_categories_metadata_statuses_and_observations_once():
    engine = _engine_session()
    try:
        with Session(engine) as db:
            records = [
                _asset("Verified substation", "substation", 12.5, 77.5, status="verified_official", voltage="220 kV"),
                _asset("Transformer", "power_transformer", 12.6, 77.6, status="authorized_unverified"),
                _asset("Line", "transmission_line", 91, 0, status="pending_verification"),
                _asset("Feeder", "distribution_feeder", None, None, status="conflicting_records"),
                _asset("  ", "other_grid_asset", 12.7, 77.7, status="missing_information"),
                _asset("Future category", "future_category", 12.8, 77.8, status="future_status"),
            ]
            records[1].voltage_level = "  "
            records[2].source_provider = None
            records[3].source_reference = None
            records[4].source_provider = None
            records[4].source_reference = None
            records[0].source_publication_date = datetime(2024, 1, 1, tzinfo=timezone.utc)
            db.add_all(records)
            db.flush()
            db.add_all([
                GridAssetObservation(
                    asset_id=records[3].id, source_provider="Provider A",
                    retrieved_at=datetime.now(timezone.utc), observed_voltage_level="132 kV",
                ),
                GridAssetObservation(
                    asset_id=records[3].id, source_provider="Provider B",
                    retrieved_at=datetime.now(timezone.utc), observed_voltage_level="220 kV",
                ),
                GridAssetObservation(
                    asset_id=None, source_provider="Regional archive",
                    retrieved_at=datetime.now(timezone.utc),
                ),
            ])
            db.commit()

            summary = summarize_grid_assets(db)
            assert summary.total_registered_assets == 6
            assert summary.substation_count == 1
            assert summary.transformer_count == 1
            assert summary.transmission_line_count == 1
            assert summary.distribution_feeder_count == 1
            assert summary.other_or_unknown_category_count == 2
            assert summary.assets_with_valid_coordinates == 4
            assert summary.coordinate_coverage.valid_count == 4
            assert summary.coordinate_coverage.missing_count == 1
            assert summary.coordinate_coverage.invalid_count == 1
            assert summary.coordinate_coverage.denominator == 6
            assert summary.coordinate_coverage.percentage == 66.67
            assert summary.voltage_coverage.present_count == 1
            assert summary.voltage_coverage.missing_count == 5
            assert summary.voltage_coverage.percentage == 16.67
            assert summary.source_provider_coverage.missing_count == 2
            assert summary.source_reference_coverage.missing_count == 2
            assert summary.source_information_coverage.missing_count == 1
            assert summary.source_publication_date_coverage.present_count == 1
            assert summary.asset_name_coverage.missing_count == 1
            assert summary.verified_assets == 1
            assert summary.unverified_assets == 5  # Legacy aggregate includes unknown; explicit breakdown does not.
            assert summary.unknown_verification_status_count == 1
            assert summary.verification_status_counts["unknown"] == 1
            assert summary.observation_coverage.total_observations == 3
            assert summary.observation_coverage.counts_by_source_provider == {
                "Provider A": 1, "Provider B": 1, "Regional archive": 1,
            }
            assert summary.observation_coverage.assets_with_multiple_observations == 1
            assert summary.observation_coverage.assets_with_conflicting_observations == 1
            assert summary.conflicting_assets == 1
            assert summary.missing_metadata_counts.coordinates == 2
            assert summary.missing_metadata_counts.voltage == 5
    finally:
        engine.dispose()


def test_facility_assessment_persists_registry_snapshot_without_mutating_asset(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Facility.__table__, Assessment.__table__, GridAsset.__table__, GridAssetObservation.__table__])

    class FakeOverpass:
        def nearby_power_features(self, *_args):
            return {"features": [], "lookup_status": "success"}

    class FakeAtlas:
        def summary(self, **_kwargs):
            return {"available": False}

    monkeypatch.setattr(assessment_service, "get_settings", lambda: type("Settings", (), {
        "overpass_default_radius_m": 15000,
        "grid_asset_search_radius_km": 25,
        "land_suitability_road_radius_m": 5000,
    })())
    monkeypatch.setattr(assessment_service, "estimate_energy", lambda _payload: {"available": False})
    monkeypatch.setattr(assessment_service, "analyze_land_suitability", lambda *_args, **_kwargs: {"summary": {"scored": False}})
    monkeypatch.setattr(assessment_service, "run_screening", lambda **_kwargs: {"category": "unknown"})

    try:
        with Session(engine) as db:
            facility = Facility(name="Test Facility", facility_type="manufacturing", latitude=0, longitude=0)
            asset = _asset("Stored Substation", "substation", 0.01, 0, status="authorized_unverified")
            db.add_all([facility, asset])
            db.commit()
            before = (asset.name, asset.latitude, asset.longitude, asset.verification_status)

            record = assessment_service.create_assessment(db, facility, overpass=FakeOverpass(), atlas=FakeAtlas())
            response = assessment_service.assessment_to_response(record, facility)

            assert response["grid_proximity"]["total_assets"] == 1
            proximity_asset = response["grid_proximity"]["assets_by_category"]["substation"][0]
            assert proximity_asset["name"] == "Stored Substation"
            assert proximity_asset["verification_status"] == "authorized_unverified"
            assert json.loads(record.grid_proximity_json)["search_radius_km"] == 25
            assert record.grid_screening_json is not None
            assert response["grid_screening"]["registered_asset_proximity"]["status"] == "evaluated"
            assert response["grid_screening"]["determination"] == "Site-specific grid feasibility has not been determined."
            db.refresh(asset)
            assert (asset.name, asset.latitude, asset.longitude, asset.verification_status) == before
    finally:
        engine.dispose()
