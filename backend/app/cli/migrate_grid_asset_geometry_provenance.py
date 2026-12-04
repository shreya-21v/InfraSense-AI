"""Preflight/apply the explicit Phase 10 P3.2.2 geometry provenance migration."""

import argparse
import json
import sys

from app.migrations.v0004_grid_asset_geometry_provenance import apply, preflight


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Preflight or explicitly apply the grid geometry provenance migration."
    )
    parser.add_argument("--database-path", required=True, help="Explicit path to an existing SQLite database file.")
    parser.add_argument("--backup-path", required=True, help="Path to an existing logically matching SQLite backup.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight", action="store_true", help="Read-only schema, integrity, and backup comparison.")
    mode.add_argument("--apply", action="store_true", help="Apply only after strict preflight checks pass.")
    args = parser.parse_args(argv)
    try:
        result = preflight(args.database_path, args.backup_path) if args.preflight else apply(
            args.database_path, args.backup_path
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
