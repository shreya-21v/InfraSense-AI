from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter

from app.cli.verify_regulatory_registry import sha256_file, verify_registry
from app.schemas.regulatory_registry import RegulatoryRegistry


def _record(document_id: str = "sample", **overrides):
    data = {
        "document_id": document_id,
        "document_title": "Sample Regulation",
        "issuing_authority": "Authority",
        "jurisdiction": "India",
        "document_type": "regulation",
        "document_status": "status_unverified",
        "official_source_url": "https://example.gov.in/regulation.pdf",
        "acquisition_status": "not_acquired",
        "extraction_status": "not_attempted",
        "verification_notes": "Source status requires verification.",
        "source_status_basis": "Official source listing.",
        "scope_note": "Prototype registry only.",
        "attribution_or_license": "Government source; attribution retained.",
    }
    data.update(overrides)
    return data


def _registry(documents):
    return {"registry_version": "test-v1", "verification_as_of": date.today().isoformat(), "documents": documents}


def _make_pdf(path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    with path.open("wb") as handle:
        writer.write(handle)


def test_checked_in_registry_validates_and_all_acquired_pdfs_verify():
    repo_root = Path(__file__).resolve().parents[2]
    registry_path = repo_root / "data/regulatory/registry/documents.json"
    validated = RegulatoryRegistry.model_validate_json(registry_path.read_text(encoding="utf-8"))
    assert len(validated.documents) >= 20
    errors = verify_registry(registry_path, repo_root / "data/regulatory")
    assert errors == []


def test_phase_90_additions_preserve_baseline_and_amendment_links():
    repo_root = Path(__file__).resolve().parents[2]
    registry_path = repo_root / "data/regulatory/registry/documents.json"
    registry = RegulatoryRegistry.model_validate_json(registry_path.read_text(encoding="utf-8"))
    records = {record.document_id: record for record in registry.documents}
    baseline_hashes = {
        "cerc-gna-2022": "9a5f35f977978c78560f390e10b4847448d69a0c4966ec3169b7fcec6bf95fb4",
        "cerc-gna-amendment-2023-1": "9af328eb5f280cc44ce138112d96ecd0283f84553cf30f219f2ff36d3c9af5d3",
        "cerc-gna-amendment-2024-2": "5cab5ad755af71cdba4d1b5b60d87102fe5745e066f39bc878b07953c76e3ef0",
        "cerc-gna-amendment-2025-3": "2dc0578b0b36cc80e67b8717e9de7b0359c65a6740accb7fc54ad71a95692ba3",
        "cerc-gna-amendment-2026-4": "844d77fbe39d9e10bb711cbb670354d7b156fcfceb4baa9f16f82c76b18204e9",
        "cerc-ie-grid-code-2024-1": "ebbf26fe055cea99ef10a13f7926b77d657a619d3ebd2ee6d496ac15a08cf6e6",
        "mop-electricity-act-rules-compilation-2023": "cd8195aecf5dfae15da3b0081a45f817e90dc209441504b2d85a16bfe510d751",
        "mop-green-energy-open-access-2022": "62f6137b46c8a9154411595ebb1db8a776a07466383ac27338765844998f71fb",
        "mop-green-energy-open-access-amendment-2023-1": "dafcb09e569acee567f275dab0fc4aa7611b18169a8a15ba0146b78e55a9ee5a",
        "mop-green-energy-open-access-amendment-2023-2": "93b2088d0d7e400a0aef2562eacd15646d61020597755d9f3bcd4bfd91863b7f",
        "mop-rights-consumers-amendment-2022": "a1442025a0f71d9ee328ff251a4147da150658d5ebbc8cf1d3d434b7a04eba48",
        "mop-rights-consumers-amendment-2023": "27e2b78950aba1e43d0bdf6940ffd9acbf9afd6778ac2cb8f1420ca590ad7b26",
        "mop-rights-consumers-amendment-2024": "98b7ad109a12b59815ad974f290bd9b106f5faf3fb98b9eafe0068bc99a20314",
    }
    assert {key: records[key].file_sha256 for key in baseline_hashes} == baseline_hashes
    assert records["mop-green-energy-open-access-amendment-2023-1"].amendment_of == ["mop-green-energy-open-access-2022"]
    assert records["mop-green-energy-open-access-amendment-2023-2"].amendment_of == ["mop-green-energy-open-access-2022"]
    assert records["cea-connectivity-draft-2026"].document_status.value == "draft_proposal"
    assert records["cea-connectivity-draft-2026"].effective_date is None
    assert records["cea-safety-amendment-2026"].document_status.value == "future_effective"
    assert records["cea-safety-amendment-2026"].effective_date.isoformat() == "2027-04-01"


def test_kerc_2025_gazette_listing_is_not_misrepresented_as_acquired_or_effective():
    repo_root = Path(__file__).resolve().parents[2]
    registry = RegulatoryRegistry.model_validate_json(
        (repo_root / "data/regulatory/registry/documents.json").read_text(encoding="utf-8")
    )
    record = next(item for item in registry.documents if item.document_id == "kerc-open-access-2025-candidate")
    assert record.gazette_reference == "Karnataka Gazette No. 200, Part III"
    assert record.gazette_date.isoformat() == "2025-03-26"
    assert record.publication_date == record.gazette_date
    assert record.effective_date is None
    assert record.document_status.value == "status_unverified"
    assert record.acquisition_status.value == "not_acquired"
    assert record.file_path is None and record.file_sha256 is None and record.page_count is None
    assert "TLS certificate validation" in record.verification_notes


def test_required_source_metadata_rejects_blank_and_missing_values():
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(official_source_url=" ")]))
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(source_status_basis="  ")]))
    missing = _record()
    missing.pop("attribution_or_license")
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([missing]))


def test_invalid_dates_and_future_effective_status_are_rejected():
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(gazette_date="2026-02-30")]))
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(document_status="future_effective", effective_date=date.today().isoformat())]))
    future = date.today() + timedelta(days=10)
    valid = _record(document_status="future_effective", effective_date=future.isoformat())
    RegulatoryRegistry.model_validate(_registry([valid]))


def test_superseded_record_requires_a_valid_successor():
    old = _record("old", document_status="superseded", superseded_by=["new"])
    new = _record("new")
    RegulatoryRegistry.model_validate(_registry([old, new]))
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record("old", document_status="superseded")]))


def test_amendment_relationships_must_resolve():
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(amendment_of=["missing"])]))
    principal = _record("principal")
    amendment = _record("amendment", document_type="amendment", amendment_of=["principal"])
    RegulatoryRegistry.model_validate(_registry([principal, amendment]))


def test_duplicate_acquired_hashes_are_rejected():
    digest = "a" * 64
    common = dict(acquisition_status="acquired", extraction_status="text_available", retrieval_date=date.today().isoformat(), file_path="source_pdfs/x.pdf", file_sha256=digest, page_count=1, document_language="English")
    with pytest.raises(ValidationError, match="duplicate acquired PDF hash"):
        RegulatoryRegistry.model_validate(_registry([_record("a", **common), _record("b", **common)]))


def test_sha256_is_reproducible_and_streamed(tmp_path: Path):
    data = b"regulatory-pdf-content" * 1000
    path = tmp_path / "payload.bin"
    path.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()
    assert sha256_file(path, chunk_size=37) == expected
    assert sha256_file(path, chunk_size=1024) == expected


def test_missing_pdf_and_metadata_mismatches_are_reported(tmp_path: Path):
    digest = "a" * 64
    record = _record("missing", acquisition_status="acquired", extraction_status="text_available", retrieval_date=date.today().isoformat(), file_path="source_pdfs/missing.pdf", file_sha256=digest, page_count=1, document_language="English")
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(json.dumps(_registry([record])), encoding="utf-8")
    errors = verify_registry(registry_path, tmp_path)
    assert any("missing or resolves outside corpus" in error for error in errors)


def test_pdf_hash_page_count_and_text_metadata_are_checked(tmp_path: Path):
    corpus = tmp_path / "corpus"
    pdf_dir = corpus / "source_pdfs"
    pdf_dir.mkdir(parents=True)
    pdf_path = pdf_dir / "blank.pdf"
    _make_pdf(pdf_path)
    record = _record(
        "blank",
        acquisition_status="acquired",
        extraction_status="no_text",
        retrieval_date=date.today().isoformat(),
        file_path="source_pdfs/blank.pdf",
        file_sha256=sha256_file(pdf_path),
        page_count=len(PdfReader(str(pdf_path)).pages),
        document_language="English",
    )
    registry_path = tmp_path / "registry.json"
    registry_path.write_text(json.dumps(_registry([record])), encoding="utf-8")
    assert verify_registry(registry_path, corpus) == []
    record["page_count"] = 2
    registry_path.write_text(json.dumps(_registry([record])), encoding="utf-8")
    assert any("page count mismatch" in error for error in verify_registry(registry_path, corpus))


def test_registered_paths_cannot_escape_corpus(tmp_path: Path):
    record = _record("escape", acquisition_status="acquired", extraction_status="text_available", retrieval_date=date.today().isoformat(), file_path="source_pdfs/../../outside.pdf", file_sha256="a" * 64, page_count=1, document_language="English")
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([record]))


def test_future_dates_cannot_be_mislabeled_current():
    future = date.today() + timedelta(days=1)
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(document_status="current_effective", effective_date=future.isoformat())]))


def test_original_source_filename_and_source_verification_metadata_validate():
    valid = _record(
        original_filename="notice.pdf",
        source_verification_status="verified_official_source",
    )
    parsed = RegulatoryRegistry.model_validate(_registry([valid]))
    assert parsed.documents[0].original_filename == "notice.pdf"
    with pytest.raises(ValidationError):
        RegulatoryRegistry.model_validate(_registry([_record(original_filename="   ")]))
