"""Add nullable source-as-of dates to grid assets and source observations.

This explicit migration is never invoked by application startup. Both target
and backup must be existing rollback-journal SQLite files with matching logical
state before the migration is allowed to run.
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


VERSION = "0002_grid_asset_as_of_date"
TARGET_COLUMNS = {
    "grid_assets": "source_as_of_date",
    "grid_asset_observations": "source_as_of_date",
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


def _columns(connection: sqlite3.Connection, table: str) -> dict[str, tuple]:
    return {row[1]: row for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _migration_state(connection: sqlite3.Connection) -> tuple[bool, dict[str, bool]]:
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table'"
        )
    }
    if not set(TARGET_COLUMNS).issubset(tables):
        missing = sorted(set(TARGET_COLUMNS) - tables)
        raise MigrationPreflightError(
            "Grid as-of migration requires existing grid registry tables; missing: " + ", ".join(missing)
        )
    present: dict[str, bool] = {}
    for table, column in TARGET_COLUMNS.items():
        info = _columns(connection, table)
        present[table] = column in info
        if column in info and (str(info[column][2]).upper() != "DATE" or info[column][3] != 0):
            raise MigrationPreflightError(
                f"{table}.{column} exists but is not a nullable DATE column; refusing migration."
            )
    if present["grid_assets"] != present["grid_asset_observations"]:
        raise MigrationPreflightError(
            "Only one source_as_of_date column exists; schema is partially applied and requires manual review."
        )
    version_applied = False
    if MIGRATION_TABLE in tables:
        version_applied = connection.execute(
            f'SELECT 1 FROM "{MIGRATION_TABLE}" WHERE version=?', (VERSION,)
        ).fetchone() is not None
    if version_applied and not all(present.values()):
        raise MigrationPreflightError(
            f"Migration ledger contains {VERSION}, but one or more migrated columns are missing."
        )
    if all(present.values()) and not version_applied:
        for table, column in TARGET_COLUMNS.items():
            if connection.execute(
                f'SELECT 1 FROM "{table}" WHERE "{column}" IS NOT NULL LIMIT 1'
            ).fetchone():
                raise MigrationPreflightError(
                    f"{table}.{column} contains values but {VERSION} is absent from the migration ledger."
                )
    return version_applied, present


def preflight(database_path: str | Path, backup_path: str | Path) -> dict:
    target, backup = Path(database_path).resolve(), Path(backup_path).resolve()
    if not target.is_file():
        raise MigrationPreflightError(f"Target database does not exist: {target}")
    if not backup.is_file():
        raise MigrationPreflightError("A verified backup file is required before preflight or migration.")
    if target == backup or target.samefile(backup):
        raise MigrationPreflightError("Backup path must be different from the target database.")

    before = {path: _sidecar_snapshot(path) for path in (target, backup)}
    try:
        for path in (target, backup):
            if _database_journal_mode(path) != "rollback":
                raise MigrationPreflightError(
                    f"Strict read-only preflight refuses WAL-mode database '{path}'. Use an approved consistent rollback-journal copy."
                )
            if any(item[1] for item in _sidecar_snapshot(path)):
                raise MigrationPreflightError(
                    f"Database '{path}' has a SQLite WAL, SHM, or journal sidecar; refusing to inspect it."
                )
        with _readonly(target) as target_db, _readonly(backup) as backup_db:
            for label, connection in (("Target", target_db), ("Backup", backup_db)):
                integrity = _integrity(connection)
                if integrity != "ok":
                    raise MigrationPreflightError(f"{label} SQLite integrity check failed: {integrity}")
                if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise MigrationPreflightError(f"{label} database has foreign-key violations.")
            target_state = _database_state(target_db)["sha256"]
            backup_state = _database_state(backup_db)["sha256"]
            if target_state != backup_state:
                raise MigrationPreflightError(
                    f"Full logical database state mismatch between target '{target}' and backup '{backup}'."
                )
            applied, present = _migration_state(target_db)
            backup_applied, backup_present = _migration_state(backup_db)
            if (applied, present) != (backup_applied, backup_present):
                raise MigrationPreflightError("Target and backup migration state does not match.")
            return {
                "version": VERSION,
                "target": str(target),
                "backup": str(backup),
                "migration_already_applied": applied,
                "columns_present": present,
                "columns_to_add": [table for table, exists in present.items() if not exists],
                "read_only": True,
            }
    finally:
        after = {path: _sidecar_snapshot(path) for path in (target, backup)}
        if before != after:
            raise MigrationPreflightError(
                "SQLite sidecar state changed during preflight; stop and inspect concurrent database activity."
            )


def apply(database_path: str | Path, backup_path: str | Path) -> dict:
    check = preflight(database_path, backup_path)
    target = Path(database_path).resolve()
    if check["migration_already_applied"] and not check["columns_to_add"]:
        return {**check, "applied": False, "message": "Migration already applied; no schema changes made."}

    connection = sqlite3.connect(target)
    try:
        connection.execute("BEGIN IMMEDIATE")
        target_state = _database_state(connection)["sha256"]
        with _readonly(Path(backup_path).resolve()) as backup_db:
            expected_state = _database_state(backup_db)["sha256"]
        if target_state != expected_state:
            raise MigrationPreflightError("Target changed after backup preflight; migration transaction aborted.")

        _, present = _migration_state(connection)
        for table, column in TARGET_COLUMNS.items():
            if not present[table]:
                connection.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" DATE NULL')
        connection.execute(
            f'CREATE TABLE IF NOT EXISTS "{MIGRATION_TABLE}" '
            "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        connection.execute(
            f'INSERT INTO "{MIGRATION_TABLE}" (version, applied_at) VALUES (?, ?)',
            (VERSION, datetime.now(timezone.utc).isoformat()),
        )
        for table, column in TARGET_COLUMNS.items():
            info = _columns(connection, table)[column]
            if str(info[2]).upper() != "DATE" or info[3] != 0:
                raise MigrationPreflightError(f"Post-check failed: {table}.{column} is not nullable DATE.")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise MigrationPreflightError("Post-check failed: foreign-key violations detected.")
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
        applied, present = _migration_state(migrated)
        if not applied or not all(present.values()):
            raise MigrationPreflightError("Post-migration check failed: migration ledger or columns are missing.")
    return {
        **check,
        "migration_already_applied": True,
        "columns_present": {table: True for table in TARGET_COLUMNS},
        "columns_to_add": [],
        "applied": True,
        "message": "Nullable source_as_of_date columns added; existing publication dates and rows were preserved.",
    }
