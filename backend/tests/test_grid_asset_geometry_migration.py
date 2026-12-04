from __future__ import annotations

import shutil
import sqlite3

import pytest

import app.migrations.v0003_grid_coordinate_provenance as migration_0003
import app.migrations.v0004_grid_asset_geometry_provenance as migration_0004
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


def _make_p22_database(path) -> None:
    """Create a database with 0001, 0002, and 0003 applied."""
    temp_backup = path.with_suffix(".p21_bak")
    _make_p21_database(path)
    shutil.copy2(path, temp_backup)
    migration_0003.apply(path, temp_backup)
    temp_backup.unlink(missing_ok=True)


def _copy_pair(tmp_path):
    target = tmp_path / "target.sqlite"
    backup = tmp_path / "backup.sqlite"
    _make_p22_database(target)
    shutil.copy2(target, backup)
    return target, backup


def test_geometry_migration_preserves_points_snapshots_and_adds_nullable_fields(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)

    result = migration_0004.apply(target, backup)

    assert result["applied"] is True
    connection = sqlite3.connect(target)
    try:
        for table, columns in migration_0004.COLUMNS.items():
            for name, (_definition, expected_type) in columns.items():
                info = next(row for row in connection.execute(f'PRAGMA table_info("{table}")') if row[1] == name)
                assert str(info[2]).upper() == expected_type
                assert info[3] == 0  # nullable

        asset = connection.execute(
            "SELECT latitude, longitude, coordinate_source_observation_id, geometry_source_observation_id "
            "FROM grid_assets WHERE id='asset-1'"
        ).fetchone()
        observation = connection.execute(
            "SELECT observed_latitude, observed_longitude, coordinate_origin, geometry_json, "
            "geometry_validation_status, geometry_verification_status "
            "FROM grid_asset_observations WHERE id='observation-1'"
        ).fetchone()
        snapshots = connection.execute(
            "SELECT grid_proximity_json, grid_screening_json FROM assessments WHERE id='assessment-1'"
        ).fetchone()

        assert asset == (12.5, 77.5, None, None)
        assert observation == (12.5, 77.5, None, None, None, None)
        assert snapshots == ('{"grid":"unchanged"}', '{"screening":"unchanged"}')
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("SELECT version FROM schema_migrations WHERE version=?", (migration_0004.VERSION,)).fetchone()
    finally:
        connection.close()


def test_geometry_migration_requires_p22_ledger(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(target)
    connection.execute("DELETE FROM schema_migrations WHERE version=?", (migration_0004.P22_VERSION,))
    connection.commit()
    connection.close()
    shutil.copy2(target, backup)

    with pytest.raises(MigrationPreflightError, match="Prerequisite migration"):
        migration_0004.preflight(target, backup)


def test_geometry_migration_requires_p22_columns(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(target)
    connection.execute("ALTER TABLE grid_asset_observations DROP COLUMN coordinate_origin")
    connection.commit()
    connection.close()
    shutil.copy2(target, backup)

    with pytest.raises(MigrationPreflightError, match="coordinate provenance columns are missing"):
        migration_0004.preflight(target, backup)


def test_geometry_migration_rejects_partial_schema(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(target)
    connection.execute("ALTER TABLE grid_asset_observations ADD COLUMN geometry_origin VARCHAR(40) NULL")
    connection.commit()
    connection.close()
    shutil.copy2(target, backup)

    with pytest.raises(MigrationPreflightError, match="partially present"):
        migration_0004.preflight(target, backup)


def test_geometry_migration_refuses_mismatched_backup(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    connection = sqlite3.connect(backup)
    connection.execute("UPDATE grid_assets SET latitude=13.0 WHERE id='asset-1'")
    connection.commit()
    connection.close()

    with pytest.raises(MigrationPreflightError, match="logical database state mismatch"):
        migration_0004.preflight(target, backup)


def test_geometry_migration_rolls_back_schema_and_ledger_on_failure(tmp_path, monkeypatch) -> None:
    target, backup = _copy_pair(tmp_path)
    original_migration_state = migration_0004._migration_state
    calls = 0

    def fail_during_postcheck(connection):
        nonlocal calls
        calls += 1
        # Calls: 1 in preflight target, 2 in preflight backup, 3 in apply pre-DDL, 4 in apply post-DDL
        if calls == 4:
            raise RuntimeError("simulated post-DDL validation failure")
        return original_migration_state(connection)

    monkeypatch.setattr(migration_0004, "_migration_state", fail_during_postcheck)
    with pytest.raises(RuntimeError, match="simulated post-DDL"):
        migration_0004.apply(target, backup)

    connection = sqlite3.connect(target)
    try:
        assert "geometry_source_observation_id" not in {
            row[1] for row in connection.execute('PRAGMA table_info("grid_assets")')
        }
        assert "geometry_json" not in {
            row[1] for row in connection.execute('PRAGMA table_info("grid_asset_observations")')
        }
        assert connection.execute(
            "SELECT 1 FROM schema_migrations WHERE version=?", (migration_0004.VERSION,)
        ).fetchone() is None
        assert connection.execute("SELECT latitude, longitude FROM grid_assets WHERE id='asset-1'").fetchone() == (12.5, 77.5)
    finally:
        connection.close()


def test_geometry_migration_rerun_is_idempotent_with_matching_backup(tmp_path) -> None:
    target, backup = _copy_pair(tmp_path)
    assert migration_0004.apply(target, backup)["applied"] is True
    shutil.copy2(target, backup)

    result = migration_0004.apply(target, backup)

    assert result["applied"] is False
    assert result["migration_already_applied"] is True
