"""Build offline page-text and hierarchical clause artifacts for acquired PDFs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.services.regulatory_extraction import build_corpus


def main(argv: list[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=repo_root / "data/regulatory/registry/documents.json")
    parser.add_argument("--corpus-root", type=Path, default=repo_root / "data/regulatory")
    parser.add_argument("--output-root", type=Path, default=repo_root / "data/regulatory/extracted")
    args = parser.parse_args(argv)
    try:
        result = build_corpus(args.registry, args.corpus_root, args.output_root)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1
    failed = sum(record["extraction_status"] == "failed" for record in result["documents"])
    print(json.dumps({
        "ok": failed == 0,
        "acquired_pdf_count": result["acquired_pdf_count"],
        "extraction_failures": failed,
        "manifest": str(args.output_root / "manifest.json"),
    }, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
