"""Import human-reviewed NPP substation report rows from a staging CSV.

Run from ``backend`` with ``python -m app.cli.import_npp_substations ...``.
Dry-run is the default; ``--commit`` is required to persist anything.
"""

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from app.db import SessionLocal, init_db
from app.importers.npp_substations import (
    ImportReport,
    ImportIssue,
    import_npp_review_rows,
    read_review_csv,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate or import reviewed NPP substation report rows.")
    parser.add_argument("--input", required=True, help="Reviewer-prepared CSV using the documented NPP staging headers.")
    parser.add_argument("--report-type", required=True, choices=("progress_status", "commissioned_monthly", "commissioned_yearly"))
    parser.add_argument("--report-title", required=True, help="Exact title shown on the NPP report.")
    parser.add_argument("--source-url", required=True, help="Stable public NPP report URL.")
    parser.add_argument(
        "--as-of-date", "--reporting-date", dest="reporting_date", required=True,
        type=date.fromisoformat,
        help="Date the NPP report's data represents (YYYY-MM-DD); --reporting-date remains a compatible alias.",
    )
    parser.add_argument("--retrieved-at", type=datetime.fromisoformat, help="Optional retrieval timestamp (ISO-8601); defaults to current UTC.")
    parser.add_argument("--review-output", help="Optional path for a structured JSON review/validation report.")
    parser.add_argument("--commit", action="store_true", help="Persist validated rows. Omit for a read-only dry run.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    rows, read_issues = read_review_csv(args.input)
    if read_issues:
        result = ImportReport(
            dry_run=not args.commit,
            report_type=args.report_type,
            report_title=args.report_title,
            source_url=args.source_url,
            reporting_date=args.reporting_date.isoformat(),
            retrieved_at=(args.retrieved_at.isoformat() if args.retrieved_at else "not_retrieved"),
            issues=read_issues,
        )
    else:
        init_db()
        with SessionLocal() as db:
            try:
                result = import_npp_review_rows(
                    db,
                    rows=rows,
                    report_type=args.report_type,
                    report_title=args.report_title,
                    source_url=args.source_url,
                    reporting_date=args.reporting_date,
                    retrieved_at=args.retrieved_at,
                    dry_run=not args.commit,
                )
            except Exception as exc:
                db.rollback()
                result = ImportReport(
                    dry_run=not args.commit,
                    report_type=args.report_type,
                    report_title=args.report_title,
                    source_url=args.source_url,
                    reporting_date=args.reporting_date.isoformat(),
                    retrieved_at=(args.retrieved_at.isoformat() if args.retrieved_at else "not_retrieved"),
                    rows_read=len(rows),
                    issues=[ImportIssue(None, "database_rollback", f"Import rolled back: {exc}")],
                )

    rendered = json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
    print(rendered)
    if args.review_output:
        output = Path(args.review_output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
    return 1 if result.issues else 0


if __name__ == "__main__":
    sys.exit(main())
