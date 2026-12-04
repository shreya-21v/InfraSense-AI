# Data Sources — InfraSense AI

Inspected before integration. Do not treat a website that publishes PDFs as an API.

## India Energy Atlas

- Developer portal: https://www.energymap.in/developer
- Base URL: `https://api.energymap.in`
- Auth: `X-API-Key` (keys documented as `iea_live_...`)
- Version: `/developer/v1/`
- Inspected endpoints used in Phase 1:
  - `GET /developer/v1/grid/demand/latest`
  - `GET /developer/v1/grid/demand/history?state=&hours=`
  - `GET /developer/v1/grid/frequency/latest`
- Documented health: `https://api.energymap.in/api/health`
- Notes: Trial/Starter may omit `states` in demand/latest. National demand is **not** site capacity.
- Licence / terms: follow Energy Atlas developer terms. Do not commit keys.
- Integration status: **client implemented; live calls only when `ENERGY_ATLAS_API_KEY` is set.**

## OpenStreetMap via Overpass API

- Interpreter (default): https://overpass-api.de/api/interpreter
- Query language: Overpass QL
- Queried tags: `power=substation`, `line`, `minor_line`, `cable`, `tower`, `plant`, `generator`, and `transformer`
- Display categories: substations, lines/cables, plants/generators, transformers, and other mapped power features (including towers)
- Attribution: © OpenStreetMap contributors, ODbL
- Usage: small radius, timeout, identifiable User-Agent, no tight polling
- Limitations: incomplete mapping, missing tags, not a connectivity model
- Integration status: **implemented with graceful failure**
- Phase 2 use: `is_in(latitude, longitude)` reports generated OSM areas tagged with `landuse`, `landcover`, or `natural`; nearby selected `highway` ways include their geometry for straight-line point-to-segment distance. This is mapped context only, not parcel, zoning, or access analysis.
- Query references: [Overpass QL documentation](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL); [OSM landuse tagging](https://wiki.openstreetmap.org/wiki/Key%3Alanduse); [OSM copyright and attribution](https://www.openstreetmap.org/copyright).
- Coverage and vintage: no fixed spatial resolution; coverage depends on mapping. The upstream OSM base timestamp and application retrieval time are retained only when returned/known.
- Licence: OSM data is © OpenStreetMap contributors under ODbL; attribution is included in results. Public Overpass capacity is best-effort and can time out or throttle queries.

## NRSC / Bhuvan land, flood, and terrain services investigated for Phase 2

- The Bhuvan Store lists LULC services at 1:50,000 for 2005–06, 2011–12, and 2015–16; LULC at 1:250,000 through 2022–23; and additional district/phase products with different coverage. It lists flood hazard at 1:250,000 based on 1998–2007 flood observations and annual layers for 1999–2010. These are uneven in vintage and coverage.
- References: [Bhuvan Store catalog](https://bhuvan-app1.nrsc.gov.in/2dresources/bhuvanstore2.php); [Bhuvan WMS/WMTS guide](https://bhuvan.nrsc.gov.in/wiki/index.php/How_to_use_WMS_services); [Bhuvan API catalog](https://bhuvan-app1.nrsc.gov.in/api/); [Bhuvan terms](https://bhuvan.nrsc.gov.in/terms.php); [Bhuvan flood-hazard service](https://bhuvan-app1.nrsc.gov.in/disaster/usrtasks/flood_hz/flood_hz.php).
- Bhuvan documents OGC WMS/WMTS for viewing thematic maps and an API catalog for LULC statistics/AOI statistics. A stable, licensed per-coordinate feature/value endpoint for the required analysis was not established. WMS/WMTS image output is not treated as analytical raster data.
- Bhuvan terms restrict access methods, derivative works, redistribution, and bulk feeds without authorization; content is described as for viewing. The app therefore does not ingest or analyze Bhuvan content pending a permitted machine-readable data agreement/provider.
- The official flood service also warns that satellite acquisition timing/swath may miss peak flooding, flash floods, and minor flooding. Historical map absence cannot establish flood safety.
- The listed Cartosat-1 DEM product is 1 arc-second (about 32 m), but a permitted, dependable point-sampling interface and current site-level provenance were not established. OSM `ele` tags are not a general elevation database.
- Integration status: **not integrated**. Flood hazard and terrain indicators are explicitly `data_unavailable`; provider interfaces are present for a future permitted dataset.

## National Power Portal

- Portal: https://www.npp.gov.in/publishedReports
- Phase 3 Step 2 inspected NPP's Transformation Capacity reports: **Progress Status of Sub Station**, **Sub Station Commissioned Monthly**, and **Sub Station Commissioned Yearly**. The portal displayed the monthly/yearly reports as PDF and XLS downloads; in the report listing reviewed, Progress Status had no active PDF/XLS links, although an archived PDF was publicly accessible.
- Actual inspected report examples and fields are documented in [NPP report investigation and import process](npp_import.md).
- The current portal listing observed for this investigation showed `Transmission Reports [AS ON MAR-2026]`; NPP's report archive is time-sensitive and the visible vintage can lag the current date.
- Integration is a **manual, review-gated CSV staging importer**. It does not scrape the portal or parse PDF/XLS files. Dry run is the default; persistence requires the backend CLI `--commit` flag.
- NPP rows are classified `authorized_unverified`, not independently verified. Exact source values, report title, report type, as-of date, source URL, and retrieval timestamp are retained in the observation.
- NPP reports do not supply coordinates in the inspected tables. Executing agency is preserved in raw source values and is not asserted as asset owner. Project/period capacity is retained with its exact reported value/unit, not mapped to transformer nameplate MVA.
- Do not treat historic commissioned or project capacity as current transformer loading or spare capacity.

## Bureau of Energy Efficiency

- https://beeindia.gov.in/
- Phase 1: **no unofficial SEC numbers copied**. Import only after recording exact publication, sector, units, and scope.

## Zerowatt SEC guide

- https://zerowatt.energy/knowledge-centre/sec-guide/
- Phase 1: not loaded as official benchmarks.

## Institute for Industrial Productivity India

- https://www.iipinetwork.org/database/iebp
- Phase 1: not integrated. Contextual recommendations only in later phases with evidence.

## User-provided data

Classified as `user_provided`, `measured`, or `estimated` based on the form field the user selects. Never relabelled as official.

## Supply voltage and location presets

- No authoritative supply-voltage threshold source is integrated. The voltage brackets displayed in the assessment are project-defined illustrative assumptions and must not be presented as CEA or utility requirements.
- The industrial-corridor coordinates in the facility form are convenience starting points. The application does not verify their exact site location; users must confirm or replace them.
- No regulatory frequency limits are imported or independently verified by the application. Grid frequency values and bands are displayed only when supplied by the Energy Atlas response.

## Phase 3 Step 1 — grid asset registry status

- The backend defines source-independent asset and source-observation tables. The NPP review-gated CSV importer is documented above; no records were loaded in this step. CEA, STU, DISCOM, authorized ISRO/SAC Energy Map, and OSM registry ingestion are not implemented.
- The CEA updates index lists the [Manual on Transmission Planning Criteria, 2026](https://cea.nic.in/whats-new/all-updates?lang=en), posted 14 October 2026. The manual PDF was not retrievable from the public index during this review, so no specific 2026 criteria are asserted or encoded. The registry adds no planning limits or engineering conclusions and the manual is not used to fill missing asset fields.
- Transformer MVA is a nameplate field only. The registry does not store or derive spare capacity. No nearby OSM feature is treated as a verified grid asset or connected to a facility.
- Source-specific observations are retained independently. Conflicting values remain visible as separate observations; no records are merged by name or proximity automatically.

## Phase 8 — cost and solar screening sources

- **CEA, Concept Paper on Insulated Cross Arm, May 2021**, Government of India, Central Electricity Authority, cost comparison section 11.1. It presents a 10 km new 110 kV D/C line scenario (ACSR Wolf/Lynx, 300 m average span, Wind Zone 2, Reliability 1, Terrain Category 2): ₹0.902 crore/km conventional and ₹0.816 crore/km with composite insulated cross arms. These are scenario figures, not generic present-day rates or utility connection charges; the paper does not establish a universal geographic price level. [Source PDF](https://www.cea.nic.in/api/dashboardReports/view-pdf/hi/9704426a-2e0e-4154-b7d5-8669879714fd). Only usable as a user-selected sourced benchmark when the exact scope is relevant.
- **CEA, Guidelines for Acceptance, Examination and Concurrence of Detailed Project Reports for Hydro Electric Schemes, Revision 7.0, June 2023**, Annex-TS. It asks for project price level and transmission line/bay quantities and rates, and describes use of schedules, recent comparable projects/orders, and budgetary offers. It is hydro-project DPR guidance, not a tariff schedule or general line-price catalog. [CEA document page](https://cea.nic.in/tcd/guidelines-for-preparing-the-civil-cost-estimates-of-transmission-system-project/?lang=en).
- **CERC Petition 86/TT/2024 order**, 2025 order: the accessed schedule contains admitted capital-cost history for that named project and is not a universal equipment unit rate. The 2024–29 norms found in separate CERC documents are operation and maintenance norms, not capital costs; neither is used as a cost input. [Order PDF](https://cercind.gov.in/2025/orders/86-TT-2024.pdf).
- No suitable universal Indian official capital rates for utility connection, transformer, substation, bay, switching equipment, civil installation, or site/land preparation were identified for this application. These components remain unavailable unless a user enters quantity, rate, source/scope, unit, date and applicability. User-configured rates are labeled illustrative. No assumed contingency is applied by default.
- **NIWE Solar Resource Map**, Ministry of New and Renewable Energy, Government of India; page says last updated 28 November 2022. Interactive coordinate lookup provides nearest-grid coordinates, GHI/DNI/DHI/GTI, AEP/MW and CUF. It is a public point-query portal, not an app-integrated API; the app does not fetch or infer a yield from coordinates. [Solar resource map](https://maps.niwe.res.in/resource_map/map/solar/).
- For numeric sanity only, NREL explains that rated PV capacity is the peak DC rating under standard test conditions and module efficiency is rated capacity divided by module area × 1,000 W/m². The schema therefore uses 1 kWp/m² only as an idealized physical ceiling (100% conversion), not as a practical layout density. Annual yield's 8,760 kWh/kWp/year ceiling is an application input-policy bound (nameplate power × all annual hours), not an Indian PV benchmark. [NREL PV capacity definitions](https://www.nrel.gov/docs/fy06osti/38603.pdf).
- Solar generation requires user-supplied usable roof area (not facility floor area), explicit capacity density, and annual yield. The yield's named source and geographic applicability are captured. No official universal roof-use factor or equipment performance assumption is embedded.

## CEA Power Supply Position (Phase 3 Step 4)

- Inspected the supplied CEA **Energy Power Supply Position Report (Revised)** and **Peak Power Supply Position Report (Revised)** PDFs for August 2026, with cumulative April–August 2026 tables. They report MU net energy requirement/supply/not supplied and MW net peak demand/met/not met by state, region, system, and All India. The report tables are rounded and are based on data furnished by State Utilities/Electricity Departments.
- Exact values and the importer/API design are documented in [CEA regional electricity context](cea_regional_context.md). The importer is constrained to these two layouts, dry-runs by default, preserves source-file hashes/vintages, and requires explicit `--commit` for writes. No automated download/scrape is implemented.
- Regional observations use a separate table and API; they are not grid assets. The dashboard labels this as regional context and never presents it as site-specific capacity or connectivity.
- The CEA PDFs do not provide site coordinates, substation/transformer IDs, nameplate transformer MVA, loading, spare capacity, topology, or local connection availability. No local capacity assessment can be made from these state/region statistics.
