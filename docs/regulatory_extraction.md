# Phase 9.1 Regulatory PDF extraction

## Scope and use

The offline extractor operates only on registry records marked `acquired`. It verifies each source PDF's registered SHA-256 and page count before extraction, uses installed `pypdf`, and never downloads or edits source PDFs. It does not consolidate amendments, decide applicability, or establish compliance.

Run from `backend/` with the project virtual environment:

```powershell
..\.venv\Scripts\python.exe -m app.cli.extract_regulatory_documents
```

Optional `--registry`, `--corpus-root`, and `--output-root` arguments support isolated runs. The command writes deterministic UTF-8 JSON artifacts to `data/regulatory/extracted/`.

## Artifact layout

- `documents/{document_id}.json`: registry provenance, each extracted source page, quality warnings, extraction digest, clause units and retrieval eligibility.
- `clauses/{document_id}.json`: the same document's traceable structural units without replacing the source document artifact.
- `manifest.json`: one row for every registry record. Unacquired records remain `not_assessed`; no text is fabricated for them.

Page numbers are one-based PDF page positions. Each page has verbatim `pypdf` text and a SHA-256. Clause units have deterministic IDs, document IDs, type, clause number, parent ID, exact assembled extracted text, page start/end, confidence/status, content SHA-256 and parsing warnings. Text without a confident marker is preserved in a low-confidence `unstructured_page_text` unit. A page with no text is represented in `pages` and flagged; the extractor does not silently drop it.

## Structure recognition and quality

The parser recognizes common English forms for Parts, Chapters, Regulations/Rules/Sections, numbered clauses and dotted subclauses, parenthesized numeric/letter/roman items, provisos, explanations, schedules and annexures. It uses anchored line patterns and parent context for roman items. This is heuristic, not a legal grammar; ambiguous content stays unstructured and detected units retain confidence and warnings. It does not use arbitrary fixed-size chunks.

Extraction validation checks contiguous page references, page/unit hashes, source digest format, unique unit IDs, resolvable parent IDs and valid page ranges. Warnings detect empty pages, extraction exceptions, replacement characters, suspicious legacy-font text, control characters and duplicate extracted text. Legacy-font detection is a conservative heuristic and may flag source text that is technically extractable but not reliably readable. OCR is not run.

## Retrieval eligibility

Eligibility is a technical screening for later retrieval, not a legal determination. The states are `retrieval_ready`, `amendment_only`, `source_status_unverified`, `principal_missing`, `future_effective`, `draft_only`, `superseded`, `extraction_incomplete`, and `not_assessed`. Only registry status, local parent acquisition, and extraction quality feed this label. A `retrieval_ready` source is still not evidence of facility applicability or compliance. Amendment PDFs remain standalone, with amendment relationships preserved; no parent text is rewritten.

The current acquired corpus has incomplete Karnataka source coverage. The 2025 KERC Open Access Gazette entry is metadata-only and not acquired. No legal screening should be inferred from these artifacts.

## Phase 9.1.1 language and hierarchy corrections

`manifests/page_language_ranges.json` stores audited inclusive, one-based page language ranges for the five bilingual CERC Gazette documents. Hindi legacy-font pages remain in each document artifact with `legacy_font_unreliable` status and are not sent through the English clause parser. Clean English pages produce `clauses/en/{document_id}.json`; their `page_start`, `page_end`, and `source_page_numbers` retain original PDF numbering. No translation or legal equivalence is claimed. Pages without registered language evidence are labeled `und` / `unclassified` and are not English search candidates.

The parser excludes Gazette `PART ...—Section ...` mastheads from the statutory hierarchy while retaining the line in page text. It recognizes only explicit uppercase schedule headings. Section/rule/regulation markers whose suffix begins with citation language (for example, `of ...`, `read with`, `pursuant to`, or `in exercise of`) are retained as ordinary clause text. Roman/letter labels use surrounding item and local sequence context; unresolved overlaps become low-confidence `ambiguous_item` units with no parent.

The PIB Electricity Act rules compilation remains a mixed-source compilation and is explicitly `excluded_mixed_compilation` from active clause retrieval. Repeated text is retained. Its prior duplicate-text warning list is carried forward in `historical_extraction_warnings`; it is not interpreted as a reason to remove statutory text.

## Phase 9.2 exploratory clause discovery

`GET /api/regulatory/discovery/status` reports local corpus coverage and `GET /api/regulatory/search?query=...&limit=20` performs deterministic, offline clause search. Query length is limited to 500 characters and the result limit to 50. The search is read-only: it does not access the application database, download documents, extract PDFs, build indexes at startup, or modify source or extraction files.

Search is case-insensitive and token based. Every distinct query term must occur in a clause; contiguous query-token matches rank first, then term frequency is used, with document ID and stable clause ID breaking ties. Results preserve clause IDs, exact extracted text for excerpt generation, original one-based page references, registry identity, source status and source PDF hash. Excerpts are clipped for display only; source artifacts are not changed. This is deterministic text matching, not semantic search or legal interpretation.

A document is searched only when every gate passes: it is acquired; its registry status is `current_effective`; the extraction manifest says `complete` and `retrieval_ready`; source PDF hash and page count match the registry; the saved document artifact passes its extraction integrity checks; the language-specific artifact is English with `clean_text_verified`; and `candidate_for_active_clause_retrieval` is explicitly true with no exclusion flag. Amendment instruments, unresolved amendment chains, expired/superseded records, unverified source status, incomplete extraction, non-English/unclassified material, and `excluded_mixed_compilation` are not returned. These checks never promote or alter an eligibility decision.

### Current coverage

The current registry has 31 document records and 13 acquired PDFs. No document currently passes all Phase 9.2 search gates, so searches return an explicit `no_eligible_documents` response and zero clauses. Current manifest states are 18 `not_assessed`, 5 `extraction_incomplete`, 3 `source_status_unverified`, 3 `principal_missing`, 1 `amendment_only`, and 1 `excluded_mixed_compilation`. Specifically, the KERC Electricity Supply Code, 2004, KERC Green Energy Open Access Regulations, 2023, CERC IEGC principal regulation, and Electricity Act, 2003 are not acquired; the CERC GNA principal has incomplete extraction; and the Consumer Rights amendment instruments do not have an acquired principal in this corpus. The mixed PIB compilation is never searched, and CERC amendment texts are not silently treated as consolidated principal regulations. Karnataka supply and open-access requirements cannot currently be discovered from this corpus. This corpus is not comprehensive Indian regulatory coverage.

### Adding a verified source for later discovery

Use the offline acquisition and registry verification workflow to acquire an authentic official PDF, record its provenance and amendment relationships, and verify its hash and page count. Run the registry verifier and offline extractor explicitly. Review source current-status and the complete amendment chain independently. Only the existing extraction/source review process may mark an artifact retrieval-ready and set its active-candidate flag; do not edit a flag merely to make a source searchable. Preserve principal regulations and amendments as separate source instruments. Re-run registry, extraction, search eligibility, and API tests after a verified corpus change. No network access or extraction is performed by the search endpoint.

Every result is labeled **“Exploratory document discovery — not a legal applicability determination.”** A match does not establish that a clause applies to a facility, that a facility complies, or that any utility/regulatory approval is required or granted. Users must review the original official source, effective/amendment status, jurisdiction, and applicability with the issuing authority or a qualified professional.
