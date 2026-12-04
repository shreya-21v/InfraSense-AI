from __future__ import annotations

import shutil
import sqlite3

import pytest

from app.migrations.v0002_grid_asset_as_of_date import (
    MigrationPreflightError,
    apply as apply_grid_as_of,
    preflight as preflight_grid_as_of,
)


def _make_legacy_database(path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            "CREATE TABLE assessments (id TEXT PRIMARY KEY, infrastructure_json TEXT NOT NULL);"
            "CREATE TABLE grid_assets (id TEXT PRIMARY KEY, source_publication_date DATETIME NULL, imported_at DATETIME NOT NULL);"
            "CREATE TABLE grid_asset_observations (id TEXT PRIMARY KEY, asset_id TEXT, "
            "source_publication_date DATETIME NULL, retrieved_at DATETIME NOT NULL);"
            "INSERT INTO assessments VALUES ('assessment-1', '{\"keep\":true}');"
            "INSERT INTO grid_assets VALUES ('asset-1', '2025-03-31 00:00:00+00:00', '2025-04-02 10:30:00+00:00');"
            "INSERT INTO grid_asset_observations VALUES ('observation-1', 'asset-1', "
            "'2025-03-31 00:00:00+00:00', '2025-04-02 10:30:00+00:00');"
        )
        connection.commit()
    finally:
        connection.close()


def test_grid_as_of_migration_adds_only_nullable_columns_and_preserves_existing_values(tmp_path) -> None:
    target = tmp_path / "target.sqlite"
    backup = tmp_path / "backup.sqlite"
    _make_legacy_database(target)
    shutil.copy2(target, backup)

    check = preflight_grid_as_of(target, backup)
    assert check["columns_to_add"] == ["grid_assets", "grid_asset_observations"]
    result = apply_grid_as_of(target, backup)

    assert result["applied"] is True
    connection = sqlite3.connect(target)
    try:
        for table in ("grid_assets", "grid_asset_observations"):
            column = next(row for row in connection.execute(f'PRAGMA table_info("{table}")') if row[1] == "source_as_of_date")
            assert column[2].upper() == "DATE"
            assert column[3] == 0
        assert connection.execute(
            "SELECT source_publication_date, source_as_of_date, imported_at FROM grid_assets WHERE id='asset-1'"
        ).fetchone() == ("2025-03-31 00:00:00+00:00", None, "2025-04-02 10:30:00+00:00")
        assert connection.execute(
            "SELECT source_publication_date, source_as_of_date, retrieved_at "
            "FROM grid_asset_observations WHERE id='observation-1'"
        ).fetchone() == ("2025-03-31 00:00:00+00:00", None, "2025-04-02 10:30:00+00:00")
        assert connection.execute("SELECT version FROM schema_migrations").fetchone()[0] == "0002_grid_asset_as_of_date"
        assert connection.execute("SELECT infrastructure_json FROM assessments WHERE id='assessment-1'").fetchone()[0] == '{"keep":true}'
    finally:
        connection.close()


def test_grid_as_of_migration_refuses_nonmatching_backup(tmp_path) -> None:
    target = tmp_path / "target.sqlite"
    backup = tmp_path / "backup.sqlite"
    _make_legacy_database(target)
    shutil.copy2(target, backup)
    connection = sqlite3.connect(backup)
    connection.execute("UPDATE grid_assets SET imported_at='changed'")
    connection.commit()
    connection.close()

    with pytest.raises(MigrationPreflightError, match="logical database state mismatch"):
        preflight_grid_as_of(target, backup)


def test_grid_as_of_migration_can_be_verified_as_already_applied_on_matching_pair(tmp_path) -> None:
    target = tmp_path / "target.sqlite"
    backup = tmp_path / "backup.sqlite"
    _make_legacy_database(target)
    shutil.copy2(target, backup)
    apply_grid_as_of(target, backup)
    shutil.copy2(target, backup)

    result = apply_grid_as_of(target, backup)
    assert result["applied"] is False
    assert result["migration_already_applied"] is True
