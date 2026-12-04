from app.main import app
import pytest


def test_energy_forecast_endpoint_returns_a_real_model_result(client):
    assert any(
        getattr(route, "path", None) == "/api/energy/forecast"
        and "POST" in getattr(route, "methods", set())
        for route in app.routes
    )
    response = client.post(
        "/api/energy/forecast",
        json={"facility_type": "warehouse", "area_value": 1457, "area_unit": "sqm"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["method"] == "supervised_machine_learning_forecast"
    assert body["unit"] == "kWh/month"
    assert body["facility_type"] == "warehouse"
    assert body["floor_area_value"] == 1457
    assert body["floor_area_unit"] == "sqm"
    assert body["floor_area_sqm"] == 1457
    assert body["prediction_kwh_per_month"] >= 0
    assert body["model"]["training_dataset"]["dataset_name"] == "Building Data Genome Project 2 (BDG2)"
    assert set(body["model"]["heldout_metrics"]) == {
        "mae_kwh_per_month",
        "rmse_kwh_per_month",
        "r2",
    }
    api_metrics = body["model"]["heldout_api_average_metrics"]
    assert api_metrics["evaluation_unit"].startswith("one average monthly")
    assert api_metrics["independent_building_count"] == 3
    assert api_metrics["heldout_building_count"] == 6
    assert api_metrics["actual_complete_building_count"] == 5
    assert api_metrics["unavailable_outside_training_support_count"] == 2
    assert api_metrics["unavailable_actual_incomplete_count"] == 1
    assert body["model"]["heldout_metrics_level"].startswith("building_month_rows")
    assert body["model"]["training_area_ranges_sqm"]["manufacturing"] == {
        "minimum": 965.0,
        "maximum": 10360.4,
    }


def test_energy_forecast_endpoint_handles_unsupported_and_missing_inputs(client):
    unsupported = client.post(
        "/api/energy/forecast",
        json={"facility_type": "cement", "area_value": 1000, "area_unit": "sqm"},
    )
    missing_area = client.post(
        "/api/energy/forecast",
        json={"facility_type": "warehouse"},
    )
    outside_training_range = client.post(
        "/api/energy/forecast",
        json={"facility_type": "manufacturing", "area_value": 500, "area_unit": "sqm"},
    )
    negative_prediction_area = client.post(
        "/api/energy/forecast",
        json={"facility_type": "warehouse", "area_value": 1000, "area_unit": "sqm"},
    )

    assert unsupported.status_code == 200
    assert unsupported.json()["available"] is False
    assert unsupported.json()["prediction_kwh_per_month"] is None
    assert "formula fallback" in unsupported.json()["reason"]
    assert missing_area.status_code == 200
    assert missing_area.json()["available"] is False
    assert missing_area.json()["prediction_kwh_per_month"] is None
    assert missing_area.json()["floor_area_value"] is None
    assert outside_training_range.status_code == 200
    assert outside_training_range.json()["available"] is False
    assert outside_training_range.json()["prediction_kwh_per_month"] is None
    assert "does not extrapolate" in outside_training_range.json()["reason"]
    assert outside_training_range.json()["floor_area_sqm"] == 500
    assert negative_prediction_area.status_code == 200
    assert negative_prediction_area.json()["available"] is False
    assert negative_prediction_area.json()["prediction_kwh_per_month"] is None
    assert negative_prediction_area.json()["method"] == "machine_learning_forecast_unavailable"
    assert "negative" in negative_prediction_area.json()["reason"]


def test_energy_forecast_endpoint_converts_square_feet_to_model_square_metres(client):
    area_sqft = 1457 / 0.09290304
    response = client.post(
        "/api/energy/forecast",
        json={"facility_type": "warehouse", "area_value": area_sqft, "area_unit": "sqft"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["floor_area_unit"] == "sqft"
    assert body["floor_area_value"] == pytest.approx(area_sqft)
    assert body["floor_area_sqm"] == pytest.approx(1457)
