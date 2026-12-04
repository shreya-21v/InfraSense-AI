from app.services.energy import estimate_energy


def test_monthly_kwh_to_mwh() -> None:
    result = estimate_energy(
        {
            "known_monthly_energy": 2500,
            "known_monthly_energy_unit": "kWh",
            "monthly_energy_classification": "measured",
        }
    )
    assert result["available"] is True
    assert result["method"] == "user_provided_monthly_energy"
    assert result["monthly_energy_mwh"] == 2.5
    assert result["provenance"]["data_classification"] == "measured"


def test_annual_divided_by_twelve() -> None:
    result = estimate_energy(
        {
            "known_annual_energy": 1200,
            "known_annual_energy_unit": "MWh",
        }
    )
    assert result["monthly_energy_mwh"] == 100.0
    assert result["method"] == "user_provided_annual_energy"
    assert any("12" in a for a in result["assumptions"])


def test_zero_monthly_energy_is_preserved_but_explicit() -> None:
    result = estimate_energy(
        {"known_monthly_energy": 0, "known_monthly_energy_unit": "MWh"}
    )

    assert result["available"] is True
    assert result["monthly_energy_mwh"] == 0
    assert result["requirement_interpretation"] == "zero_recorded_not_evaluated"
    assert "zero monthly energy" in result["explanation"].lower()


def test_zero_annual_energy_is_preserved_but_explicit() -> None:
    result = estimate_energy(
        {"known_annual_energy": 0, "known_annual_energy_unit": "MWh"}
    )

    assert result["available"] is True
    assert result["monthly_energy_mwh"] == 0
    assert result["requirement_interpretation"] == "zero_recorded_not_evaluated"
    assert "zero annual energy" in result["explanation"].lower()


def test_sec_per_1000_units() -> None:
    result = estimate_energy(
        {
            "production_quantity": 5000,
            "production_unit": "tonnes",
            "user_sec_value": 2.0,
            "user_sec_basis": "per_1000_units",
            "user_sec_energy_unit": "MWh",
        }
    )
    assert result["monthly_energy_mwh"] == 10.0
    assert result["benchmark"]["kind"] == "user_provided_sec"
    assert "not an official" in result["benchmark"]["label"].lower() or "not an official" in str(result).lower()


def test_sec_per_unit() -> None:
    result = estimate_energy(
        {
            "production_quantity": 10,
            "production_unit": "tonnes",
            "user_sec_value": 0.5,
            "user_sec_basis": "per_unit",
            "user_sec_energy_unit": "MWh",
        }
    )
    assert result["monthly_energy_mwh"] == 5.0


def test_average_power() -> None:
    result = estimate_energy(
        {
            "known_monthly_energy": 240,
            "known_monthly_energy_unit": "MWh",
            "operating_hours_per_day": 8,
            "operating_days_per_month": 30,
        }
    )
    assert result["average_operating_power_mw"] == 1.0


def test_peak_not_inferred_from_average() -> None:
    result = estimate_energy(
        {
            "known_monthly_energy": 240,
            "known_monthly_energy_unit": "MWh",
            "operating_hours_per_day": 8,
            "operating_days_per_month": 30,
        }
    )
    assert result["peak"]["available"] is False
    assert result["peak_demand_mw"] is None


def test_user_peak() -> None:
    result = estimate_energy(
        {
            "known_peak_power": 1500,
            "known_peak_power_unit": "kW",
        }
    )
    assert result["available"] is False
    assert result["peak_demand_mw"] == 1.5


def test_missing_inputs_explained() -> None:
    result = estimate_energy({"facility_type": "warehouse"})
    assert result["available"] is False
    assert result["method"] == "unavailable"
    assert "No defensible" in result["limitations"][-1] or "could not" in result["explanation"].lower()
