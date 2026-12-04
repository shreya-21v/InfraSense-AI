import csv
import calendar
import json
import math
from datetime import datetime, timedelta

import pytest

from app.services.energy_forecasting import (
    FEATURE_NAMES,
    ForecastError,
    area_to_sqm,
    load_bdg2_monthly_rows,
    load_model_artifact,
    predict_monthly_energy,
    train_bdg2_model,
)


def _write_fixture_dataset(directory, buildings=16):
    metadata_path = directory / "metadata.csv"
    electricity_path = directory / "electricity.csv"
    ids = [f"Test_{'warehouse' if index % 2 == 0 else 'industrial'}_{index}" for index in range(buildings)]
    with metadata_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["building_id", "primaryspaceusage", "sqm"],
        )
        writer.writeheader()
        for index, building_id in enumerate(ids):
            writer.writerow({
                "building_id": building_id,
                "primaryspaceusage": "Warehouse/storage" if index % 2 == 0 else "Manufacturing/industrial",
                "sqm": 100 + (index * 20),
            })
    with electricity_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["timestamp", *ids])
        for year in (2016, 2017):
            for month in range(1, 13):
                month_hours = calendar.monthrange(year, month)[1] * 24
                for hour in range(month_hours):
                    stamp = (datetime(year, month, 1) + timedelta(hours=hour)).isoformat(sep=" ")
                    writer.writerow([stamp, *[str(2 + i + month) for i in range(buildings)]])
    return metadata_path, electricity_path


def test_bdg2_loader_cleans_missing_rows_and_averages_calendar_months(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=1)
    rows, audit = load_bdg2_monthly_rows(metadata, electricity, minimum_buildings=1)

    assert len(rows) == 12
    assert rows[0]["facility_type"] == "warehouse"
    assert rows[0]["floor_area_sqm"] == 100
    assert rows[0]["month"] == 1
    assert rows[0]["monthly_energy_kwh"] == 2232.0
    assert rows[0]["valid_years"] == 2
    assert audit["usable_building_count"] == 1
    assert audit["target_unit"] == "kWh/month"
    assert len(audit["source_sha256"]) == 64


def test_bdg2_loader_drops_building_month_with_insufficient_coverage(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=1)
    source = electricity.read_text(encoding="utf-8")
    lines = source.splitlines()
    # Remove all of Jan 1 in both years; these incomplete monthly totals are excluded.
    for index, line in enumerate(lines):
        if line.startswith("2016-01-01") or line.startswith("2017-01-01"):
            lines[index] = line.rsplit(",", 1)[0] + ","
    electricity.write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows, audit = load_bdg2_monthly_rows(metadata, electricity, minimum_buildings=1)

    assert len(rows) == 11
    assert all(row["month"] != 1 for row in rows)
    assert audit["dropped_building_month_count"] == 1


def test_bdg2_loader_excludes_incomplete_year_month_without_scaling(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=1)
    lines = electricity.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if not line.startswith("2016-01-01 00:00:00")]
    electricity.write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows, audit = load_bdg2_monthly_rows(metadata, electricity, minimum_buildings=1)
    january = next(row for row in rows if row["month"] == 1)

    assert audit["coverage_threshold"] == 1.0
    assert january["monthly_energy_kwh"] == 2232.0
    assert january["valid_years"] == 1
    assert "incomplete months are excluded" in audit["target_definition"]


def test_bdg2_loader_rejects_duplicate_timestamps_that_could_mask_missing_hours(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=1)
    lines = electricity.read_text(encoding="utf-8").splitlines()
    missing_index = next(index for index, line in enumerate(lines) if line.startswith("2016-01-01 00:00:00"))
    lines.pop(missing_index)
    duplicate = next(line for line in lines if line.startswith("2016-01-01 01:00:00"))
    lines.append(duplicate)
    electricity.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(ForecastError, match="duplicate hourly timestamp"):
        load_bdg2_monthly_rows(metadata, electricity, minimum_buildings=1)


def test_training_is_reproducible_grouped_and_saves_safe_model(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=16)
    first_path = tmp_path / "model-1.json"
    second_path = tmp_path / "model-2.json"

    first = train_bdg2_model(metadata, electricity, first_path)
    second = train_bdg2_model(metadata, electricity, second_path)

    assert first["heldout_metrics"] == second["heldout_metrics"]
    assert first["heldout_model_comparison"] == second["heldout_model_comparison"]
    assert first["heldout_api_average_metrics"] == second["heldout_api_average_metrics"]
    assert first["heldout_api_average_baselines"] == second["heldout_api_average_baselines"]
    assert first["training_building_count"] == 12
    assert first["heldout_building_count"] == 4
    assert first["training_month_record_count"] + first["heldout_month_record_count"] == first["usable_month_records"]
    assert set(first["heldout_metrics"]) == {"mae_kwh_per_month", "rmse_kwh_per_month", "r2"}
    assert all(math.isfinite(value) for value in first["heldout_metrics"].values())
    assert first["heldout_metrics_level"].startswith("building_month_rows")
    assert first["heldout_api_average_metrics"]["independent_building_count"] <= 4
    assert first["heldout_api_average_metrics"]["evaluation_unit"].startswith("one average monthly")
    assert first["training_area_ranges_sqm"]["warehouse"]["minimum"] > 0
    artifact = load_model_artifact(first_path)
    assert artifact["metadata"]["feature_names"] == FEATURE_NAMES
    assert artifact["model"] == json.loads(second_path.read_text(encoding="utf-8"))["model"]


def test_area_conversion_and_missing_or_unsupported_inputs_are_explicit(tmp_path):
    assert area_to_sqm(1000, "sqft") == pytest.approx(92.90304)
    assert predict_monthly_energy({"facility_type": "cement", "area_value": 1000, "area_unit": "sqm"})["status"] == "unavailable"
    missing = predict_monthly_energy({"facility_type": "warehouse"}, model_path=tmp_path / "absent.json")
    assert missing["available"] is False
    assert missing["prediction_kwh_per_month"] is None
    assert "area" in missing["reason"].lower()


def test_prediction_output_and_invalid_model_are_rejected(tmp_path):
    metadata, electricity = _write_fixture_dataset(tmp_path, buildings=16)
    artifact_path = tmp_path / "model.json"
    train_bdg2_model(metadata, electricity, artifact_path)
    result = predict_monthly_energy(
        {"facility_type": "warehouse", "area_value": 200, "area_unit": "sqm"},
        model_path=artifact_path,
    )
    assert result["available"] is True
    assert result["unit"] == "kWh/month"
    assert math.isfinite(result["prediction_kwh_per_month"])
    assert result["prediction_kwh_per_month"] >= 0

    outside_range = predict_monthly_energy(
        {"facility_type": "warehouse", "area_value": 1, "area_unit": "sqm"},
        model_path=artifact_path,
    )
    assert outside_range["available"] is False
    assert outside_range["prediction_kwh_per_month"] is None
    assert "outside" in outside_range["reason"]
    assert "does not extrapolate" in outside_range["reason"]

    negative_artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    negative_artifact["model"] = {
        "kind": "linear_regression",
        "intercept": -1.0,
        "coefficients": [0.0] * len(FEATURE_NAMES),
    }
    negative_path = tmp_path / "negative-output-model.json"
    negative_path.write_text(json.dumps(negative_artifact), encoding="utf-8")
    negative_result = predict_monthly_energy(
        {"facility_type": "warehouse", "area_value": 200, "area_unit": "sqm"},
        model_path=negative_path,
    )
    assert negative_result["available"] is False
    assert negative_result["prediction_kwh_per_month"] is None
    assert "negative" in negative_result["reason"]

    legacy_artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    legacy_artifact["metadata"].pop("training_area_ranges_sqm")
    legacy_path = tmp_path / "legacy-model.json"
    legacy_path.write_text(json.dumps(legacy_artifact), encoding="utf-8")
    legacy_result = predict_monthly_energy(
        {"facility_type": "warehouse", "area_value": 200, "area_unit": "sqm"},
        model_path=legacy_path,
    )
    assert legacy_result["available"] is False
    assert "support is required" in legacy_result["reason"]

    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps({"schema_version": "1.0", "model": {}, "metadata": {}}), encoding="utf-8")
    invalid = predict_monthly_energy(
        {"facility_type": "warehouse", "area_value": 1000, "area_unit": "sqm"},
        model_path=bad_path,
    )
    assert invalid["available"] is False
    assert "invalid" in invalid["reason"].lower()


def test_model_loader_rejects_non_finite_parameters(tmp_path):
    path = tmp_path / "bad-model.json"
    path.write_text(
        json.dumps({
            "schema_version": "1.0",
            "metadata": {
                "model_version": "1.0.0",
                "feature_names": FEATURE_NAMES,
                "trained_at": "2026-11-22T00:00:00+00:00",
                "training_dataset": {"dataset_version": "test"},
                "heldout_metrics": {"mae_kwh_per_month": 1, "rmse_kwh_per_month": 1, "r2": 0.5},
                "feature_importance": {"floor area": 1.0},
                "limitations": ["Test fixture only."],
            },
            "model": {"kind": "linear_regression", "intercept": float("inf"), "coefficients": [0] * len(FEATURE_NAMES)},
        }),
        encoding="utf-8",
    )
    with pytest.raises(ForecastError):
        load_model_artifact(path)
