import json
from datetime import date, datetime, timezone
from io import StringIO

import pytest

from app.importers.npp_substations import (
    REVIEW_COLUMNS,
    import_npp_review_rows,
    read_review_csv_stream,
)
from app.models.grid_asset import GridAsset, GridAssetObservation


def row(**overrides):
    value = {
        "NPP Serial No": "1",
        "Name of Sub Stations": "Example 220 kV Substation",
        "Voltage Ratio (kV/kV)": "220/132",
        "Reported Capacity Value": "160",
        "Reported Capacity Unit": "MW/MVA",
        "Executing Agency": "Example STU",
        "Month of Completion": "APR-2025",
        "NPP Status": "completed_during_fy",
        "Internal Asset ID": "",
    }
    value.update(overrides)
    return value


def import_rows(db, rows, *, dry_run=False, source_url="https://npp.gov.in/public-reports/report.pdf", report_type="commissioned_yearly"):
    return import_npp_review_rows(
        db,
        rows=rows,
        report_type=report_type,
        report_title="Sub Stations Commissioned Yearly",
        source_url=source_url,
        reporting_date=date(2025, 3, 31),
        retrieved_at=datetime(2025, 4, 2, 10, 30, tzinfo=timezone.utc),
        dry_run=dry_run,
    )


def test_valid_supported_npp_record_preserves_provenance_and_capacity_semantics(db) -> None:
    result = import_rows(db, [row()], dry_run=False)
    asset = db.query(GridAsset).one()
    observation = db.query(GridAssetObservation).one()
    raw = json.loads(observation.raw_record_json)

    assert result.created == 1
    assert asset.name == "Example 220 kV Substation"
    assert asset.category == "substation"
    assert asset.source_provider == "National Power Portal (NPP)"
    assert asset.source_reference == "https://npp.gov.in/public-reports/report.pdf"
    assert asset.source_publication_date is None
    assert asset.source_as_of_date == date(2025, 3, 31)
    assert asset.latitude is None and asset.longitude is None
    assert observation.source_publication_date is None
    assert observation.source_as_of_date == date(2025, 3, 31)
    assert observation.observed_latitude is None and observation.observed_longitude is None
    assert observation.coordinate_verification_status is None
    assert observation.retrieved_at.replace(tzinfo=timezone.utc) == datetime(2025, 4, 2, 10, 30, tzinfo=timezone.utc)
    assert asset.imported_at.replace(tzinfo=timezone.utc) != observation.retrieved_at.replace(tzinfo=timezone.utc)
    assert asset.verification_status == "authorized_unverified"
    assert asset.transformer_rating_mva is None
    assert asset.latitude is None and asset.longitude is None
    assert asset.owner_utility is None
    assert observation.observed_transformer_rating_mva is None
    assert observation.observed_operational_status == "completed_during_fy"
    assert raw["report_title"] == "Sub Stations Commissioned Yearly"
    assert raw["source_values"]["Reported Capacity Value"] == "160"
    assert raw["source_values"]["Reported Capacity Unit"] == "MW/MVA"
    assert "not_verified_nameplate" in raw["capacity_semantics"]


def test_missing_coordinates_and_capacity_remain_missing(db) -> None:
    report = import_rows(
        db,
        [row(**{"Reported Capacity Value": "", "Reported Capacity Unit": "not_reported"})],
        dry_run=False,
    )
    asset = db.query(GridAsset).one()
    observation = db.query(GridAssetObservation).one()
    assert report.created == 1
    assert asset.latitude is None and asset.longitude is None
    assert asset.transformer_rating_mva is None
    assert observation.observed_latitude is None and observation.observed_longitude is None
    assert observation.observed_transformer_rating_mva is None
    assert any("no reported capacity" in note for note in report.actions[0].notes)


def test_invalid_capacity_units_block_entire_import(db) -> None:
    report = import_rows(db, [row(**{"Reported Capacity Unit": "kW"})], dry_run=False)
    assert report.created == 0
    assert any(issue.code == "invalid_capacity_unit" for issue in report.issues)
    assert db.query(GridAsset).count() == 0
    assert db.query(GridAssetObservation).count() == 0


def test_planned_under_construction_tested_and_commissioned_statuses_stay_distinct(db) -> None:
    statuses = ["planned", "under_construction", "tested", "commissioned"]
    rows = [row(**{"Name of Sub Stations": f"Status asset {status}", "NPP Status": status}) for status in statuses]
    import_rows(db, rows, dry_run=False, report_type="progress_status")
    assets = {asset.name: asset for asset in db.query(GridAsset).all()}
    observations = {obs.observed_name: obs for obs in db.query(GridAssetObservation).all()}

    assert assets["Status asset planned"].operational_status == "planned"
    assert assets["Status asset under_construction"].operational_status == "under_construction"
    assert assets["Status asset tested"].operational_status == "unknown"
    assert assets["Status asset commissioned"].operational_status == "unknown"
    assert [observations[f"Status asset {status}"].observed_operational_status for status in statuses] == statuses


def test_duplicate_import_is_idempotently_skipped(db) -> None:
    source_url = "https://npp.gov.in/public-reports/duplicate.pdf"
    import_rows(db, [row()], dry_run=False, source_url=source_url)
    second = import_rows(db, [row()], dry_run=False, source_url=source_url)
    assert second.duplicates_skipped == 1
    assert db.query(GridAsset).count() == 1
    assert db.query(GridAssetObservation).count() == 1


def test_explicitly_linked_conflicting_source_record_is_retained(db) -> None:
    first_url = "https://npp.gov.in/public-reports/first.pdf"
    second_url = "https://npp.gov.in/public-reports/revised.pdf"
    import_rows(db, [row()], dry_run=False, source_url=first_url)
    asset = db.query(GridAsset).one()
    db.commit()
    conflicting = row(**{
        "Name of Sub Stations": "Example Substation Revised",
        "Reported Capacity Value": "200",
        "Internal Asset ID": asset.id,
    })

    report = import_rows(db, [conflicting], dry_run=False, source_url=second_url)
    db.refresh(asset)
    assert report.conflicting_observations == 1
    assert asset.verification_status == "conflicting_records"
    observations = db.query(GridAssetObservation).filter_by(asset_id=asset.id).all()
    assert len(observations) == 2
    assert {observation.source_reference for observation in observations} == {first_url, second_url}
    assert {observation.observed_name for observation in observations} == {
        "Example 220 kV Substation", "Example Substation Revised"
    }


def test_conflict_detection_uses_as_of_date_and_preserves_distinct_vintages(db) -> None:
    first_result = import_rows(db, [row()], dry_run=False)
    asset = db.query(GridAsset).one()
    later_row = row(**{
        "Name of Sub Stations": "Example Substation later report",
        "Internal Asset ID": asset.id,
    })
    later_result = import_npp_review_rows(
        db,
        rows=[later_row],
        report_type="commissioned_yearly",
        report_title="Sub Stations Commissioned Yearly",
        source_url="https://npp.gov.in/public-reports/report.pdf",
        reporting_date=date(2026, 3, 31),
        retrieved_at=datetime(2026, 4, 2, 10, 30, tzinfo=timezone.utc),
        dry_run=False,
    )
    observations = db.query(GridAssetObservation).filter_by(asset_id=asset.id).order_by(
        GridAssetObservation.source_as_of_date
    ).all()

    assert first_result.created == 1
    assert later_result.conflicting_observations == 0
    assert [item.source_as_of_date for item in observations] == [date(2025, 3, 31), date(2026, 3, 31)]
    assert all(item.source_publication_date is None for item in observations)
    assert asset.verification_status == "authorized_unverified"


def test_same_vintage_conflict_is_detected_by_as_of_date(db) -> None:
    import_rows(db, [row()], dry_run=False)
    asset = db.query(GridAsset).one()
    conflict = row(**{
        "Name of Sub Stations": "Same vintage revised name",
        "Internal Asset ID": asset.id,
    })
    report = import_rows(db, [conflict], dry_run=False, source_url="https://npp.gov.in/public-reports/revision.pdf")

    assert report.conflicting_observations == 1
    observations = db.query(GridAssetObservation).filter_by(asset_id=asset.id).all()
    assert len(observations) == 2
    assert {item.source_as_of_date for item in observations} == {date(2025, 3, 31)}
    assert all(item.source_publication_date is None for item in observations)


def test_dry_run_does_not_persist_assets_or_observations(db) -> None:
    report = import_rows(db, [row()], dry_run=True)
    assert report.dry_run is True
    assert report.created == 1  # one creation is proposed in the review report
    assert db.query(GridAsset).count() == 0
    assert db.query(GridAssetObservation).count() == 0


def test_malformed_or_incomplete_review_csv_returns_validation_report() -> None:
    missing_header = StringIO("Name of Sub Stations,Voltage Ratio (kV/kV)\nA,220/132\n")
    rows, issues = read_review_csv_stream(missing_header)
    assert rows == []
    assert issues[0].code == "missing_columns"

    malformed = StringIO(",".join(REVIEW_COLUMNS) + '\n"unclosed\n')
    rows, issues = read_review_csv_stream(malformed)
    assert rows == []
    assert issues[0].code == "malformed_csv"


def test_import_failure_rolls_back_prior_rows_in_same_batch(db) -> None:
    rows = [
        row(),
        row(**{
            "NPP Serial No": "2",
            "Name of Sub Stations": "Second staged row",
            "Internal Asset ID": "missing-asset-id",
        }),
    ]
    with pytest.raises(ValueError, match="unknown Internal Asset ID"):
        import_rows(db, rows, dry_run=False)
    assert db.query(GridAsset).count() == 0
    assert db.query(GridAssetObservation).count() == 0


def test_naive_retrieval_timestamp_is_rejected(db) -> None:
    report = import_npp_review_rows(
        db,
        rows=[row()],
        report_type="commissioned_yearly",
        report_title="Sub Stations Commissioned Yearly",
        source_url="https://npp.gov.in/public-reports/report.pdf",
        reporting_date=date(2025, 3, 31),
        retrieved_at=datetime(2025, 4, 2, 10, 30),
        dry_run=False,
    )
    assert any(issue.code == "invalid_retrieval_timestamp" for issue in report.issues)
    assert db.query(GridAsset).count() == 0
