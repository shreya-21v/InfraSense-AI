# Grid Asset Source Onboarding Specification

**Status:** Proposed acquisition specification; documentation only. It does not change the SQLAlchemy schema or authorize ingestion.

## Design principles

1. Preserve every source record as an immutable, attributable observation before reconciliation.
2. Keep a normalized grid asset separate from source-specific observations. One normalized asset may have several observations; one unresolved source observation may remain unlinked.
3. Never merge on name similarity or distance alone. A human reconciliation decision must record the evidence and reviewer.
4. Missing source values remain null/absent. Do not fill coordinates, owner, voltage, status or capacity from inference.
5. Preserve source wording and original units alongside normalized values.
6. Coordinate provenance is field-level: station point, surveyed point, approximate point, site centroid, boundary corner, tentative planning coordinate, or unknown.
7. Do not equate nameplate rating, aggregate transformation capacity, commissioned additions, actual loading, bay margin, or spare capacity.

## Observation record

One record per source feature / row / document assertion:

| Field | Requiredness and meaning |
|---|---|
| observation_id | Internal immutable identifier. |
| source_organization | Exact custodian/provider name (e.g., CTUIL, KPTCL, KSRSAC, NITI Aayog/ISRO-SAC, OpenStreetMap). |
| source_dataset_or_document | Exact dataset/report title, file name, sheet/table/page or feature layer. |
| source_asset_identifier | Source ID as published; null if absent. Do not synthesize a provider ID. |
| source_asset_name | Original source name/label, preserved verbatim. |
| source_asset_category | Original classification and separately normalized category, e.g. substation, transformer, transmission line, feeder, other/unknown. |
| source_url_or_reference | Exact URL, document reference, page/table and retrieval route. |
| source_publication_date | Date stated by source; null if not stated. |
| source_data_vintage | Reporting/as-of date, distinct from publication date. |
| retrieved_at | UTC timestamp for retrieval/import. |
| raw_source_values | All source fields/tags and row text in a lossless structured snapshot; preserve original units and nulls. |
| geometry_or_coordinates | Original geometry/coordinate values. Retain point, line, polygon, boundary corners and coordinate text as supplied; do not silently reduce geometry. |
| coordinate_crs | Exact declared CRS / datum / projection; null if not stated. Never infer CRS from familiar-looking values. |
| coordinate_type | Controlled descriptive value from the source or reviewer; preserve the source's own terminology too. |
| coordinate_precision_or_accuracy | Only a stated precision/accuracy; null if unavailable. Decimal places are not positional accuracy. |
| voltage_original | Original voltage text and unit; normalized voltage only when unambiguous. Preserve multiple voltage levels. |
| capacity_original | Original value, unit, label and scope (asset/equipment/station/system/project). Null if absent or ambiguous. |
| capacity_interpretation | For example individual transformer nameplate, station transformation capacity, capacity addition, tested/commissioned capacity, or unknown. Never calculate spare capacity. |
| operator_or_owner | Preserve as separately labeled source fields. Executing agency is not automatically owner. |
| status_original | Exact project/operational status text and source date. |
| verification_status | Use the application's existing statuses only after review; source type alone never grants official verification. |
| quality_notes | Parser issues, contradictions, missing fields, source caveats and human-review notes. |
| evidence_reference | Stable evidence locator: page/table/row, feature ID, file checksum or equivalent where available. |
| review_decision | Reviewer, timestamp, outcome and evidence for link / no-link / conflict decision. |

## Normalized asset record

A normalized asset should contain only attributes supported by one or more linked observations and a recorded reconciliation decision:

- Internal asset ID.
- Optional external asset ID only when the source supplies a stable identifier.
- Name and category with linked supporting observations.
- State, district, city and owner/utility only when supported by source evidence.
- Latitude/longitude only for a defensible asset point. Keep approximate/boundary geometries in the observation until reviewed; do not substitute a centroid.
- Voltage level(s) with source lineage.
- Transformer nameplate MVA only when the source explicitly identifies an individual transformer and rating.
- Operational/project status with as-of date and source lineage.
- Provider, original URL/document, publication/data-vintage date, retrieval timestamp, verification status and quality notes.

The current registry model already separates GridAsset and GridAssetObservation and supports provenance/raw source values. Its normalized location fields do not by themselves express CRS, geometry type, or coordinate quality. Before importing coordinate-bearing source data that needs those distinctions, decide whether an additive observation-level schema extension is required; do not discard these properties to fit the present asset point fields.

## Intake workflow

1. Preserve the source file unchanged; record retrieval time, URL, title, file hash, and any access terms.
2. Create an extraction manifest with source row/page/feature locator, original values, parser version and validation outcome.
3. Classify source records as asset-specific, project-level, aggregate, or unknown before normalization.
4. Validate units, dates, coordinate ranges and CRS only against documented source semantics. Range checks do not verify location.
5. Store accepted source assertions as observations; retain rejects and ambiguous rows in a human-review report, not as normalized assets.
6. Reconcile with an explicit reviewer decision. Keep unresolved source observations unlinked; keep conflicts visible rather than choosing a winner.
7. Use dry-run, then a transactionally controlled explicit commit only after a human review. Preserve earlier observations on re-import or source revision.
8. Publish or redistribute only after source terms explicitly permit it.

## Identity and duplicate handling

The import identity is source-specific: organization + dataset/document vintage + source identifier, or a stable source-row/feature reference when no asset identifier exists. Exact repeated ingestion of the same source assertion should be idempotent. A later publication or changed source row is a new observation. Similar station names, coordinates, voltage or owner do not prove identity. Conflicting observations are retained and marked for reconciliation.
