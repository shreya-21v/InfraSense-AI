"""Add nullable geometry evidence, provenance, and validation columns.

This migration is explicit and is never run by application startup. Phase 10
P2.2 (0003_grid_coordinate_provenance) must already be applied to target and backup.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Iterator

from app.migrations.v0001_phase8_assessment_snapshots import (
    MIGRATION_TABLE,
    MigrationPreflightError,
    _database_journal_mode,
    _database_state,
    _integrity,
    _sidecar_snapshot,
)
from app.migrations.v0003_grid_coordinate_provenance import COLUMNS as P22_COLUMNS


VERSION = "0004_grid_asset_geometry_provenance"
P22_VERSION = "0003_grid_coordinate_provenance"
COLUMNS = {
    "grid_assets": {
        "geometry_source_observation_id": ("VARCHAR(36) NULL", "VARCHAR(36)"),
    },
    "grid_asset_observations": {
        "source_geometry_json": ("TEXT NULL", "TEXT"),
        "geometry_json": ("TEXT NULL", "TEXT"),
        "geometry_type": ("VARCHAR(40) NULL", "VARCHAR(40)"),
        "geometry_origin": ("VARCHAR(40) NULL", "VARCHAR(40)"),
        "geometry_role": ("VARCHAR(40) NULL", "VARCHAR(40)"),
        "geometry_source_crs": ("VARCHAR(100) NULL", "VARCHAR(100)"),
        "geometry_crs": ("VARCHAR(100) NULL", "VARCHAR(100)"),
        "geometry_transformation_method": ("VARCHAR(120) NULL", "VARCHAR(120)"),
        "geometry_validation_status": ("VARCHAR(40) NULL", "VARCHAR(40)"),
        "geometry_validation_issues": ("TEXT NULL", "TEXT"),
        "geometry_accuracy_m": ("FLOAT NULL", "FLOAT"),
        "geometry_accuracy_method": ("VARCHAR(120) NULL", "VARCHAR(120)"),
        "geometry_verification_status": ("VARCHAR(40) NULL", "VARCHAR(40)"),
        "geometry_verification_method": ("VARCHAR(120) NULL", "VARCHAR(120)"),
        "geometry_verification_reference": ("TEXT NULL", "TEXT"),
        "geometry_verified_at": ("DATETIME NULL", "DATETIME"),
    },
}


@contextmanager
def _readonly(path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        connection.execute("BEGIN")
        yield connection
    finally:
        connection.rollback()
        connection.close()


def _table_columns(connection: sqlite3.Connection, table: str) -> dict[str, tuple]:
    return {row[1]: row for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _ledger_versions(connection: sqlite3.Connection) -> set[str]:
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if MIGRATION_TABLE not in tables:
        raise MigrationPreflightError(
            "A versioned migration ledger is required; apply and verify Phase 8 and Phase 10 migrations first."
        )
    versions = {
        row[0] for row in connection.execute(f'SELECT version FROM "{MIGRATION_TABLE}"')
    }
    if P22_VERSION not in versions:
        raise MigrationPreflightError(
            f"Prerequisite migration {P22_VERSION} is not recorded; apply and verify P2.2 before P3.2.2."
        )
    return versions


def _p22_columns_present(connection: sqlite3.Connection) -> bool:
    for table, columns in P22_COLUMNS.items():
        info = _table_columns(connection, table)
        for col_name, (_definition, expected_type) in columns.items():
            col_info = info.get(col_name)
            if col_info is None or str(col_info[2]).upper() != expected_type or col_info[3] != 0:
                return False
    return True


def _migration_state(connection: sqlite3.Connection) -> tuple[bool, dict[str, dict[str, bool]]]:
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if not set(COLUMNS).issubset(tables):
        missing = sorted(set(COLUMNS) - tables)
        raise MigrationPreflightError("Grid geometry migration requires existing tables: " + ", ".join(missing))
    versions = _ledger_versions(connection)
    if not _p22_columns_present(connection):
        raise MigrationPreflightError(
            f"P2.2 migration {P22_VERSION} is recorded but its coordinate provenance columns are missing or invalid."
        )

    present: dict[str, dict[str, bool]] = {}
    for table, columns in COLUMNS.items():
        info = _table_columns(connection, table)
        present[table] = {}
        for column, (_definition, expected_type) in columns.items():
            present[table][column] = column in info
            if column in info and (
                str(info[column][2]).upper() != expected_type
                or info[column][3] != 0
                or info[column][5] != 0
            ):
                raise MigrationPreflightError(
                    f"{table}.{column} exists but is not the expected nullable {expected_type} column."
                )

    all_present = all(all(table_state.values()) for table_state in present.values())
    any_present = any(any(table_state.values()) for table_state in present.values())
    if any_present and not all_present:
        raise MigrationPreflightError(
            "Geometry-provenance migration is partially present; refusing automatic repair."
        )
    applied = VERSION in versions
    if applied and not all_present:
        raise MigrationPreflightError(f"Migration ledger contains {VERSION}, but one or more columns are missing.")
    if all_present and not applied:
        for table, columns in COLUMNS.items():
            for column in columns:
                if connection.execute(
                    f'SELECT 1 FROM "{table}" WHERE "{column}" IS NOT NULL LIMIT 1'
                ).fetchone():
                    raise MigrationPreflightError(
                        f"{table}.{column} contains data but {VERSION} is absent from the ledger."
                    )
    if all_present:
        invalid_lineage = connection.execute(
            "SELECT 1 FROM grid_assets AS asset "
            "LEFT JOIN grid_asset_observations AS observation "
            "ON observation.id = asset.geometry_source_observation_id "
            "WHERE asset.geometry_source_observation_id IS NOT NULL AND "
            "(observation.id IS NULL OR observation.asset_id IS NULL OR observation.asset_id <> asset.id OR "
            "observation.geometry_json IS NULL) "
            "LIMIT 1"
        ).fetchone()
        if invalid_lineage:
            raise MigrationPreflightError("A normalized geometry lineage reference is invalid or inconsistent.")
    return applied, present


def _target_path(database_path: str | Path, backup_path: str | Path) -> tuple[Path, Path]:
    target, backup = Path(database_path).resolve(), Path(backup_path).resolve()
    if not target.is_file():
        raise MigrationPreflightError(f"Target database does not exist: {target}")
    if not backup.is_file():
        raise MigrationPreflightError("A verified backup file is required before preflight or migration.")
    if target == backup or target.samefile(backup):
        raise MigrationPreflightError("Backup path must be different from the target database.")
    return target, backup


def preflight(database_path: str | Path, backup_path: str | Path) -> dict:
    target, backup = _target_path(database_path, backup_path)
    before = {path: _sidecar_snapshot(path) for path in (target, backup)}
    try:
        for path in (target, backup):
            if _database_journal_mode(path) != "rollback":
                raise MigrationPreflightError(f"Strict read-only preflight refuses WAL-mode database '{path}'.")
            if any(sidecar[1] for sidecar in _sidecar_snapshot(path)):
                raise MigrationPreflightError(f"Database '{path}' has a SQLite WAL, SHM, or journal sidecar.")
        with _readonly(target) as target_db, _readonly(backup) as backup_db:
            for label, connection in (("Target", target_db), ("Backup", backup_db)):
                integrity = _integrity(connection)
                if integrity != "ok":
                    raise MigrationPreflightError(f"{label} SQLite integrity check failed: {integrity}")
                if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise MigrationPreflightError(f"{label} database has foreign-key violations.")
            if _database_state(target_db)["sha256"] != _database_state(backup_db)["sha256"]:
                raise MigrationPreflightError(
                    f"Full logical database state mismatch between target '{target}' and backup '{backup}'."
                )
            target_state = _migration_state(target_db)
            backup_state = _migration_state(backup_db)
            if target_state != backup_state:
                raise MigrationPreflightError("Target and backup geometry-migration states do not match.")
            applied, present = target_state
            return {
                "version": VERSION,
                "target": str(target),
                "backup": str(backup),
                "migration_already_applied": applied,
                "columns_present": present,
                "columns_to_add": [
                    f"{table}.{column}"
                    for table, values in present.items()
                    for column, exists in values.items()
                    if not exists
                ],
                "read_only": True,
            }
    finally:
        after = {path: _sidecar_snapshot(path) for path in (target, backup)}
        if before != after:
            raise MigrationPreflightError("SQLite sidecar state changed during preflight; refusing to continue.")


def apply(database_path: str | Path, backup_path: str | Path) -> dict:
    check = preflight(database_path, backup_path)
    if check["migration_already_applied"] and not check["columns_to_add"]:
        return {**check, "applied": False, "message": "Migration already applied; no schema changes made."}
    target, backup = _target_path(database_path, backup_path)
    connection = sqlite3.connect(target)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        with _readonly(backup) as backup_db:
            expected_state = _database_state(backup_db)["sha256"]
        if _database_state(connection)["sha256"] != expected_state:
            raise MigrationPreflightError("Target changed after backup preflight; migration transaction aborted.")
        _, present = _migration_state(connection)
        for table, columns in COLUMNS.items():
            for column, (definition, _expected_type) in columns.items():
                if not present[table][column]:
                    connection.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {definition}')
        connection.execute(
            f'INSERT INTO "{MIGRATION_TABLE}" (version, applied_at) VALUES (?, ?)',
            (VERSION, datetime.now(timezone.utc).isoformat()),
        )
        applied, after_state = _migration_state(connection)
        if not applied or not all(all(table_state.values()) for table_state in after_state.values()):
            raise MigrationPreflightError("Post-check failed: migration ledger or nullable columns are missing.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    with _readonly(target) as migrated:
        integrity = _integrity(migrated)
        if integrity != "ok":
            raise MigrationPreflightError(f"Post-migration integrity check failed: {integrity}")
        if migrated.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise MigrationPreflightError("Post-migration foreign-key check failed.")
        applied, present = _migration_state(migrated)
        if not applied or not all(all(table_state.values()) for table_state in present.values()):
            raise MigrationPreflightError("Post-migration verification failed.")
    return {
        **check,
        "migration_already_applied": True,
        "columns_present": {
            table: {column: True for column in columns}
            for table, columns in COLUMNS.items()
        },
        "columns_to_add": [],
        "applied": True,
        "message": "Nullable geometry evidence, provenance, and validation columns added without backfilling data.",
    }
