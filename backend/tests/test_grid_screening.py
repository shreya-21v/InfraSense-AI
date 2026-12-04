from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.cea_context import CEARegionalObservation
from app.models.grid_asset import GridAsset, GridAssetObservation
from app.schemas.grid_screening import GridScreeningResult
from app.services.grid_proximity import analyze_grid_proximity
from app.services.grid_screening import _osm_observations, build_grid_screening, grid_screening_not_recorded
from app.services.grid_asset_coordinates import link_coordinate_source_observation


def _cea_row(metric: str, month: int, *, revision: str = "revised", fingerprint: str | None = None):
    energy = metric == "energy"
    return CEARegionalObservation(
        geography_type="state",
        geography_name="Karnataka",
        parent_region=None,
        metric_type=metric,
        reporting_month=month,
        reporting_year=2026,
        actual_data_vintage_month=month,
        actual_data_vintage_year=2026,
        actual_data_vintage_status="source_report_month",
        reporting_period_start=date(2026, month, 1),
        reporting_period_end=date(2026, month, 28),
        cumulative_period_start=date(2026, 4, 1),
        cumulative_period_end=date(2026, month, 28),
        monthly_energy_requirement_mu=8941 if energy else None,
        monthly_energy_supplied_mu=8939 if energy else None,
        monthly_energy_not_supplied_mu=2 if energy else None,
        monthly_energy_not_supplied_percent=0.0 if energy else None,
        cumulative_energy_requirement_mu=45673 if energy else None,
        cumulative_energy_supplied_mu=45653 if energy else None,
        cumulative_energy_not_supplied_mu=21 if energy else None,
        cumulative_energy_not_supplied_percent=0.0 if energy else None,
        monthly_peak_demand_mw=None if energy else 16894,
        monthly_peak_met_mw=None if energy else 16894,
        monthly_demand_not_met_mw=None if energy else 0,
        monthly_demand_not_met_percent=None if energy else 0.0,
        cumulative_peak_demand_mw=None if energy else 18514,
        cumulative_peak_met_mw=None if energy else 18478,
        cumulative_demand_not_met_mw=None if energy else 36,
        cumulative_demand_not_met_percent=None if energy else 0.2,
        unit="MU net" if energy else "MW net",
        revision_status=revision,
        source_provider="Central Electricity Authority (CEA)",
        source_document_name=f"Power_Supply_Position_-_{metric.title()}.pdf",
        source_reference=f"https://cea.example/{metric}.pdf",
        source_reporting_month="August" if month == 8 else "July",
        source_publication_date=date(2026, 9, 10),
        source_vintage=f"2026-{month:02d}",
        retrieved_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
        provenance_notes="Source row retained.",
        quality_notes="Regional state observation; not local capacity.",
        import_fingerprint=fingerprint or f"{'E' if energy else 'P'}-{month}-{revision}",
    )


def _energy_result(monthly: float | None = None, peak: float | None = None):
    return {
        "available": monthly is not None,
        "requirement_interpretation": "zero_recorded_not_evaluated" if monthly == 0 else "energy_estimate_available",
        "method": "user_provided_monthly_energy" if monthly is not None else "unavailable",
        "monthly_energy_mwh": monthly,
        "average_operating_power_mw": None,
        "peak_demand_mw": peak,
        "peak": {"available": peak is not None, "method": "user_provided_peak" if peak is not None else None},
        "inputs_used": {},
        "provenance": {"source_name": "User-provided facility inputs", "data_classification": "user_provided"},
    }


def _osm(*, available: bool, features=None, lookup_status="success"):
    return {
        "available": available,
        "lookup_status": lookup_status if available else "unavailable",
        "source_name": "OpenStreetMap via Overpass API",
        "source_url": "https://overpass.example/interpreter",
        "data_classification": "derived",
        "retrieved_at": "2026-11-01T10:00:00+00:00" if available else None,
        "requested_at": "2026-11-01T09:59:00+00:00",
        "source_data_timestamp": "2026-10-31T09:45:00Z" if available else None,
        "search_radius_m": 15000,
        "distance_type": "straight_line_geodesic",
        "distance_basis": "node_coordinate_or_overpass_bbox_center",
        "features": features or [],
        "warnings": [],
        "error": None if available else "Overpass timeout",
        "quality_summary": {"flags": [], "feature_count": len(features or [])},
    }


def _feature():
    return {
        "osm_type": "node",
        "osm_id": 901,
        "power_tag": "substation",
        "category": "substation",
        "name": "Community mapped station",
        "operator": "Tagged operator",
        "voltage_raw": "110000",
        "voltage_kv": [110.0],
        "geometry_type": "point",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "distance_m": 800.0,
        "distance_type": "straight_line_geodesic",
        "tags": {"power": "substation", "name": "Community mapped station", "voltage": "110000"},
        "quality_flags": ["mapped_substation_not_proof_of_connection"],
        "retrieved_at": "2026-11-01T10:00:00+00:00",
        "source_name": "OpenStreetMap",
        "source_identifier": "node/901",
    }


def _run(db, *, facility=None, energy=None, osm=None):
    facility_data = facility or {
        "state": "Karnataka",
        "latitude": 12.97,
        "longitude": 77.59,
        "known_peak_power": None,
        "known_peak_power_unit": None,
    }
    snapshot = analyze_grid_proximity(db, facility_data["latitude"], facility_data["longitude"], 25).model_dump(mode="json")
    return build_grid_screening(db, facility_data, energy or _energy_result(), osm, snapshot)


def test_karnataka_matching_keeps_metric_periods_revisions_and_vintage_separate():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add_all([
                _cea_row("energy", 7, revision="revised", fingerprint="energy-july"),
                _cea_row("energy", 8, revision="provisional", fingerprint="energy-aug-provisional"),
                _cea_row("energy", 8, revision="revised", fingerprint="energy-aug-revised"),
                _cea_row("peak", 7, revision="revised", fingerprint="peak-july"),
            ])
            db.commit()
            result = _run(db, energy=_energy_result(80, 12.5))

            assert result.regional_electricity_context.status == "available"
            assert [row.reporting_month for row in result.regional_electricity_context.energy_observations] == [8, 8]
            assert [row.reporting_month for row in result.regional_electricity_context.peak_observations] == [7]
            assert {row.revision_status for row in result.regional_electricity_context.energy_observations} == {"provisional", "revised"}
            energy_row = result.regional_electricity_context.energy_observations[-1]
            assert energy_row.unit == "MU net"
            assert energy_row.reporting_period_start == date(2026, 8, 1)
            assert energy_row.cumulative_period_start == date(2026, 4, 1)
            assert energy_row.actual_data_vintage_month == 8
            assert energy_row.source_document_name == "Power_Supply_Position_-_Energy.pdf"
            assert energy_row.quality_notes == "Regional state observation; not local capacity."
            assert result.regional_electricity_context.peak_observations[0].unit == "MW net"
    finally:
        engine.dispose()


def test_representative_unverified_coordinate_is_disclosed_in_screening():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            asset = GridAsset(
                id="screening-grid-asset",
                name="Mapped station area",
                category="substation",
                latitude=12.9716,
                longitude=77.5946,
                operational_status="unknown",
                verification_status="verified_official",
                data_quality_notes_json="[]",
            )
            db.add(asset)
            db.flush()
            observation = GridAssetObservation(
                id="screening-coordinate-source",
                asset_id=asset.id,
                source_provider="Open utility archive",
                observed_latitude=12.9716,
                observed_longitude=77.5946,
                coordinate_origin="derived",
                coordinate_role="representative_point",
                coordinate_crs="EPSG:4326",
                coordinate_verification_status="unverified",
                verification_status="verified_official",
            )
            db.add(observation)
            db.flush()
            link_coordinate_source_observation(asset, observation)
            db.commit()

            result = _run(db, osm=_osm(available=True, features=[]))
            registered = result.registered_asset_proximity
            finding = next(item for item in result.findings if item.code == "registered_asset_proximity")

            assert registered.snapshot.coordinate_evidence_quality == "representative_point"
            assert "representative point" in registered.quality_note
            assert "still contributes to the recorded distance and classification" in registered.quality_note
            assert "representative_point" in finding.source_information[0].coordinate_role
            assert result.determination == "Site-specific grid feasibility has not been determined."
    finally:
        engine.dispose()


def test_legacy_osm_feature_snapshot_remains_readable_without_coordinate_provenance():
    observations = _osm_observations(_osm(available=True, features=[_feature()]))
    feature = observations.features[0]

    assert feature.osm_id == 901
    assert feature.coordinate_origin is None
    assert feature.coordinate_role is None
    assert feature.coordinate_accuracy_m is None


def test_missing_cea_observations_are_explicit_and_state_matching_is_not_fuzzy():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add(_cea_row("energy", 8))
            db.commit()
            result = _run(db, facility={"state": "Karnataka Rural", "latitude": 12.97, "longitude": 77.59})
            assert result.regional_electricity_context.status == "unavailable"
            assert not result.regional_electricity_context.energy_observations
            assert "No exact normalized state-name match" in result.regional_electricity_context.unavailable_reason
    finally:
        engine.dispose()


def test_empty_registry_is_insufficient_and_osm_only_stays_unverified():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            result = _run(db, energy=_energy_result(80), osm=_osm(available=True, features=[_feature()]))
            assert result.status == "partially_evaluated"
            assert result.registered_asset_proximity.status == "insufficient_data"
            assert result.registered_asset_proximity.snapshot.coordinate_valid_asset_count == 0
            assert result.osm_infrastructure_observations.status == "available"
            feature = result.osm_infrastructure_observations.features[0]
            assert feature.osm_type == "node" and feature.osm_id == 901
            assert feature.tags["power"] == "substation"
            assert feature.distance_basis == "osm_node_coordinate"
            assert feature.retrieved_at == "2026-11-01T10:00:00+00:00"
            assert result.osm_infrastructure_observations.data_classification == "community_mapped_unverified"
            assert result.osm_infrastructure_observations.distance_basis == "node_coordinate_or_overpass_bbox_center"
            assert "bounding-box center" in result.osm_infrastructure_observations.distance_basis_note
            assert result.determination == "Site-specific grid feasibility has not been determined."
            assert all(f.code != "positive_grid_feasibility" for f in result.findings)
    finally:
        engine.dispose()


def test_conflicting_asset_observations_are_visible_in_screening_result():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            asset = GridAsset(
                name="Stored station",
                category="substation",
                state="Karnataka",
                latitude=12.9717,
                longitude=77.5947,
                operational_status="unknown",
                verification_status="conflicting_records",
            )
            db.add(asset)
            db.flush()
            db.add_all([
                GridAssetObservation(
                    asset_id=asset.id,
                    source_provider="Provider A",
                    observed_name="Station Alpha",
                    observed_latitude=12.9717,
                    observed_longitude=77.5947,
                    verification_status="pending_verification",
                ),
                GridAssetObservation(
                    asset_id=asset.id,
                    source_provider="Provider B",
                    observed_name="Station Beta",
                    observed_latitude=12.9717,
                    observed_longitude=77.5947,
                    verification_status="pending_verification",
                ),
            ])
            db.commit()
            result = _run(db, energy=_energy_result(80))

            snapshot_asset = result.registered_asset_proximity.snapshot.assets_by_category["substation"][0]
            assert snapshot_asset.observation_conflict_detected is True
            finding = next(item for item in result.findings if item.code == "registered_asset_proximity")
            assert finding.outcome == "conflicting"
            assert len(snapshot_asset.source_observations) == 2
            assert "not resolved or selected as authoritative" in finding.quality_explanation
    finally:
        engine.dispose()


def test_failed_osm_retrieval_is_distinct_from_successful_empty_result():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            failed = _run(db, osm=_osm(available=False))
            empty = _run(db, osm=_osm(available=True, features=[]))
            assert failed.osm_infrastructure_observations.status == "failed"
            assert empty.osm_infrastructure_observations.status == "successful_empty"
            assert any("failed" in text for text in failed.missing_information)
            assert any("query succeeded" in text for text in empty.missing_information)
    finally:
        engine.dispose()


def test_zero_demand_is_not_positive_and_historical_snapshot_is_not_fabricated():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            facility = {
                "state": "Karnataka",
                "latitude": 12.97,
                "longitude": 77.59,
                "known_monthly_energy": 0,
                "known_monthly_energy_unit": "MWh",
                "known_peak_power": 0,
                "known_peak_power_unit": "MW",
            }
            result = _run(db, facility=facility, energy=_energy_result(0, 0), osm=_osm(available=True, features=[]))
            assert result.facility_power_context.status == "zero_recorded"
            assert result.status == "insufficient_data"
            assert result.determination == "Site-specific grid feasibility has not been determined."

        historical = grid_screening_not_recorded()
        parsed = GridScreeningResult.model_validate(historical.model_dump(mode="json"))
        assert parsed.status == "not_evaluated"
        assert parsed.evaluated_at is None
        assert parsed.determination == "Site-specific grid feasibility has not been determined."
        assert not parsed.regional_electricity_context.energy_observations
    finally:
        engine.dispose()


def test_representative_unverified_coordinate_is_disclosed_in_screening():
    engine = create_engine("sqlite:///:memory:")
    try:
        from app import models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(engine)
        with Session(engine) as db:
            asset = GridAsset(
                id="screening-grid-asset",
                name="Mapped station area",
                category="substation",
                latitude=12.9716,
                longitude=77.5946,
                operational_status="unknown",
                verification_status="verified_official",
                data_quality_notes_json="[]",
            )
            db.add(asset)
            db.flush()
            observation = GridAssetObservation(
                id="screening-coordinate-source",
                asset_id=asset.id,
                source_provider="Open utility archive",
                observed_latitude=12.9716,
                observed_longitude=77.5946,
                coordinate_origin="derived",
                coordinate_role="representative_point",
                coordinate_crs="EPSG:4326",
                coordinate_verification_status="unverified",
                verification_status="verified_official",
            )
            db.add(observation)
            db.flush()
            link_coordinate_source_observation(asset, observation)
            db.commit()

            result = _run(db, osm=_osm(available=True, features=[]))
            registered = result.registered_asset_proximity
            finding = next(item for item in result.findings if item.code == "registered_asset_proximity")

            assert registered.snapshot.coordinate_evidence_quality == "representative_point"
            assert "representative point" in registered.quality_note
            assert "still contributes to the recorded distance and classification" in registered.quality_note
            assert finding.source_information[0].coordinate_role == "representative_point"
            assert result.determination == "Site-specific grid feasibility has not been determined."
    finally:
        engine.dispose()
