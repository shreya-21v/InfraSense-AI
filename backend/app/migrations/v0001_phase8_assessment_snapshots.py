"""Versioned Phase 8 assessment snapshot columns migration.

This module is deliberately not imported by application startup. Invoke its CLI
only with explicit rollback-journal SQLite paths and a verified matching backup.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any


VERSION = "0001_phase8_assessment_snapshots"
PHASE8_COLUMNS = ("infrastructure_cost_json", "renewable_assessment_json")
MIGRATION_TABLE = "schema_migrations"


class MigrationPreflightError(RuntimeError):
    pass


def _readonly_connection(path: Path) -> sqlite3.Connection:
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    # Called only for rollback-journal databases. SQLite read-only WAL opens can
    # still update the -shm wal-index, so WAL inputs are rejected beforehand.
    connection.execute("BEGIN")
    return connection


SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")
FINGERPRINT_BATCH_ROWS = 256
# Local safety policy: reject one oversized row before JSON/hex serialization.
# This bounds Python-side fingerprint memory; it is not an SQLite format limit.
MAX_FINGERPRINT_ROW_BYTES = 64 * 1024 * 1024


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sidecar_snapshot(database_path: Path) -> tuple[tuple[Any, ...], ...]:
    """Read-only fingerprint of SQLite sidecar presence, metadata, and bytes."""
    snapshot = []
    for suffix in SIDECAR_SUFFIXES:
        sidecar = Path(str(database_path) + suffix)
        try:
            if not os.path.lexists(sidecar):
                snapshot.append((suffix, False))
                continue
            if sidecar.is_symlink():
                raise MigrationPreflightError(f"Sidecar '{sidecar}' is a symbolic link; safe inspection is unsupported.")
            stat = sidecar.stat()
            is_file = sidecar.is_file()
            content_hash = _hash_file(sidecar) if is_file else None
            snapshot.append((
                suffix, True, is_file, stat.st_size, stat.st_mtime_ns,
                getattr(stat, "st_ino", None), stat.st_mode, content_hash,
            ))
        except OSError as exc:
            raise MigrationPreflightError(
                f"Cannot safely inspect sidecar '{sidecar}': {exc}. Ensure it is readable and retry."
            ) from exc
    return tuple(snapshot)


def _database_journal_mode(path: Path) -> str:
    """Read SQLite's journal-format bytes without opening a database connection."""
    try:
        with path.open("rb") as stream:
            header = stream.read(20)
    except OSError as exc:
        raise MigrationPreflightError(f"Cannot read SQLite header for '{path}': {exc}") from exc
    if len(header) < 20 or header[:16] != b"SQLite format 3\x00":
        raise MigrationPreflightError(f"Target or backup '{path}' is not a readable SQLite database file.")
    write_version, read_version = header[18], header[19]
    if (write_version, read_version) == (2, 2):
        return "wal"
    if (write_version, read_version) == (1, 1):
        return "rollback"
    raise MigrationPreflightError(
        f"SQLite journal format for '{path}' is unsupported (header bytes {write_version}/{read_version})."
    )


def _frame_hash(digest: Any, tag: bytes, payload: bytes) -> None:
    """Add an unambiguous length-framed item to a streaming fingerprint."""
    digest.update(len(tag).to_bytes(2, "big"))
    digest.update(tag)
    digest.update(len(payload).to_bytes(8, "big"))
    digest.update(payload)


def _canonical_row_payload(row: tuple[Any, ...]) -> bytes:
    # JSON escaping can expand a string to six ASCII bytes per code point;
    # BLOBs are hex encoded at two bytes per input byte. Check before creating
    # the serialized row so a single pathological value fails closed.
    estimated_size = 2
    for value in row:
        if isinstance(value, str):
            estimated_size += len(value) * 6
        elif isinstance(value, bytes):
            estimated_size += len(value) * 2
        else:
            estimated_size += 128
        if estimated_size > MAX_FINGERPRINT_ROW_BYTES:
            raise MigrationPreflightError(
                f"A database row exceeds the {MAX_FINGERPRINT_ROW_BYTES}-byte fingerprint safety limit; "
                "use an approved offline verification process for this database."
            )
    return _canonical_json([_json_value(value) for value in row]).encode("utf-8")


def _register_fingerprint_functions(connection: sqlite3.Connection) -> None:
    def sort_key(*values: Any) -> str:
        try:
            return _canonical_row_payload(values).decode("utf-8")
        except MigrationPreflightError:
            # SQLite wraps UDF exceptions as OperationalError. Let row reading
            # raise the actionable domain error after the bounded sort key.
            return "\uffff"

    connection.create_function(
        "_phase8_fingerprint_sort_key", -1,
        sort_key,
        deterministic=True,
    )


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _ordered_rows_query(table: str, columns: list[str]) -> str:
    quoted_table = _quote_identifier(table)
    select = ", ".join(_quote_identifier(name) for name in columns) if columns else "*"
    arguments = ", ".join(_quote_identifier(name) for name in columns)
    ordering = f" ORDER BY _phase8_fingerprint_sort_key({arguments}) COLLATE BINARY"
    return f"SELECT {select} FROM {quoted_table}{ordering}"


def _table_columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def _integrity(connection: sqlite3.Connection) -> str:
    cursor = connection.execute("PRAGMA integrity_check")
    issue_count = 0
    first_issues: list[str] = []
    while batch := cursor.fetchmany(64):
        for row in batch:
            value = str(row[0])
            if value != "ok":
                issue_count += 1
                if len(first_issues) < 10:
                    first_issues.append(value)
    if issue_count == 0:
        return "ok"
    summary = "; ".join(first_issues)
    if issue_count > len(first_issues):
        summary += f"; ... and {issue_count - len(first_issues)} more issue(s)"
    return f"{issue_count} integrity issue(s): {summary}"


def _assessment_fingerprint(connection: sqlite3.Connection, columns: list[str]) -> tuple[int, str]:
    if "id" not in columns:
        raise MigrationPreflightError("assessments table must contain an id column.")
    preserved_columns = [name for name in columns if name not in PHASE8_COLUMNS]
    _register_fingerprint_functions(connection)
    cursor = connection.execute(_ordered_rows_query("assessments", preserved_columns))
    digest = hashlib.sha256()
    count = 0
    while row := cursor.fetchone():
        _frame_hash(digest, b"assessment-row", _canonical_row_payload(row))
        count += 1
    _frame_hash(digest, b"assessment-count", str(count).encode("ascii"))
    return count, digest.hexdigest()


def _json_value(value: Any) -> list[str | None]:
    """Type-tag SQLite values so NULL, blobs, text, integers, and reals cannot collide."""
    if value is None:
        return ["null", None]
    if isinstance(value, bytes):
        return ["blob", value.hex()]
    if isinstance(value, int):
        return ["integer", str(value)]
    if isinstance(value, float):
        return ["real", value.hex()]
    if isinstance(value, str):
        return ["text", value]
    raise MigrationPreflightError(f"Unsupported SQLite value type in database fingerprint: {type(value).__name__}")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _split_create_table(sql: str) -> tuple[str, list[str], str]:
    """Split CREATE TABLE column/constraint clauses, respecting nested SQL syntax."""
    opening = sql.find("(")
    if opening < 0:
        raise MigrationPreflightError("Could not parse assessments table definition for full-database comparison.")
    quote: str | None = None
    depth = 0
    closing = -1
    parts: list[str] = []
    start = opening + 1
    index = opening
    while index < len(sql):
        char = sql[index]
        if quote:
            if char == quote:
                if quote in {"'", '"', "`"} and index + 1 < len(sql) and sql[index + 1] == quote:
                    index += 2
                    continue
                quote = None
        elif char in {"'", '"', "`"}:
            quote = char
        elif char == "[":
            quote = "]"
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                if start < index:
                    parts.append(sql[start:index].strip())
                closing = index
                break
        elif char == "," and depth == 1:
            parts.append(sql[start:index].strip())
            start = index + 1
        index += 1
    if closing < 0:
        raise MigrationPreflightError("Could not parse assessments table definition for full-database comparison.")
    return sql[:opening], parts, sql[closing + 1:]


def _canonical_assessment_sql(sql: str, columns_to_ignore: set[str]) -> str:
    prefix, clauses, suffix = _split_create_table(sql)
    kept: list[str] = []
    for clause in clauses:
        match = re.match(r'\s*(?:"((?:""|[^"])*)"|`([^`]*)`|\[([^\]]+)\]|([^\s(]+))\s+(.*)$', clause, re.S)
        name = next((part for part in match.groups()[:4] if part is not None), None) if match else None
        if name is not None:
            name = name.replace('""', '"')
        if name in columns_to_ignore:
            declaration = match.group(5).strip().upper()
            if declaration not in {"TEXT", "TEXT NULL"}:
                raise MigrationPreflightError(
                    f"Phase 8 column {name} has an incompatible definition; refusing backup comparison."
                )
            continue
        kept.append(clause)
    return prefix + "(" + ", ".join(kept) + ")" + suffix


def _schema_migration_ledger(
    connection: sqlite3.Connection, tables: set[str]
) -> tuple[bool, bool, list[tuple[str, str]]]:
    """Validate the exact ledger schema and return unrelated entries for fingerprinting."""
    if MIGRATION_TABLE not in tables:
        return True, False, []
    columns = connection.execute(f'PRAGMA table_info("{MIGRATION_TABLE}")').fetchall()
    expected = [("version", "TEXT", 0, None, 1), ("applied_at", "TEXT", 1, None, 0)]
    actual = [(row[1], str(row[2]).upper(), row[3], row[4], row[5]) for row in columns]
    table_sql = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (MIGRATION_TABLE,)
    ).fetchone()
    expected_sql = 'CREATE TABLE "schema_migrations" (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)'
    normalize_sql = lambda value: re.sub(r"\s+", " ", value.strip()).casefold() if value else None
    if actual != expected or not table_sql or normalize_sql(table_sql[0]) != normalize_sql(expected_sql):
        raise MigrationPreflightError(
            "Migration ledger schema is not the exact expected Phase 8 table (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)."
        )

    schema_objects = connection.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE tbl_name=? AND name<>? ORDER BY type,name",
        (MIGRATION_TABLE, MIGRATION_TABLE),
    ).fetchall()
    allowed_autoindex = ("index", "sqlite_autoindex_schema_migrations_1", None)
    unexpected_objects = [tuple(row) for row in schema_objects if tuple(row) != allowed_autoindex]
    if unexpected_objects:
        raise MigrationPreflightError(
            f"Migration ledger has unexpected indexes, triggers, or schema objects: {unexpected_objects!r}."
        )

    rows = connection.execute(
        f'SELECT version, applied_at FROM "{MIGRATION_TABLE}" ORDER BY version COLLATE BINARY'
    ).fetchall()
    phase8_applied = False
    unrelated_rows: list[tuple[str, str]] = []
    for version, applied_at_text in rows:
        if not isinstance(version, str) or not version.strip() or not isinstance(applied_at_text, str):
            raise MigrationPreflightError("Migration ledger contains an invalid version or applied_at value.")
        try:
            applied_at = datetime.fromisoformat(applied_at_text)
        except ValueError as exc:
            raise MigrationPreflightError(
                f"Migration ledger applied_at value is invalid for version {version!r}."
            ) from exc
        if applied_at.tzinfo is None:
            raise MigrationPreflightError(
                f"Migration ledger applied_at value must include a timezone for version {version!r}."
            )
        if version == VERSION:
            phase8_applied = True
        else:
            unrelated_rows.append((version, applied_at_text))
    return True, phase8_applied, unrelated_rows


def _phase8_columns_to_ignore(connection: sqlite3.Connection, info: list[tuple[Any, ...]]) -> set[str]:
    columns = [row for row in info if row[6] != 1]
    present = set(row[1] for row in columns) & set(PHASE8_COLUMNS)
    for row in columns:
        if row[1] in present and (
            str(row[2]).upper() != "TEXT" or row[3] != 0 or row[4] is not None or row[5] != 0
        ):
            raise MigrationPreflightError(
                f"Assessment column {row[1]} is not the expected nullable TEXT migration column."
            )
    if not present:
        return set()
    ordered_present = sorted(present)
    select = ", ".join(_quote_identifier(name) for name in ordered_present)
    cursor = connection.execute(f"SELECT {select} FROM \"assessments\"")
    while batch := cursor.fetchmany(FINGERPRINT_BATCH_ROWS):
        if any(value is not None for row in batch for value in row):
            return set()
    return present


def _database_state(connection: sqlite3.Connection) -> dict[str, Any]:
    """Stream a deterministic, type-aware fingerprint with bounded Python row memory."""
    _register_fingerprint_functions(connection)
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT IN ('sqlite_schema', 'sqlite_master')"
        )
    }
    migration_normalized, migration_applied, unrelated_migration_rows = _schema_migration_ledger(connection, tables)
    assessment_info = connection.execute('PRAGMA table_xinfo("assessments")').fetchall()
    phase8_columns_to_ignore = _phase8_columns_to_ignore(connection, assessment_info)
    sqlite_header = {
        "application_id": connection.execute("PRAGMA application_id").fetchone()[0],
        "user_version": connection.execute("PRAGMA user_version").fetchone()[0],
        "encoding": connection.execute("PRAGMA encoding").fetchone()[0],
        "auto_vacuum": connection.execute("PRAGMA auto_vacuum").fetchone()[0],
    }

    schema_digest = hashlib.sha256()
    _frame_hash(schema_digest, b"sqlite-header", _canonical_json(sqlite_header).encode("utf-8"))
    object_count = 0
    for object_type, name, table_name, sql in connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema "
        "WHERE name NOT IN ('sqlite_schema', 'sqlite_master') ORDER BY type, name, tbl_name"
    ):
        if migration_normalized and name == MIGRATION_TABLE:
            continue
        if migration_normalized and name == "sqlite_autoindex_schema_migrations_1" and table_name == MIGRATION_TABLE:
            continue
        if table_name == "assessments" and object_type == "table" and sql:
            sql = _canonical_assessment_sql(sql, phase8_columns_to_ignore)
        obj = _canonical_json([object_type, name, table_name, sql]).encode("utf-8")
        _frame_hash(schema_digest, b"schema-object", obj)
        object_count += 1

    table_count = 0
    for table in sorted(tables):
        if table == MIGRATION_TABLE and migration_normalized:
            continue
        quoted_table = _quote_identifier(table)
        info = connection.execute(f"PRAGMA table_xinfo({quoted_table})").fetchall()
        ignored = phase8_columns_to_ignore if table == "assessments" else set()
        retained_columns = [row for row in info if row[6] != 1 and row[1] not in ignored]
        foreign_keys = connection.execute(f"PRAGMA foreign_key_list({quoted_table})").fetchall()
        definition = _canonical_json({
            "table": table,
            "columns": [[_json_value(value) for value in row] for row in retained_columns],
            "foreign_keys": sorted(
                [[_json_value(value) for value in row] for row in foreign_keys], key=_canonical_json
            ),
        }).encode("utf-8")
        _frame_hash(schema_digest, b"table-definition", definition)
        table_count += 1

    schema_hash = schema_digest.digest()
    full_digest = hashlib.sha256()
    _frame_hash(full_digest, b"schema-sha256", schema_hash)
    if migration_normalized:
        # Hash a normalized ledger marker even when the ledger table is absent.
        # Only this migration's own row is excluded; all other version records
        # remain part of the full logical database fingerprint.
        _frame_hash(full_digest, b"table", MIGRATION_TABLE.encode("utf-8"))
        for row in unrelated_migration_rows:
            _frame_hash(full_digest, b"row", _canonical_row_payload(row))
        _frame_hash(full_digest, b"row-count", str(len(unrelated_migration_rows)).encode("ascii"))
    for table in sorted(tables):
        if table == MIGRATION_TABLE and migration_normalized:
            continue
        info = connection.execute(f"PRAGMA table_xinfo({_quote_identifier(table)})").fetchall()
        ignored = phase8_columns_to_ignore if table == "assessments" else set()
        columns = [row[1] for row in info if row[6] != 1 and row[1] not in ignored]
        _frame_hash(full_digest, b"table", table.encode("utf-8"))
        cursor = connection.execute(_ordered_rows_query(table, columns))
        count = 0
        while row := cursor.fetchone():
            _frame_hash(full_digest, b"row", _canonical_row_payload(row))
            count += 1
        _frame_hash(full_digest, b"row-count", str(count).encode("ascii"))
    return {
        "sha256": full_digest.hexdigest(),
        "schema_sha256": schema_hash.hex(),
        "table_count": table_count,
        "object_count": object_count,
        "migration_applied": migration_applied,
    }


def preflight(database_path: str | Path, backup_path: str | Path) -> dict[str, Any]:
    target = Path(database_path).resolve()
    backup = Path(backup_path).resolve()
    if not target.is_file():
        raise MigrationPreflightError(f"Target database does not exist: {target}")
    if not backup.is_file():
        raise MigrationPreflightError("A verified backup file is required before preflight or migration.")
    if target == backup or target.samefile(backup):
        raise MigrationPreflightError("Backup path must be different from the target database.")
    before_sidecars = {path: _sidecar_snapshot(path) for path in (target, backup)}
    try:
        modes = {path: _database_journal_mode(path) for path in (target, backup)}
        for path, mode in modes.items():
            if mode == "wal":
                raise MigrationPreflightError(
                    f"Strict read-only preflight refuses WAL-mode database '{path}' with Python SQLite "
                    f"{sqlite3.sqlite_version}: opening a WAL reader may update its -shm wal-index. "
                    "No database connection was opened. In an approved maintenance procedure, stop writers, "
                    "create a consistent SQLite backup, checkpoint/switch both inputs to rollback-journal "
                    "mode, and retry."
                )
            if any(state[1] for state in before_sidecars[path]):
                raise MigrationPreflightError(
                    f"Rollback-journal database '{path}' has an unexpected -wal, -shm, or -journal sidecar. "
                    "Resolve it through an approved SQLite maintenance procedure; preflight will not open it."
                )

        with _readonly_connection(target) as target_db, _readonly_connection(backup) as backup_db:
            target_integrity = _integrity(target_db)
            backup_integrity = _integrity(backup_db)
            if target_integrity != "ok":
                raise MigrationPreflightError(f"Target SQLite integrity check failed: {target_integrity}")
            if backup_integrity != "ok":
                raise MigrationPreflightError(f"Backup SQLite integrity check failed: {backup_integrity}")
            target_tables = {row[0] for row in target_db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            backup_tables = {row[0] for row in backup_db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "assessments" not in target_tables or "assessments" not in backup_tables:
                raise MigrationPreflightError(
                    f"Both target '{target}' and backup '{backup}' must contain an assessments table."
                )
            target_columns = _table_columns(target_db, "assessments")
            backup_columns = _table_columns(backup_db, "assessments")
            target_base = [name for name in target_columns if name not in PHASE8_COLUMNS]
            backup_base = [name for name in backup_columns if name not in PHASE8_COLUMNS]
            if set(target_base) != set(backup_base):
                raise MigrationPreflightError(
                    f"Assessment schema mismatch between target '{target}' and backup '{backup}'."
                )
            target_count, target_hash = _assessment_fingerprint(target_db, target_columns)
            backup_count, backup_hash = _assessment_fingerprint(backup_db, backup_columns)
            if (target_count, target_hash) != (backup_count, backup_hash):
                raise MigrationPreflightError(
                    f"Assessment data mismatch between target '{target}' and backup '{backup}'."
                )

            target_state = _database_state(target_db)
            backup_state = _database_state(backup_db)
            if backup_state["migration_applied"] and not target_state["migration_applied"]:
                raise MigrationPreflightError(
                    "Migration ledger state mismatch: backup contains the Phase 8 entry while target does not; "
                    "the target cannot be older than its verified backup."
                )
            for label, state, columns in (
                ("target", target_state, target_columns), ("backup", backup_state, backup_columns),
            ):
                if state["migration_applied"] and not set(PHASE8_COLUMNS).issubset(columns):
                    raise MigrationPreflightError(
                        f"Phase 8 migration ledger in {label} '{target if label == 'target' else backup}' "
                        "exists but one or more snapshot columns are missing."
                    )
            if target_state["schema_sha256"] != backup_state["schema_sha256"]:
                raise MigrationPreflightError(
                    f"Full database schema/version mismatch between target '{target}' "
                    f"({target_state['schema_sha256']}) and backup '{backup}' ({backup_state['schema_sha256']})."
                )
            if target_state["sha256"] != backup_state["sha256"]:
                raise MigrationPreflightError(
                    f"Full logical database state mismatch between target '{target}' "
                    f"({target_state['sha256']}) and backup '{backup}' ({backup_state['sha256']})."
                )

            present = [column for column in PHASE8_COLUMNS if column in target_columns]
            return {
                "version": VERSION,
                "target": str(target),
                "backup": str(backup),
                "target_integrity": target_integrity,
                "backup_integrity": backup_integrity,
                "assessment_count": target_count,
                "preexisting_assessment_data_sha256": target_hash,
                "target_database_sha256": target_state["sha256"],
                "backup_database_sha256": backup_state["sha256"],
                "database_schema_sha256": target_state["schema_sha256"],
                "database_table_count": target_state["table_count"],
                "database_schema_object_count": target_state["object_count"],
                "phase8_columns_present": present,
                "phase8_columns_to_add": [column for column in PHASE8_COLUMNS if column not in present],
                "migration_already_applied": target_state["migration_applied"],
                "journal_mode": "rollback",
                "sidecars_unchanged": True,
                "read_only": True,
            }
    finally:
        after_sidecars = {path: _sidecar_snapshot(path) for path in (target, backup)}
        if before_sidecars != after_sidecars:
            raise MigrationPreflightError(
                f"SQLite sidecar state changed during preflight for target '{target}' or backup '{backup}'. "
                "Do not continue; inspect the database files and concurrent SQLite clients."
            )


def apply(database_path: str | Path, backup_path: str | Path) -> dict[str, Any]:
    check = preflight(database_path, backup_path)
    target = Path(database_path).resolve()
    if check["migration_already_applied"] and not check["phase8_columns_to_add"]:
        return {**check, "applied": False, "message": "Migration already applied; no schema changes made."}

    connection = sqlite3.connect(target)
    try:
        connection.execute("BEGIN IMMEDIATE")
        before_state = _database_state(connection)
        if before_state["sha256"] != check["target_database_sha256"]:
            raise MigrationPreflightError(
                f"Target '{target}' changed after backup preflight; transaction aborted."
            )
        columns = _table_columns(connection, "assessments")
        for column in PHASE8_COLUMNS:
            if column not in columns:
                connection.execute(f'ALTER TABLE "assessments" ADD COLUMN "{column}" TEXT NULL')
        connection.execute(
            f'CREATE TABLE IF NOT EXISTS "{MIGRATION_TABLE}" '
            "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        connection.execute(
            f'INSERT OR IGNORE INTO "{MIGRATION_TABLE}" (version, applied_at) VALUES (?, ?)',
            (VERSION, datetime.now(timezone.utc).isoformat()),
        )
        after_state = _database_state(connection)
        if after_state["sha256"] != check["target_database_sha256"]:
            raise MigrationPreflightError("Logical application records or non-migration schema changed during migration; transaction aborted.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    result = preflight(database_path, backup_path)
    if result["phase8_columns_to_add"]:
        raise MigrationPreflightError("Migration post-check failed: a Phase 8 column is still missing.")
    return {**result, "applied": True, "message": "Nullable Phase 8 snapshot columns added; existing assessment values verified unchanged."}
