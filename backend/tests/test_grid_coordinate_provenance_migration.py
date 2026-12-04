from __future__ import annotations

import shutil
import sqlite3

import pytest

import app.migrations.v0003_grid_coordinate_provenance as migration
from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError


def _make_p21_database(path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(
            'CREATE TABLE "schema_migrations" (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL);'
            "CREATE TABLE assessments (id TEXT PRIMARY KEY, grid_proximity_json TEXT, grid_screening_json TEXT);"
            "CREATE TABLE grid_assets (id TEXT PRIMARY KEY, latitude FLOAT NULL, longitude FLOAT NULL, "
            "source_as_of_date DATE NULL);"
            "CREATE TABLE grid_asset_observations (id TEXT PRIMARY KEY, asset_id TEXT, "
            "observed_latitude FLOAT NULL, observed_longitude FLOAT NULL, source_as_of_date DATE NULL, "
            "FOREIGN KEY(asset_id) REFERENCES grid_assets(id) ON DELETE SET NULL);"
            "INSERT INTO schema_migrations VALUES ('0001_phase8_assessment_snapshots', '2026-01-01T00:00:00+00:00');"
            "INSERT INTO schema_migrations VALUES ('0002_grid_asset_as_of_date', '2026-01-02T00:00:00+00:00');"
            "INSERT INTO assessments VALUES ('assessment-1', '{\"grid\":\"unchanged\"}', '{\"screening\":\"unchanged\"}');"
            "INSERT INTO grid_assets VALUES ('asset-1', 12.5, 77.5, '2025-03-31');"
            "INSERT INTO grid_asset_observations VALUES ('observation-1', 'asset-1', 12.5, 77.5, '2025-03-31');"
        )
        connection.commit()
    finally:
        connection.close()


def _copy_pair(tmp_path):
    target = tmp_path / "target.sqlite"
    backup = tmp_path / "backup.sqlite"
    _make_p21_database(target)
    shutil.copy2(target, backup)
    return target, backup


def test_coordinate_migration_preserves_points_snapshots_and_adds_nullable_fields(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)

    result = migration.apply(target, backup)

    assert result["applied"] is True
    connection = sqlite3.connect(target)
    try:
        for table, columns in migration.COLUMNS.items():
            for name, (_definition, expected_type) in columns.items():
                info = next(row for row in connection.execute(f'PRAGMA table_info("{table}")') if row[1] == name)
                assert str(info[2]).upper() == expected_type
                assert info[3] == 0
        asset = connection.execute(
            "SELECT latitude, longitude, coordinate_source_observation_id FROM grid_assets WHERE id='asset-1'"
        ).fetchone()
        observation = connection.execute(
            "SELECT observed_latitude, observed_longitude, coordinate_origin, coordinate_role, "
            "coordinate_verification_status FROM grid_asset_observations WHERE id='observation-1'"
        ).fetchone()
        snapshots = connection.execute(
            "SELECT grid_proximity_json, grid_screening_json FROM assessments WHERE id='assessment-1'"
        ).fetchone()
        assert asset == (12.5, 77.5, None)
        assert observation == (12.5, 77.5, None, None, None)
        assert snapshots == ('{"grid":"unchanged"}', '{"screening":"unchanged"}')
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT version FROM schema_migrations WHERE version=?", (migration.VERSION,)).fetchone()
    finally:
        connection.close()


def test_coordinate_migration_requires_p21_ledger_and_columns(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(target)
    connection.execute("DELETE FROM schema_migrations WHERE version=?", (migration.P21_VERSION,))
    connection.commit()
    connection.close()
    shutil.copy2(target, backup)

    with pytest.raises(MigrationPreflightError, match="Prerequisite migration"):
        migration.preflight(target, backup)


def test_coordinate_migration_rejects_partial_schema(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(target)
    connection.execute("ALTER TABLE grid_asset_observations ADD COLUMN coordinate_origin VARCHAR(40) NULL")
    connection.commit()
    connection.close()
    shutil.copy2(target, backup)

    with pytest.raises(MigrationPreflightError, match="partially present"):
        migration.preflight(target, backup)


def test_coordinate_migration_refuses_mismatched_backup(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(backup)
    connection.execute("UPDATE grid_assets SET latitude=13.0 WHERE id='asset-1'")
    connection.commit()
    connection.close()

    with pytest.raises(MigrationPreflightError, match="logical database state mismatch"):
        migration.preflight(target, backup)


def test_coordinate_migration_rolls_back_schema_and_ledger_on_failure(tmp_path, monkeypatch) -> None:
    target, backup = _copy_pair(tmp_path)
    original = migration._table_columns
    calls = 0

    def fail_during_postcheck(connection, table):
        nonlocal calls
        calls += 1
        if calls == 13:
            raise RuntimeError("simulated post-DDL validation failure")
        return original(connection, table)

    monkeypatch.setattr(migration, "_table_columns", fail_during_postcheck)
    with pytest.raises(RuntimeError, match="simulated post-DDL"):
        migration.apply(target, backup)

    connection = sqlite3.connect(target)
    try:
        assert "coordinate_origin" not in {
            row[1] for row in connection.execute('PRAGMA table_info("grid_asset_observations")')
        }
        assert connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version=?", (migration.VERSION,)
        ).fetchone() is None
        assert connection.execute("SELECT latitude, longitude FROM grid_assets WHERE id='asset-1'").fetchone() == (12.5, 77.5)
    finally:
        connection.close()


def test_coordinate_migration_rerun_is_idempotent_with_matching_backup(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    assert migration.apply(target, backup)["applied"] is True
    shutil.copy2(target, backup)

    result = migration.apply(target, backup)

    assert result["applied"] is False
    assert result["migration_already_applied"] is True
