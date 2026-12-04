# Data Dictionary — InfraSense AI

Canonical units used internally: **MWh** (energy), **MW** (power), **hours**, **metres** (distance), **kV** (voltage when parseable).

## Facilities

| Field | Type | Required | Notes |
|---|---|---|---|
| id | UUID string | yes (assigned) | Primary key |
| name | string | yes | 1–200 chars |
| facility_type | enum | yes | See facility types |
| industrial_sector | string | no | Free text |
| country | string | no | Default India in UI, not forced |
| state | string | no | Used only as display / Atlas state slug hint |
| city | string | no | |
| address | string | no | |
| latitude | float | yes | −90 to 90 |
| longitude | float | yes | −180 to 180 |
| area_value | float | no | Must be > 0 if set |
| area_unit | enum | no | sqm, sqft, acre, hectare |
| number_of_machines | int | no | ≥ 0 |
| operating_hours_per_day | float | no | 0–24 |
| operating_days_per_month | float | no | 0–31 |
| production_quantity | float | no | Monthly; > 0 if set |
| production_unit | string | no | Unknown units are rejected, not guessed |
| known_monthly_energy | float | no | ≥ 0 |
| known_monthly_energy_unit | enum | no | kWh, MWh, GWh |
| monthly_energy_classification | enum | no | measured, estimated, user_provided |
| known_annual_energy | float | no | ≥ 0 |
| known_annual_energy_unit | enum | no | kWh, MWh, GWh |
| annual_energy_classification | enum | no | measured, estimated, user_provided |
| known_peak_power | float | no | ≥ 0 |
| known_peak_power_unit | enum | no | kW, MW |
| user_sec_value | float | no | User-supplied SEC; **not** an official benchmark |
| user_sec_basis | enum | no | per_unit, per_1000_units |
| user_sec_energy_unit | enum | no | kWh, MWh, GWh |
| created_at / updated_at | datetime UTC | yes | |

## Assessments

| Field | Type | Notes |
|---|---|---|
| id | UUID | |
| facility_id | UUID FK | |
| created_at | datetime UTC | |
| search_radius_m | int | Overpass around-radius |
| energy_result_json | JSON | Full energy provenance |
| screening_result_json | JSON | Rules + category |
| infrastructure_json | JSON | Features + source metadata |
| grid_context_json | JSON | Optional Atlas snapshot; classification official/unavailable |
| land_suitability_json | nullable JSON text | Phase 2 separate land indicators; nullable for older rows |
| grid_proximity_json | nullable JSON text | Phase 5 snapshot of registered grid proximity, source evidence, verification and screening limits; nullable for older rows |

The Phase 5 migration adds `grid_proximity_json` with `ALTER TABLE ... ADD COLUMN` only when absent. It does not rewrite existing assessments or any grid/CEA observations.

## Infrastructure feature (API)

| Field | Notes |
|---|---|
| osm_type / osm_id | Source identifiers |
| power_tag | OSM `power=*` |
| category | Normalized display category: substation, line, plant, transformer, or other; raw tag is retained separately |
| name | May be missing |
| voltage_raw | Original tag |
| voltage_kv | Parsed list or null |
| geometry_type | point, linestring, polygon, unknown |
| lat / lon | OSM node coordinate, or Overpass bounding-box center for ways and relations |
| distance_m | WGS84 straight-line geodesic to the OSM node coordinate for nodes, or straight-line geodesic distance to the Overpass bounding-box center for ways and relations; not a nearest-boundary, electrical-equipment, road, electrical-path, or connectivity measure |
| distance_basis | Identifies `osm_node_coordinate` or `overpass_bbox_center`; display wording is derived from the OSM element type and basis |
| distance_type | always `straight_line_geodesic` in Phase 1 |
| quality_flags | e.g. missing_name, missing_voltage, unparseable_voltage |
| retrieved_at | UTC application retrieval time, only after a usable upstream response |

## Infrastructure lookup response

| Field | Notes |
|---|---|
| lookup_status | `success`, `partial`, or `unavailable`; a successful empty response is distinct from an unavailable lookup |
| source_name / source_url | OpenStreetMap via the Overpass endpoint used |
| source_data_timestamp | OSM data timestamp only when supplied by the upstream response |
| search_radius_m / query_center | Lookup request context |
| nearest_by_category | Nearest feature with usable coordinates/distance for each supported category |
| diagnostics | Attempt and malformed-element details when applicable |

## Land suitability indicators (Phase 2)

Assessment JSON contains `land_suitability` with separate `land_use`, `road_proximity`, `flood_hazard`, and `terrain` indicators. Each indicator has a status (`evaluated`, `no_feature_found`, `data_unavailable`, `lookup_failed`, or `inconclusive`), message, method, optional value, source metadata, timestamps when available, and warnings.

- `land_use` is the raw mapped OSM `landuse`, `landcover`, and `natural` tags on generated areas containing the exact facility point. It does not establish a parcel boundary or permitted use.
- `road_proximity` gives the minimum straight-line distance from the point to selected OSM road way geometry within `road_search_radius_m` (default 5,000 m). It is not network distance, access, or proof of ingress.
- `flood_hazard` and `terrain` remain `data_unavailable` until suitable providers are configured.
- No overall land suitability score is calculated. Existing assessments without the JSON column are migrated with a nullable field and served as explicitly not recorded.

## Data classification values

`official` | `measured` | `user_provided` | `modelled` | `derived` | `estimated` | `demonstration` | `unavailable`

## Grid asset registry (Phase 3 Step 1)

### `grid_assets` normalized record

| Field | Type | Notes |
|---|---|---|
| id | UUID string | Internal registry identity; not an external utility identifier |
| external_asset_id | string, nullable | Provider-issued identifier, if supplied |
| name | string, nullable | Missing names stay null |
| category | enum | `substation`, `power_transformer`, `transmission_line`, `distribution_feeder`, `other_grid_asset` |
| state / district / city | string, nullable | Names as supplied/normalized; no inferred location |
| owner_utility | string, nullable | Utility/owner when the source identifies it |
| latitude / longitude | float, nullable pair | WGS84; both coordinates must be present together and within range |
| voltage_level | string, nullable | Raw descriptive level/ratio; not an assumed connection voltage |
| transformer_rating_mva | positive float, nullable | Transformer nameplate rating only. Not loading, spare capacity, or available capacity |
| operational_status | enum | `operational`, `under_construction`, `planned`, `retired`, `decommissioned`, `unknown` |
| source_provider / source_reference | string, nullable | Provider name and original URL/document reference |
| source_publication_date | datetime, nullable | Source vintage where known |
| imported_at | datetime | Registry record creation/import timestamp (UTC) |
| verification_status | enum | `verified_official`, `authorized_unverified`, `community_mapped_unverified`, `pending_verification`, `conflicting_records`, `missing_information` |
| data_quality_notes_json | JSON text | Missing, approximate, conflicting, or otherwise relevant quality notes |

### `grid_asset_observations` source evidence

Each observation stores a provider and external ID, source reference/vintage, retrieval timestamp, and provider-observed values separately from the normalized asset. `asset_id` is nullable so unmatched provider records can be held without name/coordinate-based auto-merging. Differing observations can coexist and the normalized record can be marked `conflicting_records`. `raw_record_json` is internal-only and excluded from API response schemas. Observation values are not an operational loading feed and are not used to calculate capacity.

Read API: `GET /api/grid/assets` supports `state`, `category`, `verification_status`, `limit`, and `offset`; `GET /api/grid/assets/{asset_id}` returns one asset and its safe observation summaries. No write/import endpoint or provider integration is part of this step.

### Grid infrastructure proximity screening (Phase 5)

`GET /api/grid/proximity?latitude=...&longitude=...&radius_km=...` measures WGS84 geodesic distance to coordinate-valid registered assets. The radius defaults to the single `GRID_ASSET_SEARCH_RADIUS_KM` setting (25 km) and is constrained to 1–100 km. Results group nearby records by their existing registry category, sort each group by distance, and preserve verification status, source observations, source references, observation dates, conflict indication, and quality notes. Assets with missing or invalid coordinates are not assigned distances. The classification labels are project screening bands, not engineering criteria.

`GET /api/grid/assets/summary` returns database-backed totals, substation and transformer counts, valid-coordinate count, verified/unverified counts, and conflict/incomplete counts. It counts registry assets only, not CEA rows or OSM features. Assessment responses persist a nullable `grid_proximity_json` snapshot so the report reflects the assessment-time registry state. Proximity does not establish connectivity, spare capacity, power availability, connection cost, or approval.

## CEA regional electricity observations (Phase 3 Step 4)

`cea_regional_observations` is separate from the grid asset registry. A row represents one geography, metric, reporting month/year, and source revision. `geography_type` is `state`, `region`, `national`, or the source-preserving `system` type for rows such as DVC/Others.

| Field group | Notes |
|---|---|
| reporting month/year | Source reporting period identity |
| actual data vintage month/year/status | Actual source data period, distinct from the report period; nullable for legacy records with no recorded vintage |
| reporting period start/end | Monthly period boundaries |
| cumulative period start/end | Cumulative April-to-report-month boundaries from the report |
| monthly/cumulative energy columns | Requirement, supplied, not supplied, and source percentage; MU net only |
| monthly/cumulative peak columns | Demand, met, not met, and source percentage; MW net only |
| revision_status | `provisional`, `revised`, or `unknown`; distinct vintages are not overwritten |
| source document/provider/reference | CEA provider, PDF filename, and original local document reference; publication date is nullable when the PDF does not state it |
| source_vintage / retrieved_at | Source PDF SHA-256 and UTC import retrieval time |
| provenance / quality notes | Report title and exact source table row with source footnotes/caveats |
| import_fingerprint | Unique idempotency key for the exact source row and document vintage |

Read API: `GET /api/cea-context/periods`, `/energy`, and `/peak`. Metric-specific columns are deliberately separate; only the applicable energy or peak columns are populated. Report values are not recalculated. These observations are regional context and do not establish asset capacity, loading, spare capacity, or site connectivity.

## Phase 8 assessment snapshots and units

`assessments.infrastructure_cost_json` and `assessments.renewable_assessment_json` are nullable JSON-text snapshots. Existing assessment rows receive `NULL` in these new columns after the explicit versioned migration; reports display them as not recorded and do not reconstruct historical values. Startup does not add these columns.

Cost request quantities (`unit`) and rate denominators (`rate_unit`) are both required. Matching units are used directly. Only line-extension quantities support explicit `m`/`km` conversion; normalized quantities and conversion formula are persisted. Other mismatches are rejected. Numeric inputs must be finite and non-negative. For numerical safety, this API caps quantity at 1e12 stated units and rate at INR 1e15 per stated unit; these are broad application guardrails, not project design or industry cost norms. Contingency uses an explicit application policy of 0–100% and requires cost components.

Solar area, capacity density, and annual yield must be finite and non-negative. Area also has a broad application input-safety cap of 1e9 m², not a roof-size norm. Capacity density is capped at 1 kWp/m² as a theoretical physical ceiling: STC irradiance is 1,000 W/m² and conversion cannot exceed 100%; it is not a practical installation density. Annual yield is capped at 8,760 kWh/kWp/year as an application input policy (rated capacity multiplied by every hour of a year), not an industry yield benchmark. Capacity can be reported without a yield; generation and demand offset remain unavailable until their own inputs exist.
