"""Human-reviewed CSV staging importer for NPP substation reports.

NPP's PDFs and legacy XLS exports are not parsed here. A reviewer transcribes or
exports selected report rows into the documented staging columns, checks the
result against the original report, then runs a dry run before an explicit commit.
"""

import csv
import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.models.grid_asset import GridAsset, GridAssetObservation

PROVIDER = "National Power Portal (NPP)"
REVIEW_COLUMNS = (
    "NPP Serial No",
    "Name of Sub Stations",
    "Voltage Ratio (kV/kV)",
    "Reported Capacity Value",
    "Reported Capacity Unit",
    "Executing Agency",
    "Month of Completion",
    "NPP Status",
    "Internal Asset ID",
)
REPORT_TYPES = {"progress_status", "commissioned_monthly", "commissioned_yearly"}
CAPACITY_UNITS = {"MVA", "MW", "MW/MVA", "No.xMVA", "unknown", "not_reported"}
SOURCE_STATUSES = {
    "planned",
    "under_construction",
    "tested",
    "commissioned",
    "ready_for_commissioning",
    "commissioned_or_ready_for_commissioning",
    "completed_during_fy",
    "cancelled",
    "unknown",
}


@dataclass
class ImportIssue:
    row_number: int | None
    code: str
    message: str


@dataclass
class ImportAction:
    row_number: int
    action: str
    asset_id: str | None
    name: str | None
    reported_capacity_value: str | None
    reported_capacity_unit: str | None
    source_status: str | None
    notes: list[str] = field(default_factory=list)


@dataclass
class ImportReport:
    dry_run: bool
    report_type: str
    report_title: str
    source_url: str
    reporting_date: str
    retrieved_at: str
    rows_read: int = 0
    created: int = 0
    duplicates_skipped: int = 0
    conflicting_observations: int = 0
    actions: list[ImportAction] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "actions": [asdict(action) for action in self.actions],
            "issues": [asdict(issue) for issue in self.issues],
        }


def read_review_csv(path: str | Path) -> tuple[list[dict[str, str]], list[ImportIssue]]:
    """Read a reviewer-prepared CSV with exact documented staging headers."""
    try:
        with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
            return read_review_csv_stream(handle)
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], [ImportIssue(None, "malformed_csv", f"Unable to read review CSV: {exc}")]


def read_review_csv_stream(stream: TextIO) -> tuple[list[dict[str, str]], list[ImportIssue]]:
    try:
        reader = csv.DictReader(stream, strict=True)
        headers = reader.fieldnames or []
        missing = [column for column in REVIEW_COLUMNS if column not in headers]
        if missing:
            return [], [
                ImportIssue(None, "missing_columns", "Missing required review columns: " + ", ".join(missing))
            ]
        rows: list[dict[str, str]] = []
        for row in reader:
            if None in row:
                return [], [ImportIssue(reader.line_num, "malformed_csv", "Row has more values than the header.")]
            rows.append({key: (value or "").strip() for key, value in row.items() if key is not None})
        return rows, []
    except (csv.Error, UnicodeError) as exc:
        return [], [ImportIssue(None, "malformed_csv", f"Unable to parse review CSV: {exc}")]


def import_npp_review_rows(
    db: Session,
    *,
    rows: list[dict[str, str]],
    report_type: str,
    report_title: str,
    source_url: str,
    reporting_date: date,
    retrieved_at: datetime | None = None,
    dry_run: bool = True,
) -> ImportReport:
    """Validate reviewed NPP rows and stage or commit registry assets/observations.

    No row is merged by name. An ``Internal Asset ID`` explicitly links a row to
    an already known asset; otherwise a distinct normalized asset is created.
    """
    retrieved_at = retrieved_at or datetime.now(timezone.utc)
    report = ImportReport(
        dry_run=dry_run,
        report_type=report_type,
        report_title=report_title,
        source_url=source_url,
        reporting_date=reporting_date.isoformat(),
        retrieved_at=retrieved_at.isoformat(),
        rows_read=len(rows),
    )
    report.issues.extend(_validate_metadata(report_type, report_title, source_url))
    if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
        report.issues.append(ImportIssue(None, "invalid_retrieval_timestamp", "Retrieval timestamp must include a timezone."))
    validated: list[tuple[int, dict[str, str], str | None, list[str]]] = []
    for row_number, row in enumerate(rows, start=2):
        issue_count = len(report.issues)
        row_issues, notes = _validate_row(row, row_number)
        report.issues.extend(row_issues)
        if len(report.issues) == issue_count:
            validated.append((row_number, row, row.get("Internal Asset ID") or None, notes))
    if report.issues:
        return report

    # Respect a transaction the caller already owns (for example, a service
    # layer or a session that performed a lookup) while still isolating this
    # import batch so failures can roll back atomically.
    owns_transaction = not db.in_transaction()
    transaction = db.begin() if owns_transaction else db.begin_nested()
    try:
        for row_number, row, linked_asset_id, notes in validated:
            source_values = {column: row.get(column, "") for column in REVIEW_COLUMNS if column != "Internal Asset ID"}
            raw_payload = {
                "provider": PROVIDER,
                "report_type": report_type,
                "report_title": report_title,
                "reporting_date": reporting_date.isoformat(),
                "source_values": source_values,
                "capacity_semantics": _capacity_semantics(report_type, row),
            }
            raw_record_json = json.dumps(raw_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            duplicate = (
                db.query(GridAssetObservation)
                .filter(
                    GridAssetObservation.source_provider == PROVIDER,
                    GridAssetObservation.source_reference == source_url,
                    GridAssetObservation.raw_record_json == raw_record_json,
                )
                .first()
            )
            if duplicate is not None:
                report.duplicates_skipped += 1
                report.actions.append(
                    ImportAction(row_number, "duplicate_skipped", duplicate.asset_id, row.get("Name of Sub Stations"),
                                 row.get("Reported Capacity Value") or None, row.get("Reported Capacity Unit") or None,
                                 row.get("NPP Status"), ["Exact source row already imported."])
                )
                continue

            asset = db.get(GridAsset, linked_asset_id) if linked_asset_id else None
            if linked_asset_id and asset is None:
                raise ValueError(f"Row {row_number} targets unknown Internal Asset ID {linked_asset_id!r}.")
            if asset is not None and asset.category != "substation":
                raise ValueError(f"Row {row_number} targets asset {linked_asset_id!r}, which is not a substation.")
            conflict = bool(asset and _conflicts_with_same_vintage(db, asset, row, reporting_date))
            if asset is None:
                asset = GridAsset(
                    name=row.get("Name of Sub Stations") or None,
                    category="substation",
                    state=None,
                    district=None,
                    city=None,
                    owner_utility=None,
                    latitude=None,
                    longitude=None,
                    voltage_level=row.get("Voltage Ratio (kV/kV)") or None,
                    # Reported period/project capacity is not safely equivalent to
                    # a transformer's individual nameplate rating.
                    transformer_rating_mva=None,
                    operational_status=_normalized_status(row["NPP Status"]),
                    source_provider=PROVIDER,
                    source_reference=source_url,
                    source_publication_date=None,
                    source_as_of_date=reporting_date,
                    verification_status="conflicting_records" if conflict else "authorized_unverified",
                    data_quality_notes_json=json.dumps(notes, ensure_ascii=False),
                )
                db.add(asset)
                db.flush()
                report.created += 1
            elif conflict:
                asset.verification_status = "conflicting_records"
                report.conflicting_observations += 1

            observation = GridAssetObservation(
                asset_id=asset.id,
                source_provider=PROVIDER,
                external_asset_id=None,
                source_reference=source_url,
                source_publication_date=None,
                source_as_of_date=reporting_date,
                retrieved_at=retrieved_at,
                observed_name=row.get("Name of Sub Stations") or None,
                observed_category="substation",
                observed_state=None,
                observed_district=None,
                observed_city=None,
                # Executing agency is preserved as a source value, not asserted as owner.
                observed_owner_utility=None,
                observed_latitude=None,
                observed_longitude=None,
                observed_voltage_level=row.get("Voltage Ratio (kV/kV)") or None,
                observed_transformer_rating_mva=None,
                observed_operational_status=row["NPP Status"],
                verification_status="authorized_unverified",
                data_quality_notes_json=json.dumps(notes, ensure_ascii=False),
                raw_record_json=raw_record_json,
            )
            db.add(observation)
            db.flush()
            if conflict:
                action = "conflicting_observation"
            elif linked_asset_id:
                action = "observation_added_to_explicit_asset"
            else:
                action = "asset_and_observation_created"
            report.actions.append(
                ImportAction(row_number, action, asset.id, row.get("Name of Sub Stations") or None,
                             row.get("Reported Capacity Value") or None, row.get("Reported Capacity Unit") or None,
                             row.get("NPP Status"), notes)
            )

        if dry_run:
            transaction.rollback()
        else:
            transaction.commit()
    except Exception:
        if transaction.is_active:
            transaction.rollback()
        raise
    return report


def _validate_metadata(report_type: str, report_title: str, source_url: str) -> list[ImportIssue]:
    issues: list[ImportIssue] = []
    if report_type not in REPORT_TYPES:
        issues.append(ImportIssue(None, "unsupported_report_type", f"Unsupported report type: {report_type!r}."))
    if not report_title.strip():
        issues.append(ImportIssue(None, "missing_report_title", "Report title is required."))
    parsed = urlsplit(source_url)
    if parsed.scheme != "https" or parsed.hostname not in {"npp.gov.in", "www.npp.gov.in"} or parsed.username or parsed.password:
        issues.append(ImportIssue(None, "invalid_source_url", "Source URL must be a public HTTPS NPP report URL without embedded credentials."))
    if parsed.query:
        issues.append(ImportIssue(None, "invalid_source_url", "Use a stable public report URL without query parameters."))
    return issues


def _validate_row(row: dict[str, str], row_number: int) -> tuple[list[ImportIssue], list[str]]:
    issues: list[ImportIssue] = []
    notes: list[str] = []
    if not row.get("Name of Sub Stations"):
        issues.append(ImportIssue(row_number, "missing_asset_name", "Substation name is required for reviewable asset creation."))
    unit = row.get("Reported Capacity Unit", "")
    value = row.get("Reported Capacity Value", "")
    if unit not in CAPACITY_UNITS:
        issues.append(ImportIssue(row_number, "invalid_capacity_unit", f"Unsupported or missing capacity unit: {unit!r}."))
    if value and unit in {"unknown", "not_reported"}:
        issues.append(ImportIssue(row_number, "capacity_unit_required", "A reported capacity value needs an explicit source unit."))
    if not value:
        notes.append("NPP row has no reported capacity value; normalized transformer nameplate MVA remains missing.")
    if row.get("NPP Status") not in SOURCE_STATUSES:
        issues.append(ImportIssue(row_number, "invalid_source_status", f"NPP Status must be reviewed and set to one of: {', '.join(sorted(SOURCE_STATUSES))}."))
    if not row.get("Voltage Ratio (kV/kV)"):
        notes.append("Voltage ratio is missing in the staged row.")
    if not row.get("Month of Completion") and row.get("NPP Status") in {"commissioned", "completed_during_fy"}:
        notes.append("Completion month is missing from the staged row.")
    notes.extend([
        "NPP transmission-capacity reports do not provide asset coordinates; coordinates were not inferred.",
        "Executing Agency is retained in the original source row and is not assumed to be the asset owner.",
        "Reported project/period capacity is preserved as reported and is not mapped to transformer nameplate MVA.",
    ])
    return issues, notes


def _capacity_semantics(report_type: str, row: dict[str, str]) -> str:
    if report_type == "progress_status":
        return "project_capacity_or_capacity_under_progress_not_verified_nameplate"
    if report_type == "commissioned_monthly":
        return "capacity_reported_for_monthly_commissioned_or_ready_entry_not_verified_nameplate"
    return "capacity_reported_for_fy_completed_entry_not_verified_nameplate"


def _normalized_status(source_status: str) -> str:
    if source_status == "planned":
        return "planned"
    if source_status == "under_construction":
        return "under_construction"
    # Existing normalized enum has no tested/ready/commissioned states. Keep
    # the exact reviewed source state on the observation and avoid overstating.
    return "unknown"


def _conflicts_with_same_vintage(
    db: Session, asset: GridAsset, row: dict[str, str], as_of_date: date
) -> bool:
    observations = (
        db.query(GridAssetObservation)
        .filter(
            GridAssetObservation.asset_id == asset.id,
            GridAssetObservation.source_as_of_date == as_of_date,
        )
        .all()
    )
    current = {
        "Name of Sub Stations": row.get("Name of Sub Stations", ""),
        "Voltage Ratio (kV/kV)": row.get("Voltage Ratio (kV/kV)", ""),
        "Reported Capacity Value": row.get("Reported Capacity Value", ""),
        "Reported Capacity Unit": row.get("Reported Capacity Unit", ""),
    }
    for observation in observations:
        try:
            old = json.loads(observation.raw_record_json or "{}").get("source_values", {})
        except (TypeError, json.JSONDecodeError):
            continue
        if any(old.get(field, "") != value for field, value in current.items()):
            return True
    return False
