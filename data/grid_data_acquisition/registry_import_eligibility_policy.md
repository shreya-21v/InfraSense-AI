# Grid Registry Import Eligibility and Evidence Policy

**Status:** Proposed review policy for future human-approved ingestion. It does not authorize import or change existing verification enums.

## Separate three questions

Every candidate must be assessed independently for:

1. **Identity:** Is this source record demonstrably about the same physical asset?
2. **Location:** Does an authoritative source independently provide or corroborate this asset's physical location, and what coordinate type/accuracy does it establish?
3. **Asset facts:** Which category, voltage, owner, capacity and status fields does the cited evidence actually support?

A positive answer to one does not answer the others. A directory name match is identity evidence only. A map point does not by itself prove voltage, ownership, commissioning or current operation.

## Evidence outcomes

| Investigation result | Minimum evidence | Registry treatment |
|---|---|---|
| Identity corroborated | Explicit identifier match, or sufficiently specific name plus contextual source evidence reviewed by a human. Similar name/proximity alone is insufficient. | May be considered for normalization; retain every source observation and match rationale. |
| Coordinates independently corroborated | Coordinate/geometry explicitly published by a competent source and linked to the identified asset; record CRS, coordinate type, vintage, precision and source locator. | A point may populate normalized latitude/longitude only if the source represents an asset point. Store approximate or boundary geometries separately; do not invent a centroid. |
| Approximate coordinates | Source explicitly describes a tentative/proposed/approximate point or only gives locality/map depiction. | Keep in observation/review data with its approximate type; do not label exact/verified location or use for asset proximity screening as a verified point. |
| Community-mapped coordinates | OSM or another community mapping source, without independent coordinate evidence. | Preserve as community-mapped observation; use existing community_mapped_unverified status. Never auto-promote. |
| Conflicting evidence | Credible source observations disagree on identity, location, voltage, ownership, category or status. | Preserve both; use existing conflicting_records status where applicable; hold from automatic normalization until reviewer resolution. |
| Insufficient evidence / missing fields | Source lacks an essential identity or location fact, or extraction is ambiguous. | Keep observation unlinked or pending; use existing missing_information / pending_verification status as appropriate. Do not substitute inferred values. |

## Existing registry verification values

Reuse the project's current statuses; do not create an application status in this documentation step:

- verified_official
- authorized_unverified
- community_mapped_unverified
- pending_verification
- conflicting_records
- missing_information

### When each status is permitted

- **verified_official:** Use only when authoritative evidence supports the normalized record identity and the critical attributes represented by that record, including its normalized location when present. The application stores verification status at record level; field-level evidence belongs in source observations and quality notes, not in an implied per-field status. An official directory that only names a station is not enough to label a record with community-derived coordinates verified_official.
- **authorized_unverified:** The record was obtained through a documented authorized route from a recognized custodian, but independent validation or required fields remain incomplete. Store the permission/provenance basis.
- **community_mapped_unverified:** Community-provided record, including OSM, without independent evidence for the relevant fields. Multiple snapshots of the same OSM feature are observation history, not independent verification.
- **pending_verification:** Review is incomplete or evidence is awaiting a decision.
- **conflicting_records:** Two or more source assertions materially conflict. Do not silently select one.
- **missing_information:** Essential facts are absent or not determinable from the available source.

## Import gates

A future record is eligible for a controlled registry review only when:

1. The source is lawfully/publicly accessible or the required written authorization is recorded.
2. Original file/document and URL, title, publication/data-vintage date, retrieval timestamp and evidence locator are preserved.
3. Parsing is reviewable and source values/units/status wording are retained without lossy conversion.
4. Asset identity and category are specific enough for a human to judge; project-level, pooled, aggregate or ambiguous rows remain unlinked.
5. Coordinates, if supplied, have an explicit type and CRS or are flagged unresolved. Invalid/missing coordinates remain missing.
6. Transformer MVA is accepted only for explicit individual transformer nameplate ratings. Station-level transformation capacity, planned additions, tested/commissioned totals, bay margin, loading and spare capacity remain separate concepts.
7. Planned, under-construction, tested, commissioned and operational states remain distinct.
8. Owner is populated only when the source explicitly supports ownership; executing agency is not substituted.
9. No automatic match occurs solely on name or distance. Conflicts and duplicate identity candidates are shown to a reviewer.
10. Dry-run and a single transaction-bound commit are used; duplicate imports are idempotent and historical source revisions remain as separate observations.

## Explicit exclusion / hold rules

- OSM-only records cannot receive verified_official.
- Identity-only matches cannot populate authoritative coordinates or other unverified fields.
- Boundary corners, site peripheries, tentative RE pooling station coordinates and proposed locations are not asset points.
- A station directory or system-level report without asset-specific location is not a geospatial grid asset.
- An ambiguous PDF/OCR row, non-specific project entry, aggregate capacity, or unclear MW/MVA value is held/rejected from normalized asset insertion.
- Regional CEA statistics are not individual assets.
- No source in this process establishes spare capacity, electrical connectivity, site-specific availability or connection approval.

## Review record

For each decision retain reviewer identity/role, review timestamp, source row/page/feature, matching rationale, independently established fields, unresolved fields, evidence links, chosen status and any reason for rejection/hold. Re-review when a source revises its record or new conflicting evidence arrives.
