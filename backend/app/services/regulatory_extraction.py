"""Offline, traceable extraction of acquired regulatory PDFs.

The extractor preserves pypdf page text verbatim and adds conservative structural
markers. It is a research aid: it does not consolidate amendments or determine
legal applicability.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.schemas.regulatory_registry import AcquisitionStatus, DocumentStatus, RegulatoryDocument, RegulatoryRegistry


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class _Line:
    page: int
    text: str


_STRUCTURE_PATTERNS: tuple[tuple[str, int, re.Pattern[str]], ...] = (
    ("part", 0, re.compile(r"^\s*(PART\s+[IVXLCDM0-9]+)\b[\s.:—-]*(.*)$")),
    ("chapter", 1, re.compile(r"^\s*(CHAPTER\s+[IVXLCDM0-9]+)\b[\s.:—-]*(.*)$")),
    ("annexure", 0, re.compile(r"^\s*(ANNEX(?:URE)?\s+[A-Z0-9IVXLCDM]+)\b[\s.:—-]*(.*)$")),
    ("section", 2, re.compile(r"^\s*((?:REGULATION|RULE|SECTION)\s+\d+[A-Z]?(?:\([A-Za-z0-9]+\))?)\s*(?:[.:—-]\s*|\s+)(.+)$", re.I)),
    ("numbered_heading", 2, re.compile(r"^\s*(\d{1,3})\.\s*$")),
    ("hierarchical_clause", 3, re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3})+)\s+(\S.*)$")),
    ("numbered_clause", 2, re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3})*)\.(?:\s+)(\S.*)$")),
    ("subclause", 3, re.compile(r"^\s*(\(\d{1,3}\))\s+(\S.*)$")),
    ("proviso", 6, re.compile(r"^\s*((?:Provided(?:\s+further)?\s+that|Provided\s+also|Provided))\b[\s,:—-]*(.*)$", re.I)),
    ("explanation", 6, re.compile(r"^\s*((?:Explanation|Illustration)\s*(?:[IVXLCDM0-9]+)?)\s*[.:—-]*(.*)$", re.I)),
)
_LEGACY_FONT_SIGNATURES = re.compile(r"(?<!\w)(?:fo\|qr|vf/k|fu;e|iznÙk|dsUæh)(?!\w)", re.I)
_GAZETTE_MASTHEAD = re.compile(
    r"^\s*PART\s+(?:I|II|III|IV|V|VI|VII|VIII|IX|X|\d+)\s*[—-]\s*SECTION\s+\d+"
    r"(?:\s*[—-]\s*SUB-SECTION\s*\([^)]+\))?\s*$",
    re.I,
)
_CITATION_SUFFIX = re.compile(
    r"^\s*(?:of\b|read\s+with\b|"
    r"pursuant\s+to|in\s+exercise\s+of)\b",
    re.I,
)
_PAREN_ITEM = re.compile(r"^\s*\(([a-z]{1,2})\)\s+(\S.*)$", re.I)
# Schedule names are statutory headings only when the capitalization and line
# shape are explicit. The optional title must be introduced by punctuation;
# bare sentence references such as "Schedule 18." remain ordinary text.
_SCHEDULE_HEADING = re.compile(
    r"^\s*\[?((?:SCHEDULE|Schedule))(?:\s+|-)"
    r"((?=[MDCLXVI])M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})|\d{1,3})\]?"
    r"(?:\s*[-—–:]\s*(\S.*))?\s*$"
)
_ROMAN_VALUES = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}


def validate_page_language_ranges(ranges: list[dict[str, Any]], page_count: int) -> dict[int, dict[str, Any]]:
    """Validate inclusive one-based ranges; omitted pages are explicitly unclassified."""
    if page_count < 1:
        raise ValueError("page_count must be positive")
    assigned: dict[int, dict[str, Any]] = {}
    allowed = {"legacy_font_unreliable", "clean_text_verified"}
    for item in ranges:
        try:
            start, end = item["page_start"], item["page_end"]
            language, status = item["language"], item["extraction_status"]
        except (KeyError, TypeError) as exc:
            raise ValueError("each language range requires language, page_start, page_end, and extraction_status") from exc
        if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > page_count:
            raise ValueError(f"invalid page language range {start}-{end} for {page_count} pages")
        if language not in {"hi", "en"} or status not in allowed:
            raise ValueError(f"unsupported language range classification: {language}/{status}")
        for page_number in range(start, end + 1):
            if page_number in assigned:
                raise ValueError(f"overlapping page language ranges at page {page_number}")
            assigned[page_number] = dict(item)
    return {
        page_number: assigned.get(page_number, {
            "language": "und",
            "page_start": page_number,
            "page_end": page_number,
            "extraction_status": "unclassified",
            "evidence": "No document-specific page language audit is registered.",
        })
        for page_number in range(1, page_count + 1)
    }


def _roman_value(label: str) -> int | None:
    return _ROMAN_VALUES.get(label.lower())


def _item_marker(
    line: str,
    stack: list[tuple[int, str, str, str]],
    previous_marker: dict[str, Any] | None,
) -> tuple[str, int, str, str, str | None] | None:
    match = _PAREN_ITEM.match(line)
    if not match:
        return None
    label, heading = match.group(1).lower(), match.group(2).strip()
    # Compute candidate parent IDs after the appropriate sibling pop.
    item_stack = [entry for entry in stack if entry[2] == "item"]
    potential_item_stack = [entry for entry in stack if entry[0] < 4]
    potential_item_parent = potential_item_stack[-1][1] if potential_item_stack else None
    potential_subitem_parent = stack[-1][1] if stack and stack[-1][0] < 5 else (
        next((entry[1] for entry in reversed(stack) if entry[2] == "item"), None)
    )
    if len(label) == 1 and label not in _ROMAN_VALUES:
        return "item", 4, f"({label})", heading, None

    # A single i/v/x can be alphabetic or Roman. Prefer an observed alphabetic
    # sequence; otherwise a clear item ancestor makes it a nested subitem.
    if len(label) == 1 and previous_marker and previous_marker["kind"] == "item":
        prev_label = previous_marker["label"].strip("()").lower()
        expected_alpha = chr(ord(prev_label) + 1) if len(prev_label) == 1 and prev_label.isalpha() else None
        if previous_marker["parent_id"] == potential_item_parent and label == expected_alpha:
            return "item", 4, f"({label})", heading, None
    if item_stack:
        nearest_item = item_stack[-1]
        if previous_marker and previous_marker["kind"] == "subitem" and previous_marker["parent_id"] == nearest_item[1]:
            return "subitem", 5, f"({label})", heading, None
        if label == "i" and previous_marker and previous_marker["kind"] == "item" and previous_marker["node_id"] == nearest_item[1]:
            return "subitem", 5, f"({label})", heading, None
        return "ambiguous_item", 100, f"({label})", heading, "Roman/alphabetic marker is ambiguous in this item context; hierarchy intentionally not assigned."
    if previous_marker and previous_marker["kind"] == "subitem":
        prev_value = _roman_value(previous_marker["label"].strip("()"))
        current_value = _roman_value(label)
        if previous_marker["parent_id"] == potential_subitem_parent and prev_value and current_value == prev_value + 1:
            return "subitem", 5, f"({label})", heading, None
    # The token could be either an alphabetic item or a Roman subitem. Preserve
    # it without assigning a parent when local context cannot resolve it.
    return "ambiguous_item", 100, f"({label})", heading, "Ambiguous Roman/alphabetic item; hierarchy intentionally not assigned."


def _marker(
    line: str,
    stack: list[tuple[int, str, str, str]] | None = None,
    previous_marker: dict[str, Any] | None = None,
) -> tuple[str, int, str, str, str | None] | None:
    stack = stack or []
    if _GAZETTE_MASTHEAD.fullmatch(line):
        return None
    item_mark = _item_marker(line, stack, previous_marker)
    if item_mark:
        return item_mark
    schedule_match = _SCHEDULE_HEADING.fullmatch(line)
    if schedule_match:
        capitalization, identifier, heading = schedule_match.groups()
        return "schedule", 0, f"{capitalization} {identifier}", (heading or "").strip(), None
    for kind, level, pattern in _STRUCTURE_PATTERNS:
        match = pattern.match(line)
        if match:
            number = match.group(1).strip()
            heading = match.group(2).strip() if match.lastindex and match.lastindex >= 2 else ""
            if kind == "hierarchical_clause":
                level = 2 + number.count(".")
            if kind == "section" and _CITATION_SUFFIX.search(heading):
                continue
            return kind, level, number, heading, None
    return None


def _stable_id(document_id: str, kind: str, page_start: int, page_end: int, text: str) -> str:
    digest = sha256_bytes(text.encode("utf-8"))[:16]
    return f"{document_id}:{kind}:{page_start}-{page_end}:{digest}"


def _content_units(document_id: str, pages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    lines: list[_Line] = []
    for page in pages:
        # splitlines(keepends=True) lets the unit text retain the extraction's
        # line breaks. Page text itself remains separately available verbatim.
        for line in page["text"].splitlines(keepends=True):
            lines.append(_Line(page=page["page_number"], text=line))

    units: list[dict[str, Any]] = []
    warnings: list[str] = []
    current: dict[str, Any] | None = None
    stack: list[tuple[int, str, str, str]] = []
    marker_sequence = 0
    previous_marker: dict[str, Any] | None = None
    page_metadata = {page["page_number"]: page for page in pages}

    def flush() -> None:
        nonlocal current
        if current is None:
            return
        text = "".join(current.pop("_parts"))
        if not text.strip():
            current = None
            return
        current["text"] = text
        current["page_end"] = max(current["_page_numbers"])
        current["content_sha256"] = sha256_bytes(text.encode("utf-8"))
        current["clause_id"] = _stable_id(
            document_id, current["unit_type"], current["page_start"], current["page_end"], text
        )
        source_page_numbers = current.pop("_page_numbers")
        metadata = [page_metadata[number] for number in source_page_numbers if number in page_metadata]
        languages = {page.get("language", "und") for page in metadata}
        language_statuses = {page.get("language_extraction_status", "unclassified") for page in metadata}
        current["source_page_numbers"] = source_page_numbers
        current["language"] = next(iter(languages)) if len(languages) == 1 else "und"
        current["language_extraction_status"] = next(iter(language_statuses)) if len(language_statuses) == 1 else "mixed_or_unclassified"
        current["candidate_for_english_clause_search"] = (
            current["language"] == "en"
            and current["language_extraction_status"] == "clean_text_verified"
            and bool(metadata)
        )
        units.append(current)
        current = None

    for item in lines:
        mark = _marker(item.text.rstrip("\r\n"), stack, previous_marker)
        if mark:
            flush()
            marker_sequence += 1
            kind, level, number, heading, marker_warning = mark
            ambiguous = kind == "ambiguous_item"
            if not ambiguous:
                while stack and stack[-1][0] >= level:
                    stack.pop()
            parent = None if ambiguous else (stack[-1][1] if stack else None)
            current = {
                "unit_type": kind,
                "clause_number": number,
                "heading": heading or None,
                "parent_clause_id": parent,
                "page_start": item.page,
                "_page_numbers": [item.page],
                "_parts": [item.text],
                "extraction_status": "ambiguous" if ambiguous else "identified",
                "confidence": "low" if ambiguous else ("high" if kind in {"chapter", "part", "schedule", "annexure", "section", "proviso", "explanation"} else "medium"),
                "parsing_warnings": [marker_warning] if marker_warning else [],
            }
            # Parent IDs need to be stable before children are seen. The final
            # text digest is not yet known, so use a deterministic structural ID.
            marker_id = f"{document_id}:node:{marker_sequence}:{kind}:{item.page}:{number}"
            if not ambiguous:
                current["_node_id"] = marker_id
                stack.append((level, marker_id, kind, number))
            previous_marker = {"kind": kind, "label": number, "parent_id": parent, "node_id": marker_id}
            continue
        if current is None:
            current = {
                "unit_type": "unstructured_page_text",
                "clause_number": None,
                "heading": None,
                "parent_clause_id": None,
                "page_start": item.page,
                "_page_numbers": [item.page],
                "_parts": [item.text],
                "extraction_status": "unstructured",
                "confidence": "low",
                "parsing_warnings": ["No confident legal structure marker was found for this text block."],
            }
        else:
            current["_parts"].append(item.text)
            if not current["_page_numbers"] or current["_page_numbers"][-1] != item.page:
                current["_page_numbers"].append(item.page)

    flush()

    # Replace provisional stack parent references with stable IDs by tracking
    # the structural nodes in source order.
    provisional_to_stable: dict[str, str] = {}
    stable_id_occurrences: dict[str, int] = {}
    for unit in units:
        original_id = unit["clause_id"]
        occurrence = stable_id_occurrences.get(original_id, 0)
        stable_id_occurrences[original_id] = occurrence + 1
        if occurrence:
            unit["clause_id"] = f"{original_id}:duplicate-{occurrence + 1}"
        provisional = unit.pop("_node_id", None)
        if provisional:
            if unit["parent_clause_id"]:
                unit["parent_clause_id"] = provisional_to_stable.get(unit["parent_clause_id"], unit["parent_clause_id"])
            provisional_to_stable[provisional] = unit["clause_id"]

    seen: set[str] = set()
    for unit in units:
        normalized = re.sub(r"\s+", " ", unit["text"]).strip().casefold()
        if normalized in seen:
            unit["parsing_warnings"].append("Duplicate extracted text detected within this document.")
            warnings.append(f"duplicate_text:{unit['clause_id']}")
        seen.add(normalized)
    return units, warnings


def _eligibility(
    document: RegulatoryDocument,
    pages: list[dict[str, Any]],
    parent_ids: set[str],
    registry_documents: list[RegulatoryDocument],
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if document.document_id == "mop-electricity-act-rules-compilation-2023":
        return "excluded_mixed_compilation", [
            "This file contains multiple separate instruments; it is excluded until each instrument is independently identified and verified."
        ]
    if document.document_status == DocumentStatus.FUTURE_EFFECTIVE:
        return "future_effective", ["Document is not effective as of the registry verification date."]
    if document.document_status == DocumentStatus.DRAFT_PROPOSAL:
        return "draft_only", ["Draft proposals are not effective regulations."]
    if document.document_status in {DocumentStatus.SUPERSEDED, DocumentStatus.REPEALED}:
        return "superseded", ["Registry marks this document superseded or repealed."]
    if any(not page["text"].strip() for page in pages) or any(page["warnings"] for page in pages):
        return "extraction_incomplete", ["One or more pages are empty or have extraction quality warnings."]
    if document.document_type.lower() in {"amendment", "amendment_regulation", "amendment_rules"}:
        if not document.amendment_of or any(parent_id not in parent_ids for parent_id in document.amendment_of):
            return "principal_missing", ["The linked principal regulation is not among the acquired corpus documents."]
    if document.document_status == DocumentStatus.STATUS_UNVERIFIED:
        return "source_status_unverified", ["Source status is unverified; do not treat as an active requirement."]
    if any(
        item.acquisition_status == AcquisitionStatus.ACQUIRED and document.document_id in item.amendment_of
        for item in registry_documents
    ):
        return "amendment_chain_unresolved", ["Acquired amendments exist; no consolidated text or fully resolved amendment chain is represented."]
    if document.document_type.lower() in {"amendment", "amendment_regulation", "amendment_rules"}:
        return "amendment_only", ["This is an amendment instrument, not a consolidated regulation."]
    return "retrieval_ready", reasons


def extract_document(
    document: RegulatoryDocument,
    pdf_path: Path,
    registry: RegulatoryRegistry,
    page_language_ranges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract one acquired PDF; fail closed if the registered hash differs."""
    actual_hash = sha256_file(pdf_path)
    if actual_hash != document.file_sha256:
        raise ValueError(f"{document.document_id}: source PDF SHA-256 mismatch")
    reader = PdfReader(str(pdf_path), strict=True)
    if len(reader.pages) != document.page_count:
        raise ValueError(f"{document.document_id}: registered page count mismatch")
    language_by_page = validate_page_language_ranges(page_language_ranges or [], len(reader.pages))

    pages: list[dict[str, Any]] = []
    all_warnings: list[str] = []
    for number, pdf_page in enumerate(reader.pages, start=1):
        try:
            text = pdf_page.extract_text() or ""
        except Exception as exc:  # pypdf may fail on individual malformed pages
            text = ""
            warning = f"page_extraction_failed:{type(exc).__name__}"
        else:
            warning = None
        page_warnings: list[str] = []
        if warning:
            page_warnings.append(warning)
        if not text.strip():
            page_warnings.append("empty_or_unextractable_page")
        if "\ufffd" in text:
            page_warnings.append("replacement_character_detected")
        legacy_hits = len(_LEGACY_FONT_SIGNATURES.findall(text))
        if legacy_hits >= 2:
            page_warnings.append(f"legacy_font_encoding_suspected:{legacy_hits}")
        language_metadata = language_by_page[number]
        if language_metadata["extraction_status"] == "legacy_font_unreliable":
            page_warnings.append("legacy_font_unreliable_archived_not_candidate")
        invalid_controls = sum(ord(char) < 32 and char not in "\n\r\t\f" for char in text)
        if invalid_controls:
            page_warnings.append(f"malformed_control_characters:{invalid_controls}")
        if page_warnings:
            all_warnings.extend(f"page_{number}:{item}" for item in page_warnings)
        pages.append({
            "page_number": number,
            "text": text,
            "text_sha256": sha256_bytes(text.encode("utf-8")),
            "character_count": len(text),
            "has_text": bool(text.strip()),
            "extraction_status": "extracted" if text.strip() and not page_warnings else "incomplete",
            "language": language_metadata["language"],
            "language_extraction_status": language_metadata["extraction_status"],
            "language_evidence": language_metadata.get("evidence"),
            "candidate_for_english_clause_search": (
                language_metadata["language"] == "en"
                and language_metadata["extraction_status"] == "clean_text_verified"
            ),
            "warnings": page_warnings,
        })

    parser_pages = (
        [page for page in pages if page["language"] == "en" and page["language_extraction_status"] == "clean_text_verified"]
        if page_language_ranges else pages
    )
    units, parse_warnings = _content_units(document.document_id, parser_pages)
    all_warnings.extend(parse_warnings)
    excluded_gazette_mastheads = [
        {"page_number": page["page_number"], "text": line.strip()}
        for page in pages
        for line in page["text"].splitlines()
        if _GAZETTE_MASTHEAD.fullmatch(line)
    ]
    parent_ids = {
        item.document_id for item in registry.documents
        if item.acquisition_status == AcquisitionStatus.ACQUIRED
    }
    eligibility, eligibility_reasons = _eligibility(document, pages, parent_ids, registry.documents)
    extracted_text = "\n".join(page["text"] for page in pages)
    artifact = {
        "schema_version": "phase9.1.1-v1",
        "document": {
            "document_id": document.document_id,
            "document_title": document.document_title,
            "issuing_authority": document.issuing_authority,
            "jurisdiction": document.jurisdiction,
            "document_type": document.document_type,
            "gazette_reference": document.gazette_reference,
            "gazette_date": document.gazette_date.isoformat() if document.gazette_date else None,
            "publication_date": document.publication_date.isoformat() if document.publication_date else None,
            "effective_date": document.effective_date.isoformat() if document.effective_date else None,
            "expiry_or_repeal_date": document.expiry_or_repeal_date.isoformat() if document.expiry_or_repeal_date else None,
            "amendment_of": document.amendment_of,
            "supersedes": document.supersedes,
            "superseded_by": document.superseded_by,
            "document_status": document.document_status.value,
            "official_source_url": document.official_source_url,
            "acquisition_url": document.acquisition_url,
            "retrieval_date": document.retrieval_date.isoformat() if document.retrieval_date else None,
            "file_path": document.file_path,
            "registered_page_count": document.page_count,
            "document_language": document.document_language,
            "source_pdf_sha256": actual_hash,
            "registered_extraction_status": document.extraction_status.value,
            "verification_notes": document.verification_notes,
            "source_status_basis": document.source_status_basis,
            "scope_note": document.scope_note,
            "attribution_or_license": document.attribution_or_license,
            "page_language_ranges": page_language_ranges or [],
        },
        "extraction": {
            "status": "complete" if pages and all(p["has_text"] and not p["warnings"] for p in pages) else "incomplete",
            "page_count": len(pages),
            "pages_with_text": sum(p["has_text"] for p in pages),
            "coverage_fraction": (sum(p["has_text"] for p in pages) / len(pages)) if pages else 0.0,
            "extracted_text_sha256": sha256_bytes(extracted_text.encode("utf-8")),
            "warnings": all_warnings,
            "ocr_status": "not_performed",
        },
        "retrieval_eligibility": {
            "state": eligibility,
            "reasons": eligibility_reasons,
            "excluded_from_active_clause_retrieval": eligibility != "retrieval_ready",
        },
        "structure_diagnostics": {
            "gazette_masthead_lines_excluded_from_hierarchy": excluded_gazette_mastheads,
            "ambiguous_item_count": sum(unit["unit_type"] == "ambiguous_item" for unit in units),
            "unstructured_unit_count": sum(unit["unit_type"] == "unstructured_page_text" for unit in units),
            "text_preserved_in_page_artifacts": True,
        },
        "pages": pages,
        "units": units,
        "limitations": [
            "Extracted text is a machine-readable transcription of the source PDF, not an authenticated legal opinion.",
            "Amendment instruments remain separate and are not applied to principal text.",
            "Retrieval eligibility does not establish applicability, compliance or legal effect.",
            "Language labels reflect document-specific page metadata only; no translation or Hindi-English legal equivalence is claimed.",
            "Unclassified page text is retained but is not an English clause-search candidate.",
        ],
    }
    validation_errors = validate_extracted_document(artifact)
    artifact["extraction"]["validation"] = {
        "status": "valid" if not validation_errors else "invalid",
        "errors": validation_errors,
    }
    if validation_errors:
        artifact["extraction"]["status"] = "incomplete"
        artifact["retrieval_eligibility"] = {
            "state": "extraction_incomplete",
            "reasons": ["Extracted artifact integrity checks failed."],
        }
    return artifact


def validate_extracted_document(artifact: dict[str, Any]) -> list[str]:
    """Check reproducible page/unit digests and references without legal inference."""
    errors: list[str] = []
    pages = artifact.get("pages", [])
    expected_numbers = list(range(1, len(pages) + 1))
    actual_numbers = [page.get("page_number") for page in pages]
    if actual_numbers != expected_numbers:
        errors.append("page numbers are not contiguous and one-based")
    for page in pages:
        if sha256_bytes(page.get("text", "").encode("utf-8")) != page.get("text_sha256"):
            errors.append(f"page {page.get('page_number')}: text digest mismatch")
    page_count = len(pages)
    unit_ids: set[str] = set()
    parent_ids: list[tuple[str, str | None]] = []
    for unit in artifact.get("units", []):
        unit_id = unit.get("clause_id")
        if not unit_id or unit_id in unit_ids:
            errors.append(f"duplicate or missing clause ID: {unit_id}")
        unit_ids.add(unit_id)
        start, end = unit.get("page_start"), unit.get("page_end")
        if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start or end > page_count:
            errors.append(f"{unit_id}: invalid page reference {start}-{end}")
        if sha256_bytes(unit.get("text", "").encode("utf-8")) != unit.get("content_sha256"):
            errors.append(f"{unit_id}: unit digest mismatch")
        parent_ids.append((unit_id, unit.get("parent_clause_id")))
    for unit_id, parent_id in parent_ids:
        if parent_id and parent_id not in unit_ids:
            errors.append(f"{unit_id}: parent clause reference does not resolve")
    source_digest = artifact.get("document", {}).get("source_pdf_sha256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", source_digest):
        errors.append("source PDF digest is missing or malformed")
    return errors


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def build_corpus(registry_path: Path, corpus_root: Path, output_root: Path) -> dict[str, Any]:
    """Build deterministic page and clause artifacts for acquired PDFs only."""
    registry = RegulatoryRegistry.model_validate_json(registry_path.read_text(encoding="utf-8"))
    documents_dir = output_root / "documents"
    clauses_dir = output_root / "clauses"
    documents_dir.mkdir(parents=True, exist_ok=True)
    clauses_dir.mkdir(parents=True, exist_ok=True)
    language_config_path = corpus_root / "manifests" / "page_language_ranges.json"
    language_config = json.loads(language_config_path.read_text(encoding="utf-8")) if language_config_path.exists() else {"documents": {}}
    language_ranges_by_id = language_config.get("documents", {})
    registry_ids = {doc.document_id for doc in registry.documents}
    unknown_language_ids = set(language_ranges_by_id) - registry_ids
    if unknown_language_ids:
        raise ValueError(f"page language metadata references unknown registry IDs: {sorted(unknown_language_ids)}")
    acquired = [doc for doc in registry.documents if doc.acquisition_status == AcquisitionStatus.ACQUIRED]
    acquired_ids = {doc.document_id for doc in acquired}
    manifest_records: list[dict[str, Any]] = []

    for doc in registry.documents:
        if doc.acquisition_status != AcquisitionStatus.ACQUIRED:
            manifest_records.append({
                "document_id": doc.document_id,
                "acquisition_status": doc.acquisition_status.value,
                "extraction_status": "not_attempted",
                "retrieval_eligibility": "not_assessed",
                "reason": "No source PDF is acquired in the local corpus.",
            })
            continue
        pdf_path = corpus_root / (doc.file_path or "")
        page_language_ranges = language_ranges_by_id.get(doc.document_id, [])
        try:
            artifact = extract_document(doc, pdf_path, registry, page_language_ranges)
            if doc.document_id == "mop-electricity-act-rules-compilation-2023":
                prior_path = documents_dir / f"{doc.document_id}.json"
                prior_warnings: list[str] = []
                if prior_path.exists():
                    try:
                        prior = json.loads(prior_path.read_text(encoding="utf-8"))
                        prior_warnings = prior.get("historical_extraction_warnings") or prior.get("extraction", {}).get("warnings", [])
                    except (OSError, json.JSONDecodeError):
                        prior_warnings = []
                artifact["historical_extraction_warnings"] = prior_warnings
                artifact["extraction"]["historical_warning_count"] = len(prior_warnings)
                artifact["extraction"]["repeated_text_policy"] = "No repeated statutory text is removed or deduplicated."
        except Exception as exc:
            failure = {
                "schema_version": "phase9.1.1-v1",
                "document": {
                    "document_id": doc.document_id,
                    "document_title": doc.document_title,
                    "issuing_authority": doc.issuing_authority,
                    "official_source_url": doc.official_source_url,
                    "file_path": doc.file_path,
                    "source_pdf_sha256": doc.file_sha256,
                    "document_status": doc.document_status.value,
                    "amendment_of": doc.amendment_of,
                },
                "extraction": {
                    "status": "failed",
                    "page_count": 0,
                    "pages_with_text": 0,
                    "coverage_fraction": 0.0,
                    "extracted_text_sha256": None,
                    "warnings": [f"extraction_failed:{type(exc).__name__}:{exc}"],
                    "ocr_status": "not_performed",
                    "validation": {"status": "not_run", "errors": []},
                },
                "retrieval_eligibility": {
                    "state": "extraction_incomplete",
                    "reasons": ["Extraction failed; no extracted text is available."],
                },
                "pages": [],
                "units": [],
                "limitations": ["Extraction failure is explicit; this artifact contains no legal text."],
            }
            (documents_dir / f"{doc.document_id}.json").write_bytes(_json_bytes(failure))
            (clauses_dir / f"{doc.document_id}.json").write_bytes(_json_bytes({
                "schema_version": "phase9.1.1-v1",
                "document_id": doc.document_id,
                "source_pdf_sha256": doc.file_sha256,
                "extraction_status": "failed",
                "retrieval_eligibility": "extraction_incomplete",
                "units": [],
            }))
            manifest_records.append({
                "document_id": doc.document_id,
                "acquisition_status": "acquired",
                "extraction_status": "failed",
                "retrieval_eligibility": "extraction_incomplete",
                "document_artifact": f"extracted/documents/{doc.document_id}.json",
                "clauses_artifact": f"extracted/clauses/{doc.document_id}.json",
                "reason": f"{type(exc).__name__}: {exc}",
            })
            continue
        doc_path = documents_dir / f"{doc.document_id}.json"
        clause_path = clauses_dir / f"{doc.document_id}.json"
        doc_path.write_bytes(_json_bytes(artifact))
        clause_path.write_bytes(_json_bytes({
            "schema_version": "phase9.1.1-v1",
            "document_id": doc.document_id,
            "source_pdf_sha256": artifact["document"]["source_pdf_sha256"],
            "language": "en" if page_language_ranges else "und",
            "language_specific": bool(page_language_ranges),
            "candidate_for_english_clause_search": bool(page_language_ranges),
            "excluded_from_active_clause_retrieval": artifact["retrieval_eligibility"]["excluded_from_active_clause_retrieval"],
            "retrieval_eligibility": artifact["retrieval_eligibility"],
            "units": artifact["units"],
        }))
        language_artifact = None
        english_units = [unit for unit in artifact["units"] if unit["candidate_for_english_clause_search"]]
        if page_language_ranges:
            english_dir = clauses_dir / "en"
            english_dir.mkdir(parents=True, exist_ok=True)
            english_path = english_dir / f"{doc.document_id}.json"
            english_path.write_bytes(_json_bytes({
                "schema_version": "phase9.1.1-v1",
                "document_id": doc.document_id,
                "language": "en",
                "language_extraction_status": "clean_text_verified",
                "source_pdf_sha256": artifact["document"]["source_pdf_sha256"],
                "source_page_numbers_preserved": True,
                "page_ranges": page_language_ranges,
                "retrieval_eligibility": artifact["retrieval_eligibility"],
                "candidate_for_active_clause_retrieval": False,
                "units": english_units,
                "limitations": ["English page extraction only; no legal translation or bilingual equivalence is claimed."],
            }))
            language_artifact = english_path.relative_to(output_root.parent).as_posix()
        manifest_records.append({
            "document_id": doc.document_id,
            "acquisition_status": "acquired",
            "extraction_status": artifact["extraction"]["status"],
            "page_count": artifact["extraction"]["page_count"],
            "pages_with_text": artifact["extraction"]["pages_with_text"],
            "unit_count": len(artifact["units"]),
            "structured_unit_count": sum(unit["unit_type"] != "unstructured_page_text" for unit in artifact["units"]),
            "warning_count": len(artifact["extraction"]["warnings"]),
            "historical_warning_count": len(artifact.get("historical_extraction_warnings", [])),
            "retrieval_eligibility": artifact["retrieval_eligibility"]["state"],
            "language_page_counts": dict(Counter(page["language"] for page in artifact["pages"])),
            "english_candidate_unit_count": len(english_units),
            "language_specific_clause_artifact": language_artifact,
            "document_artifact": doc_path.relative_to(output_root.parent).as_posix(),
            "clauses_artifact": clause_path.relative_to(output_root.parent).as_posix(),
        })

    manifest = {
        "schema_version": "phase9.1.1-v1",
        "registry_version": registry.registry_version,
        "verification_as_of": registry.verification_as_of.isoformat(),
        "scope": "Local acquired PDFs only; no network access; no amendment consolidation.",
        "page_language_metadata": language_config_path.relative_to(corpus_root).as_posix() if language_config_path.exists() else None,
        "acquired_pdf_count": len(acquired_ids),
        "documents": manifest_records,
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "manifest.json").write_bytes(_json_bytes(manifest))
    return manifest
