from sqlalchemy import create_engine, inspect, text
import sqlite3
import hashlib
import pytest

from app.db import (
    ensure_assessment_grid_proximity_column,
    ensure_assessment_grid_screening_column,
    ensure_assessment_facility_snapshot_column,
    ensure_assessment_land_suitability_column,
    migrate_grid_asset_registry,
)
from app.migrations.v0001_phase8_assessment_snapshots import apply as apply_phase8, preflight as preflight_phase8
import app.migrations.v0001_phase8_assessment_snapshots as phase8_migration


def _create_full_phase8_legacy_db(path, *, wal: bool = False) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    if wal:
        connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript(
        "CREATE TABLE facilities (id TEXT PRIMARY KEY, name TEXT NOT NULL, nullable_text TEXT, score REAL, payload BLOB);"
        "CREATE TABLE assessments (id TEXT PRIMARY KEY, facility_id TEXT NOT NULL, energy_result_json TEXT NOT NULL, "
        "infrastructure_json TEXT NOT NULL, FOREIGN KEY(facility_id) REFERENCES facilities(id));"
        "CREATE TABLE grid_assets (id TEXT PRIMARY KEY, name TEXT NOT NULL, voltage_kv REAL);"
        "CREATE TABLE grid_asset_observations (id TEXT PRIMARY KEY, asset_id TEXT, payload TEXT NOT NULL);"
        "CREATE TABLE cea_regional_observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL);"
        "CREATE TABLE audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL);"
        "CREATE INDEX idx_facilities_name ON facilities(name);"
        "CREATE TRIGGER facilities_name_audit AFTER UPDATE OF name ON facilities "
        "BEGIN INSERT INTO audit_log(event) VALUES ('facility-name-updated'); END;"
    )
    connection.execute(
        "INSERT INTO facilities VALUES ('facility-1', 'Plant One', NULL, 1.25, ?) ", (sqlite3.Binary(b'\x00\x01'),)
    )
    connection.execute(
        "INSERT INTO assessments VALUES ('assessment-1', 'facility-1', '{\"energy\":1}', '{\"grid\":2}')"
    )
    connection.execute("INSERT INTO grid_assets VALUES ('grid-1', 'Substation A', 132.0)")
    connection.execute("INSERT INTO grid_asset_observations VALUES ('obs-1', 'grid-1', '{\"source\":\"CEA\"}')")
    connection.execute("INSERT INTO cea_regional_observations VALUES ('cea-1', '{\"period\":\"2026-01\"}')")
    connection.commit()
    return connection


def _sqlite_online_backup(source: sqlite3.Connection, backup_path) -> None:
    backup = sqlite3.connect(backup_path)
    try:
        source.backup(backup)
    finally:
        backup.close()


def _sidecar_state(database_path):
    state = {}
    for suffix in ("-wal", "-shm", "-journal"):
        path = type(database_path)(str(database_path) + suffix)
        if not path.exists():
            state[suffix] = None
        else:
            state[suffix] = (
                path.stat().st_size, path.stat().st_mtime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
    return state


def _add_empty_migration_ledger(path) -> None:
    connection = sqlite3.connect(path)
    connection.execute(
        'CREATE TABLE "schema_migrations" (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)'
    )
    connection.commit()
    connection.close()


def _add_phase8_migration_record(path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("ALTER TABLE assessments ADD COLUMN infrastructure_cost_json TEXT NULL")
    connection.execute("ALTER TABLE assessments ADD COLUMN renewable_assessment_json TEXT NULL")
    connection.execute(
        'CREATE TABLE IF NOT EXISTS "schema_migrations" (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)'
    )
    connection.execute(
        "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
        ("0001_phase8_assessment_snapshots", "2026-01-01T00:00:00+00:00"),
    )
    connection.commit()
    connection.close()


def _create_multiline_legacy_assessments_db(path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            '''
            CREATE TABLE "assessments" (
	            "id" VARCHAR(36) NOT NULL,
	            "facility_id" VARCHAR(36) NOT NULL,
	            "created_at" DATETIME NOT NULL,
	            "search_radius_m" INTEGER NOT NULL,
	            "energy_result_json" TEXT NOT NULL,
	            "screening_result_json" TEXT NOT NULL,
	            "infrastructure_json" TEXT NOT NULL,
	            "grid_context_json" TEXT NOT NULL,
	            "land_suitability_json" TEXT,
	            "grid_proximity_json" TEXT,
	            "grid_screening_json" TEXT,
	            "facility_snapshot_json" TEXT,
	            PRIMARY KEY ("id")
            );
            CREATE TABLE application_data (
                key TEXT PRIMARY KEY,
                nullable_value TEXT,
                integer_value INTEGER
            );
            INSERT INTO assessments VALUES (
                'assessment-multiline', 'facility-old', '2026-01-01 00:00:00', 1000,
                '{"old":true}', '{"screening":"saved"}', '{"features":[]}', '{}', NULL, NULL, NULL, NULL
            );
            INSERT INTO application_data VALUES ('keep-me', NULL, 7);
            '''
        )
        connection.commit()
    finally:
        connection.close()


def test_legacy_assessments_table_gets_nullable_land_json_without_losing_rows() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE assessments (id TEXT PRIMARY KEY, infrastructure_json TEXT NOT NULL)"))
            connection.execute(text("INSERT INTO assessments (id, infrastructure_json) VALUES ('old-1', '{}')"))

        ensure_assessment_land_suitability_column(engine)
        ensure_assessment_land_suitability_column(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("assessments")}
        with engine.connect() as connection:
            row = connection.execute(text("SELECT id, infrastructure_json, land_suitability_json FROM assessments")).one()
        assert "land_suitability_json" in columns
        assert row == ("old-1", "{}", None)
    finally:
        engine.dispose()


def test_legacy_assessment_grid_proximity_migration_is_additive_and_idempotent() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE assessments (id TEXT PRIMARY KEY, infrastructure_json TEXT NOT NULL)"))
            connection.execute(
                text("INSERT INTO assessments (id, infrastructure_json) VALUES (:id, :payload)"),
                {"id": "old-2", "payload": '{"keep":true}'},
            )

        ensure_assessment_grid_proximity_column(engine)
        ensure_assessment_grid_proximity_column(engine)
        columns = {column["name"] for column in inspect(engine).get_columns("assessments")}
        with engine.connect() as connection:
            row = connection.execute(text("SELECT id, infrastructure_json, grid_proximity_json FROM assessments")).one()
        assert "grid_proximity_json" in columns
        assert row == ("old-2", '{"keep":true}', None)
    finally:
        engine.dispose()


def test_legacy_assessment_grid_screening_migration_is_additive_and_idempotent() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE assessments (id TEXT PRIMARY KEY, screening_result_json TEXT NOT NULL, "
                "grid_proximity_json TEXT)"
            ))
            connection.execute(
                text("INSERT INTO assessments (id, screening_result_json, grid_proximity_json) VALUES (:id, :screening, :proximity)"),
                {"id": "old-screening", "screening": '{"legacy":true}', "proximity": '{"keep":true}'},
            )

        ensure_assessment_grid_screening_column(engine)
        ensure_assessment_grid_screening_column(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("assessments")}
        assert "grid_screening_json" in columns
        with engine.connect() as connection:
            row = connection.execute(text(
                "SELECT id, screening_result_json, grid_proximity_json, grid_screening_json FROM assessments"
            )).one()
        assert row == ("old-screening", '{"legacy":true}', '{"keep":true}', None)
    finally:
        engine.dispose()


def test_facility_snapshot_migration_is_idempotent_and_preserves_existing_data() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE assessments (id TEXT PRIMARY KEY, energy_result_json TEXT NOT NULL, "
                "grid_screening_json TEXT)"
            ))
            connection.execute(text("CREATE TABLE grid_assets (id TEXT PRIMARY KEY, name TEXT NOT NULL)"))
            connection.execute(text("CREATE TABLE grid_asset_observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"))
            connection.execute(text("CREATE TABLE cea_regional_observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"))
            connection.execute(
                text("INSERT INTO assessments (id, energy_result_json, grid_screening_json) VALUES (:id, :energy, :grid)"),
                {"id": "assessment-old", "energy": '{"energy":true}', "grid": '{"grid":true}'},
            )
            connection.execute(text("INSERT INTO grid_assets (id, name) VALUES ('asset-1', 'Preserved asset')"))
            connection.execute(
                text("INSERT INTO grid_asset_observations (id, payload) VALUES (:id, :payload)"),
                {"id": "observation-1", "payload": '{"source":"test"}'},
            )
            connection.execute(
                text("INSERT INTO cea_regional_observations (id, payload) VALUES (:id, :payload)"),
                {"id": "cea-1", "payload": '{"metric":"energy"}'},
            )

        ensure_assessment_facility_snapshot_column(engine)
        ensure_assessment_facility_snapshot_column(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("assessments")}
        assert "facility_snapshot_json" in columns
        with engine.connect() as connection:
            assessment = connection.execute(text(
                "SELECT id, energy_result_json, grid_screening_json, facility_snapshot_json FROM assessments"
            )).one()
            assets = connection.execute(text("SELECT id, name FROM grid_assets")).all()
            observations = connection.execute(text("SELECT id, payload FROM grid_asset_observations")).all()
            cea = connection.execute(text("SELECT id, payload FROM cea_regional_observations")).all()
            integrity = connection.execute(text("PRAGMA integrity_check")).scalar_one()
        assert assessment == ("assessment-old", '{"energy":true}', '{"grid":true}', None)
        assert assets == [("asset-1", "Preserved asset")]
        assert observations == [("observation-1", '{"source":"test"}')]
        assert cea == [("cea-1", '{"metric":"energy"}')]
        assert integrity == "ok"
    finally:
        engine.dispose()


def test_grid_registry_migration_is_additive_and_idempotent() -> None:
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE facilities (id TEXT PRIMARY KEY, name TEXT NOT NULL)"))
            connection.execute(
                text("CREATE TABLE assessments (id TEXT PRIMARY KEY, infrastructure_json TEXT NOT NULL, land_suitability_json TEXT)")
            )
            connection.execute(text("INSERT INTO facilities (id, name) VALUES ('facility-1', 'Existing site')"))
            connection.execute(
                text("INSERT INTO assessments (id, infrastructure_json, land_suitability_json) VALUES (:id, :infrastructure, :land)") ,
                {"id": "assessment-1", "infrastructure": '{"keep":true}', "land": '{"phase2":true}'},
            )

        migrate_grid_asset_registry(engine)
        migrate_grid_asset_registry(engine)

        tables = set(inspect(engine).get_table_names())
        assert {"facilities", "assessments", "grid_assets", "grid_asset_observations"} <= tables
        with engine.connect() as connection:
            facility = connection.execute(text("SELECT id, name FROM facilities")).one()
            assessment = connection.execute(
                text("SELECT id, infrastructure_json, land_suitability_json FROM assessments")
            ).one()
        assert facility == ("facility-1", "Existing site")
        assert assessment == ("assessment-1", '{"keep":true}', '{"phase2":true}')
    finally:
        engine.dispose()


def test_phase8_explicit_migration_is_idempotent_and_preserves_full_legacy_database(tmp_path) -> None:
    target = tmp_path / "legacy.sqlite"
    backup = tmp_path / "legacy-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    try:
        # Use SQLite's backup API to avoid copying only the main file while a WAL is active.
        _sqlite_online_backup(source, backup)
        before = preflight_phase8(target, backup)
        assert before["assessment_count"] == 1
        assert len(before["phase8_columns_to_add"]) == 2
        assert before["read_only"] is True
        assert before["target_database_sha256"] == before["backup_database_sha256"]
        assert before["database_table_count"] >= 6
    finally:
        source.close()

    first = apply_phase8(target, backup)
    second = apply_phase8(target, backup)
    assert first["applied"] is True
    assert second["applied"] is False
    assert first["preexisting_assessment_data_sha256"] == before["preexisting_assessment_data_sha256"]
    migrated = sqlite3.connect(target)
    try:
        columns = {row[1]: row[3] for row in migrated.execute("PRAGMA table_info(assessments)")}
        assessment_rows = migrated.execute(
            "SELECT id, facility_id, energy_result_json, infrastructure_json, infrastructure_cost_json, renewable_assessment_json "
            "FROM assessments ORDER BY id"
        ).fetchall()
        facilities = migrated.execute("SELECT id, name, nullable_text, score, payload FROM facilities ORDER BY id").fetchall()
        assets = migrated.execute("SELECT id, name, voltage_kv FROM grid_assets ORDER BY id").fetchall()
        grid_observations = migrated.execute("SELECT id, asset_id, payload FROM grid_asset_observations ORDER BY id").fetchall()
        cea = migrated.execute("SELECT id, payload FROM cea_regional_observations ORDER BY id").fetchall()
        index_present = migrated.execute("SELECT 1 FROM sqlite_schema WHERE type='index' AND name='idx_facilities_name'").fetchone()
        trigger_present = migrated.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' AND name='facilities_name_audit'").fetchone()
        version = migrated.execute("SELECT version FROM schema_migrations").fetchone()[0]
        integrity = migrated.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        migrated.close()
    assert columns["infrastructure_cost_json"] == 0
    assert columns["renewable_assessment_json"] == 0
    assert assessment_rows == [("assessment-1", "facility-1", '{"energy":1}', '{"grid":2}', None, None)]
    assert facilities == [("facility-1", "Plant One", None, 1.25, b"\x00\x01")]
    assert assets == [("grid-1", "Substation A", 132.0)]
    assert grid_observations == [("obs-1", "grid-1", '{"source":"CEA"}')]
    assert cea == [("cea-1", '{"period":"2026-01"}')]
    assert index_present and trigger_present
    assert version == "0001_phase8_assessment_snapshots"
    assert integrity == "ok"


def test_multiline_assessment_ddl_canonicalizes_and_migrates_idempotently(tmp_path) -> None:
    target, backup = tmp_path / "multiline.sqlite", tmp_path / "multiline-backup.sqlite"
    _create_multiline_legacy_assessments_db(target)
    source = sqlite3.connect(target)
    _sqlite_online_backup(source, backup)
    source.close()

    legacy = sqlite3.connect(target)
    try:
        before_sql = legacy.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name='assessments'"
        ).fetchone()[0]
        assert "\n" in before_sql and "\t" in before_sql
        canonical_before = phase8_migration._canonical_assessment_sql(before_sql, set())
    finally:
        legacy.close()

    preflight = preflight_phase8(target, backup)
    assert preflight["assessment_count"] == 1
    assert preflight["phase8_columns_to_add"] == list(phase8_migration.PHASE8_COLUMNS)
    before_fingerprint_connection = sqlite3.connect(target)
    try:
        before_fingerprint = phase8_migration._database_state(before_fingerprint_connection)["sha256"]
    finally:
        before_fingerprint_connection.close()

    first = apply_phase8(target, backup)
    second = apply_phase8(target, backup)
    assert first["applied"] is True
    assert second["applied"] is False

    migrated = sqlite3.connect(target)
    try:
        columns = {row[1]: (row[2], row[3]) for row in migrated.execute('PRAGMA table_info("assessments")')}
        after_sql = migrated.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name='assessments'"
        ).fetchone()[0]
        canonical_after = phase8_migration._canonical_assessment_sql(
            after_sql, set(phase8_migration.PHASE8_COLUMNS)
        )
        assessment = migrated.execute(
            "SELECT id, facility_id, energy_result_json, screening_result_json, infrastructure_json, "
            "grid_context_json, infrastructure_cost_json, renewable_assessment_json FROM assessments"
        ).fetchone()
        unrelated = migrated.execute("SELECT key, nullable_value, integer_value FROM application_data").fetchall()
        version_rows = migrated.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        integrity = migrated.execute("PRAGMA integrity_check").fetchone()[0]
        after_fingerprint = phase8_migration._database_state(migrated)["sha256"]
    finally:
        migrated.close()

    assert canonical_after == canonical_before
    assert after_fingerprint == before_fingerprint
    assert columns["infrastructure_cost_json"] == ("TEXT", 0)
    assert columns["renewable_assessment_json"] == ("TEXT", 0)
    assert assessment == (
        "assessment-multiline", "facility-old", '{"old":true}', '{"screening":"saved"}',
        '{"features":[]}', "{}", None, None,
    )
    assert unrelated == [("keep-me", None, 7)]
    assert version_rows == [("0001_phase8_assessment_snapshots",)]
    assert integrity == "ok"


@pytest.mark.parametrize("column_definition", [
    '"infrastructure_cost_json" INTEGER',
    '"renewable_assessment_json" TEXT NOT NULL',
])
def test_phase8_preflight_rejects_incompatible_snapshot_column_definition(tmp_path, column_definition) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "invalid-column.sqlite", tmp_path / "invalid-column-backup.sqlite"
    _create_multiline_legacy_assessments_db(target)
    connection = sqlite3.connect(target)
    connection.execute("DELETE FROM assessments")
    connection.execute(f'ALTER TABLE "assessments" ADD COLUMN {column_definition}')
    connection.commit()
    _sqlite_online_backup(connection, backup)
    connection.close()

    with pytest.raises(MigrationPreflightError, match="not the expected nullable TEXT"):
        preflight_phase8(target, backup)


def test_phase8_apply_failure_rolls_back_schema_and_preserves_backup(tmp_path, monkeypatch) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "rollback-target.sqlite", tmp_path / "rollback-backup.sqlite"
    _create_multiline_legacy_assessments_db(target)
    source = sqlite3.connect(target)
    _sqlite_online_backup(source, backup)
    source.close()
    target_hash_before = hashlib.sha256(target.read_bytes()).hexdigest()
    backup_hash_before = hashlib.sha256(backup.read_bytes()).hexdigest()

    original_state = phase8_migration._database_state
    calls = 0

    def fail_after_ddl(connection):
        nonlocal calls
        calls += 1
        if calls == 4:
            raise MigrationPreflightError("Simulated post-DDL fingerprint failure.")
        return original_state(connection)

    monkeypatch.setattr(phase8_migration, "_database_state", fail_after_ddl)
    with pytest.raises(MigrationPreflightError, match="Simulated post-DDL"):
        apply_phase8(target, backup)

    assert hashlib.sha256(target.read_bytes()).hexdigest() == target_hash_before
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == backup_hash_before
    rolled_back = sqlite3.connect(target)
    try:
        columns = {row[1] for row in rolled_back.execute('PRAGMA table_info("assessments")')}
        assert not (set(phase8_migration.PHASE8_COLUMNS) & columns)
        assert rolled_back.execute("SELECT id, energy_result_json FROM assessments").fetchall() == [
            ("assessment-multiline", '{"old":true}')
        ]
        assert rolled_back.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name='schema_migrations'"
        ).fetchone() is None
        assert rolled_back.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        rolled_back.close()


@pytest.mark.parametrize("table,statement", [
    ("assessments", "UPDATE assessments SET energy_result_json='{}' WHERE id='assessment-1'"),
    ("facilities", "UPDATE facilities SET name='Stale facility' WHERE id='facility-1'"),
    ("grid_assets", "UPDATE grid_assets SET voltage_kv=220 WHERE id='grid-1'"),
    ("grid_asset_observations", "UPDATE grid_asset_observations SET payload='{}' WHERE id='obs-1'"),
    ("cea_regional_observations", "UPDATE cea_regional_observations SET payload='{}' WHERE id='cea-1'"),
])
def test_phase8_preflight_rejects_full_database_row_mismatches(tmp_path, table, statement) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "target.sqlite", tmp_path / "backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    changed = sqlite3.connect(backup)
    changed.execute(statement)
    changed.commit()
    changed.close()
    with pytest.raises(MigrationPreflightError, match="mismatch"):
        preflight_phase8(target, backup)


@pytest.mark.parametrize("change", [
    "ALTER TABLE facilities ADD COLUMN region TEXT",
    "DROP INDEX idx_facilities_name",
    "DROP TRIGGER facilities_name_audit",
    "PRAGMA user_version=99",
])
def test_phase8_preflight_rejects_full_database_schema_mismatches(tmp_path, change) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "target-schema.sqlite", tmp_path / "backup-schema.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    changed = sqlite3.connect(backup)
    changed.execute(change)
    changed.commit()
    changed.close()
    with pytest.raises(MigrationPreflightError, match="schema/version mismatch"):
        preflight_phase8(target, backup)


def test_phase8_preflight_rejects_stale_backup_and_same_file(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "newer.sqlite", tmp_path / "older-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.execute("INSERT INTO grid_assets VALUES ('grid-2', 'Newer asset', 66.0)")
    source.commit()
    source.close()
    with pytest.raises(MigrationPreflightError, match="mismatch"):
        preflight_phase8(target, backup)
    with pytest.raises(MigrationPreflightError, match="different from the target"):
        preflight_phase8(target, target)


def test_phase8_preflight_requires_backup_with_matching_schema_version(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "current-schema.sqlite", tmp_path / "old-schema.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    changed = sqlite3.connect(backup)
    changed.execute("ALTER TABLE assessments ADD COLUMN incompatible_version TEXT")
    changed.commit()
    changed.close()
    with pytest.raises(MigrationPreflightError, match="schema"):
        preflight_phase8(target, backup)


def test_wal_preflight_refuses_valid_existing_sidecars_without_changing_them(tmp_path, monkeypatch) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "wal-target.sqlite", tmp_path / "wal-backup.sqlite"
    target_connection = _create_full_phase8_legacy_db(target, wal=True)
    backup_connection = _create_full_phase8_legacy_db(backup, wal=True)
    try:
        before = {path: _sidecar_state(path) for path in (target, backup)}
        assert before[target]["-wal"] is not None and before[target]["-shm"] is not None
        assert before[backup]["-wal"] is not None and before[backup]["-shm"] is not None
        monkeypatch.setattr(phase8_migration, "_readonly_connection", lambda _path: pytest.fail("WAL path was opened"))
        with pytest.raises(MigrationPreflightError, match="Strict read-only preflight refuses WAL-mode"):
            preflight_phase8(target, backup)
        assert {path: _sidecar_state(path) for path in (target, backup)} == before
    finally:
        target_connection.close()
        backup_connection.close()


def test_wal_preflight_with_missing_sidecars_rejects_without_creating_them(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "wal-no-sidecars.sqlite", tmp_path / "wal-no-sidecars-backup.sqlite"
    target_connection = _create_full_phase8_legacy_db(target, wal=True)
    backup_connection = _create_full_phase8_legacy_db(backup, wal=True)
    target_connection.close()
    backup_connection.close()
    for database_path in (target, backup):
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = type(database_path)(str(database_path) + suffix)
            if sidecar.exists():
                sidecar.unlink()
    before = {path: _sidecar_state(path) for path in (target, backup)}
    with pytest.raises(MigrationPreflightError, match="Strict read-only preflight refuses WAL-mode"):
        preflight_phase8(target, backup)
    assert {path: _sidecar_state(path) for path in (target, backup)} == before
    assert all(state["-wal"] is None and state["-shm"] is None for state in before.values())


def test_preflight_fails_closed_when_wal_sidecar_cannot_be_read(tmp_path, monkeypatch) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "wal-permission.sqlite", tmp_path / "wal-permission-backup.sqlite"
    source = _create_full_phase8_legacy_db(target, wal=True)
    backup_source = _create_full_phase8_legacy_db(backup, wal=True)
    original_hash = phase8_migration._hash_file

    def unreadable(path):
        if str(path).endswith("-wal"):
            raise PermissionError("simulated sidecar access denial")
        return original_hash(path)

    monkeypatch.setattr(phase8_migration, "_hash_file", unreadable)
    monkeypatch.setattr(phase8_migration, "_readonly_connection", lambda _path: pytest.fail("DB was opened"))
    try:
        with pytest.raises(MigrationPreflightError, match="Cannot safely inspect sidecar"):
            preflight_phase8(target, backup)
    finally:
        source.close()
        backup_source.close()


def test_rollback_journal_preflight_is_read_only_and_target_backup_match(tmp_path) -> None:
    target, backup = tmp_path / "rollback-target.sqlite", tmp_path / "rollback-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    before = {path: _sidecar_state(path) for path in (target, backup)}
    result = preflight_phase8(target, backup)
    after = {path: _sidecar_state(path) for path in (target, backup)}
    assert result["journal_mode"] == "rollback"
    assert result["sidecars_unchanged"] is True
    assert result["target_database_sha256"] == result["backup_database_sha256"]
    assert before == after


def test_expected_empty_and_phase8_migration_ledgers_normalize_only_the_expected_transition(tmp_path) -> None:
    target, backup = tmp_path / "ledger-target.sqlite", tmp_path / "ledger-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    _add_empty_migration_ledger(target)
    assert preflight_phase8(target, backup)["migration_already_applied"] is False
    _add_phase8_migration_record(target)
    result = preflight_phase8(target, backup)
    assert result["migration_already_applied"] is True
    assert result["phase8_columns_to_add"] == []


def test_preflight_rejects_target_older_than_backup_ledger_state(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "ledger-old-target.sqlite", tmp_path / "ledger-new-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    _add_empty_migration_ledger(backup)
    _add_phase8_migration_record(backup)
    with pytest.raises(MigrationPreflightError, match="target cannot be older"):
        preflight_phase8(target, backup)


@pytest.mark.parametrize("schema_change", [
    'CREATE INDEX unexpected_ledger_idx ON schema_migrations(applied_at)',
    "CREATE TRIGGER unexpected_ledger_trigger AFTER INSERT ON schema_migrations BEGIN SELECT 1; END",
    "ALTER TABLE schema_migrations ADD COLUMN note TEXT",
])
def test_preflight_rejects_unexpected_migration_ledger_objects(tmp_path, schema_change) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "ledger-object-target.sqlite", tmp_path / "ledger-object-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    _sqlite_online_backup(source, backup)
    source.close()
    _add_empty_migration_ledger(target)
    changed = sqlite3.connect(target)
    changed.execute(schema_change)
    changed.commit()
    changed.close()
    with pytest.raises(MigrationPreflightError, match="ledger"):
        preflight_phase8(target, backup)


def test_preflight_preserves_unrelated_migration_records_and_requires_backup_match(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "ledger-version-target.sqlite", tmp_path / "ledger-version-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    source.close()
    _add_empty_migration_ledger(target)
    for path in (target,):
        changed = sqlite3.connect(path)
        changed.execute("INSERT INTO schema_migrations VALUES ('0000_previous_migration', '2025-12-01T00:00:00+00:00')")
        changed.commit()
        changed.close()
    target_connection = sqlite3.connect(target)
    _sqlite_online_backup(target_connection, backup)
    target_connection.close()

    assert preflight_phase8(target, backup)["migration_already_applied"] is False
    applied = apply_phase8(target, backup)
    assert applied["applied"] is True
    migrated = sqlite3.connect(target)
    try:
        versions = migrated.execute("SELECT version, applied_at FROM schema_migrations ORDER BY version").fetchall()
    finally:
        migrated.close()
    assert [row[0] for row in versions] == ["0000_previous_migration", "0001_phase8_assessment_snapshots"]
    assert versions[0] == ("0000_previous_migration", "2025-12-01T00:00:00+00:00")

    changed_backup = sqlite3.connect(backup)
    changed_backup.execute(
        "UPDATE schema_migrations SET applied_at='2025-12-02T00:00:00+00:00' "
        "WHERE version='0000_previous_migration'"
    )
    changed_backup.commit()
    changed_backup.close()
    with pytest.raises(MigrationPreflightError, match="logical database state mismatch"):
        preflight_phase8(target, backup)


def test_preflight_fingerprint_is_independent_of_insertion_order_and_type_sensitive(tmp_path) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "ordered-target.sqlite", tmp_path / "ordered-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    source.execute("CREATE TABLE loose_rows (value, label TEXT, payload BLOB)")
    rows = [(1, "one", None), (1.0, "real one", b"x"), ("1", "text one", b"y")]
    source.executemany("INSERT INTO loose_rows VALUES (?, ?, ?)", rows)
    source.commit()
    _sqlite_online_backup(source, backup)
    source.close()
    changed = sqlite3.connect(backup)
    changed.execute("DELETE FROM loose_rows")
    changed.executemany("INSERT INTO loose_rows VALUES (?, ?, ?)", list(reversed(rows)))
    changed.commit()
    changed.close()
    matching = preflight_phase8(target, backup)
    assert matching["target_database_sha256"] == matching["backup_database_sha256"]

    changed = sqlite3.connect(backup)
    changed.execute("UPDATE loose_rows SET value=1.0 WHERE label='one'")
    changed.commit()
    changed.close()
    with pytest.raises(MigrationPreflightError, match="mismatch"):
        preflight_phase8(target, backup)


def test_fingerprint_sorting_handles_signed_zero_independent_of_insertion_order(tmp_path) -> None:
    target, backup = tmp_path / "signed-zero-target.sqlite", tmp_path / "signed-zero-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    source.execute("CREATE TABLE signed_zero (value)")
    source.executemany("INSERT INTO signed_zero VALUES (?)", [(0.0,), (-0.0,)])
    source.commit()
    _sqlite_online_backup(source, backup)
    source.close()
    changed = sqlite3.connect(backup)
    changed.execute("DELETE FROM signed_zero")
    changed.executemany("INSERT INTO signed_zero VALUES (?)", [(-0.0,), (0.0,)])
    changed.commit()
    changed.close()
    result = preflight_phase8(target, backup)
    assert result["target_database_sha256"] == result["backup_database_sha256"]


def test_fingerprint_rejects_oversized_single_row_before_serialization(tmp_path, monkeypatch) -> None:
    from app.migrations.v0001_phase8_assessment_snapshots import MigrationPreflightError

    target, backup = tmp_path / "large-target.sqlite", tmp_path / "large-backup.sqlite"
    source = _create_full_phase8_legacy_db(target)
    source.execute("CREATE TABLE oversized (value TEXT)")
    source.execute("INSERT INTO oversized VALUES (?)", ("x" * 20,))
    source.commit()
    _sqlite_online_backup(source, backup)
    source.close()
    monkeypatch.setattr(phase8_migration, "MAX_FINGERPRINT_ROW_BYTES", 32)
    with pytest.raises(MigrationPreflightError, match="fingerprint safety limit"):
        preflight_phase8(target, backup)


def test_ordinary_init_db_does_not_auto_apply_phase8_columns(monkeypatch) -> None:
    import app.db as db_module

    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE assessments (id TEXT PRIMARY KEY, infrastructure_json TEXT NOT NULL)"))
            connection.execute(text("INSERT INTO assessments VALUES ('legacy', '{}')"))
        monkeypatch.setattr(db_module, "engine", engine)
        db_module.init_db()
        columns = {column["name"] for column in inspect(engine).get_columns("assessments")}
        with engine.connect() as connection:
            row = connection.execute(text("SELECT id, infrastructure_json FROM assessments")).one()
        assert "infrastructure_cost_json" not in columns
        assert "renewable_assessment_json" not in columns
        assert row == ("legacy", "{}")
    finally:
        engine.dispose()
