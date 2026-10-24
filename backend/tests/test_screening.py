from app.services.screening import SITE_CAPACITY_MESSAGE, run_screening


def _base_facility() -> dict:
    return {"latitude": 28.61, "longitude": 77.21, "name": "Test"}


def test_missing_capacity_never_confirms_spare() -> None:
    result = run_screening(
        facility=_base_facility(),
        energy={"available": True, "method": "user_provided_monthly_energy", "monthly_energy_mwh": 10, "peak": {}},
        infrastructure={
            "available": True,
            "features": [
                {
                    "power_tag": "substation",
                    "distance_m": 2000,
                    "osm_id": 1,
                    "name": "Example substation",
                    "voltage_kv": [220],
                }
            ],
        },
        grid_context={"available": True, "data_classification": "official"},
    )
    cap = result["site_specific_capacity"]
    assert cap["confirmed_spare_capacity"] is False
    assert cap["official_approval"] is False
    assert cap["available_connection"] is False
    assert cap["evaluated"] is False
    blob = str(result).lower()
    assert "confirmed spare capacity" not in blob or "could not" in SITE_CAPACITY_MESSAGE.lower()
    assert result["category"] == "positive_preliminary_indicators"
    assert "not official" in result["disclaimer"].lower()


def test_no_data_insufficient() -> None:
    result = run_screening(
        facility=_base_facility(),
        energy={"available": False, "peak": {}},
        infrastructure={"available": False, "features": [], "error": "timeout"},
        grid_context={"available": False},
    )
    assert result["category"] == "insufficient_data"
    assert result["site_specific_capacity"]["confirmed_spare_capacity"] is False


def test_grid_context_does_not_imply_capacity() -> None:
    result = run_screening(
        facility=_base_facility(),
        energy={"available": False, "peak": {}},
        infrastructure={"available": False, "features": []},
        grid_context={
            "available": True,
            "demand_latest": {"national": {"demand_mw": 200000}},
            "data_classification": "official",
        },
    )
    rule = next(r for r in result["rules"] if r["id"] == "state_or_national_demand_is_not_site_capacity")
    assert "not evidence of spare capacity" in rule["summary"].lower()
    assert result["site_specific_capacity"]["confirmed_spare_capacity"] is False


def test_contradictory_inputs_still_no_approval() -> None:
    result = run_screening(
        facility=_base_facility(),
        energy={"available": True, "method": "user_provided_sec", "monthly_energy_mwh": 1, "peak": {"available": False}},
        infrastructure={
            "available": True,
            "features": [{"power_tag": "substation", "distance_m": 80000, "osm_id": 9, "name": None}],
        },
        grid_context={"available": False},
    )
    assert result["category"] == "further_technical_investigation_required"
    assert result["site_specific_capacity"]["official_approval"] is False
