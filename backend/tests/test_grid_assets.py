import json
from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.grid_asset import GridAsset, GridAssetObservation
from app.schemas.grid_asset import GridAssetCreate, GridAssetObservationCreate, GridAssetRead
from app.services.grid_asset_coordinates import link_coordinate_source_observation


def make_asset(**overrides):
    values = {
        "id": "asset-1",
        "name": "Example Grid Substation",
        "category": "substation",
        "state": "Tamil Nadu",
        "latitude": 13.08,
        "longitude": 80.27,
        "verification_status": "verified_official",
        "data_quality_notes_json": "[]",
        "operational_status": "operational",
    }
    values.update(overrides)
    return GridAsset(**values)


def test_grid_asset_create_schema_allows_missing_optional_fields() -> None:
    asset = GridAssetCreate(category="substation")
    assert asset.latitude is None
    assert asset.longitude is None
    assert asset.transformer_rating_mva is None
    assert asset.verification_status == "pending_verification"


def test_source_references_are_redacted_before_api_exposure() -> None:
    payload = GridAssetCreate(
        category="substation",
        source_reference="https://user:pass@example.gov/assets?api_key=secret&id=7#token",
    )
    assert payload.source_reference == "https://example.gov/assets?id=7"


@pytest.mark.parametrize(
    "payload",
    [
        {"category": "substation", "latitude": 91, "longitude": 10},
        {"category": "substation", "latitude": 10, "longitude": 181},
        {"category": "substation", "latitude": 10},
        {"category": "substation", "latitude": float("inf"), "longitude": 10},
    ],
)
def test_grid_asset_create_rejects_invalid_coordinates(payload) -> None:
    with pytest.raises(ValidationError):
        GridAssetCreate.model_validate(payload)


@pytest.mark.parametrize("rating", [0, -1, float("inf"), float("nan")])
def test_grid_asset_create_rejects_invalid_transformer_rating(rating) -> None:
    with pytest.raises(ValidationError):
        GridAssetCreate(category="power_transformer", transformer_rating_mva=rating)


def test_coordinate_metadata_is_controlled_nullable_and_range_checked() -> None:
    unrecorded = GridAssetObservationCreate(source_provider="Manual archive")
    assert unrecorded.coordinate_origin is None
    assert unrecorded.coordinate_verification_status is None
    assert unrecorded.coordinate_accuracy_m is None

    verified = GridAssetObservationCreate(
        source_provider="Utility survey",
        observed_latitude=12.5,
        observed_longitude=77.5,
        coordinate_origin="manually_surveyed",
        coordinate_role="asset_point",
        coordinate_crs="EPSG:4326",
        coordinate_accuracy_m=4.0,
        coordinate_accuracy_method="survey_specification",
        coordinate_verification_status="verified_exact",
        coordinate_verification_method="utility_signed_coordinate_schedule",
        coordinate_verification_reference="https://utility.example/coordinates/asset-1",
    )
    assert verified.coordinate_verification_status == "verified_exact"


@pytest.mark.parametrize(
    "payload",
    [
        {"coordinate_origin": "trusted_by_name"},
        {"coordinate_role": "nearest_point"},
        {"coordinate_crs": "EPSG:3857"},
        {"coordinate_verification_status": "verified_exact"},
        {"coordinate_accuracy_m": -1},
        {"coordinate_accuracy_m": float("nan")},
        {"observed_latitude": 10},
        {
            "observed_latitude": 10,
            "observed_longitude": 20,
            "coordinate_verification_status": "verified_exact",
        },
    ],
)
def test_coordinate_metadata_rejects_invalid_or_unsupported_evidence(payload) -> None:
    with pytest.raises(ValidationError):
        GridAssetObservationCreate(source_provider="Manual archive", **payload)


def test_grid_asset_database_create_and_retrieval(db) -> None:
    asset = make_asset(transformer_rating_mva=100.0, voltage_level="110/33 kV")
    db.add(asset)
    db.commit()

    loaded = db.get(GridAsset, "asset-1")
    assert loaded is not None
    assert loaded.name == "Example Grid Substation"
    assert loaded.transformer_rating_mva == 100.0
    assert not hasattr(loaded, "actual_loading_mva")
    assert not hasattr(loaded, "available_capacity_mva")


def test_grid_asset_api_list_filter_and_get(client, db) -> None:
    db.add_all(
        [
            make_asset(id="a", state="Tamil Nadu", category="substation", verification_status="verified_official"),
            make_asset(id="b", state="Tamil Nadu", category="transmission_line", verification_status="community_mapped_unverified"),
            make_asset(id="c", state="Gujarat", category="substation", verification_status="pending_verification"),
        ]
    )
    db.commit()

    response = client.get("/api/grid/assets", params={"state": "Tamil Nadu", "category": "substation"})
    assert response.status_code == 200
    assert [record["id"] for record in response.json()] == ["a"]
    detail = client.get("/api/grid/assets/a")
    assert detail.status_code == 200
    assert detail.json()["verification_status"] == "verified_official"
    assert detail.json()["transformer_rating_mva"] is None
    assert client.get("/api/grid/assets/missing").status_code == 404


def test_grid_asset_api_verification_filter_and_query_validation(client, db) -> None:
    db.add_all(
        [
            make_asset(id="verified", verification_status="verified_official"),
            make_asset(id="mapped", verification_status="community_mapped_unverified"),
        ]
    )
    db.commit()

    response = client.get("/api/grid/assets", params={"verification_status": "community_mapped_unverified"})
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["mapped"]
    assert client.get("/api/grid/assets", params={"category": "not-a-category"}).status_code == 422
    assert client.get("/api/grid/assets", params={"verification_status": "trusted"}).status_code == 422


def test_conflicting_source_observations_are_preserved_and_raw_payload_is_not_exposed(client, db) -> None:
    asset = make_asset(verification_status="conflicting_records")
    observations = [
        GridAssetObservation(
            id="observation-1",
            asset=asset,
            source_provider="CEA",
            external_asset_id="CEA-1",
            observed_name="North Station",
            observed_transformer_rating_mva=100,
            verification_status="verified_official",
            raw_record_json=json.dumps({"internal_token": "should-not-be-returned"}),
        ),
        GridAssetObservation(
            id="observation-2",
            asset=asset,
            source_provider="STU",
            external_asset_id="STU-9",
            observed_name="North S/S",
            observed_transformer_rating_mva=125,
            verification_status="authorized_unverified",
            retrieved_at=datetime.now(timezone.utc),
        ),
    ]
    db.add_all([asset, *observations])
    db.commit()

    body = client.get("/api/grid/assets/asset-1").json()
    assert body["verification_status"] == "conflicting_records"
    assert len(body["observations"]) == 2
    assert {row["observed_transformer_rating_mva"] for row in body["observations"]} == {100, 125}
    assert "raw_record_json" not in str(body)
    assert "internal_token" not in str(body)


def test_asset_read_schema_decodes_quality_notes() -> None:
    asset = make_asset(
        data_quality_notes_json='["coordinates approximate"]',
        imported_at=datetime.now(timezone.utc),
    )
    read = GridAssetRead.model_validate(asset)
    assert read.data_quality_notes == ["coordinates approximate"]


def test_grid_asset_and_observation_api_expose_optional_as_of_dates(client, db) -> None:
    asset = make_asset(source_as_of_date=date(2025, 3, 31))
    observation = GridAssetObservation(
        id="as-of-observation",
        asset=asset,
        source_provider="NPP",
        source_as_of_date=date(2025, 3, 31),
        source_publication_date=None,
        raw_record_json="{}",
    )
    db.add_all([asset, observation])
    db.commit()

    body = client.get("/api/grid/assets/asset-1").json()
    assert body["source_as_of_date"] == "2025-03-31"
    assert body["source_publication_date"] is None
    assert body["observations"][0]["source_as_of_date"] == "2025-03-31"
    assert body["observations"][0]["source_publication_date"] is None


def test_legacy_grid_asset_and_observation_without_as_of_dates_serialize_as_null(client, db) -> None:
    asset = make_asset()
    observation = GridAssetObservation(
        id="legacy-observation",
        asset=asset,
        source_provider="Legacy provider",
        raw_record_json="{}",
    )
    db.add_all([asset, observation])
    db.commit()

    body = client.get("/api/grid/assets/asset-1").json()
    assert body["source_as_of_date"] is None
    assert body["observations"][0]["source_as_of_date"] is None


def test_asset_coordinate_lineage_is_returned_through_grid_asset_api(client, db) -> None:
    asset = make_asset(id="lineage-asset")
    db.add(asset)
    db.flush()
    observation = GridAssetObservation(
        id="lineage-observation",
        asset_id=asset.id,
        source_provider="Utility survey",
        observed_latitude=asset.latitude,
        observed_longitude=asset.longitude,
        coordinate_origin="manually_surveyed",
        coordinate_role="asset_point",
        coordinate_crs="EPSG:4326",
        coordinate_verification_status="unverified",
        verification_status="verified_official",
        raw_record_json="{}",
    )
    db.add(observation)
    db.flush()
    link_coordinate_source_observation(asset, observation)
    db.commit()

    body = client.get("/api/grid/assets/lineage-asset").json()
    assert body["coordinate_source_observation_id"] == "lineage-observation"
    assert body["verification_status"] == "verified_official"
    assert body["observations"][0]["coordinate_verification_status"] == "unverified"
    assert body["observations"][0]["coordinate_role"] == "asset_point"


def test_coordinate_lineage_helper_rejects_other_asset_and_coordinate_mismatch() -> None:
    asset = make_asset(id="asset-a")
    other_asset = make_asset(id="asset-b")
    wrong_owner = GridAssetObservation(
        id="wrong-owner",
        asset_id=other_asset.id,
        source_provider="Provider",
        observed_latitude=asset.latitude,
        observed_longitude=asset.longitude,
        coordinate_crs="EPSG:4326",
    )
    wrong_point = GridAssetObservation(
        id="wrong-point",
        asset_id=asset.id,
        source_provider="Provider",
        observed_latitude=asset.latitude + 1,
        observed_longitude=asset.longitude,
        coordinate_crs="EPSG:4326",
    )

    with pytest.raises(ValueError, match="same grid asset"):
        link_coordinate_source_observation(asset, wrong_owner)
    with pytest.raises(ValueError, match="must match"):
        link_coordinate_source_observation(asset, wrong_point)
    assert asset.coordinate_source_observation_id is None


def test_coordinate_verification_reference_is_redacted() -> None:
    observation = GridAssetObservationCreate(
        source_provider="Utility",
        coordinate_verification_reference="https://user:pass@example.gov/record?token=secret&id=2#private",
    )
    assert observation.coordinate_verification_reference == "https://example.gov/record?id=2"
