"""Dry-run by default importer for the supplied CEA Revised PDFs."""
import argparse
import json
import sys
from pathlib import Path

from app.db import SessionLocal, init_db
from app.importers.cea_regional_context import import_cea_pdf


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review/import CEA regional electricity context reports.")
    parser.add_argument("--energy", required=True, help="Path to the CEA Energy Revised PDF.")
    parser.add_argument("--peak", required=True, help="Path to the CEA Peak Revised PDF.")
    parser.add_argument("--output", help="Optional JSON report path.")
    parser.add_argument("--commit", action="store_true", help="Persist accepted observations; omitted means dry run.")
    args = parser.parse_args(argv)
    init_db()
    results = []
    with SessionLocal() as db:
        # The importer only flushes rows; this is the single commit boundary
        # for both Energy and Peak reports.
        transaction = db.begin()
        try:
            for path in (args.energy, args.peak):
                results.append(import_cea_pdf(db, path, dry_run=not args.commit).to_dict())
            if args.commit and all(not item["issues"] for item in results):
                transaction.commit()
            else:
                transaction.rollback()
        except Exception as exc:
            # Flush failures can leave the Session transaction inactive while
            # still requiring Session.rollback() to clear its failed state.
            if db.in_transaction():
                db.rollback()
            results.append({"error": str(exc), "rolled_back": True})
    rendered = json.dumps({"dry_run": not args.commit, "reports": results}, ensure_ascii=False, indent=2)
    try:
        print(rendered)
    except UnicodeEncodeError:
        # Windows consoles may use a legacy code page while source row text is Unicode.
        print(rendered.encode("ascii", "backslashreplace").decode("ascii"))
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
    return 1 if any(item.get("issues") or item.get("error") for item in results) else 0


if __name__ == "__main__":
    sys.exit(main())
