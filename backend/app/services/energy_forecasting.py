"""Offline-trained, safely persisted academic building-energy prototype.

Training is deliberately separate from request handling. The deployed artifact is
plain JSON containing numeric model parameters; loading it never unpickles code.
"""

from __future__ import annotations

import csv
import calendar
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

MODEL_SCHEMA_VERSION = "1.0"
MODEL_VERSION = "1.0.0"
SUPPORTED_FACILITY_TYPES = {"warehouse", "manufacturing"}
AREA_TO_SQM = {
    "sqm": 1.0,
    "sqft": 0.09290304,
    "acre": 4046.8564224,
    "hectare": 10000.0,
}
FEATURE_NAMES = [
    "log_floor_area_sqm",
    "month_sin",
    "month_cos",
    "facility_type_manufacturing",
    "facility_type_warehouse",
]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "models" / "energy_forecast_v1.json"
DATASET_VERSION = "BDG2@9b97ccbe90096aff42ed4fd6493bf7ae692d7118"
DATASET_NAME = "Building Data Genome Project 2 (BDG2)"
DATASET_URL = "https://github.com/buds-lab/building-data-genome-project-2"
DATASET_LICENSE = "CC BY-SA 4.0 (repository license; cite BDG2 and retain attribution/share-alike terms)"
ACADEMIC_LIMITATIONS = [
    "Academic prototype only; not validated industrial forecasting or an engineering design estimate.",
    "Training observations are from North American and European non-residential buildings (2016–2017), not Indian facilities.",
    "Only the dataset's warehouse/storage and manufacturing/industrial categories are mapped; steel, cement, textile, pharmaceutical, and food-processing facilities are not separately represented.",
    "The training sample contains few matching buildings; held-out metrics are exploratory and may be unstable.",
    "Only facility category and floor area are used. Site climate/location, occupancy, connected load, and operating schedule are not modeled.",
    "Forecasts are unavailable when floor area is outside the category-specific training-building range; the model does not extrapolate beyond that support.",
    "The linear model can produce negative monthly values for some in-range inputs; those forecasts are returned as unavailable and are never clipped to zero.",
    "The output is an average monthly electricity consumption across calendar months, not peak demand, installed capacity, grid capacity, or a site-specific utility forecast.",
]


class ForecastError(ValueError):
    pass


def area_to_sqm(area_value: Any, area_unit: Any) -> float:
    try:
        value = float(area_value)
    except (TypeError, ValueError) as exc:
        raise ForecastError("A positive floor area is required for the ML forecast.") from exc
    if not math.isfinite(value) or value <= 0:
        raise ForecastError("Floor area must be a finite positive number for the ML forecast.")
    factor = AREA_TO_SQM.get(str(area_unit or "").strip().lower())
    if factor is None:
        raise ForecastError("A supported floor-area unit (sqm, sqft, acre, hectare) is required.")
    result = value * factor
    if not math.isfinite(result) or result <= 0:
        raise ForecastError("Converted floor area must be a finite positive number.")
    return result


def _features(facility_type: str, floor_area_sqm: float, month: int) -> list[float]:
    if facility_type not in SUPPORTED_FACILITY_TYPES:
        raise ForecastError(
            "The academic model supports only warehouse and generic manufacturing facilities."
        )
    if not 1 <= int(month) <= 12:
        raise ForecastError("Month must be an integer from 1 to 12.")
    if not math.isfinite(floor_area_sqm) or floor_area_sqm <= 0:
        raise ForecastError("Floor area must be a finite positive number.")
    angle = (2.0 * math.pi * (int(month) - 1)) / 12.0
    return [
        math.log(floor_area_sqm),
        math.sin(angle),
        math.cos(angle),
        1.0 if facility_type == "manufacturing" else 0.0,
        1.0 if facility_type == "warehouse" else 0.0,
    ]


def _unavailable(reason: str) -> dict[str, Any]:
    return {
        "status": "unavailable",
        "available": False,
        "prediction_kwh_per_month": None,
        "unit": "kWh/month",
        "method": "machine_learning_forecast_unavailable",
        "reason": reason,
        "model": None,
        "limitations": list(ACADEMIC_LIMITATIONS),
    }


def _forecast_input_details(facility: dict[str, Any]) -> dict[str, Any]:
    area_value = facility.get("area_value")
    area_unit = facility.get("area_unit")
    area_sqm = None
    if area_value is not None and area_unit is not None:
        try:
            area_sqm = area_to_sqm(area_value, area_unit)
        except ForecastError:
            pass
    return {
        "facility_type": facility.get("facility_type"),
        "floor_area_value": area_value,
        "floor_area_unit": area_unit,
        "floor_area_sqm": area_sqm,
    }


def predict_monthly_energy(
    facility: dict[str, Any], model_path: str | Path | None = None
) -> dict[str, Any]:
    """Predict the average calendar-month electricity use, or explain why not."""
    facility_type = str(facility.get("facility_type") or "").strip().lower()
    input_details = _forecast_input_details(facility)
    if facility_type not in SUPPORTED_FACILITY_TYPES:
        return {
            **_unavailable(
            "No trained dataset coverage is available for this facility category; no formula fallback is returned as an ML prediction."
            ),
            **input_details,
        }
    try:
        floor_area_sqm = area_to_sqm(facility.get("area_value"), facility.get("area_unit"))
    except ForecastError as exc:
        return {**_unavailable(str(exc)), **input_details}

    artifact_path = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    try:
        artifact = load_model_artifact(artifact_path)
    except FileNotFoundError:
        return {**_unavailable("No trained model artifact is installed. Run the documented offline training command after staging the licensed dataset."), **input_details}
    except (OSError, json.JSONDecodeError, ForecastError) as exc:
        return {**_unavailable(f"The trained model artifact is unavailable or invalid: {exc}"), **input_details}

    model = artifact["model"]
    support = artifact["metadata"].get("training_area_ranges_sqm")
    if isinstance(support, dict):
        category_range = support.get(facility_type)
        if not isinstance(category_range, dict):
            return {**_unavailable("The training split has no recorded floor-area support for this facility category."), **input_details}
        minimum, maximum = category_range.get("minimum"), category_range.get("maximum")
        if not _finite_number(minimum) or not _finite_number(maximum) or minimum <= 0 or maximum < minimum:
            return {**_unavailable("The model artifact has invalid training floor-area support metadata."), **input_details}
        if floor_area_sqm < minimum or floor_area_sqm > maximum:
            return {
                **_unavailable(
                f"Floor area {floor_area_sqm:g} sqm is outside the {facility_type} training range "
                f"({minimum:g}–{maximum:g} sqm); the model does not extrapolate beyond training support."
                ),
                **input_details,
            }
    values = [_predict_one(model, _features(facility_type, floor_area_sqm, month)) for month in range(1, 13)]
    if not values or any(not math.isfinite(value) or value < 0 for value in values):
        return {**_unavailable("The model produced an invalid or negative energy value; it was not reported."), **input_details}
    prediction = sum(values) / len(values)
    if not math.isfinite(prediction) or prediction < 0:
        return {**_unavailable("The model produced an invalid or negative energy value; it was not reported."), **input_details}

    metadata = artifact["metadata"]
    return {
        "status": "available",
        "available": True,
        "prediction_kwh_per_month": prediction,
        "unit": "kWh/month",
        "target_definition": metadata.get("target_definition", "Mean electricity consumption per calendar month based on complete recorded calendar months."),
        "method": "supervised_machine_learning_forecast",
        "model": metadata,
        "limitations": list(metadata.get("limitations", ACADEMIC_LIMITATIONS)),
        "explanation": "Inputs used: facility category and floor area. A calendar-year average is computed from twelve modelled month-of-year values. Global permutation importance describes model sensitivity, not causation.",
        **input_details,
    }


def load_model_artifact(path: str | Path) -> dict[str, Any]:
    """Load and strictly validate the non-executable JSON model artifact."""
    with Path(path).open(encoding="utf-8") as file:
        artifact = json.load(file, parse_constant=_reject_json_constant)
    if not isinstance(artifact, dict) or artifact.get("schema_version") != MODEL_SCHEMA_VERSION:
        raise ForecastError("Unsupported model artifact schema.")
    metadata = artifact.get("metadata")
    model = artifact.get("model")
    if not isinstance(metadata, dict) or not isinstance(model, dict):
        raise ForecastError("Model artifact must include metadata and model objects.")
    if metadata.get("model_version") != MODEL_VERSION:
        raise ForecastError("Unsupported trained model version.")
    if metadata.get("feature_names") != FEATURE_NAMES:
        raise ForecastError("Model feature list does not match the serving implementation.")
    if not isinstance(metadata.get("trained_at"), str):
        raise ForecastError("Model training timestamp is missing.")
    dataset = metadata.get("training_dataset")
    if not isinstance(dataset, dict) or not isinstance(dataset.get("dataset_version"), str):
        raise ForecastError("Model training dataset provenance is missing.")
    metrics = metadata.get("heldout_metrics")
    if not isinstance(metrics, dict) or not all(
        _finite_number(metrics.get(key)) for key in ("mae_kwh_per_month", "rmse_kwh_per_month", "r2")
    ):
        raise ForecastError("Held-out model metrics must be finite MAE, RMSE, and R² values.")
    if metrics["mae_kwh_per_month"] < 0 or metrics["rmse_kwh_per_month"] < 0:
        raise ForecastError("Held-out MAE and RMSE cannot be negative.")
    ranges = metadata.get("training_area_ranges_sqm")
    if not isinstance(ranges, dict) or not ranges:
        raise ForecastError("Training floor-area support is required to prevent unsupported extrapolation.")
    for category, bounds in ranges.items():
        if category not in SUPPORTED_FACILITY_TYPES or not isinstance(bounds, dict):
            raise ForecastError("Training floor-area support contains an unsupported category.")
        minimum, maximum = bounds.get("minimum"), bounds.get("maximum")
        if not _finite_number(minimum) or not _finite_number(maximum) or minimum <= 0 or maximum < minimum:
            raise ForecastError("Training floor-area support bounds are invalid.")
    importance = metadata.get("feature_importance")
    if not isinstance(importance, dict) or not all(
        isinstance(name, str) and _finite_number(value) for name, value in importance.items()
    ):
        raise ForecastError("Feature-importance metadata must contain finite numeric values.")
    limitations = metadata.get("limitations")
    if not isinstance(limitations, list) or not all(isinstance(item, str) for item in limitations):
        raise ForecastError("Model limitations must be recorded as text.")
    kind = model.get("kind")
    if kind == "linear_regression":
        coefficients = model.get("coefficients")
        if not isinstance(coefficients, list) or len(coefficients) != len(FEATURE_NAMES):
            raise ForecastError("Linear model coefficients do not match the feature list.")
        if not all(_finite_number(value) for value in coefficients) or not _finite_number(model.get("intercept")):
            raise ForecastError("Linear model parameters must be finite numbers.")
    elif kind == "random_forest":
        trees = model.get("trees")
        if not isinstance(trees, list) or not trees or len(trees) > 500:
            raise ForecastError("Random forest must contain between 1 and 500 trees.")
        for tree in trees:
            _validate_tree(tree)
    else:
        raise ForecastError("Unsupported model kind.")
    return artifact


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _reject_json_constant(value: str) -> None:
    raise ForecastError(f"Non-standard JSON numeric constant {value} is not permitted.")


def _validate_tree(tree: Any) -> None:
    if not isinstance(tree, dict):
        raise ForecastError("Random forest tree must be an object.")
    keys = ("left", "right", "feature", "threshold", "value")
    arrays = [tree.get(key) for key in keys]
    if any(not isinstance(array, list) or not array for array in arrays):
        raise ForecastError("Random forest tree arrays are missing.")
    count = len(arrays[0])
    if any(len(array) != count for array in arrays):
        raise ForecastError("Random forest tree arrays have inconsistent lengths.")
    if count > 20000:
        raise ForecastError("Random forest tree exceeds the safe node limit.")
    for index in range(count):
        left, right, feature = arrays[0][index], arrays[1][index], arrays[2][index]
        threshold, value = arrays[3][index], arrays[4][index]
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in (left, right, feature)):
            raise ForecastError("Tree child and feature indexes must be integers.")
        if not _finite_number(threshold) or not _finite_number(value):
            raise ForecastError("Tree thresholds and values must be finite.")
        if left == -1 and right == -1:
            continue
        if not (0 <= left < count and 0 <= right < count and 0 <= feature < len(FEATURE_NAMES)):
            raise ForecastError("Tree contains an invalid branch index.")
        if left == index or right == index:
            raise ForecastError("Tree contains a self-referencing branch.")


def _predict_one(model: dict[str, Any], row: list[float]) -> float:
    if model["kind"] == "linear_regression":
        return float(model["intercept"]) + sum(
            float(coefficient) * value for coefficient, value in zip(model["coefficients"], row, strict=True)
        )
    tree_predictions = []
    for tree in model["trees"]:
        node = 0
        for _ in range(len(tree["left"])):
            left = tree["left"][node]
            right = tree["right"][node]
            if left == -1 and right == -1:
                break
            node = left if row[tree["feature"][node]] <= tree["threshold"][node] else right
        else:
            raise ForecastError("Model tree traversal exceeded its node limit.")
        tree_predictions.append(float(tree["value"][node]))
    return sum(tree_predictions) / len(tree_predictions)


def _training_features(facility_type: str, area_sqm: float, month: int) -> list[float]:
    return _features(facility_type, area_sqm, month)


def load_bdg2_monthly_rows(
    metadata_path: str | Path,
    electricity_path: str | Path,
    *,
    minimum_buildings: int = 16,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read actual BDG2 files and return grouped, coverage-screened monthly rows.

    Empty/invalid readings are omitted. Building-month-year totals are retained
    only when every hourly timestamp has a finite nonnegative reading. Incomplete
    months are excluded rather than scaled or imputed, then complete matching
    calendar months are averaged across available years.
    """
    metadata: dict[str, tuple[str, float]] = {}
    metadata_count = 0
    category_counts: dict[str, int] = defaultdict(int)
    with Path(metadata_path).open(newline="", encoding="utf-8") as file:
        for record in csv.DictReader(file):
            metadata_count += 1
            category = (record.get("primaryspaceusage") or "").strip().casefold()
            if category == "warehouse/storage":
                facility_type = "warehouse"
            elif category == "manufacturing/industrial":
                facility_type = "manufacturing"
            else:
                continue
            area = _float_or_none(record.get("sqm"))
            if area is None or area <= 0:
                continue
            building_id = (record.get("building_id") or "").strip()
            if not building_id:
                continue
            metadata[building_id] = (facility_type, area)
            category_counts[facility_type] += 1

    totals: dict[tuple[str, int, int], list[float]] = defaultdict(lambda: [0.0, 0.0])
    expected_hours: dict[tuple[int, int], int] = defaultdict(int)
    meter_columns: list[tuple[int, str]] = []
    seen_timestamps: set[datetime] = set()
    row_count = 0
    with Path(electricity_path).open(newline="", encoding="utf-8") as file:
        reader = csv.reader(file)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ForecastError("BDG2 electricity file is empty.") from exc
        meter_columns = [(index, name) for index, name in enumerate(header[1:], start=1) if name in metadata]
        if not meter_columns:
            raise ForecastError("No supported facility categories match electricity meter columns.")
        for record in reader:
            if not record:
                continue
            row_count += 1
            try:
                timestamp = datetime.fromisoformat(record[0].replace("Z", "+00:00"))
            except (ValueError, TypeError) as exc:
                raise ForecastError("BDG2 contains an invalid timestamp.") from exc
            if timestamp in seen_timestamps:
                raise ForecastError("BDG2 contains a duplicate hourly timestamp; complete-month coverage cannot be verified.")
            seen_timestamps.add(timestamp)
            year_month = (timestamp.year, timestamp.month)
            expected_hours[year_month] = calendar.monthrange(timestamp.year, timestamp.month)[1] * 24
            for column, building_id in meter_columns:
                if column >= len(record) or not record[column].strip():
                    continue
                value = _float_or_none(record[column])
                if value is None or value < 0:
                    continue
                aggregate = totals[(building_id, timestamp.year, timestamp.month)]
                aggregate[0] += value
                aggregate[1] += 1

    if expected_hours:
        current_year, current_month = min(expected_hours)
        last_year, last_month = max(expected_hours)
        while (current_year, current_month) <= (last_year, last_month):
            expected_hours[(current_year, current_month)] = calendar.monthrange(current_year, current_month)[1] * 24
            if current_month == 12:
                current_year, current_month = current_year + 1, 1
            else:
                current_month += 1

    by_building_month: dict[tuple[str, int], list[float]] = defaultdict(list)
    valid_year_month_count = 0
    incomplete_month_year_count = 0
    for (building_id, year, month), (total, count) in totals.items():
        expected = expected_hours.get((year, month), 0)
        if expected and count == expected and total > 0:
            by_building_month[(building_id, month)].append(total)
            valid_year_month_count += 1
        elif expected and count < expected:
            incomplete_month_year_count += 1

    rows: list[dict[str, Any]] = []
    for (building_id, month), values in sorted(by_building_month.items()):
        facility_type, area_sqm = metadata[building_id]
        rows.append(
            {
                "building_id": building_id,
                "facility_type": facility_type,
                "floor_area_sqm": area_sqm,
                "month": month,
                "monthly_energy_kwh": sum(values) / len(values),
                "valid_years": len(values),
            }
        )
    source_hash = _combined_sha256([Path(metadata_path), Path(electricity_path)])
    audit = {
        "dataset_name": DATASET_NAME,
        "dataset_version": DATASET_VERSION,
        "dataset_url": DATASET_URL,
        "dataset_license": DATASET_LICENSE,
        "source_sha256": source_hash,
        "metadata_record_count": metadata_count,
        "matching_category_buildings": len(metadata),
        "category_metadata_counts": dict(category_counts),
        "matching_electricity_meter_count": len(meter_columns),
        "hourly_record_count": row_count,
        "coverage_threshold": 1.0,
        "incomplete_building_month_year_count_excluded": max(
            0, len(meter_columns) * len(expected_hours) - valid_year_month_count
        ),
        "observed_incomplete_building_month_year_count_excluded": incomplete_month_year_count,
        "valid_building_month_year_count": valid_year_month_count,
        "usable_building_count": len({row["building_id"] for row in rows}),
        "usable_building_month_count": len(rows),
        "dropped_building_month_count": max(0, len({row['building_id'] for row in rows}) * 12 - len(rows)),
        "target_definition": "Mean electricity consumption per calendar month, averaging only complete matching 2016/2017 hourly months; incomplete months are excluded without scaling or imputation.",
        "target_unit": "kWh/month",
        "limitations": list(ACADEMIC_LIMITATIONS),
    }
    if audit["usable_building_count"] < minimum_buildings:
        raise ForecastError("At least 16 usable buildings are required for a grouped prototype evaluation.")
    return rows, audit


def train_bdg2_model(
    metadata_path: str | Path,
    electricity_path: str | Path,
    artifact_path: str | Path,
) -> dict[str, Any]:
    """Compare grouped models, test on held-out buildings, and save safe JSON."""
    try:
        import numpy as np
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.linear_model import LinearRegression
        from sklearn.model_selection import GroupKFold, GroupShuffleSplit
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    except ImportError as exc:
        raise ForecastError("Install the declared scikit-learn training dependency before training.") from exc

    rows, audit = load_bdg2_monthly_rows(metadata_path, electricity_path)
    matrix = np.asarray(
        [_training_features(row["facility_type"], row["floor_area_sqm"], row["month"]) for row in rows],
        dtype=float,
    )
    target = np.asarray([row["monthly_energy_kwh"] for row in rows], dtype=float)
    groups = np.asarray([row["building_id"] for row in rows], dtype=object)
    if not np.isfinite(matrix).all() or not np.isfinite(target).all() or (target < 0).any():
        raise ForecastError("Training matrix contains invalid features or targets.")

    split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=2026)
    train_indices, test_indices = next(split.split(matrix, target, groups))
    train_groups = np.unique(groups[train_indices])
    heldout_groups = np.unique(groups[test_indices])
    train_group_set, heldout_group_set = set(train_groups), set(heldout_groups)
    if train_group_set & heldout_group_set:
        raise ForecastError("A building appears in both training and held-out splits.")
    if len(train_groups) < 8 or len(heldout_groups) < 4:
        raise ForecastError("Grouped split has too few independent buildings for model evaluation.")

    candidates = {
        "linear_regression": lambda: LinearRegression(),
        "random_forest": lambda: RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=2,
            max_features=1.0,
            random_state=2026,
            n_jobs=1,
        ),
    }
    cv = GroupKFold(n_splits=min(4, len(train_groups)))
    comparison: dict[str, dict[str, float]] = {}
    for name, factory in candidates.items():
        fold_mae: list[float] = []
        for fit_indices, validation_indices in cv.split(matrix[train_indices], target[train_indices], groups[train_indices]):
            fit_rows = train_indices[fit_indices]
            validation_rows = train_indices[validation_indices]
            if set(groups[fit_rows]) & set(groups[validation_rows]):
                raise ForecastError("Grouped cross-validation split a building across fit and validation folds.")
            estimator = factory().fit(matrix[fit_rows], target[fit_rows])
            fold_mae.append(float(mean_absolute_error(target[validation_rows], estimator.predict(matrix[validation_rows]))))
        comparison[name] = {"group_cv_mean_mae_kwh": sum(fold_mae) / len(fold_mae), "fold_count": float(len(fold_mae))}

    selected_name = min(candidates, key=lambda name: comparison[name]["group_cv_mean_mae_kwh"])
    estimator = candidates[selected_name]().fit(matrix[train_indices], target[train_indices])
    heldout_comparison: dict[str, dict[str, float]] = {}
    for name, factory in candidates.items():
        candidate = estimator if name == selected_name else factory().fit(matrix[train_indices], target[train_indices])
        predictions = candidate.predict(matrix[test_indices])
        heldout_comparison[name] = {
            "mae_kwh_per_month": float(mean_absolute_error(target[test_indices], predictions)),
            "rmse_kwh_per_month": float(math.sqrt(mean_squared_error(target[test_indices], predictions))),
            "r2": float(r2_score(target[test_indices], predictions)),
        }
    if not all(math.isfinite(value) for result in heldout_comparison.values() for value in result.values()):
        raise ForecastError("Held-out evaluation produced non-finite metrics.")
    test_metrics = heldout_comparison[selected_name]

    # Evaluate the API's twelve-month output only where a complete 12-month
    # actual target exists and the input is inside training support. Preserve
    # separate diagnostics for complete held-out targets outside support.
    train_buildings: dict[str, dict[str, Any]] = {}
    heldout_buildings: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        group = str(row["building_id"])
        target_group = train_buildings if group in train_group_set else heldout_buildings
        entry = target_group.setdefault(group, {
            "facility_type": row["facility_type"],
            "floor_area_sqm": float(row["floor_area_sqm"]),
            "actuals": [],
            "predictions": [],
        })
        entry["actuals"].append(float(row["monthly_energy_kwh"]))

    for record in heldout_buildings.values():
        prediction_matrix = np.asarray([
            _training_features(record["facility_type"], record["floor_area_sqm"], month)
            for month in range(1, 13)
        ], dtype=float)
        record["predictions"] = [float(value) for value in estimator.predict(prediction_matrix)]

    def metric_summary(actual: list[float], predicted: list[float]) -> dict[str, float]:
        return {
            "mae_kwh_per_month": float(mean_absolute_error(actual, predicted)),
            "rmse_kwh_per_month": float(math.sqrt(mean_squared_error(actual, predicted))),
            "r2": float(r2_score(actual, predicted)),
        }

    def calendar_average(values: list[float]) -> float:
        if len(values) != 12:
            raise ForecastError("A 12-month facility average requires all twelve calendar-month values.")
        return sum(values) / 12.0

    train_facility_means = {
        group: calendar_average(record["actuals"])
        for group, record in train_buildings.items()
        if len(record["actuals"]) == 12
    }
    if not train_facility_means:
        raise ForecastError("No training building has a complete twelve-month actual target for baseline evaluation.")
    global_mean = sum(train_facility_means.values()) / len(train_facility_means)
    category_values: dict[str, list[float]] = defaultdict(list)
    for group, value in train_facility_means.items():
        category_values[train_buildings[group]["facility_type"]].append(value)
    training_area_ranges: dict[str, dict[str, float]] = {}
    for category in sorted({record["facility_type"] for record in train_buildings.values()}):
        areas = [record["floor_area_sqm"] for record in train_buildings.values() if record["facility_type"] == category]
        training_area_ranges[category] = {"minimum": min(areas), "maximum": max(areas)}

    heldout_ids = sorted(heldout_buildings)
    api_supported_ids: list[str] = []
    complete_actual_ids: list[str] = []
    heldout_api_predictions: list[dict[str, Any]] = []
    for group in heldout_ids:
        record = heldout_buildings[group]
        area_range = training_area_ranges.get(record["facility_type"])
        has_complete_actual = len(record["actuals"]) == 12
        actual = calendar_average(record["actuals"]) if has_complete_actual else None
        if has_complete_actual:
            complete_actual_ids.append(group)
        within_area_support = (
            area_range is not None
            and area_range["minimum"] <= record["floor_area_sqm"] <= area_range["maximum"]
        )
        diagnostic_prediction = calendar_average(record["predictions"])
        valid_prediction = all(math.isfinite(value) and value >= 0 for value in record["predictions"])
        served_prediction = diagnostic_prediction if within_area_support and valid_prediction else None
        if has_complete_actual and within_area_support and valid_prediction:
            api_supported_ids.append(group)
        if not has_complete_actual:
            evaluation_status = "actual_unavailable_incomplete_month_coverage"
        elif not within_area_support:
            evaluation_status = "not_api_evaluated_outside_training_area_range"
        elif not valid_prediction:
            evaluation_status = "not_api_evaluated_invalid_model_output"
        else:
            evaluation_status = "evaluated_api_supported"
        heldout_api_predictions.append({
            "building_id": group,
            "facility_type": record["facility_type"],
            "actual_average_kwh_per_month": actual,
            "predicted_average_kwh_per_month": served_prediction,
            "unserved_model_diagnostic_average_kwh_per_month": diagnostic_prediction,
            "api_status": (
                "unavailable_outside_training_area_range" if not within_area_support else
                "unavailable_invalid_model_output" if not valid_prediction else "available"
            ),
            "evaluation_status": evaluation_status,
            "complete_actual_month_count": len(record["actuals"]),
            "floor_area_sqm": record["floor_area_sqm"],
        })

    if not api_supported_ids:
        raise ForecastError("No held-out buildings fall within the model's training input support.")
    facility_actuals = [calendar_average(heldout_buildings[group]["actuals"]) for group in api_supported_ids]
    facility_predictions = [calendar_average(heldout_buildings[group]["predictions"]) for group in api_supported_ids]
    if any(heldout_buildings[group]["facility_type"] not in category_values for group in api_supported_ids):
        raise ForecastError("A training-only category mean baseline is unavailable for an evaluated category.")
    baselines = {
        "training_global_mean": metric_summary(facility_actuals, [global_mean] * len(api_supported_ids)),
        "training_category_mean": metric_summary(
            facility_actuals,
            [sum(category_values[heldout_buildings[group]["facility_type"]]) /
             len(category_values[heldout_buildings[group]["facility_type"]]) for group in api_supported_ids],
        ),
    }
    api_average_metrics = metric_summary(facility_actuals, facility_predictions)

    if not complete_actual_ids:
        raise ForecastError("No held-out building has a complete twelve-month target for facility-level diagnostics.")
    if any(heldout_buildings[group]["facility_type"] not in category_values for group in complete_actual_ids):
        raise ForecastError("A training-only category mean baseline is unavailable for a complete held-out category.")
    complete_actuals = [calendar_average(heldout_buildings[group]["actuals"]) for group in complete_actual_ids]
    complete_model_diagnostics = [calendar_average(heldout_buildings[group]["predictions"]) for group in complete_actual_ids]
    complete_category_means = [
        sum(category_values[heldout_buildings[group]["facility_type"]]) /
        len(category_values[heldout_buildings[group]["facility_type"]])
        for group in complete_actual_ids
    ]
    all_complete_baselines = {
        "training_global_mean": metric_summary(complete_actuals, [global_mean] * len(complete_actual_ids)),
        "training_category_mean": metric_summary(complete_actuals, complete_category_means),
    }
    all_complete_diagnostic_metrics = metric_summary(complete_actuals, complete_model_diagnostics)

    importance_model = candidates[selected_name]().fit(matrix[train_indices], target[train_indices])
    from sklearn.inspection import permutation_importance

    permutation = permutation_importance(
        importance_model,
        matrix[test_indices],
        target[test_indices],
        scoring="neg_mean_absolute_error",
        n_repeats=10,
        random_state=2026,
        n_jobs=1,
    )
    feature_groups = {
        "floor area": [0],
        "month of year": [1, 2],
        "facility category": [3, 4],
    }
    feature_importance = {
        name: float(sum(permutation.importances_mean[index] for index in indices))
        for name, indices in feature_groups.items()
    }

    model = _serialize_estimator(selected_name, estimator)
    metadata = {
        "model_name": "Random Forest Regressor" if selected_name == "random_forest" else "Linear Regression",
        "algorithm": selected_name,
        "model_version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_dataset": audit,
        "feature_names": list(FEATURE_NAMES),
        "input_features": ["facility_type", "floor_area_sqm", "calendar_month_internal"],
        "target_definition": audit["target_definition"],
        "target_unit": "kWh/month",
        "usable_month_records": len(rows),
        "training_month_record_count": int(len(train_indices)),
        "heldout_month_record_count": int(len(test_indices)),
        "training_building_count": int(len(train_groups)),
        "heldout_building_count": int(len(heldout_groups)),
        "heldout_metrics": test_metrics,
        "heldout_metrics_level": "building_month_rows; months are clustered within buildings and are not independent buildings",
        "heldout_api_average_metrics": {
            **api_average_metrics,
            "building_count": len(api_supported_ids),
            "independent_building_count": len(api_supported_ids),
            "heldout_building_count": len(heldout_ids),
            "actual_complete_building_count": len(complete_actual_ids),
            "unavailable_outside_training_support_count": sum(
                1 for item in heldout_api_predictions if item["api_status"] != "available"
            ),
            "unavailable_actual_incomplete_count": sum(
                1 for item in heldout_api_predictions if item["evaluation_status"] == "actual_unavailable_incomplete_month_coverage"
            ),
            "evaluation_unit": "one average monthly consumption per held-out building, averaged over its twelve calendar months",
        },
        "heldout_api_average_baselines": baselines,
        "heldout_all_complete_average_diagnostic": {
            "model": all_complete_diagnostic_metrics,
            "baselines": all_complete_baselines,
            "complete_actual_building_count": len(complete_actual_ids),
            "heldout_building_count": len(heldout_ids),
            "incomplete_actual_excluded_count": len(heldout_ids) - len(complete_actual_ids),
            "outside_training_area_support_count": sum(
                1 for item in heldout_api_predictions if item["api_status"] != "available"
            ),
            "evaluation_unit": "twelve-month actual averages for complete held-out targets; raw model diagnostic includes out-of-support cases not served by API",
        },
        "training_area_ranges_sqm": training_area_ranges,
        "heldout_building_predictions": heldout_api_predictions,
        "heldout_model_comparison": heldout_comparison,
        "grouped_cross_validation": comparison,
        "model_selection": "Lowest mean grouped cross-validation MAE on the training buildings; final metrics use a separate held-out building split.",
        "feature_importance": feature_importance,
        "feature_importance_method": "Grouped permutation importance on held-out buildings; sensitivity measure, not causal explanation.",
        "random_seed": 2026,
        "limitations": list(ACADEMIC_LIMITATIONS),
    }
    artifact = {"schema_version": MODEL_SCHEMA_VERSION, "metadata": metadata, "model": model}
    validate_model_shape(artifact)
    destination = Path(artifact_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(artifact, indent=2, allow_nan=False), encoding="utf-8")
    # Re-open what was written; this also guards the serving schema before use.
    load_model_artifact(destination)
    return metadata


def validate_model_shape(artifact: dict[str, Any]) -> None:
    """Validate a newly created in-memory artifact without invoking a loader."""
    if artifact.get("schema_version") != MODEL_SCHEMA_VERSION:
        raise ForecastError("Unsupported model artifact schema.")
    metadata = artifact.get("metadata")
    if not isinstance(metadata, dict):
        raise ForecastError("Training metadata is missing.")
    metadata["model_version"] = MODEL_VERSION


def _serialize_estimator(name: str, estimator: Any) -> dict[str, Any]:
    if name == "linear_regression":
        return {
            "kind": "linear_regression",
            "intercept": float(estimator.intercept_),
            "coefficients": [float(value) for value in estimator.coef_],
        }
    trees = []
    for fitted_tree in estimator.estimators_:
        structure = fitted_tree.tree_
        trees.append(
            {
                "left": [int(value) for value in structure.children_left],
                "right": [int(value) for value in structure.children_right],
                "feature": [int(value) for value in structure.feature],
                "threshold": [float(value) if math.isfinite(float(value)) else 0.0 for value in structure.threshold],
                "value": [float(value[0][0]) for value in structure.value],
            }
        )
    return {"kind": "random_forest", "trees": trees}


def _float_or_none(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _combined_sha256(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()
