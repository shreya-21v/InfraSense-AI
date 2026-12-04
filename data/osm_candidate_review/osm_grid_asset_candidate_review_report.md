# OSM Grid Asset Candidate Review Dataset

Generated: `2026-11-12T11:10:56+00:00`

## Scope and safety

This is a review-only dataset extracted from stored facility assessment snapshots. It is separate from the Grid Asset Registry. No rows were inserted into `grid_assets`, `grid_asset_observations`, or the CEA observations table. Every candidate is assigned the review-workflow status `pending_review`; this is not an official verification status. OSM mapping does not establish that an asset is authoritative, electrically connected, available, or suitable for a proposed facility.

Candidate identity is the composite `(OSM element type, OSM ID)`. A node and a way with the same numeric ID would remain separate. No records were merged by name or coordinates. Repeated sightings are grouped into one candidate row while every source observation and its snapshot reference is retained in `observations_json`.

## Snapshot inventory

| Assessment snapshot ID | Assessment created | Stored feature records | Substation/transformer sightings | Source | Source URL | Snapshot retrieval timestamp |
|---|---|---:|---:|---|---|---|
| `6607a874-f8d6-422f-87e5-f55d2a594f3e` | 2026-10-27 13:48:29.629244 | 0 | 0 | OpenStreetMap via Overpass API | https://overpass-api.de/api/interpreter | 2026-10-27T13:47:53.990169+00:00 |
| `0034bc39-4960-47db-a63f-933885f62b1e` | 2026-10-27 13:49:12.599494 | 0 | 0 | OpenStreetMap via Overpass API | https://overpass-api.de/api/interpreter | 2026-10-27T13:48:37.170918+00:00 |
| `d902dacb-cf69-409b-ac8d-253ae33c4fde` | 2026-10-29 01:24:04.367132 | 558 | 296 | OpenStreetMap via Overpass API | https://overpass-api.de/api/interpreter | 2026-10-29T01:23:34.844530+00:00 |
| `f5e682f9-c1f7-45d3-8824-91c768b256fa` | 2026-10-30 14:23:30.638074 | 528 | 216 | OpenStreetMap via Overpass API | https://overpass.openstreetmap.fr/api/interpreter | 2026-10-30T14:23:27.137122+00:00 |

The stored snapshots are not structurally identical: two have empty `features` arrays; the two populated payloads differ in top-level fields (`query_center` is present in both populated payloads, while `diagnostics` is present only in the later one). The extractor preserves the complete non-feature snapshot context with each sighting, so source metadata and quality summaries are not lost.

## Dataset counts

| Measure | Count |
|---|---:|
| Assessment snapshots inspected | 4 |
| All stored feature records inspected | 1086 |
| Substation/transformer source sightings | 512 |
| Distinct candidates by `(element type, OSM ID)` | 330 |
| Substation candidates | 220 |
| Transformer candidates | 110 |
| Candidates with at least one valid coordinate pair | 330 |
| Candidates with a non-empty name in at least one observation | 77 |
| Candidates with raw or parsed voltage in at least one observation | 69 |
| Incomplete candidates (missing name, voltage, or valid coordinates) | 283 |
| Repeated candidate sightings beyond each first sighting | 182 |
| Candidates observed in multiple snapshots | 182 |
| Exact duplicate source observations beyond first copy | 0 |
| Candidate rows with unusable OSM identity | 0 |
| Invalid-coordinate sightings | 0 |

Incomplete means at least one of name, voltage (raw or parsed), or a valid coordinate is missing across all observations for that candidate. Operator is preserved but is not required for this completeness count. Coordinates or other values that differ across snapshots are represented in the observation history; singular CSV fields are populated only when one value is unambiguous.

Assessment creation timestamps span `2026-10-27 13:48:29.629244` to `2026-10-30 14:23:30.638074`. Candidate observation retrieval timestamps span `2026-10-29T01:23:34.844530+00:00` to `2026-10-30T14:23:27.137122+00:00`. The snapshots do not provide a separate source-data vintage field; the OSM retrieval time is not a publication or verification date.

## Review-only data handling

- All candidate rows are `pending_review` because the inspected assessment snapshots contain no explicit human review decisions.
- No OSM candidate is promoted to an official verification status.
- Original OSM fields, raw tags, parsed voltage, quality flags, retrieval time, source URL, and complete snapshot context are retained under `observations_json` and related history columns.
- If source values vary across sightings, the individual values remain in the history; no source is silently selected as authoritative.
- Current database tables contain no dedicated candidate-review table. The extracted CSV and report are standalone review artifacts.

## UI feasibility (not implemented)

The existing Grid Analytics page already uses a filterable table pattern for registered assets, and the map explorer already handles OSM and registered assets as separate data inputs. A future review interface could reuse those table and popup styles in a clearly separate “OSM Candidate Review” view, loading only this candidate dataset and showing the observation history. It should keep review-only statuses distinct from registry verification, require an explicit human decision, and never write directly into `grid_assets` or promote candidates automatically. A data-serving path for the standalone review artifact would be needed before such a view can be wired into the app.

## Known limitations

- OSM is community-mapped data; tags and coordinates can be incomplete, outdated, or incorrect.
- The snapshots represent past assessment retrievals, not a current OSM query. No automatic refresh was performed.
- OSM `power=substation` or `power=transformer` tags do not verify asset ownership, voltage, operational status, transformation capacity, loading, spare capacity, or electrical connectivity.
- Transformer features are sparse in descriptive fields: absence of a name or voltage is preserved as missing.
- OSM `voltage` source tags are preserved verbatim. Parsed `voltage_kv` values are included only as they existed in the snapshot; no new voltage conversion was performed.
- Two snapshots contain no candidate features, and no explicit human review decisions were found in the stored assessment records.
- This dataset is not an official grid asset inventory and must not be used as evidence of grid feasibility.

## Validation and database integrity

- Candidate identity uniqueness: 330 output rows and 330 unique composite keys.
- Observation preservation: 512 candidate sightings linked to assessment snapshot references.
- Review status: 330 pending review; no auto-approved rows.
- Coordinate validity: every populated singular coordinate is range-checked; missing or invalid values are not synthesized.
- Database integrity check: `ok` before and after extraction.
- Database SHA-256 and assessment snapshot JSON digest were identical before and after artifact generation.
- Grid asset, grid observation, CEA observation, and assessment row counts were identical before and after extraction.

## Output files

- Candidate CSV: `data/osm_candidate_review/osm_grid_asset_candidates.csv`
- This report: `data/osm_candidate_review/osm_grid_asset_candidate_review_report.md`
