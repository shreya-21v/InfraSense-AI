from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.main import app
from app.models.assessment import Assessment
from app.schemas.regulatory_registry import RegulatoryRegistry
from app.services.regulatory_search import get_regulatory_discovery_status, search_regulatory_clauses


def make_corpus(tmp_path: Path, *, second_text: str | None = None) -> tuple[Path, Path, dict]:
    corpus = tmp_path / "regulatory"
    (corpus / "registry").mkdir(parents=True)
    (corpus / "source_pdfs").mkdir()
    (corpus / "extracted" / "documents").mkdir(parents=True)
    (corpus / "extracted" / "clauses" / "en").mkdir(parents=True)

    source = corpus / "source_pdfs" / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with source.open("wb") as handle:
        writer.write(handle)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    document_id = "sample-current-regulation"
    text = "Green energy supply applies to an eligible consumer."
    second = second_text
    unit = {
        "clause_id": f"{document_id}:section:1-1:stable-clause-id",
        "unit_type": "section",
        "clause_number": "Section 1",
        "heading": "Green energy supply",
        "parent_clause_id": None,
        "text": text,
        "page_start": 1,
        "page_end": 1,
        "source_page_numbers": [1],
        "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "candidate_for_english_clause_search": True,
        "language": "en",
        "language_extraction_status": "clean_text_verified",
        "extraction_status": "identified",
        "confidence": "high",
    }
    units = [unit]
    if second is not None:
        units.append({
            **unit,
            "clause_id": f"{document_id}:section:1-1:second-clause-id",
            "clause_number": "Section 2",
            "heading": "Related provision",
            "text": second,
            "content_sha256": hashlib.sha256(second.encode()).hexdigest(),
        })
    registry = {
        "registry_version": "test-v1",
        "verification_as_of": date.today().isoformat(),
        "documents": [{
            "document_id": document_id,
            "document_title": "Sample Green Energy Regulation",
            "issuing_authority": "Sample ERC",
            "jurisdiction": "Karnataka, India",
            "document_type": "regulation",
            "document_status": "current_effective",
            "official_source_url": "https://example.gov.in/regulation.pdf",
            "retrieval_date": date.today().isoformat(),
            "acquisition_status": "acquired",
            "file_path": "source_pdfs/sample.pdf",
            "file_sha256": source_hash,
            "page_count": 1,
            "document_language": "English",
            "extraction_status": "text_available",
            "verification_notes": "Test fixture source.",
            "source_status_basis": "Test fixture marked current for isolated service test.",
            "scope_note": "Test only.",
            "attribution_or_license": "Test only.",
            "amendment_of": [],
            "supersedes": [],
            "superseded_by": [],
        }],
    }
    (corpus / "registry" / "documents.json").write_text(json.dumps(registry), encoding="utf-8")
    page_text = text if second is None else f"{text}\n{second}"
    document_artifact = {
        "document": {"document_id": document_id, "source_pdf_sha256": source_hash},
        "extraction": {
            "status": "complete",
            "page_count": 1,
            "pages_with_text": 1,
            "validation": {"status": "valid", "errors": []},
        },
        "retrieval_eligibility": {"state": "retrieval_ready", "excluded_from_active_clause_retrieval": False},
        "pages": [{
            "page_number": 1,
            "text": page_text,
            "text_sha256": hashlib.sha256(page_text.encode()).hexdigest(),
        }],
        "units": units,
    }
    clause_artifact = {
        "document_id": document_id,
        "source_pdf_sha256": source_hash,
        "language": "en",
        "language_extraction_status": "clean_text_verified",
        "candidate_for_active_clause_retrieval": True,
        "excluded_from_active_clause_retrieval": False,
        "retrieval_eligibility": {"state": "retrieval_ready", "excluded_from_active_clause_retrieval": False},
        "units": units,
    }
    (corpus / "extracted" / "documents" / f"{document_id}.json").write_text(json.dumps(document_artifact), encoding="utf-8")
    (corpus / "extracted" / "clauses" / "en" / f"{document_id}.json").write_text(json.dumps(clause_artifact), encoding="utf-8")
    manifest = {
        "documents": [{
            "document_id": document_id,
            "acquisition_status": "acquired",
            "extraction_status": "complete",
            "retrieval_eligibility": "retrieval_ready",
            "page_count": 1,
        }]
    }
    (corpus / "extracted" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return corpus / "registry" / "documents.json", corpus, manifest


def test_search_uses_exact_phrase_case_insensitive_terms_and_stable_page_references(tmp_path):
    registry, corpus, _ = make_corpus(
        tmp_path,
        second_text="Green power is connected to an eligible energy supply consumer.",
    )
    response = search_regulatory_clauses("GREEN energy", registry_path=registry, corpus_root=corpus)
    assert response.status == "results_found"
    assert response.searchable_document_count == 1
    assert response.searchable_clause_count == 2
    assert response.results[0].clause_id.endswith("stable-clause-id")
    assert response.results[0].source_page_numbers == [1]
    assert response.results[0].relevance_explanation.startswith("Exact contiguous phrase match")
    assert response.results[0].label == "Exploratory document discovery — not a legal applicability determination."
    assert response.results[1].relevance_score < response.results[0].relevance_score


@pytest.mark.parametrize(
    ("manifest_state", "extraction_state", "document_status", "document_type", "expected_reason"),
    [
        ("excluded_mixed_compilation", "complete", "current_effective", "government_compilation", "eligibility:excluded_mixed_compilation"),
        ("extraction_incomplete", "incomplete", "current_effective", "regulation", "eligibility:extraction_incomplete"),
        ("source_status_unverified", "complete", "status_unverified", "regulation", "eligibility:source_status_unverified"),
        ("amendment_only", "complete", "current_effective", "amendment_regulation", "eligibility:amendment_only"),
    ],
)
def test_source_eligibility_blocks_excluded_or_unverified_records(
    tmp_path, manifest_state, extraction_state, document_status, document_type, expected_reason
):
    registry_path, corpus, manifest = make_corpus(tmp_path)
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    data["documents"][0]["document_status"] = document_status
    data["documents"][0]["document_type"] = document_type
    registry_path.write_text(json.dumps(data), encoding="utf-8")
    manifest["documents"][0]["retrieval_eligibility"] = manifest_state
    manifest["documents"][0]["extraction_status"] = extraction_state
    (corpus / "extracted" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    response = search_regulatory_clauses("green energy", registry_path=registry_path, corpus_root=corpus)
    assert response.status == "no_eligible_documents"
    assert response.results == []
    assert response.excluded_source_counts[expected_reason] == 1


def test_active_clause_flag_false_is_never_bypassed(tmp_path):
    registry, corpus, _ = make_corpus(tmp_path)
    path = next((corpus / "extracted" / "clauses" / "en").glob("*.json"))
    artifact = json.loads(path.read_text(encoding="utf-8"))
    artifact["candidate_for_active_clause_retrieval"] = False
    path.write_text(json.dumps(artifact), encoding="utf-8")
    response = search_regulatory_clauses("green energy", registry_path=registry, corpus_root=corpus)
    assert response.status == "no_eligible_documents"
    assert response.excluded_source_counts["active_english_clause_gate_failed"] == 1


def test_clause_artifact_cannot_silently_omit_candidate_source_text(tmp_path):
    registry, corpus, _ = make_corpus(tmp_path, second_text="Another green energy provision.")
    path = next((corpus / "extracted" / "clauses" / "en").glob("*.json"))
    artifact = json.loads(path.read_text(encoding="utf-8"))
    artifact["units"] = artifact["units"][:1]
    path.write_text(json.dumps(artifact), encoding="utf-8")
    response = search_regulatory_clauses("green energy", registry_path=registry, corpus_root=corpus)
    assert response.status == "no_eligible_documents"
    assert response.excluded_source_counts["clause_artifact_candidate_set_mismatch"] == 1


def test_source_pdf_hash_mismatch_excludes_artifact(tmp_path):
    registry, corpus, _ = make_corpus(tmp_path)
    source = corpus / "source_pdfs" / "sample.pdf"
    source.write_bytes(source.read_bytes() + b"unexpected change")
    response = search_regulatory_clauses("green energy", registry_path=registry, corpus_root=corpus)
    assert response.status == "no_eligible_documents"
    assert response.excluded_source_counts["source_pdf_hash_mismatch_or_missing"] == 1


def test_unavailable_corpus_returns_explicit_empty_status(tmp_path):
    response = search_regulatory_clauses(
        "green energy", registry_path=tmp_path / "missing.json", corpus_root=tmp_path / "missing-corpus"
    )
    assert response.status == "corpus_unavailable"
    assert response.results == []
    assert response.searchable_document_count == 0


def test_search_rejects_query_without_searchable_words(tmp_path):
    registry, corpus, _ = make_corpus(tmp_path)
    with pytest.raises(ValueError, match="searchable word or number"):
        search_regulatory_clauses(" -- ", registry_path=registry, corpus_root=corpus)


def test_real_corpus_has_explicitly_empty_eligible_set():
    status = get_regulatory_discovery_status()
    assert status.registry_document_count == 32
    assert status.acquired_document_count == 16
    assert status.searchable_document_count == 0
    assert status.searchable_clause_count == 0
    assert status.status == "no_eligible_documents"
    assert status.excluded_source_counts["eligibility:excluded_mixed_compilation"] == 1


def test_api_shape_input_limits_and_search_do_not_write_assessments(client: TestClient, db, monkeypatch):
    before = db.query(Assessment).count()
    status = client.get("/api/regulatory/discovery/status")
    assert status.status_code == 200
    assert status.json()["status"] == "no_eligible_documents"

    no_results = client.get("/api/regulatory/search", params={"query": "green energy"})
    assert no_results.status_code == 200
    payload = no_results.json()
    assert payload["status"] == "no_eligible_documents"
    assert payload["results"] == []
    assert payload["disclaimer"] == "Exploratory document discovery — not a legal applicability determination."

    assert client.get("/api/regulatory/search", params={"query": "   "}).status_code == 422
    assert client.get("/api/regulatory/search", params={"query": "x" * 501}).status_code == 422
    assert client.get("/api/regulatory/search", params={"query": "valid", "limit": 51}).status_code == 422
    assert db.query(Assessment).count() == before


def test_api_returns_typed_traceable_result_for_isolated_eligible_corpus(client, tmp_path, monkeypatch):
    registry, corpus, _ = make_corpus(tmp_path)
    monkeypatch.setattr(
        "app.api.routes.regulatory_discovery.search_regulatory_clauses",
        lambda query, limit=20: search_regulatory_clauses(
            query, limit=limit, registry_path=registry, corpus_root=corpus
        ),
    )
    response = client.get("/api/regulatory/search", params={"query": "GREEN energy"})
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["document_id"] == "sample-current-regulation"
    assert result["clause_id"].endswith("stable-clause-id")
    assert result["source_page_numbers"] == [1]
    assert result["document_status"] == "current_effective"
    assert result["label"] == "Exploratory document discovery — not a legal applicability determination."
