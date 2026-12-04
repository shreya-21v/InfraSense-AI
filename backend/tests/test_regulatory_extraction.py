from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from app.schemas.regulatory_registry import RegulatoryRegistry
from app.services import regulatory_extraction as extraction


def _record(document_id="sample", **overrides):
    value = {
        "document_id": document_id,
        "document_title": "Sample Regulation",
        "issuing_authority": "Sample Authority",
        "jurisdiction": "India",
        "document_type": "principal_regulation",
        "document_status": "current_effective",
        "official_source_url": "https://example.gov.in/sample.pdf",
        "acquisition_status": "acquired",
        "file_path": f"source_pdfs/{document_id}.pdf",
        "file_sha256": "a" * 64,
        "retrieval_date": date.today().isoformat(),
        "page_count": 1,
        "document_language": "English",
        "extraction_status": "text_available",
        "verification_notes": "Registry test record.",
        "source_status_basis": "Official source test fixture.",
        "scope_note": "Test only.",
        "attribution_or_license": "Test fixture.",
    }
    value.update(overrides)
    return value


def _registry(*records):
    return RegulatoryRegistry.model_validate({
        "registry_version": "test-v1",
        "verification_as_of": date.today().isoformat(),
        "documents": list(records),
    })


class _FakePage:
    def __init__(self, text):
        self.text = text

    def extract_text(self):
        return self.text


class _FakeReader:
    def __init__(self, _path, strict=True, pages=None):
        self.pages = pages or []


def _extract(monkeypatch, tmp_path, text, record=None, registry=None):
    payload = b"synthetic test pdf identity"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    record = dict(record or _record())
    record["file_sha256"] = hashlib.sha256(payload).hexdigest()
    registry = registry or _registry(record)
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, [_FakePage(text)]))
    return extraction.extract_document(registry.documents[0], pdf, registry)


def test_page_text_and_hierarchical_clause_traceability(monkeypatch, tmp_path):
    text = (
        "PREAMBLE\n\nPART I - GENERAL\nCHAPTER I - PRELIMINARY\n1. Short title and commencement - These rules apply.\n"
        "(1) The Commission shall act.\n(a) first item\n(i) inner item\n"
        "Provided that the exception applies.\nExplanation - For this rule.\nSCHEDULE I\nTable text\n"
    )
    artifact = _extract(monkeypatch, tmp_path, text)
    assert artifact["pages"][0]["page_number"] == 1
    assert artifact["pages"][0]["text"] == text
    assert artifact["document"]["document_id"] == "sample"
    units = artifact["units"]
    by_type = {unit["unit_type"]: unit for unit in units}
    assert {"part", "chapter", "numbered_clause", "subclause", "item", "subitem", "proviso", "explanation", "schedule"} <= set(by_type)
    assert by_type["chapter"]["parent_clause_id"] == by_type["part"]["clause_id"]
    assert by_type["numbered_clause"]["parent_clause_id"] == by_type["chapter"]["clause_id"]
    assert by_type["numbered_clause"]["clause_number"] == "1"
    assert by_type["numbered_clause"]["page_start"] == by_type["numbered_clause"]["page_end"] == 1
    assert by_type["subclause"]["parent_clause_id"] == by_type["numbered_clause"]["clause_id"]
    assert by_type["item"]["parent_clause_id"] == by_type["subclause"]["clause_id"]
    assert all(len(unit["content_sha256"]) == 64 for unit in units)
    repeated = _extract(monkeypatch, tmp_path, text)
    assert artifact["extraction"]["extracted_text_sha256"] == repeated["extraction"]["extracted_text_sha256"]
    assert [unit["clause_id"] for unit in units] == [unit["clause_id"] for unit in repeated["units"]]


def test_empty_and_replacement_character_pages_are_incomplete(monkeypatch, tmp_path):
    payload = b"synthetic test pdf identity"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest(), page_count=2)
    registry = _registry(record)
    pages = [_FakePage("\ufffd broken glyph"), _FakePage("")]
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, pages))
    artifact = extraction.extract_document(registry.documents[0], pdf, registry)
    assert artifact["extraction"]["status"] == "incomplete"
    assert artifact["extraction"]["pages_with_text"] == 1
    assert "replacement_character_detected" in artifact["pages"][0]["warnings"]
    assert "empty_or_unextractable_page" in artifact["pages"][1]["warnings"]
    assert artifact["retrieval_eligibility"]["state"] == "extraction_incomplete"


def test_clause_spanning_pages_keeps_start_end_and_parent_references(monkeypatch, tmp_path):
    payload = b"synthetic multi-page pdf"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest(), page_count=2)
    registry = _registry(record)
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(
        path, strict, [_FakePage("1. Main heading.\ncontinued body"), _FakePage("continuation.\n(1) Child clause.\n")]
    ))
    artifact = extraction.extract_document(registry.documents[0], pdf, registry)
    parent = next(unit for unit in artifact["units"] if unit["unit_type"] == "numbered_clause")
    child = next(unit for unit in artifact["units"] if unit["unit_type"] == "subclause")
    assert parent["page_start"] == 1 and parent["page_end"] == 2
    assert child["page_start"] == child["page_end"] == 2
    assert child["parent_clause_id"] == parent["clause_id"]


def test_page_extraction_exception_is_explicit(monkeypatch, tmp_path):
    class BrokenPage:
        def extract_text(self):
            raise RuntimeError("malformed stream")

    payload = b"synthetic broken page pdf"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest())
    registry = _registry(record)
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, [BrokenPage()]))
    artifact = extraction.extract_document(registry.documents[0], pdf, registry)
    assert artifact["extraction"]["status"] == "incomplete"
    assert artifact["extraction"]["warnings"] == ["page_1:page_extraction_failed:RuntimeError", "page_1:empty_or_unextractable_page"]


def test_ambiguous_text_is_preserved_as_unstructured_page_block(monkeypatch, tmp_path):
    artifact = _extract(monkeypatch, tmp_path, "A paragraph without a recognized legal marker.\nContinuation.\n")
    assert len(artifact["units"]) == 1
    unit = artifact["units"][0]
    assert unit["unit_type"] == "unstructured_page_text"
    assert unit["extraction_status"] == "unstructured"
    assert unit["page_start"] == unit["page_end"] == 1
    assert "No confident legal structure marker" in unit["parsing_warnings"][0]


def test_duplicate_clauses_are_detected_and_ids_remain_unique(monkeypatch, tmp_path):
    artifact = _extract(monkeypatch, tmp_path, "1. Same clause.\n1. Same clause.\n")
    clauses = [unit for unit in artifact["units"] if unit["unit_type"] == "numbered_clause"]
    assert len(clauses) == 2
    assert clauses[0]["clause_id"] != clauses[1]["clause_id"]
    assert any("Duplicate extracted text" in warning for warning in clauses[1]["parsing_warnings"])


def test_extraction_validation_rejects_invalid_page_references():
    artifact = {
        "document": {"source_pdf_sha256": "a" * 64},
        "pages": [{"page_number": 1, "text": "page", "text_sha256": hashlib.sha256(b"page").hexdigest()}],
        "units": [{
            "clause_id": "doc:clause", "parent_clause_id": "missing-parent", "page_start": 0,
            "page_end": 2, "text": "unit", "content_sha256": hashlib.sha256(b"unit").hexdigest(),
        }],
    }
    errors = extraction.validate_extracted_document(artifact)
    assert any("invalid page reference" in error for error in errors)
    assert any("parent clause reference does not resolve" in error for error in errors)


def test_amendment_only_and_missing_principal_are_distinguished(monkeypatch, tmp_path):
    payload = b"synthetic test pdf identity"
    pdf = tmp_path / "amendment.pdf"
    pdf.write_bytes(payload)
    amendment = _record(
        "amendment", document_type="amendment", amendment_of=["principal"],
        file_path="source_pdfs/amendment.pdf", file_sha256=hashlib.sha256(payload).hexdigest(),
    )
    principal = _record("principal", acquisition_status="not_acquired", file_path=None, file_sha256=None,
                        retrieval_date=None, page_count=None, document_language=None, extraction_status="not_attempted")
    registry = _registry(principal, amendment)
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, [_FakePage("1. Amended text." )]))
    artifact = extraction.extract_document(registry.documents[1], pdf, registry)
    assert artifact["retrieval_eligibility"]["state"] == "principal_missing"

    acquired_principal = _record("principal", file_path="source_pdfs/principal.pdf", file_sha256="b" * 64)
    registry = _registry(acquired_principal, amendment)
    artifact = extraction.extract_document(registry.documents[1], pdf, registry)
    assert artifact["retrieval_eligibility"]["state"] == "amendment_only"


@pytest.mark.parametrize(
    ("status", "effective_date", "expected"),
    [("future_effective", "2099-01-01", "future_effective"), ("draft_proposal", None, "draft_only")],
)
def test_future_effective_and_draft_content_are_not_retrieval_ready(
    monkeypatch, tmp_path, status, effective_date, expected
):
    artifact = _extract(monkeypatch, tmp_path, "1. Text.", record=_record(
        document_status=status, effective_date=effective_date,
    ))
    assert artifact["retrieval_eligibility"]["state"] == expected


def test_source_hash_mismatch_fails_closed(tmp_path):
    payload = b"different bytes"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    registry = _registry(_record(file_sha256="a" * 64))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        extraction.extract_document(registry.documents[0], pdf, registry)


def test_build_corpus_reports_every_registry_record_and_keeps_missing_sources_unassessed(monkeypatch, tmp_path):
    corpus = tmp_path / "data"
    (corpus / "source_pdfs").mkdir(parents=True)
    payload = b"synthetic test pdf identity"
    (corpus / "source_pdfs/sample.pdf").write_bytes(payload)
    acquired = _record(file_sha256=hashlib.sha256(payload).hexdigest())
    missing = _record("missing", acquisition_status="not_acquired", file_path=None, file_sha256=None,
                      retrieval_date=None, page_count=None, document_language=None, extraction_status="not_attempted")
    registry = _registry(acquired, missing)
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(registry.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, [_FakePage("1. Text." )]))
    manifest = extraction.build_corpus(registry_path, corpus, corpus / "extracted")
    assert manifest["acquired_pdf_count"] == 1
    assert len(manifest["documents"]) == 2
    assert manifest["documents"][1]["retrieval_eligibility"] == "not_assessed"
    assert (corpus / "extracted/documents/sample.json").exists()
    assert (corpus / "extracted/clauses/sample.json").exists()
    assert json.loads((corpus / "extracted/manifest.json").read_text(encoding="utf-8"))["documents"] == manifest["documents"]


def test_failed_build_writes_explicit_failure_status_and_no_empty_success(tmp_path, monkeypatch):
    corpus = tmp_path / "data"
    (corpus / "source_pdfs").mkdir(parents=True)
    payload = b"synthetic test pdf identity"
    (corpus / "source_pdfs/sample.pdf").write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest(), page_count=2)
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(_registry(record).model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(path, strict, [_FakePage("1. Text.")]))
    manifest = extraction.build_corpus(registry_path, corpus, corpus / "extracted")
    extracted = json.loads((corpus / "extracted/documents/sample.json").read_text(encoding="utf-8"))
    assert manifest["documents"][0]["extraction_status"] == "failed"
    assert extracted["extraction"]["status"] == "failed"
    assert extracted["pages"] == [] and extracted["units"] == []
    assert "page count mismatch" in extracted["extraction"]["warnings"][0]


def test_page_language_ranges_validate_and_leave_unlisted_pages_explicit():
    ranges = [
        {"language": "hi", "page_start": 1, "page_end": 2, "extraction_status": "legacy_font_unreliable"},
        {"language": "en", "page_start": 3, "page_end": 4, "extraction_status": "clean_text_verified"},
    ]
    pages = extraction.validate_page_language_ranges(ranges, 5)
    assert pages[1]["language"] == "hi"
    assert pages[3]["language"] == "en"
    assert pages[5]["language"] == "und"
    assert pages[5]["extraction_status"] == "unclassified"
    with pytest.raises(ValueError, match="overlapping"):
        extraction.validate_page_language_ranges(ranges + [
            {"language": "en", "page_start": 2, "page_end": 3, "extraction_status": "clean_text_verified"}
        ], 5)
    with pytest.raises(ValueError, match="invalid page language range"):
        extraction.validate_page_language_ranges([
            {"language": "en", "page_start": 0, "page_end": 2, "extraction_status": "clean_text_verified"}
        ], 5)


def test_legacy_hindi_pages_are_archived_but_excluded_from_english_units(monkeypatch, tmp_path):
    payload = b"synthetic bilingual pdf"
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest(), page_count=3)
    registry = _registry(record)
    ranges = [
        {"language": "hi", "page_start": 1, "page_end": 1, "extraction_status": "legacy_font_unreliable", "evidence": "audit"},
        {"language": "en", "page_start": 2, "page_end": 3, "extraction_status": "clean_text_verified", "evidence": "audit"},
    ]
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(
        path, strict, [_FakePage("1. Hindi legacy text."), _FakePage("1. English clause."), _FakePage("(a) English child.")]
    ))
    artifact = extraction.extract_document(registry.documents[0], pdf, registry, ranges)
    assert [page["page_number"] for page in artifact["pages"]] == [1, 2, 3]
    assert artifact["pages"][0]["text"] == "1. Hindi legacy text."
    assert artifact["pages"][0]["language_extraction_status"] == "legacy_font_unreliable"
    assert "legacy_font_unreliable_archived_not_candidate" in artifact["pages"][0]["warnings"]
    assert all("Hindi legacy" not in unit["text"] for unit in artifact["units"])
    assert all(unit["language"] == "en" and unit["candidate_for_english_clause_search"] for unit in artifact["units"])
    assert min(unit["page_start"] for unit in artifact["units"]) == 2
    assert artifact["extraction"]["status"] == "incomplete"
    assert artifact["retrieval_eligibility"]["state"] == "extraction_incomplete"


def test_build_writes_reproducible_english_only_clause_artifact_with_original_pages(tmp_path, monkeypatch):
    corpus = tmp_path / "data"
    (corpus / "source_pdfs").mkdir(parents=True)
    (corpus / "manifests").mkdir(parents=True)
    payload = b"language-specific synthetic PDF"
    (corpus / "source_pdfs/sample.pdf").write_bytes(payload)
    record = _record(file_sha256=hashlib.sha256(payload).hexdigest(), page_count=2)
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(_registry(record).model_dump_json(), encoding="utf-8")
    metadata = {"documents": {"sample": [
        {"language": "hi", "page_start": 1, "page_end": 1, "extraction_status": "legacy_font_unreliable", "evidence": "test audit"},
        {"language": "en", "page_start": 2, "page_end": 2, "extraction_status": "clean_text_verified", "evidence": "test audit"},
    ]}}
    (corpus / "manifests/page_language_ranges.json").write_text(json.dumps(metadata), encoding="utf-8")
    monkeypatch.setattr(extraction, "PdfReader", lambda path, strict=True: _FakeReader(
        path, strict, [_FakePage("1. Hindi legacy clause."), _FakePage("1. English clause.")]
    ))
    output = corpus / "extracted"
    manifest = extraction.build_corpus(registry_path, corpus, output)
    english_path = output / "clauses/en/sample.json"
    english_artifact = json.loads(english_path.read_text(encoding="utf-8"))
    document_artifact = json.loads((output / "documents/sample.json").read_text(encoding="utf-8"))
    assert english_artifact["language"] == "en"
    assert all(unit["page_start"] == 2 for unit in english_artifact["units"])
    assert all("Hindi legacy" not in unit["text"] for unit in english_artifact["units"])
    assert document_artifact["pages"][0]["text"] == "1. Hindi legacy clause."
    assert document_artifact["pages"][0]["page_number"] == 1
    assert document_artifact["document"]["source_pdf_sha256"] == hashlib.sha256(payload).hexdigest()
    assert manifest["documents"][0]["language_specific_clause_artifact"] == "extracted/clauses/en/sample.json"
    first_bytes = english_path.read_bytes()
    extraction.build_corpus(registry_path, corpus, output)
    assert english_path.read_bytes() == first_bytes


@pytest.mark.parametrize("line", ["PART III—Section 4", "PART II—Section 3—Sub-section (i)"])
def test_gazette_mastheads_are_not_statutory_parts(line):
    assert extraction._marker(line) is None
    units, _ = extraction._content_units("gazette", [{"page_number": 1, "text": line + "\nPUBLISHED BY AUTHORITY\n"}])
    assert all(unit["unit_type"] != "part" for unit in units)
    assert line in "".join(unit["text"] for unit in units)


@pytest.mark.parametrize("line", ["PART I - PRELIMINARY", "PART II - GENERAL"])
def test_genuine_statutory_parts_are_retained(line):
    assert extraction._marker(line)[0] == "part"


@pytest.mark.parametrize("line", ["SCHEDULE I", "SCHEDULE II"])
def test_uppercase_statutory_schedule_headings_are_recognized(line):
    assert extraction._marker(line)[0] == "schedule"


@pytest.mark.parametrize(
    "line",
    [
        "schedule power under any contract subject to the conditions specified in the Grid Code.",
        "Schedule for D day after downward revision.",
        "Table 4 - Schedule of rates.",
        "SCHEDULE OF D-DAY CHARGES",
    ],
)
def test_ordinary_or_ambiguous_schedule_phrases_are_not_hierarchy(line):
    assert extraction._marker(line) is None


@pytest.mark.parametrize(
    "line",
    [
        "SCHEDULE I",
        "SCHEDULE II",
        "Schedule-V",
        "Schedule-XI",
        "Schedule-I",
        "Schedule-II",
        "Schedule-III",
        "Schedule-IV",
        "Schedule 11",
        "SCHEDULE 1- CORPUS/CAPITAL FUND",
        "Schedule 11- CURRENT ASSETS, LOANS, and",
        "[Schedule-I",
    ],
)
def test_statutory_schedule_headings_accept_title_case_roman_and_numeric(line):
    marker = extraction._marker(line)
    assert marker is not None
    assert marker[0] == "schedule"
    assert marker[1] == 0


@pytest.mark.parametrize(
    "line",
    [
        "schedule power under any contract subject to the conditions specified in the Grid Code.",
        "Schedule for 'D' day after downward revision.",
        "schedule 11 - CURRENT ASSETS",
        "Schedule -",
        "Schedule-I annexed to these rules",
        "Schedule 18.",
        "Table 4 - Schedule 11",
    ],
)
def test_schedule_reference_and_sentence_shapes_remain_unstructured(line):
    assert extraction._marker(line) is None


def test_ambiguous_schedule_reference_does_not_reset_parent_hierarchy():
    text = "PART I\n1. Existing clause.\nSchedule 18.\nContinuation stays here.\n"
    units, _ = extraction._content_units("schedule-context", [{"page_number": 1, "text": text}])
    part = next(unit for unit in units if unit["unit_type"] == "part")
    clause = next(unit for unit in units if unit["clause_number"] == "1")
    assert clause["parent_clause_id"] == part["clause_id"]
    assert "Schedule 18." in clause["text"]
    assert not any(unit["unit_type"] == "schedule" for unit in units)


@pytest.mark.parametrize(
    "line",
    [
        "Section 176 of the Electricity Act.",
        "Section 2 of the Act.",
        "Section 178 read with clause 47.",
        "Regulation 11A of these Regulations.",
        "Section 5 pursuant to the Act.",
        "Rule 7 in exercise of section 176.",
    ],
)
def test_cross_references_are_not_misclassified_as_headings(line):
    assert extraction._marker(line) is None


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        ("SECTION 2. Definitions", "section"),
        ("Regulation 3: Applicability", "section"),
        ("Rule 1 - Short title and commencement", "section"),
    ],
)
def test_genuine_section_and_regulation_headings_remain(line, kind):
    assert extraction._marker(line)[0] == kind


def test_parent_context_disambiguates_alphabetic_and_roman_items():
    text = "1. List.\n(a) Parent.\n(i) Roman one.\n(v) Roman five.\n(b) Next alpha.\n(h) Later alphabetic.\n(i) Alphabetic i.\n"
    pages = [{"page_number": 1, "text": text, "language": "en", "language_extraction_status": "clean_text_verified"}]
    units, _ = extraction._content_units("items", pages)
    nodes = [(unit["clause_number"], unit["unit_type"], unit["parent_clause_id"]) for unit in units]
    item_a = next(unit for unit in units if unit["clause_number"] == "(a)")
    roman_i = next(unit for unit in units if unit["clause_number"] == "(i)" and unit["unit_type"] == "subitem")
    roman_v = next(unit for unit in units if unit["clause_number"] == "(v)")
    item_b = next(unit for unit in units if unit["clause_number"] == "(b)")
    alpha_i = [unit for unit in units if unit["clause_number"] == "(i)" and unit["unit_type"] == "item"]
    assert roman_i["parent_clause_id"] == item_a["clause_id"]
    assert roman_v["unit_type"] == "subitem" and roman_v["parent_clause_id"] == item_a["clause_id"]
    assert item_b["unit_type"] == "item"
    assert len(alpha_i) == 1 and alpha_i[0]["unit_type"] == "item"
    assert alpha_i[0]["parent_clause_id"] == next(unit for unit in units if unit["clause_number"] == "(h)")["parent_clause_id"]


def test_unresolved_roman_marker_is_explicitly_ambiguous():
    units, _ = extraction._content_units("ambig", [{"page_number": 1, "text": "(i) Item.\n", "language": "en", "language_extraction_status": "clean_text_verified"}])
    assert units[0]["unit_type"] == "ambiguous_item"
    assert units[0]["parent_clause_id"] is None
    assert units[0]["confidence"] == "low"


def test_roman_or_later_alphabetic_item_is_ambiguous_without_sequence_context():
    text = "1. List.\n(a) Parent.\n(v) Could be Roman or a later alphabetic item.\n"
    units, _ = extraction._content_units("ambig-sequence", [{"page_number": 1, "text": text}])
    ambiguous = next(unit for unit in units if unit["clause_number"] == "(v)")
    assert ambiguous["unit_type"] == "ambiguous_item"
    assert ambiguous["parent_clause_id"] is None
    assert ambiguous["confidence"] == "low"


def test_later_alphabetic_positions_keep_alpha_sequence_context():
    text = "1. List.\n" + "".join(f"({letter}) Item {letter}.\n" for letter in "uvwxyz")
    units, _ = extraction._content_units("alpha-tail", [{"page_number": 1, "text": text}])
    tail_items = [unit for unit in units if unit["clause_number"] in {"(u)", "(v)", "(w)", "(x)", "(y)", "(z)"}]
    assert len(tail_items) == 6
    assert all(unit["unit_type"] == "item" for unit in tail_items)


def test_mixed_pib_compilation_and_amended_principal_are_not_active_candidates():
    repo = Path(__file__).resolve().parents[2]
    registry = RegulatoryRegistry.model_validate_json((repo / "data/regulatory/registry/documents.json").read_text(encoding="utf-8"))
    docs = {doc.document_id: doc for doc in registry.documents}
    acquired_ids = {doc.document_id for doc in registry.documents if doc.acquisition_status.value == "acquired"}
    pages = [{"text": "source text", "warnings": []}]
    pib_state, _ = extraction._eligibility(docs["mop-electricity-act-rules-compilation-2023"], pages, acquired_ids, registry.documents)
    gna_state, _ = extraction._eligibility(docs["cerc-gna-2022"], pages, acquired_ids, registry.documents)
    assert pib_state == "excluded_mixed_compilation"
    assert gna_state == "amendment_chain_unresolved"


def test_repeated_statutory_text_is_preserved_not_deduplicated():
    text = "1. Repeated statutory text.\n1. Repeated statutory text.\n"
    units, warnings = extraction._content_units("compilation", [{"page_number": 1, "text": text}])
    assert len(units) == 2
    assert all(unit["text"].strip() for unit in units)
    assert warnings  # duplicate warning only; source text remains in both units
