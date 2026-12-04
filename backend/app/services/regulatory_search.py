"""Read-only, deterministic search over explicitly retrieval-ready English clauses."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from datetime import date
from typing import Any

from pypdf import PdfReader

from app.schemas.regulatory_registry import AcquisitionStatus, DocumentStatus, RegulatoryDocument, RegulatoryRegistry
from app.schemas.regulatory_search import (
    DISCOVERY_LABEL,
    RegulatoryDiscoveryStatus,
    RegulatorySearchResponse,
    RegulatorySearchResult,
)
from app.services.regulatory_extraction import sha256_file, validate_extracted_document


_TOKEN = re.compile(r"[\w]+", re.UNICODE)
_MAX_EXCERPT_LENGTH = 360
def _default_paths() -> tuple[Path, Path]:
    repo_root = Path(__file__).resolve().parents[3]
    corpus_root = repo_root / "data" / "regulatory"
    return corpus_root / "registry" / "documents.json", corpus_root


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def _eligible_units(
    document: RegulatoryDocument,
    manifest_row: dict[str, Any],
    corpus_root: Path,
    verification_as_of: date,
) -> tuple[list[dict[str, Any]], str | None]:
    state = manifest_row.get("retrieval_eligibility")
    if state != "retrieval_ready":
        return [], f"eligibility:{state or 'missing'}"
    if manifest_row.get("extraction_status") != "complete":
        return [], "extraction_incomplete"
    if manifest_row.get("acquisition_status") != AcquisitionStatus.ACQUIRED.value:
        return [], "manifest_acquisition_status_mismatch"
    if manifest_row.get("page_count") != document.page_count:
        return [], "manifest_page_count_mismatch"
    if document.acquisition_status != AcquisitionStatus.ACQUIRED:
        return [], "not_acquired"
    if document.document_status != DocumentStatus.CURRENT_EFFECTIVE:
        return [], f"document_status:{document.document_status.value}"
    if "amend" in document.document_type.strip().casefold() or document.amendment_of:
        return [], "amendment_only"
    if document.superseded_by or (
        document.expiry_or_repeal_date is not None
        and document.expiry_or_repeal_date <= verification_as_of
    ):
        return [], "superseded_or_expired"

    # These are independent required gates. A manifest label cannot override
    # the active retrieval flag or the artifact's source identity.
    document_path = corpus_root / "extracted" / "documents" / f"{document.document_id}.json"
    clause_path = corpus_root / "extracted" / "clauses" / "en" / f"{document.document_id}.json"
    source_path = corpus_root / (document.file_path or "")
    try:
        resolved_source = source_path.resolve(strict=True)
        resolved_source.relative_to(corpus_root.resolve())
        if not resolved_source.is_file() or sha256_file(resolved_source) != document.file_sha256:
            return [], "source_pdf_hash_mismatch_or_missing"
        if len(PdfReader(str(resolved_source), strict=True).pages) != document.page_count:
            return [], "source_pdf_page_count_mismatch"
        extracted = _read_json(document_path)
        clauses = _read_json(clause_path)
    except Exception as exc:
        # A single corrupt/missing source artifact is excluded; it does not
        # make otherwise valid documents unavailable.
        return [], f"source_or_artifact_unavailable:{type(exc).__name__}"

    if extracted.get("document", {}).get("source_pdf_sha256") != document.file_sha256:
        return [], "document_artifact_source_hash_mismatch"
    if extracted.get("document", {}).get("document_id") != document.document_id:
        return [], "document_artifact_identity_mismatch"
    if extracted.get("extraction", {}).get("status") != "complete":
        return [], "extraction_incomplete"
    if extracted.get("extraction", {}).get("validation", {}).get("status") != "valid":
        return [], "extraction_validation_failed"
    if validate_extracted_document(extracted):
        return [], "extraction_validation_failed"

    eligibility = clauses.get("retrieval_eligibility")
    if (
        clauses.get("document_id") != document.document_id
        or clauses.get("candidate_for_active_clause_retrieval") is not True
        or clauses.get("language") != "en"
        or clauses.get("language_extraction_status") != "clean_text_verified"
        or not isinstance(eligibility, dict)
        or eligibility.get("state") != "retrieval_ready"
        or eligibility.get("excluded_from_active_clause_retrieval") is True
        or clauses.get("excluded_from_active_clause_retrieval") is True
        or clauses.get("source_pdf_sha256") != document.file_sha256
    ):
        return [], "active_english_clause_gate_failed"
    document_eligibility = extracted.get("retrieval_eligibility", {})
    if (
        document_eligibility.get("state") != "retrieval_ready"
        or document_eligibility.get("excluded_from_active_clause_retrieval") is True
    ):
        return [], "document_retrieval_eligibility_mismatch"

    document_units = {unit.get("clause_id"): unit for unit in extracted.get("units", [])}
    expected_english_ids = {
        unit_id for unit_id, unit in document_units.items()
        if unit.get("candidate_for_english_clause_search") is True
    }
    artifact_english_ids = {
        unit.get("clause_id") for unit in clauses.get("units", [])
        if unit.get("candidate_for_english_clause_search") is True
    }
    if expected_english_ids != artifact_english_ids:
        return [], "clause_artifact_candidate_set_mismatch"
    eligible: list[dict[str, Any]] = []
    for unit in clauses.get("units", []):
        if (
            unit.get("candidate_for_english_clause_search") is not True
            or unit.get("language") != "en"
            or unit.get("language_extraction_status") != "clean_text_verified"
        ):
            continue
        source_unit = document_units.get(unit.get("clause_id"))
        if source_unit is None:
            return [], "clause_artifact_unit_missing_from_document_artifact"
        for key in (
            "text", "content_sha256", "page_start", "page_end", "source_page_numbers",
            "parent_clause_id", "candidate_for_english_clause_search", "language",
            "language_extraction_status",
        ):
            if unit.get(key) != source_unit.get(key):
                return [], "clause_artifact_content_mismatch"
        if not isinstance(unit.get("text"), str) or not unit["text"].strip():
            return [], "clause_artifact_empty_unit"
        pages = unit.get("source_page_numbers")
        start, end = unit.get("page_start"), unit.get("page_end")
        if (
            not isinstance(pages, list)
            or not pages
            or not all(isinstance(page, int) and 1 <= page <= (document.page_count or 0) for page in pages)
            or not isinstance(start, int)
            or not isinstance(end, int)
            or start < 1
            or end < start
            or end > (document.page_count or 0)
        ):
            return [], "clause_artifact_page_reference_invalid"
        eligible.append(unit)
    if not eligible:
        return [], "no_clean_english_clause_units"
    return eligible, None


def _load_corpus(registry_path: Path, corpus_root: Path) -> dict[str, Any]:
    try:
        registry = RegulatoryRegistry.model_validate(_read_json(registry_path))
        manifest = _read_json(corpus_root / "extracted" / "manifest.json")
        rows = manifest.get("documents")
        if not isinstance(rows, list):
            raise ValueError("extraction manifest has no documents list")
        manifest_by_id = {row.get("document_id"): row for row in rows if isinstance(row, dict)}
    except Exception as exc:  # fail closed and give callers a typed unavailable response
        return {
            "available": False,
            "registry_document_count": 0,
            "acquired_document_count": 0,
            "documents": [],
            "excluded": {"corpus_unavailable": 1},
            "warnings": [f"Regulatory corpus is unavailable or invalid ({type(exc).__name__})."],
        }

    excluded: Counter[str] = Counter()
    searchable_documents: list[dict[str, Any]] = []
    for document in registry.documents:
        if document.acquisition_status == AcquisitionStatus.ACQUIRED:
            row = manifest_by_id.get(document.document_id)
            if row is None:
                excluded["manifest_record_missing"] += 1
                continue
            try:
                units, reason = _eligible_units(document, row, corpus_root, registry.verification_as_of)
            except Exception as exc:
                excluded[f"artifact_invalid:{type(exc).__name__}"] += 1
                continue
            if reason:
                excluded[reason] += 1
                continue
            searchable_documents.append({"document": document, "units": units})
        else:
            row = manifest_by_id.get(document.document_id, {})
            state = row.get("retrieval_eligibility", "not_assessed")
            excluded[f"eligibility:{state}"] += 1

    acquired_count = sum(doc.acquisition_status == AcquisitionStatus.ACQUIRED for doc in registry.documents)
    warnings: list[str] = []
    if any(key.startswith("eligibility:source_status_unverified") for key in excluded):
        warnings.append("Documents with unverified source status are excluded from search.")
    if any(key.startswith("eligibility:extraction_incomplete") or key == "extraction_incomplete" for key in excluded):
        warnings.append("Documents with incomplete extraction are excluded from search.")
    if excluded.get("eligibility:excluded_mixed_compilation", 0):
        warnings.append("The mixed PIB compilation is excluded from search.")
    if excluded.get("amendment_only", 0) or any("amendment" in key for key in excluded):
        warnings.append("Amendment instruments are not presented as consolidated principal regulations.")
    if not searchable_documents:
        warnings.append("No document currently passes every source, extraction, English-language, and active-retrieval eligibility gate.")
    return {
        "available": True,
        "registry_document_count": len(registry.documents),
        "acquired_document_count": acquired_count,
        "documents": searchable_documents,
        "excluded": dict(sorted(excluded.items())),
        "warnings": warnings,
    }


def get_regulatory_discovery_status(
    registry_path: Path | None = None,
    corpus_root: Path | None = None,
) -> RegulatoryDiscoveryStatus:
    default_registry, default_corpus = _default_paths()
    corpus = _load_corpus(registry_path or default_registry, corpus_root or default_corpus)
    searchable_documents = corpus["documents"]
    clause_count = sum(len(item["units"]) for item in searchable_documents)
    available = corpus["available"]
    count = len(searchable_documents)
    return RegulatoryDiscoveryStatus(
        status="corpus_unavailable" if not available else ("available" if count else "no_eligible_documents"),
        registry_document_count=corpus["registry_document_count"],
        acquired_document_count=corpus["acquired_document_count"],
        searchable_document_count=count,
        searchable_clause_count=clause_count,
        excluded_source_counts=corpus["excluded"],
        source_status_warnings=corpus["warnings"],
    )


def _excerpt(text: str, terms: list[str]) -> str:
    clean = " ".join(text.split())
    if len(clean) <= _MAX_EXCERPT_LENGTH:
        return clean
    match_positions = [match.start() for term in terms if (match := re.search(re.escape(term), clean, re.IGNORECASE))]
    focus = min(match_positions) if match_positions else 0
    start = max(0, focus - _MAX_EXCERPT_LENGTH // 3)
    end = min(len(clean), start + _MAX_EXCERPT_LENGTH)
    start = max(0, end - _MAX_EXCERPT_LENGTH)
    return ("…" if start else "") + clean[start:end] + ("…" if end < len(clean) else "")


def search_regulatory_clauses(
    query: str,
    limit: int = 20,
    registry_path: Path | None = None,
    corpus_root: Path | None = None,
) -> RegulatorySearchResponse:
    normalized_query = " ".join(query.split())
    terms = list(dict.fromkeys(token.casefold() for token in _TOKEN.findall(normalized_query)))
    if not normalized_query or not terms:
        raise ValueError("query must contain at least one searchable word or number")
    default_registry, default_corpus = _default_paths()
    corpus = _load_corpus(registry_path or default_registry, corpus_root or default_corpus)
    if not corpus["available"]:
        return RegulatorySearchResponse(
            query=normalized_query,
            status="corpus_unavailable",
            searchable_document_count=0,
            searchable_clause_count=0,
            results=[],
            source_status_warnings=corpus["warnings"],
            excluded_source_counts=corpus["excluded"],
        )

    candidates: list[tuple[int, str, str, RegulatorySearchResult]] = []
    clause_count = 0
    for item in corpus["documents"]:
        document: RegulatoryDocument = item["document"]
        for unit in item["units"]:
            clause_count += 1
            text = unit["text"]
            tokens = [token.casefold() for token in _TOKEN.findall(text)]
            token_counts = Counter(tokens)
            if any(token_counts[term] == 0 for term in terms):
                continue
            phrase_match = any(
                tokens[index:index + len(terms)] == terms
                for index in range(max(0, len(tokens) - len(terms) + 1))
            )
            score = (1000 if phrase_match else 0) + (10 * len(terms)) + sum(min(token_counts[term], 5) for term in terms)
            explanation = (
                "Exact contiguous phrase match; ranked ahead of keyword-only matches."
                if phrase_match
                else f"All {len(terms)} distinct query terms occur in the clause; ranked by term frequency."
            )
            result = RegulatorySearchResult(
                document_id=document.document_id,
                document_title=document.document_title,
                issuing_authority=document.issuing_authority,
                instrument_type=document.document_type,
                document_status=document.document_status.value,
                source_status_basis=document.source_status_basis,
                clause_id=unit["clause_id"],
                clause_heading=unit.get("heading"),
                clause_number=unit.get("clause_number"),
                excerpt=_excerpt(text, terms),
                page_start=unit["page_start"],
                page_end=unit["page_end"],
                source_page_numbers=unit["source_page_numbers"],
                retrieval_eligibility="retrieval_ready",
                extraction_status=unit.get("extraction_status", "identified"),
                extraction_confidence=unit.get("confidence"),
                relevance_score=score,
                relevance_explanation=explanation,
                official_source_url=document.official_source_url,
                source_pdf_path=document.file_path or "",
                source_pdf_sha256=document.file_sha256 or "",
            )
            candidates.append((-score, document.document_id, result.clause_id, result))
    candidates.sort(key=lambda value: value[:3])
    selected = [entry[3] for entry in candidates[:limit]]
    if not corpus["documents"]:
        status = "no_eligible_documents"
    else:
        status = "results_found" if selected else "no_matches"
    return RegulatorySearchResponse(
        query=normalized_query,
        status=status,
        searchable_document_count=len(corpus["documents"]),
        searchable_clause_count=clause_count,
        results=selected,
        source_status_warnings=corpus["warnings"],
        excluded_source_counts=corpus["excluded"],
    )
