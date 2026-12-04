# InfraSense AI regulatory document corpus — Phase 9.0

Verification snapshot: **2026-11-23**. This is a small research corpus, not an exhaustive inventory of Indian electricity law and not a legal opinion. No statutory thresholds or applicability logic are encoded in this phase.

## Directory layout

- `source_pdfs/`: preserved source files as acquired; never overwritten in place.
- `registry/documents.json`: versioned document records, including not-acquired items and unresolved status.
- `manifests/source_inventory.md`: concise source audit and acquisition gaps.
- `verification_notes/`: this process note.

## Reproduce the offline verification

From the repository root, with the existing backend virtual environment:

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m app.cli.verify_regulatory_registry
Pop-Location
```

Or from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.cli.verify_regulatory_registry
```

The verifier only reads the registry and source PDFs. It validates schema and document relationships, rejects duplicate acquired hashes, checks that every acquired path stays inside `data/regulatory/`, computes SHA-256 in 1 MiB streaming blocks, checks PDF readability and page count, and confirms whether text exists. It does not download, OCR, alter files, start the application, access the database, or determine legal status beyond the recorded verification snapshot.

## Versioning and amendment rules

Each principal regulation and amendment is a separate immutable registry record. Amendment records link to the known principal through `amendment_of`; amendment links do not imply that the principal PDF is a complete consolidated version. No source file is silently replaced. SHA-256 identifies the exact acquired bytes. A new version should receive a new file name and registry record; prior records and files remain intact.

`current_effective` is used only where an official current register or the source's commencement clause and Gazette date support that specific document's effect. `future_effective` requires a future date and is not current law. `status_unverified` means the collection has not established the document's current status or a complete amendment chain. `superseded` and `repealed` are reserved for a verified successor/repeal relationship. A principal-plus-amendments set is not labeled consolidated unless an official consolidated text was obtained and checked.

Gazette publication date, notification/publication date and effective date are stored separately. Where an amendment has staged commencement or a date appointed by a separate Commission notification, the registry leaves the single `effective_date` unset and explains the limitation.

## Acquisition and source limitations

The source inventory lists each acquired PDF's official URL, hash, page count and extraction result. Records without a local PDF are marked `not_acquired`; an official listing URL is not treated as a downloaded document. The original Ministry webform URL for the Electricity (Rights of Consumers) Rules, 2020 returned a Ministry 404. The principal text was later acquired from an official Ministry static PDF endpoint, verified as G.S.R. 818(E), dated 2020-12-31, with a local 10-page count and SHA-256. An existing PIB-hosted file originally named as that principal regulation was inspected and found to be a general Electricity Act rules compilation; it is retained, correctly relabeled, and not used as a substitute.

Official government documents are reproduced for research and educational traceability with publisher attribution. Specific reuse/licensing terms were not independently established; source attribution and the original PDFs must be retained.

The Karnataka official Gazette portal is identified, but the relevant KERC Electricity Supply Code and Green Energy Open Access notification chain could not be verified and acquired from accessible official sources. They remain unacquired and status-unverified. MERC/GERC and CEA documents outside the downloaded corpus also remain gaps. No secondary summary is promoted to legal authority.

The official Karnataka e-Gazette listing identifies the KERC (Terms and Conditions for Open Access) Regulations, 2025 as Gazette No. 200, Part III, dated 2025-03-26. An official Ministry of Power listing provides its direct KERC PDF URL. The KERC host failed normal TLS certificate validation during this acquisition attempt. The registry records the Gazette listing as publication metadata only; it does not claim a downloaded PDF, text verification, effective date, amendment chain or current legal status. TLS checks were not bypassed.

This corpus does not resolve litigation, amendments not acquired, provision-specific commencement, jurisdictional applicability or the relationship between central and state rules. A human legal/utility review is required before any future feature presents a regulatory requirement.


## Phase 9.3 source verification update

On 2026-11-23, the CERC IEGC 2023 principal Gazette was fetched from its official CERC URL using ordinary TLS validation, then locally checked as a valid 185-page PDF and registered with its SHA-256. No existing PDF was overwritten. The Gazette’s early Hindi pages contain legacy-font text; this acquisition update does not regenerate, replace, or promote any Phase 9.1 extraction artifacts.

The official CERC current-regulations page identifies the 2023 principal and its 2024 First Amendment. A draft IEGC Second Amendment 2026 is listed as a draft proposal, not as a notified amendment. The principal and amendment remain separate records; no consolidated IEGC is claimed.

The official Karnataka e-Gazette homepage responded over HTTPS, but the target KERC documents were not downloaded in this pass. The KERC host failed normal TLS certificate validation and was not accessed with validation disabled. The official e-Gazette target content/listing was not independently established for the KERC 2004 Supply Code amendment chain or KERC GEOA notifications/orders, so those remain not acquired and status unverified.

The Consumer Rights 2020 principal was also acquired from the official Ministry static PDF endpoint as `mop-electricity-rights-consumers-rules-2020-official.pdf` (original filename `c24f6da0d598adc855087195fd462e4d.pdf`), SHA-256 `e4bab2817cd85d05a5d8431a81d5e5f4a1ecff8bac7934cbb9fa2de2bfc1c091`, 10 pages. It remains separate from the amendments; no consolidated current text is claimed.

The Consumer Rights 2021 amendment was acquired as a separate record linked to the 2020 principal. Original source filename on the government mirror: `Rights of Consumers (Amendment 1) 2021.pdf`. The Gazette PDF identifies G.S.R. 448(E), notification 2021-06-28, and effectiveness on Gazette publication; the issue is dated 2021-06-29. The primary e-Gazette URL could not be fetched, so the source file was obtained from an official Government of Goa electricity-sector mirror. The canonical Gazette URL and acquisition mirror are both retained in the registry. A Ministry-hosted candidate with blank notification/date fields was rejected. The record remains status_unverified because the complete present amendment chain is not consolidated here.

The India Code page identifies an amended Electricity Act PDF “As on the 1st June, 2026”; retrieval timed out. No local copy is claimed. This date is consistent with the official Jan Vishwas Act and commencement notification evidence, but this corpus does not verify a current consolidated Electricity Act document.
