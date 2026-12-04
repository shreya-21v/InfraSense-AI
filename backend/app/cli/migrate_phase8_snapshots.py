"""Preflight/apply the explicit Phase 8 snapshot columns migration.

Run from backend. No database URL or application settings are inferred, and
--apply requires an existing consistent backup whose complete logical database
state matches the target except for this migration's own NULL snapshot columns.
Preflight refuses WAL-mode files because SQLite may update their -shm sidecars
even through a read-only connection. Use rollback-journal inputs with no sidecars.
"""

import argparse
import json
import sys

from app.migrations.v0001_phase8_assessment_snapshots import apply, preflight


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preflight or explicitly apply the Phase 8 SQLite migration.")
    parser.add_argument("--database-path", required=True, help="Explicit path to an existing SQLite database file.")
    parser.add_argument("--backup-path", required=True, help="Path to an existing consistent SQLite backup file.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true", help="Read-only rollback-journal full logical database and sidecar comparison.")
    mode.add_argument("--apply", action="store_true", help="Apply the versioned migration after all preflight checks pass.")
    args = parser.parse_args(argv)
    try:
        result = preflight(args.database_path, args.backup_path) if args.preflight else apply(args.database_path, args.backup_path)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
