"""Review-gated parser/importer for the supplied CEA revised report layouts."""

import calendar
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.models.cea_context import CEARegionalObservation

MONTHS = {
    "January": 1, "February": 2, "March": 3, "April": 4, "May": 5, "June": 6,
    "July": 7, "August": 8, "September": 9, "October": 10, "November": 11, "December": 12,
}
MONTH_NAMES = {value: key for key, value in MONTHS.items()}
NUMBER = re.compile(r"(?<!\S)([\d,]+(?:\.\d+)?)(?!\S)")
ENERGY_FILE = "Power_Supply_Position_-_Energy.pdf"
PEAK_FILE = "Power_Supply_Position_-_Peak.pdf"
FOOTNOTE_TEXT = {
    "##": "Regional figures include data of other miscellaneous entities drawing power directly from ISTS.",
    "#": {
        "energy": "Lakshadweep and Andaman & Nicobar Islands are stand- alone systems, power supply position of these, does not form part of regional requirement and energy supplied.",
        "peak": "Lakshadweep and Andaman & Nicobar Islands are stand- alone systems, power supply position of these, does not form part of regional requirement and supply.",
    },
    "**": "As data of July-2026 not received hence data of June-2026 has been considered.",
    "*": {
        "energy": "Excludes energy exported to Bangladesh.",
        "peak": "Excludes supply to Bangladesh.",
    },
}


@dataclass
class CEAImportIssue:
    row_number: int | None
    code: str
    message: str


@dataclass
class CEAImportAction:
    row_number: int
    action: str
    source_row: str
    source_geography_name: str
    geography_name: str
    geography_type: str
    parent_region: str | None
    metric_type: str
    reporting_month: int
    reporting_year: int
    monthly_reporting_start: str
    monthly_reporting_end: str
    cumulative_reporting_start: str
    cumulative_reporting_end: str
    parsed_values: dict[str, dict[str, float]]
    unit: str
    revision_status: str
    source_document_name: str
    source_reporting_month: str
    source_reporting_year: int
    actual_data_vintage: dict[str, Any]
    retrieved_at: str
    source_vintage: str
    source_footnotes: list[dict[str, str]] = field(default_factory=list)
    quality_notes: list[str] = field(default_factory=list)
    import_eligibility: str = "eligible"
    review_status: str = "not_required"
    review_reason: str | None = None
    acceptance_status: str = "accepted_eligible"
    notes: list[str] = field(default_factory=list)


@dataclass
class CEAImportReport:
    dry_run: bool
    source_document_name: str
    source_title: str | None
    reporting_month: int | None
    reporting_year: int | None
    source_vintage: str | None
    revision_status: str | None = None
    unit: str | None = None
    source_reporting_month: str | None = None
    retrieved_at: str | None = None
    rows_read: int = 0
    accepted: int = 0
    accepted_eligible: int = 0
    accepted_manual_review: int = 0
    eligible: int = 0
    held: int = 0
    rejected: int = 0
    duplicates: int = 0
    flagged: int = 0
    conflicts: int = 0
    imported: int = 0
    actions: list[CEAImportAction] = field(default_factory=list)
    issues: list[CEAImportIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "actions": [asdict(action) for action in self.actions],
            "issues": [asdict(issue) for issue in self.issues],
        }


def _english_label(prefix: str) -> str:
    if "/" in prefix:
        return prefix.rsplit("/", 1)[1].strip()
    return prefix.strip()


def _source_footnotes(label: str, metric: str) -> list[dict[str, str]]:
    markers = re.findall(r"\((##|\*\*|#|\*)\)", label)
    result = []
    for marker in dict.fromkeys(markers):
        text = FOOTNOTE_TEXT[marker]
        if isinstance(text, dict):
            text = text[metric]
        result.append({"marker": marker, "source_note": text})
    return result


def _geography(label: str) -> tuple[str, str]:
    # Each marker is stripped with its own preceding whitespace so multiple
    # source markers (for example (#) (**)) are all removed from the name.
    clean = re.sub(r"(?:\s+\(##\)|\s+\(#\)|\s+\(\*\)|\s+\(\*\*\))+$", "", label).strip()
    if clean.lower() == "all india":
        return "national", clean
    if clean.lower().endswith("region"):
        return "region", clean
    if clean in {"DVC", "Others"}:
        return "system", clean
    return "state", clean


def _looks_like_data_row(lines: list[str], index: int) -> bool:
    line = lines[index]
    match = NUMBER.search(line)
    prefix = line[:match.start()].strip() if match else ""
    return "/" in line or bool(re.match(r"^(?:Others|All India|DVC)\b", line.strip())) or (
        index > 0 and lines[index - 1].rstrip().endswith("/") and bool(prefix)
    )


def _assign_parent_regions(rows: list[dict[str, Any]]) -> None:
    """Use the report's section order; retain a system row's enclosing region."""
    section_rows: list[dict[str, Any]] = []
    for row in rows:
        if row["geography_type"] == "region":
            for member in section_rows:
                # Stand-alone systems are explicitly excluded from region totals.
                if not any(note["marker"] == "#" for note in member["source_footnotes"]):
                    member["parent_region"] = row["geography_name"]
                    member["quality_notes"].append(f"Source table section: {row['geography_name']}.")
            section_rows = []
        elif row["geography_type"] == "national":
            section_rows = []
        else:
            section_rows.append(row)


def extract_cea_pdf(path: str | Path) -> tuple[list[dict[str, Any]], dict[str, Any], list[CEAImportIssue]]:
    """Extract the two inspected CEA PDFs without OCR or inferred values."""
    source = Path(path)
    issues: list[CEAImportIssue] = []
    if source.name not in {ENERGY_FILE, PEAK_FILE}:
        return [], {}, [CEAImportIssue(None, "unsupported_document", f"Unsupported CEA report filename: {source.name}")]
    try:
        reader = PdfReader(str(source))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        return [], {}, [CEAImportIssue(None, "malformed_pdf", f"Could not extract PDF text: {exc}")]

    title_match = re.search(r"(?:Energy|Peak) Power Supply Position Report \(Revised\)", text, re.I)
    period_match = re.search(
        r"([A-Za-z]+),\s*(\d{4}).{0,80}?April,\s*(\d{4})\s*to\s*([A-Za-z]+),\s*(\d{4})",
        text,
        re.I | re.S,
    )
    if not title_match or not period_match:
        return [], {}, [CEAImportIssue(None, "missing_report_metadata", "Expected revised report title and monthly/cumulative periods were not found.")]

    month_name, year_text, start_year, end_month_name, end_year = period_match.groups()
    month = MONTHS.get(month_name.title())
    end_month = MONTHS.get(end_month_name.title())
    expected_start_year = int(year_text) if month is not None and month >= 4 else int(year_text) - 1
    if (month is None or end_month is None or month != end_month or year_text != end_year
            or int(start_year) != expected_start_year):
        return [], {}, [CEAImportIssue(None, "invalid_reporting_period", "Monthly and cumulative report periods could not be reconciled.")]

    metric = "energy" if source.name == ENERGY_FILE else "peak"
    if not title_match.group(0).lower().startswith(metric):
        return [], {}, [CEAImportIssue(None, "report_title_filename_mismatch", "Report title does not match the expected filename/metric.")]
    unit = "MU net" if metric == "energy" else "MW net"
    unit_heading = "Figures in MU net" if metric == "energy" else "Figures in MW net"
    if unit_heading.lower() not in text.lower():
        return [], {}, [CEAImportIssue(None, "unit_heading_mismatch", f"Expected explicit source unit heading {unit_heading!r} was not found.")]

    rows: list[dict[str, Any]] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        number_strings = NUMBER.findall(line)
        if len(number_strings) != 8:
            if number_strings and _looks_like_data_row(lines, index):
                issues.append(CEAImportIssue(index + 1, "incomplete_table_row", f"Expected eight numeric fields but found {len(number_strings)}: {line.strip()}"))
            continue
        first_number = NUMBER.search(line)
        assert first_number is not None
        prefix = line[:first_number.start()].strip()
        source_label = _english_label(prefix)
        if not source_label and index and lines[index - 1].rstrip().endswith("/"):
            source_label = prefix
        wrapped_label = index > 0 and lines[index - 1].rstrip().endswith("/")
        if not source_label or ("/" not in prefix and not wrapped_label and source_label not in {"Others", "All India", "DVC"}):
            issues.append(CEAImportIssue(index + 1, "ambiguous_geography", f"English geography label not confidently parsed: {source_label!r}"))
            continue
        try:
            values = [float(value.replace(",", "")) for value in number_strings]
        except ValueError:
            issues.append(CEAImportIssue(index + 1, "invalid_numeric_value", f"Could not parse all numeric values: {line.strip()}"))
            continue
        geography_type, geography_name = _geography(source_label)
        footnotes = _source_footnotes(source_label, metric)
        quality_notes = [f"Original source row: {line.strip()}"]
        unit_label = "MU" if metric == "energy" else "MW"
        matched_note = (
            "Energy Supplied has been matched with Energy Requirement where Energy Requirement is less than Energy Supplied."
            if metric == "energy" else
            "Peak Met has been matched with Peak Demand where Peak Demand is less than Peak Met."
        )
        quality_notes.extend([
            f"Source report note: figures were compiled from data furnished by State Utilities/Electricity Departments and rounded to the nearest {unit_label} unit.",
            f"Source report note: {matched_note}",
        ])
        quality_notes.extend(f"Source footnote ({item['marker']}): {item['source_note']}" for item in footnotes)
        if geography_type == "system":
            quality_notes.append("CEA labels this as a system/entity row; no state or utility identity is inferred.")
        if not geography_name or any(value < 0 for value in values) or values[3] > 100 or values[7] > 100:
            issues.append(CEAImportIssue(index + 1, "invalid_source_values", f"Required geography or numeric bounds failed validation: {line.strip()}"))
            continue

        if metric == "energy":
            parsed_values = {
                "monthly": {"requirement_mu": values[0], "supplied_mu": values[1], "not_supplied_mu": values[2], "not_supplied_percent": values[3]},
                "cumulative": {"requirement_mu": values[4], "supplied_mu": values[5], "not_supplied_mu": values[6], "not_supplied_percent": values[7]},
            }
        else:
            parsed_values = {
                "monthly": {"demand_mw": values[0], "met_mw": values[1], "not_met_mw": values[2], "not_met_percent": values[3]},
                "cumulative": {"demand_mw": values[4], "met_mw": values[5], "not_met_mw": values[6], "not_met_percent": values[7]},
            }
        rows.append({
            "row_number": index + 1,
            "source_row": line.strip(),
            "source_geography_name": source_label,
            "geography_name": geography_name,
            "geography_type": geography_type,
            "parent_region": None,
            "metric_type": metric,
            "unit": unit,
            "values": values,
            "parsed_values": parsed_values,
            "source_footnotes": footnotes,
            "quality_notes": quality_notes,
            "flagged": bool(footnotes) or geography_type == "system",
        })

    _assign_parent_regions(rows)
    if not rows:
        issues.append(CEAImportIssue(None, "no_data_rows", "No supported table rows were extracted."))
    reporting_start = date(int(start_year), 4, 1)
    reporting_end = date(int(end_year), end_month, calendar.monthrange(int(end_year), end_month)[1])
    metadata = {
        "title": title_match.group(0),
        "month": month,
        "year": int(year_text),
        "period_start": reporting_start,
        "period_end": reporting_end,
        "monthly_start": date(int(year_text), month, 1),
        "metric": metric,
        "unit": unit,
        "revision_status": "revised",
        "file_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "retrieved_at": datetime.now(timezone.utc),
        "rows_read": sum(bool(NUMBER.findall(line)) and _looks_like_data_row(lines, index) for index, line in enumerate(lines)),
    }
    for row in rows:
        row["actual_data_vintage"] = _actual_data_vintage(row, metadata)
    return rows, metadata, issues


def _fingerprint(row: dict[str, Any], metadata: dict[str, Any], document_name: str) -> str:
    payload = {
        "row": row["source_row"],
        "metric": metadata["metric"],
        "period": [metadata["year"], metadata["month"]],
        "revision": metadata["revision_status"],
        "source_vintage": metadata["file_sha256"],
        "document": document_name,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _identity(row: dict[str, Any], metadata: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["geography_type"], row["geography_name"], row.get("parent_region"), row["metric_type"],
        metadata["year"], metadata["month"], metadata["revision_status"],
    )


def _actual_data_vintage(row: dict[str, Any], metadata: dict[str, Any]) -> dict[str, Any]:
    substitution = next((note["source_note"] for note in row["source_footnotes"] if note["marker"] == "**"), None)
    match = re.search(r"data of ([A-Za-z]+)-(\d{4}) has been considered", substitution or "", re.I)
    if substitution and match and MONTHS.get(match.group(1).title()):
        return {
            "month": MONTHS[match.group(1).title()], "year": int(match.group(2)),
            "status": "substituted_for_missing_july", "source_note": substitution,
        }
    if substitution:
        return {"month": None, "year": None, "status": "unresolved", "source_note": substitution}
    return {"month": metadata["month"], "year": metadata["year"], "status": "as_reported"}


def _stored_values(observation: CEARegionalObservation) -> dict[str, dict[str, float | None]]:
    if observation.metric_type == "energy":
        return {
            "monthly": {"requirement_mu": observation.monthly_energy_requirement_mu, "supplied_mu": observation.monthly_energy_supplied_mu,
                        "not_supplied_mu": observation.monthly_energy_not_supplied_mu, "not_supplied_percent": observation.monthly_energy_not_supplied_percent},
            "cumulative": {"requirement_mu": observation.cumulative_energy_requirement_mu, "supplied_mu": observation.cumulative_energy_supplied_mu,
                           "not_supplied_mu": observation.cumulative_energy_not_supplied_mu, "not_supplied_percent": observation.cumulative_energy_not_supplied_percent},
        }
    return {
        "monthly": {"demand_mw": observation.monthly_peak_demand_mw, "met_mw": observation.monthly_peak_met_mw,
                    "not_met_mw": observation.monthly_demand_not_met_mw, "not_met_percent": observation.monthly_demand_not_met_percent},
        "cumulative": {"demand_mw": observation.cumulative_peak_demand_mw, "met_mw": observation.cumulative_peak_met_mw,
                       "not_met_mw": observation.cumulative_demand_not_met_mw, "not_met_percent": observation.cumulative_demand_not_met_percent},
    }


def _action(row: dict[str, Any], metadata: dict[str, Any], document_name: str, source_vintage: str,
            *, eligibility: str, review_status: str, review_reason: str | None, action: str) -> CEAImportAction:
    quality_notes = list(row["quality_notes"])
    if row.get("parent_region"):
        quality_notes.append(f"Parent region was taken from the enclosing source table section: {row['parent_region']}.")
    if review_reason:
        quality_notes.append(review_reason)
    actual_vintage = row["actual_data_vintage"]
    source_month = MONTH_NAMES[metadata["month"]]
    return CEAImportAction(
        row_number=row["row_number"], action=action, source_row=row["source_row"],
        source_geography_name=row["source_geography_name"], geography_name=row["geography_name"],
        geography_type=row["geography_type"], parent_region=row.get("parent_region"), metric_type=row["metric_type"],
        reporting_month=metadata["month"], reporting_year=metadata["year"],
        monthly_reporting_start=metadata["monthly_start"].isoformat(), monthly_reporting_end=metadata["period_end"].isoformat(),
        cumulative_reporting_start=metadata["period_start"].isoformat(), cumulative_reporting_end=metadata["period_end"].isoformat(),
        parsed_values=row["parsed_values"], unit=row["unit"], revision_status=metadata["revision_status"],
        source_document_name=document_name, source_reporting_month=source_month, source_reporting_year=metadata["year"],
        actual_data_vintage=actual_vintage, retrieved_at=metadata["retrieved_at"].isoformat(), source_vintage=source_vintage,
        source_footnotes=list(row["source_footnotes"]), quality_notes=quality_notes,
        import_eligibility=eligibility, review_status=review_status, review_reason=review_reason,
        acceptance_status="accepted_eligible" if eligibility == "eligible" else "accepted_manual_review" if eligibility == "hold" else "rejected",
        notes=quality_notes,
    )


def _existing_identity_rows(db: Session, row: dict[str, Any], metadata: dict[str, Any]) -> list[CEARegionalObservation]:
    matches = db.query(CEARegionalObservation).filter_by(
        geography_type=row["geography_type"], geography_name=row["geography_name"], metric_type=row["metric_type"],
        reporting_month=metadata["month"], reporting_year=metadata["year"],
    ).all()
    return [match for match in matches if match.parent_region == row.get("parent_region") or match.parent_region is None]


def import_cea_pdf(db: Session, path: str | Path, *, dry_run: bool = True) -> CEAImportReport:
    """Prepare one report in the caller's transaction without committing it.

    Dry runs perform validation and database conflict checks without adding rows.
    A committing caller must own a transaction spanning every report in the
    import batch and commit or roll it back after all reports have been handled.
    """
    source = Path(path)
    rows, metadata, issues = extract_cea_pdf(source)
    report = CEAImportReport(
        dry_run=dry_run, source_document_name=source.name, source_title=metadata.get("title"),
        reporting_month=metadata.get("month"), reporting_year=metadata.get("year"),
        source_vintage=metadata.get("file_sha256"), revision_status=metadata.get("revision_status"),
        unit=metadata.get("unit"),
        source_reporting_month=MONTH_NAMES.get(metadata.get("month") or 0),
        retrieved_at=metadata.get("retrieved_at").isoformat() if metadata.get("retrieved_at") else None,
        rows_read=metadata.get("rows_read", len(rows)), issues=issues,
    )
    if issues:
        report.rejected = report.rows_read
        return report

    # Classify all same-file duplicates and identity collisions before touching the DB.
    fingerprints: dict[str, list[int]] = defaultdict(list)
    identities: dict[tuple[Any, ...], list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        fingerprints[_fingerprint(row, metadata, source.name)].append(index)
        identities[_identity(row, metadata)].append(index)
    duplicate_indices = {index for grouped in fingerprints.values() for index in grouped[1:]}
    collision_indices: set[int] = set()
    for grouped in identities.values():
        unique_source_rows = {rows[index]["source_row"] for index in grouped}
        if len(grouped) > 1 and len(unique_source_rows) > 1:
            collision_indices.update(grouped)

    try:
        for index, row in enumerate(rows):
            fingerprint = _fingerprint(row, metadata, source.name)
            reason: str | None = None
            eligibility = "eligible"
            review_status = "not_required"
            action = "accepted"

            if index in duplicate_indices:
                report.duplicates += 1
                report.rejected += 1
                eligibility, review_status, action = "rejected", "rejected", "duplicate_source_row"
                reason = "Exact duplicate source row within this report; later occurrence is excluded."
            elif db.query(CEARegionalObservation).filter_by(import_fingerprint=fingerprint).first():
                report.duplicates += 1
                report.rejected += 1
                eligibility, review_status, action = "rejected", "rejected", "duplicate_already_imported"
                reason = "Exact source row and document vintage already exist in the database."
            elif index in collision_indices:
                report.conflicts += 1
                report.accepted_manual_review += 1
                report.held += 1
                eligibility, review_status, action = "hold", "pending", "same_file_identity_collision"
                reason = "Different source rows share the same normalized geography, parent region, metric, period, and revision identity."
            else:
                existing = _existing_identity_rows(db, row, metadata)
                changed = [item for item in existing if _stored_values(item) != row["parsed_values"]]
                old_parent_unknown = [item for item in existing if item.parent_region is None and row.get("parent_region") is not None]
                if changed or old_parent_unknown:
                    report.conflicts += 1
                    report.accepted_manual_review += 1
                    report.held += 1
                    eligibility, review_status, action = "hold", "pending", "database_vintage_conflict"
                    reason = "A prior observation for this geography/period has different values or unresolved parent-region identity; reconcile vintages before import."

            if row["flagged"] and eligibility == "eligible":
                review_status = "reviewed"
                action = "flagged_reviewed"
                reason = "Source footnote/system classification was reviewed; source caveat is retained." if row["source_footnotes"] else "Source-defined system row retained under its separate geography type."
                if row["geography_type"] == "system" and row["geography_name"] == "Others" and row.get("parent_region"):
                    reason = f"The report section identifies this source-defined Others row under {row['parent_region']}; parent-region identity distinguishes it from the other Others row."
            if row["source_geography_name"].startswith("Andaman"):
                report.accepted_manual_review += 1
                report.held += 1
                eligibility, review_status, action = "hold", "pending", "data_vintage_hold"
                reason = "CEA footnote (**) explicitly substitutes June 2026 because July 2026 data were not received; held pending review of August report context and cumulative treatment."

            preview = _action(
                row, metadata, source.name, metadata["file_sha256"], eligibility=eligibility,
                review_status=review_status, review_reason=reason, action=action,
            )
            report.actions.append(preview)
            if eligibility == "eligible":
                report.accepted += 1
                report.accepted_eligible += 1
                report.eligible += 1
            elif eligibility == "hold":
                report.accepted += 1
            elif eligibility == "rejected":
                continue

            if row["flagged"]:
                report.flagged += 1

            if eligibility == "eligible" and not dry_run:
                values = row["values"]
                if row["metric_type"] == "energy":
                    metric_values = {
                        "monthly_energy_requirement_mu": values[0], "monthly_energy_supplied_mu": values[1],
                        "monthly_energy_not_supplied_mu": values[2], "monthly_energy_not_supplied_percent": values[3],
                        "cumulative_energy_requirement_mu": values[4], "cumulative_energy_supplied_mu": values[5],
                        "cumulative_energy_not_supplied_mu": values[6], "cumulative_energy_not_supplied_percent": values[7],
                    }
                else:
                    metric_values = {
                        "monthly_peak_demand_mw": values[0], "monthly_peak_met_mw": values[1],
                        "monthly_demand_not_met_mw": values[2], "monthly_demand_not_met_percent": values[3],
                        "cumulative_peak_demand_mw": values[4], "cumulative_peak_met_mw": values[5],
                        "cumulative_demand_not_met_mw": values[6], "cumulative_demand_not_met_percent": values[7],
                    }
                observation = CEARegionalObservation(
                    geography_type=row["geography_type"], geography_name=row["geography_name"], parent_region=row.get("parent_region"),
                    metric_type=row["metric_type"], reporting_month=metadata["month"], reporting_year=metadata["year"],
                    actual_data_vintage_month=row["actual_data_vintage"]["month"],
                    actual_data_vintage_year=row["actual_data_vintage"]["year"],
                    actual_data_vintage_status=row["actual_data_vintage"]["status"],
                    reporting_period_start=metadata["monthly_start"], reporting_period_end=metadata["period_end"],
                    cumulative_period_start=metadata["period_start"], cumulative_period_end=metadata["period_end"],
                    **metric_values, unit=row["unit"], revision_status=metadata["revision_status"],
                    source_provider="Central Electricity Authority (CEA)", source_document_name=source.name,
                    source_reference=str(source.as_posix()), source_reporting_month=f"{MONTH_NAMES[metadata['month']]} {metadata['year']}",
                    source_publication_date=None, source_vintage=metadata["file_sha256"], retrieved_at=metadata["retrieved_at"],
                    provenance_notes=f"{metadata['title']}; source row and footnotes retained in quality notes.",
                    quality_notes="\n".join(preview.quality_notes), import_fingerprint=fingerprint,
                )
                db.add(observation)
                report.imported += 1

        # Flush each report so its fingerprints are visible to the next report
        # in the same caller-owned transaction. This never commits the batch.
        if not dry_run:
            db.flush()
    except Exception:
        # The caller owns transaction rollback. In particular, do not release a
        # nested SQLite savepoint here: SQLite's legacy transaction mode can
        # treat a top-level SAVEPOINT release as a commit.
        raise
    return report
