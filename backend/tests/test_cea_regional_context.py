from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base, migrate_cea_regional_context
from app.importers import cea_regional_context as cea_importer
from app.importers.cea_regional_context import extract_cea_pdf, import_cea_pdf
from app.models.cea_context import CEARegionalObservation

ROOT = Path(__file__).resolve().parents[2]
ENERGY = ROOT / "data" / "cea" / "Power_Supply_Position_-_Energy.pdf"
PEAK = ROOT / "data" / "cea" / "Power_Supply_Position_-_Peak.pdf"


def test_source_pdfs_parse_period_revision_and_expected_units():
    energy, energy_meta, energy_issues = extract_cea_pdf(ENERGY)
    peak, peak_meta, peak_issues = extract_cea_pdf(PEAK)
    assert not energy_issues and not peak_issues
    assert energy_meta["title"] == "Energy Power Supply Position Report (Revised)"
    assert peak_meta["title"] == "Peak Power Supply Position Report (Revised)"
    assert (energy_meta["month"], energy_meta["year"], energy_meta["unit"]) == (8, 2026, "MU net")
    assert (peak_meta["month"], peak_meta["year"], peak_meta["unit"]) == (8, 2026, "MW net")
    assert energy_meta["period_start"].isoformat() == "2026-04-01"
    assert energy_meta["period_end"].isoformat() == "2026-08-31"
    assert peak_meta["period_start"] == energy_meta["period_start"]
    assert peak_meta["period_end"] == energy_meta["period_end"]
    assert all(row["metric_type"] == "energy" for row in energy)
    assert all(row["metric_type"] == "peak" for row in peak)
    assert sum(row["geography_type"] == "region" for row in energy) == 5
    assert sum(row["geography_type"] == "national" for row in energy) == 1


def test_karnataka_values_match_both_source_pdfs():
    energy, _, _ = extract_cea_pdf(ENERGY)
    peak, _, _ = extract_cea_pdf(PEAK)
    e = next(row["values"] for row in energy if row["geography_name"] == "Karnataka")
    p = next(row["values"] for row in peak if row["geography_name"] == "Karnataka")
    assert e == [8941, 8939, 2, 0.0, 45673, 45653, 21, 0.0]
    assert p == [16894, 16894, 0, 0.0, 18514, 18478, 36, 0.2]


def test_dry_run_preview_is_complete_and_writes_no_database_rows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        dry = import_cea_pdf(db, ENERGY, dry_run=True).to_dict()
        assert dry["accepted"] == 43
        assert dry["accepted_eligible"] == 42
        assert dry["accepted_manual_review"] == 1
        assert dry["eligible"] == 42 and dry["held"] == 1
        assert dry["rejected"] == dry["duplicates"] == dry["conflicts"] == 0
        assert dry["flagged"] == 10 and dry["imported"] == 0
        assert db.query(CEARegionalObservation).count() == 0
        row = next(item for item in dry["actions"] if item["geography_name"] == "Karnataka")
        assert row["source_row"].endswith("8,941 8,939 2 0.0 45,673 45,653 21 0.0")
        assert row["parsed_values"] == {
            "monthly": {"requirement_mu": 8941, "supplied_mu": 8939, "not_supplied_mu": 2, "not_supplied_percent": 0.0},
            "cumulative": {"requirement_mu": 45673, "supplied_mu": 45653, "not_supplied_mu": 21, "not_supplied_percent": 0.0},
        }
        assert row["unit"] == "MU net" and row["revision_status"] == "revised"
        assert row["monthly_reporting_start"] == "2026-08-01" and row["monthly_reporting_end"] == "2026-08-31"
        assert row["cumulative_reporting_start"] == "2026-04-01" and row["cumulative_reporting_end"] == "2026-08-31"
        assert row["source_document_name"] == ENERGY.name
        assert row["source_reporting_month"] == "August" and row["source_reporting_year"] == 2026
        assert row["retrieved_at"] and row["import_eligibility"] == "eligible"
        region = next(item for item in dry["actions"] if item["geography_name"] == "Northern Region")
        assert region["source_footnotes"][0]["marker"] == "##"
        assert "drawing power directly from ISTS" in region["source_footnotes"][0]["source_note"]
        assert region["review_status"] == "reviewed" and region["import_eligibility"] == "eligible"


def test_different_revised_values_against_existing_vintage_are_held_without_writes(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        rows, metadata, issues = extract_cea_pdf(ENERGY)
        assert not issues
        row = next(item for item in rows if item["geography_name"] == "Karnataka")
        db.add(CEARegionalObservation(
            geography_type="state", geography_name="Karnataka", parent_region="Southern Region", metric_type="energy",
            reporting_month=8, reporting_year=2026, reporting_period_start=date(2026, 8, 1), reporting_period_end=date(2026, 8, 31),
            cumulative_period_start=date(2026, 4, 1), cumulative_period_end=date(2026, 8, 31),
            monthly_energy_requirement_mu=8900, monthly_energy_supplied_mu=8890, monthly_energy_not_supplied_mu=10,
            monthly_energy_not_supplied_percent=0.1, cumulative_energy_requirement_mu=45000, cumulative_energy_supplied_mu=44900,
            cumulative_energy_not_supplied_mu=100, cumulative_energy_not_supplied_percent=0.2, unit="MU net", revision_status="provisional",
            source_document_name=ENERGY.name, source_reporting_month="August 2026", source_vintage="prior-vintage",
            retrieved_at=datetime.now(timezone.utc), import_fingerprint="a" * 64,
        ))
        db.commit()
        report = import_cea_pdf(db, ENERGY, dry_run=True)
        assert report.conflicts == 1 and report.held == 2 and report.imported == 0
        held = next(action for action in report.actions if action.geography_name == "Karnataka")
        assert held.parent_region == "Southern Region" and held.import_eligibility == "hold"
        existing = db.query(CEARegionalObservation).filter_by(geography_name="Karnataka").one()
        assert existing.monthly_energy_requirement_mu == 8900
        assert existing.revision_status == "provisional"
        assert db.query(CEARegionalObservation).count() == 1


def test_malformed_and_unsupported_documents_are_rejected(tmp_path):
    malformed = tmp_path / ENERGY.name
    malformed.write_bytes(b"not a PDF")
    _, _, malformed_issues = extract_cea_pdf(malformed)
    assert malformed_issues and malformed_issues[0].code == "malformed_pdf"
    wrong_name = tmp_path / "unknown.pdf"
    wrong_name.write_bytes(ENERGY.read_bytes())
    _, _, unsupported_issues = extract_cea_pdf(wrong_name)
    assert unsupported_issues and unsupported_issues[0].code == "unsupported_document"


def test_footnoted_and_system_rows_are_flagged_not_discarded():
    rows, _, issues = extract_cea_pdf(ENERGY)
    assert not issues
    assert any(row["geography_type"] == "system" and row["geography_name"] == "Others" for row in rows)
    assert any(row["flagged"] and "(**)" in " ".join(row["quality_notes"]) for row in rows)
    andaman = next(row for row in rows if row["source_geography_name"].startswith("Andaman"))
    assert andaman["geography_name"] == "Andaman- Nicobar"


def test_peak_others_rows_have_distinct_parent_region_identity_and_remain_eligible():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        report = import_cea_pdf(db, PEAK, dry_run=True)
        others = [action for action in report.actions if action.geography_name == "Others"]
        assert len(others) == 2
        assert {action.parent_region for action in others} == {"Western Region", "North-Eastern Region"}
        assert {action.source_geography_name for action in others} == {"Others"}
        assert all(action.geography_type == "system" and action.import_eligibility == "eligible" for action in others)
        assert all(action.review_status == "reviewed" for action in others)
        assert report.duplicates == 0 and report.conflicts == 0 and report.imported == 0
        assert db.query(CEARegionalObservation).count() == 0


def test_andaman_rows_keep_august_context_june_substitution_and_are_held():
    for path in (ENERGY, PEAK):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            report = import_cea_pdf(db, path, dry_run=True)
            row = next(action for action in report.actions if action.geography_name == "Andaman- Nicobar")
            assert row.reporting_month == 8 and row.reporting_year == 2026
            assert row.actual_data_vintage == {
                "month": 6, "year": 2026, "status": "substituted_for_missing_july",
                "source_note": "As data of July-2026 not received hence data of June-2026 has been considered.",
            }
            assert row.import_eligibility == "hold" and row.review_status == "pending"
            assert "cumulative treatment" in (row.review_reason or "")
            assert any(note["marker"] == "**" for note in row.source_footnotes)
            assert db.query(CEARegionalObservation).count() == 0


def test_same_file_identity_collision_holds_all_conflicting_rows(monkeypatch):
    rows, metadata, issues = extract_cea_pdf(ENERGY)
    assert not issues
    duplicate_key = deepcopy(rows[0])
    duplicate_key["row_number"] = 99
    duplicate_key["source_row"] += " [different source content]"
    duplicate_key["values"][0] += 1
    duplicate_key["parsed_values"]["monthly"]["requirement_mu"] += 1
    rows.append(duplicate_key)
    metadata["rows_read"] = len(rows)
    monkeypatch.setattr(cea_importer, "extract_cea_pdf", lambda _path: (rows, metadata, []))
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        report = import_cea_pdf(db, ENERGY, dry_run=True)
        conflicted = [action for action in report.actions if action.row_number in {rows[0]["row_number"], 99}]
        assert len(conflicted) == 2
        assert all(action.import_eligibility == "hold" for action in conflicted)
        assert report.conflicts == 2 and report.held == 3  # Includes the held Andaman row.
        assert report.imported == 0 and db.query(CEARegionalObservation).count() == 0


def test_exact_same_file_duplicate_is_rejected_and_counted(monkeypatch):
    rows, metadata, issues = extract_cea_pdf(ENERGY)
    assert not issues
    exact_copy = deepcopy(rows[0])
    exact_copy["row_number"] = 99
    rows.append(exact_copy)
    metadata["rows_read"] = len(rows)
    monkeypatch.setattr(cea_importer, "extract_cea_pdf", lambda _path: (rows, metadata, []))
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        report = import_cea_pdf(db, ENERGY, dry_run=True)
        duplicate = next(action for action in report.actions if action.row_number == 99)
        assert duplicate.acceptance_status == "rejected"
        assert duplicate.import_eligibility == "rejected"
        assert report.duplicates == 1 and report.rejected == 1 and report.imported == 0
        assert db.query(CEARegionalObservation).count() == 0


def test_additive_migration_is_idempotent_and_preserves_existing_data():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE facilities (id TEXT PRIMARY KEY, name TEXT NOT NULL)"))
        conn.execute(text("INSERT INTO facilities VALUES ('keep', 'Existing')"))
    migrate_cea_regional_context(engine)
    migrate_cea_regional_context(engine)
    assert {"facilities", "cea_regional_observations"} <= set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id, name FROM facilities")).one() == ("keep", "Existing")


def test_migration_adds_parent_region_to_existing_table_without_changing_rows():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE cea_regional_observations (id TEXT PRIMARY KEY, geography_type TEXT NOT NULL, geography_name TEXT NOT NULL, metric_type TEXT NOT NULL, reporting_month INTEGER NOT NULL, reporting_year INTEGER NOT NULL, revision_status TEXT NOT NULL, import_fingerprint TEXT NOT NULL)"))
        conn.execute(text("INSERT INTO cea_regional_observations VALUES ('legacy-1', 'system', 'Others', 'peak', 8, 2026, 'revised', 'legacy-hash')"))
    migrate_cea_regional_context(engine)
    migrate_cea_regional_context(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("cea_regional_observations")}
    assert {"parent_region", "actual_data_vintage_month", "actual_data_vintage_year", "actual_data_vintage_status"} <= columns
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id, geography_name, parent_region FROM cea_regional_observations")).one() == ("legacy-1", "Others", None)


def test_api_filters_period_and_returns_source_metadata(db):
    from app.api.routes.cea_context import list_energy, list_peak, list_periods
    from app.main import app

    energy_preview = import_cea_pdf(db, ENERGY, dry_run=True)
    peak_preview = import_cea_pdf(db, PEAK, dry_run=True)
    assert energy_preview.imported == peak_preview.imported == 0
    assert db.query(CEARegionalObservation).count() == 0
    periods = list_periods(db)
    assert periods == []
    result = list_energy("Karnataka", "state", 8, 2026, "revised", 500, 0, db)
    assert result == []
    peak = list_peak("Karnataka", "state", None, None, None, 500, 0, db)
    assert peak == []
    paths = app.openapi()["paths"]
    assert "/api/cea-context/periods" in paths
    assert "get" in paths["/api/cea-context/energy"] and "get" in paths["/api/cea-context/peak"]
    parameters = paths["/api/cea-context/energy"]["get"]["parameters"]
    query_params = {item["name"] for item in parameters}
    assert {"geography_name", "geography_type", "reporting_month", "reporting_year", "revision_status"} <= query_params
    month_schema = next(item["schema"] for item in parameters if item["name"] == "reporting_month")
    integer_schema = next(item for item in month_schema["anyOf"] if item.get("type") == "integer")
    assert integer_schema["minimum"] == 1 and integer_schema["maximum"] == 12


def _temporary_cea_engine(tmp_path, name="cea-import.sqlite"):
    engine = create_engine(f"sqlite:///{(tmp_path / name).as_posix()}")
    Base.metadata.create_all(engine, tables=[CEARegionalObservation.__table__])
    return engine


def _use_temporary_cli_database(monkeypatch, engine):
    from app.cli import import_cea_context as cea_cli

    monkeypatch.setattr(cea_cli, "init_db", lambda: None)
    monkeypatch.setattr(
        cea_cli,
        "SessionLocal",
        sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True),
    )
    return cea_cli.main


def _insert_failure_after(engine, insert_number=1):
    attempts = {"count": 0, "rows_in_insert_batches": []}

    def fail(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT INTO CEA_REGIONAL_OBSERVATIONS"):
            attempts["count"] += 1
            attempts["rows_in_insert_batches"].append(len(context.compiled_parameters))
            if attempts["count"] == insert_number:
                raise RuntimeError("Injected temporary SQLite write failure")

    # SessionLocal batches the report at flush. Raise after its INSERT batch
    # executes, while it is still inside the caller-owned outer transaction.
    event.listen(engine, "after_cursor_execute", fail)
    return fail, attempts


def _run_cli_commit(main):
    return main(["--energy", str(ENERGY), "--peak", str(PEAK), "--commit"])


def test_temporary_cli_import_is_atomic_and_repeat_import_is_idempotent(tmp_path, monkeypatch, capsys):
    engine = _temporary_cea_engine(tmp_path)
    try:
        main = _use_temporary_cli_database(monkeypatch, engine)
        assert _run_cli_commit(main) == 0
        capsys.readouterr()
        with Session(engine) as db:
            assert db.query(CEARegionalObservation).count() == 85
            assert db.query(CEARegionalObservation).filter_by(metric_type="energy").count() == 42
            assert db.query(CEARegionalObservation).filter_by(metric_type="peak").count() == 43
            assert db.query(CEARegionalObservation).filter(CEARegionalObservation.geography_name.like("Andaman%")).count() == 0
            others = db.query(CEARegionalObservation).filter_by(metric_type="peak", geography_name="Others").all()
            assert len(others) == 2
            assert {item.parent_region for item in others} == {"Western Region", "North-Eastern Region"}

        assert _run_cli_commit(main) == 0
        repeat_output = capsys.readouterr().out
        repeat_reports = json.loads(repeat_output)["reports"]
        assert [item["imported"] for item in repeat_reports] == [0, 0]
        assert [item["duplicates"] for item in repeat_reports] == [42, 43]
        with Session(engine) as db:
            assert db.query(CEARegionalObservation).count() == 85
    finally:
        engine.dispose()


@pytest.mark.parametrize("failure_report", ["energy", "peak"])
def test_temporary_cli_failure_rolls_back_both_reports(tmp_path, monkeypatch, capsys, failure_report):
    engine = _temporary_cea_engine(tmp_path, f"failure-{failure_report}.sqlite")
    try:
        main = _use_temporary_cli_database(monkeypatch, engine)
        listener, attempts = _insert_failure_after(engine)
        if failure_report == "peak":
            # The Energy import completes and flushes inside the same outer transaction.
            from app.cli import import_cea_context as cea_cli

            original_import = cea_cli.import_cea_pdf

            def arm_failure_for_peak(db, path, *, dry_run=True):
                if Path(path).name == PEAK.name:
                    event.listen(engine, "after_cursor_execute", listener)
                return original_import(db, path, dry_run=dry_run)

            monkeypatch.setattr(cea_cli, "import_cea_pdf", arm_failure_for_peak)
            # Listener is installed by the wrapper; remove its initial registration.
            event.remove(engine, "after_cursor_execute", listener)
        else:
            # Energy is the first report, so the listener is active immediately.
            event.listen(engine, "after_cursor_execute", listener)

        try:
            assert _run_cli_commit(main) == 1
            output = capsys.readouterr().out
            assert '"rolled_back": true' in output
            assert attempts["count"] == 1
            assert attempts["rows_in_insert_batches"] == [42 if failure_report == "energy" else 43]
        finally:
            event.remove(engine, "after_cursor_execute", listener)

        with Session(engine) as db:
            assert db.query(CEARegionalObservation).count() == 0
    finally:
        engine.dispose()


def test_temporary_cli_failure_preserves_preexisting_records(tmp_path, monkeypatch, capsys):
    engine = _temporary_cea_engine(tmp_path, "preexisting.sqlite")
    try:
        with Session(engine) as db:
            db.add(CEARegionalObservation(
                geography_type="state", geography_name="Existing test observation", metric_type="energy",
                reporting_month=7, reporting_year=2025,
                reporting_period_start=date(2025, 7, 1), reporting_period_end=date(2025, 7, 31),
                cumulative_period_start=date(2025, 4, 1), cumulative_period_end=date(2025, 7, 31),
                unit="MU net", revision_status="revised", source_document_name="preexisting-test.pdf",
                source_reporting_month="July 2025", source_vintage="existing-test-vintage",
                import_fingerprint="preexisting-test-fingerprint",
            ))
            db.commit()

        main = _use_temporary_cli_database(monkeypatch, engine)
        listener, attempts = _insert_failure_after(engine)
        event.listen(engine, "after_cursor_execute", listener)
        try:
            assert _run_cli_commit(main) == 1
            output = capsys.readouterr().out
            assert '"rolled_back": true' in output
            assert attempts["count"] == 1
            assert attempts["rows_in_insert_batches"] == [42]
        finally:
            event.remove(engine, "after_cursor_execute", listener)

        with Session(engine) as db:
            rows = db.query(CEARegionalObservation).all()
            assert len(rows) == 1
            assert rows[0].geography_name == "Existing test observation"
            assert rows[0].import_fingerprint == "preexisting-test-fingerprint"
    finally:
        engine.dispose()
