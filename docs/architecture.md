# Architecture — InfraSense AI

## Beginner overview

Think of two programs that talk over HTTP:

1. **Frontend** — the screens you see in the browser.
2. **Backend** — a Python API that validates data, does math, talks to external services, and stores results.

The browser never receives Energy Atlas keys. That is a security rule, not a style choice.

## Modular monolith

One FastAPI process contains modules:

| Module | Responsibility |
|---|---|
| `api/routes` | HTTP endpoints |
| `schemas` | Request/response shapes (Pydantic) |
| `models` | Database tables |
| `services/energy` | Energy formulas |
| `services/energy_forecasting` | Validated JSON artifact inference; offline BDG2 training entry point |
| `services/screening` | Deterministic rules |
| `services/geo` | Distances, voltage parsing, OSM feature shaping |
| `services/geo_advisory` | Reference anchor validation, geodesic distance calculation, non-blocking advisories |
| `services/land_suitability` | Descriptive land/road indicators plus explicit unavailable-provider results |
| `clients` | External HTTP (Overpass, Energy Atlas) |
| `config` | Environment variables |
| `models/grid_asset` | Source-independent grid asset records and source-specific observations |

## Data flow for an assessment

1. User submits facility form.
2. Frontend `POST /api/facilities`.
3. Frontend `POST /api/assessments` with the new facility id.
4. Backend loads the facility, queries Overpass for infrastructure and Phase 2 site context, optionally fetches state-level Energy Atlas demand **only as context**, and screens coordinate-valid registered grid assets within the configured registry radius.
5. The deterministic energy service picks a method: user monthly energy → user annual energy → user SEC × production → unavailable. A separately labeled ML forecast is read from the locally trained JSON artifact only when its supported features are supplied; it is saved with the assessment snapshot and is never used as a formula fallback.
6. Screening service evaluates electrical rules and **cannot** output “confirmed spare capacity”. Land indicators are separate and do not affect those rules.
7. Assessment results, including land-indicator and registered-grid-proximity JSON snapshots, are stored in SQLite and returned as JSON. Startup adds nullable columns to an existing SQLite `assessments` table without dropping existing rows.
8. UI renders evidence, assumptions, and limitations in a separate Land Suitability Indicators tab.

## Phase 8 — cost and renewable screening

`services/infrastructure_cost.py` calculates only explicit quantity × rate components supplied to `POST /api/assessments`. Rate records require provenance and distinguish official rates, sourced benchmarks, and user assumptions. No default cost is populated. Quantity and denominator units are explicit; matching units are required except metre/kilometre conversion for line extension, which is recorded in the calculation. NaN and infinite numeric inputs and non-finite derived results are rejected. CEA's May 2021 Concept Paper on Insulated Cross Arm contains scenario-specific 110 kV line construction comparisons; it is retained as a possible user-selected benchmark only when scope matches, not treated as a current general rate. CERC O&M norms are not used as capital costs. OSM proximity is never converted into route length. Cost outputs and assumptions are persisted in nullable assessment snapshot columns.

`services/renewable.py` calculates installed capacity from explicit usable roof area and capacity density independently of annual yield. Generation requires capacity and yield; demand offset additionally requires positive finite declared/deterministic consumption. Annual yield can cite NIWE's public point resource map, but no NIWE feed is integrated. BDG2 ML output is excluded. Ground solar remains unavailable without parcel/land inputs. Battery, grid-connected, and captive options are qualitative only. Reports serialize both Phase 8 snapshots; legacy records return not-recorded/unavailable rather than being recalculated.

Assessment requests may include `infrastructure_cost.rates[]`, optional explicitly based `contingency_percent`, and `renewable_screen` fields. `GET /api/assessments/{id}/phase8` is the typed Phase 8 response. For example, a rate item is `{ "component": "line_extension", "quantity": 2, "unit": "km", "rate_unit": "km", "rate_inr": 9020000, "rate_basis": "sourced_benchmark", "source_name": "CEA Concept Paper on Insulated Cross Arm", "source_document": "Concept Paper, May 2021", "source_url": "https://www.cea.nic.in/api/dashboardReports/view-pdf/hi/9704426a-2e0e-4154-b7d5-8669879714fd", "publication_or_effective_date": "May 2021", "geographic_applicability": "India; exact 110 kV D/C scenario conditions must match", "scope_note": "User-selected 10 km line benchmark; not a quotation" }`. Quantity and rate units must match except `m` and `km` conversion for line extensions; the conversion and normalized quantity are saved with the component. Solar screen fields are `usable_rooftop_area_sqm`, `capacity_density_kwp_per_sqm`, `annual_yield_kwh_per_kwp`, and source name/URL/date/geographic applicability.

Example solar request fields: `{ "renewable_screen": { "usable_rooftop_area_sqm": 1000, "capacity_density_kwp_per_sqm": 0.15, "annual_yield_kwh_per_kwp": 1400, "capacity_density_basis": "User-provided design assumption", "solar_resource_source_name": "User-provided NIWE point lookup scenario", "solar_resource_source_url": "https://maps.niwe.res.in/resource_map/map/solar/", "solar_resource_publication_date": "2022-11-28", "solar_resource_geographic_applicability": "Nearest grid point selected for site coordinates" } }`. Those illustrative values are not defaults.

The two Phase 8 assessment columns are **not** added automatically during application startup. Create a consistent SQLite backup through SQLite's online backup API (`sqlite3.Connection.backup()` or the SQLite CLI `.backup` command) during a reviewed maintenance window with writers stopped. This operation accounts for committed WAL frames; do not copy only the main database file while a WAL may be active. Verify the backup's integrity and secure its location. This migration's preflight accepts only rollback-journal database files with no `-wal`, `-shm`, or `-journal` sidecars. The project Python runtime uses SQLite 3.40.1; a temporary WAL reproduction confirmed that a read-only connection changed the `-shm` bytes. Therefore preflight detects WAL mode from the SQLite file header and refuses it before opening a SQLite connection. It fingerprints target and backup sidecars before and after reading and rejects any change. For a WAL-mode installation, operators must separately review and perform a quiesced checkpoint/journal-mode transition or produce reviewed rollback-journal inputs before running preflight; preflight never changes journal mode or deletes sidecars. Do not use SQLite immutable mode for WAL inputs because it could omit committed WAL content.

Run the read-only preflight: `python -m app.cli.migrate_phase8_snapshots --database-path <sqlite-file> --backup-path <verified-backup> --preflight`. Preflight identifies both paths and compares the complete logical database: table and column definitions, stored rows (including NULLs and BLOBs), indexes, triggers, other schema objects, migration-version metadata and SQLite application/user version. Python hashes rows incrementally one at a time with deterministic type-tagged canonical ordering; it does not retain table payloads or a serialized database state. A row whose canonical representation could exceed 64 MiB is rejected before serialization as a local memory-safety policy, not an SQLite limit. The only normalized differences are the two expected nullable Phase 8 columns while every saved value remains NULL, and the Phase 8 migration entry only; unrelated migration entries remain fingerprinted and must match between target and backup. The ledger must have precisely `version TEXT PRIMARY KEY, applied_at TEXT NOT NULL` and its primary-key autoindex only. Well-formed version entries with timezone-qualified `applied_at` values are retained and fingerprinted; only the exact `0001_phase8_assessment_snapshots` row is normalized for this migration transition. An applied Phase 8 ledger entry in the backup with no corresponding target entry is rejected. Unexpected ledger columns, indexes, triggers, constraints, or malformed entries are rejected. Review that target and backup state hashes match, integrity checks pass, and exactly the two nullable columns are planned. Only then use the same command with `--apply`. The migration rechecks the target inside its write transaction, adds nullable text columns and the exact `schema_migrations` version record, and verifies the complete logical state is otherwise unchanged before commit. Afterward confirm both columns, the version record, full state hashes, and `PRAGMA integrity_check`. Rollback is restoration of the verified full-database backup after stopping the application and preserving the migrated file for investigation; no destructive down migration is provided. Never run it against production without separate review.

## Geospatial notes

- Coordinates are stored as WGS84 latitude/longitude.
- Infrastructure distances use `pyproj.Geod` geodesic length. For OSM nodes, distance is to the OSM node coordinate. For ways and relations returned with Overpass `out center`, distance is straight-line geodesic distance to the Overpass bounding-box center.
- Road proximity uses a local WGS84 azimuthal-equidistant projection to measure a straight line from the site to returned road-way segments. It is not road-network or electrical-network distance.
- OSM geometries may be points, lines, or polygons. For ways and relations, `out center` supplies the bounding-box center; the resulting distance is not to the nearest boundary or electrical equipment. Historical stored distances are retained as recorded.

## Database (Phase 2 and Phase 3 Step 1)

SQLite file: `data/infrasense.db` (created at runtime).

Tables: `facilities`, `assessments`, `grid_assets`, `grid_asset_observations`.

The Phase 3 Step 1 registry is an independent, initially empty asset catalog. `grid_assets` stores the normalized record; `grid_asset_observations` stores provider-specific evidence and can retain multiple differing observations without overwriting normalized values. Unmatched observations may remain unlinked. There is no automatic matching by name or location. API reads omit raw provider payloads.

The startup migration creates the two registry tables if absent. It does not rewrite or delete facility, assessment, infrastructure, or land-suitability records. Verification status is explicit and OSM/community data is never promoted automatically to official verification.

Phase 5 adds one nullable `assessments.grid_proximity_json` snapshot column through an idempotent additive migration. The configurable registry search radius defaults to 25 km and is constrained to 1–100 km. `GET /api/grid/proximity` performs a read-only WGS84 geodesic screening; `GET /api/grid/assets/summary` reports registry counts. Assessment snapshots retain asset coordinates, distance, status, provenance, observation summaries, and limitations as seen when the assessment ran. Only assets with valid coordinate pairs can be measured. The result is proximity context, not a connectivity, capacity, or utility-approval decision.

**Migration path to PostgreSQL/PostGIS:** change `DATABASE_URL`, add geometry columns and spatial indexes, run Alembic. Application services should not embed SQLite-specific SQL.

## External systems

### OpenStreetMap / Overpass

- Default interpreter: `https://overpass-api.de/api/interpreter`
- Queries: existing power tags and Phase 2 road/land-use context (`highway` way geometry and generated areas containing the site point)
- Attribution: © OpenStreetMap contributors (ODbL)
- Failure mode: HTTP 200 with `available: false` and an error message — **no substitute features**

### India Energy Atlas (documented)

- Base URL: `https://api.energymap.in`
- Version prefix: `/developer/v1/`
- Auth: header `X-API-Key`
- Used in Phase 1: `GET /developer/v1/grid/demand/latest`, `GET /developer/v1/grid/frequency/latest`, `GET /developer/v1/grid/demand/history`
- Health (unauthenticated, documented): `https://api.energymap.in/api/health`
- State-level demand is **not** site-specific spare capacity.

## Frontend structure

React Router pages share a layout (sidebar + content). API calls go through `src/services/api.ts` to `http://localhost:8000` (or Vite proxy `/api`).

## What is intentionally absent

- LLM / RAG
- India-trained, sector-specific energy forecasting (the current BDG2 result is a limited academic prototype)
- Official industrial SEC library
- PDF generation
- User login (local prototype; production auth is documented as future work)
- External grid asset ingestion, asset reconciliation, transformer loading, spare-capacity estimation, and connectivity analysis

## Grid asset registry status

The registry has read-only listing, detail, summary, and proximity endpoints under `/api/grid/assets` and `/api/grid/proximity`. It stores nameplate transformer MVA separately from any operational loading or headroom; those latter values are not fields in this step. Source observations retain provider identifiers, references, publication vintage, retrieval time, observed attributes, verification status, and quality notes. Raw provider payload is persisted internally when supplied by a future trusted importer but is never exposed by the read API. The map plots registry records at their stored coordinates and keeps source records separate from OSM features, including when exact coordinates coincide.

The CEA updates index lists the **Manual on Transmission Planning Criteria, 2026**, posted 14 October 2026: https://cea.nic.in/whats-new/all-updates?lang=en. The direct manual file was not retrievable from the public index during this review, so no specific 2026 planning clauses are asserted here. This registry step applies no engineering thresholds or planning calculations and does not encode criteria as asset facts. Any later engineering feature must review the manual text and separate planning assumptions from observed asset data.

## Geospatial Consistency Advisory and Map-Click Protection (Phase 6.5.2)

- `app/services/geo_advisory.py` provides non-blocking reference-distance checks against documented industrial corridor anchors (Okhla NCR, Chakan Pune, Sanand Gujarat, Peenya Bengaluru, Sriperumbudur Chennai).
- All checks use straight-line geodesic distance (`geodesic_distance_m`); straight-line distance is explicitly distinguished from road network distance.
- Coordinates outside preset radii generate advisory warnings without blocking submission or replacing user coordinates.
- Overpass `is_in` administrative boundary queries provide an optional secondary non-blocking signal; failure or ambiguity defaults gracefully to an inconclusive state without claiming a mismatch.
- Map-click overwrite protection in `FacilityMap.tsx` and `NewFacilityPage.tsx` requires explicit user confirmation before applying clicked coordinates to the form.

## Multilingual PDF Architecture (Phase 6.5.2)

- Built on ReportLab 5.1.0 with `uharfbuzz` 0.56.4 integration.
- Bundled TrueType fonts: DejaVu Sans (Latin/English), Noto Sans Devanagari (Hindi), Noto Sans Kannada (Kannada), Noto Sans Tamil (Tamil), and Noto Sans Telugu (Telugu), all licensed under SIL Open Font License 1.1 or DejaVu free license.
- Complex-script shaping is validated through HarfBuzz (`validate_indic_shaping`), verifying that conjuncts, vowel signs, and ligatures resolve through OpenType GSUB/GPOS tables without missing glyphs.
- `_safe_text` automatically wraps multilingual text runs into their matching font tags, sanitizes control characters, and emits structured warnings with Unicode codepoints for unsupported scripts to prevent `.notdef` null-byte substitutions.
