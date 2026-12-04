"""Read-only validation for the versioned Phase 9.0 PDF registry."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from pypdf import PdfReader
from pydantic import ValidationError

from app.schemas.regulatory_registry import AcquisitionStatus, ExtractionStatus, RegulatoryRegistry


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def verify_registry(registry_path: Path, corpus_root: Path) -> list[str]:
    """Validate registry metadata and acquired files without writing anything."""
    errors: list[str] = []
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
        registry = RegulatoryRegistry.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        return [f"Registry validation failed: {exc}"]

    corpus_root = corpus_root.resolve()
    for document in registry.documents:
        if document.acquisition_status != AcquisitionStatus.ACQUIRED:
            continue
        relative = Path(document.file_path or "")
        path = corpus_root / relative
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(corpus_root)
        except (OSError, ValueError):
            errors.append(f"{document.document_id}: PDF is missing or resolves outside corpus: {relative}")
            continue
        if not resolved.is_file():
            errors.append(f"{document.document_id}: registered PDF path is not a file")
            continue
        actual_hash = sha256_file(resolved)
        if actual_hash != document.file_sha256:
            errors.append(f"{document.document_id}: SHA-256 mismatch (registered {document.file_sha256}, actual {actual_hash})")
        try:
            reader = PdfReader(str(resolved), strict=True)
            if len(reader.pages) != document.page_count:
                errors.append(f"{document.document_id}: page count mismatch (registered {document.page_count}, actual {len(reader.pages)})")
            has_text = False
            for page in reader.pages:
                if (page.extract_text() or "").strip():
                    has_text = True
                    break
            actual_extraction = ExtractionStatus.TEXT_AVAILABLE if has_text else ExtractionStatus.NO_TEXT
            if actual_extraction != document.extraction_status:
                errors.append(
                    f"{document.document_id}: extraction status mismatch (registered {document.extraction_status.value}, actual {actual_extraction.value})"
                )
        except Exception as exc:  # pypdf reports malformed/encrypted PDFs with several exception types
            errors.append(f"{document.document_id}: PDF verification failed: {type(exc).__name__}: {exc}")
    return errors


def main(argv: list[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=repo_root / "data/regulatory/registry/documents.json")
    parser.add_argument("--corpus-root", type=Path, default=repo_root / "data/regulatory")
    args = parser.parse_args(argv)
    errors = verify_registry(args.registry, args.corpus_root)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"valid": True, "registry": str(args.registry), "documents_checked": "all acquired records"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
