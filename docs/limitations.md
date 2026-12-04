# Limitations and disclaimers — InfraSense AI

InfraSense AI is a **preliminary decision-support** tool. It is not:

- An electricity utility
- An official engineering approval system
- A substitute for a qualified electrical engineer
- A substitute for legal advice
- Proof of an available electricity connection

## Capacity and connectivity

The application **does not** know site-specific spare transformer capacity, sanctioned load, fault level, or whether a mapped line is electrically connected to the proposed site.

A nearby OpenStreetMap substation is only a **mapped geographic feature**. It is not proof that a connection exists or can be granted.

State-level or national electricity demand from Energy Atlas is **context**, not local spare capacity.

CEA Power Supply Position observations are also state/region/system context. Their energy and peak shortfall values cannot be translated into a particular site's transformer capacity, spare capacity, connectivity, or grid feasibility. Reports are rounded and include source-specific footnotes and matching rules.

## Data gaps

- OSM coverage varies by region; names and voltages are often missing.
- Overpass public servers can be slow or rate-limit clients.
- Phase 2 land-use/land-cover indicators use OSM mapped area tags and can be incomplete, generalized, or stale. They do not establish parcel boundaries, ownership, zoning, permission for industrial use, or environmental clearance.
- Phase 2 road proximity is straight-line distance to mapped road geometry; it is not road-network distance, legal access, or proof of a site entrance.
- Flood-hazard and terrain analysis are unavailable. A missing OSM feature or unavailable dataset must not be interpreted as flood safety or favorable terrain.
- NRSC/Bhuvan products were reviewed but are not integrated because available service methods, coverage/vintage, and terms do not establish a permitted, dependable point-analysis data feed for this app.
- Energy Atlas requires an API key; without it, live grid charts are unavailable.
- Phase 1 has **no verified official SEC benchmark library**. User SEC values are labelled user-provided.
- NPP / BEE / Zerowatt / IIPI imports are not in Phase 1.

## Energy estimates

Estimates depend on user inputs. Annual energy divided by 12 is an assumption, not a measured monthly load. Average operating power is **not** peak demand or installed capacity.

A reported zero monthly or annual energy value is retained as user input, but it is not treated as a meaningful positive energy requirement for screening. Confirm an intentional zero-load scenario or provide a non-zero requirement before interpreting energy feasibility.

The application does not load an official SEC benchmark catalog or verified supply-voltage thresholds. Any voltage brackets shown in the interface are project-defined illustrative assumptions, not CEA or utility guidance. Facility-location presets are starting coordinates and must be confirmed by the user.

### Academic machine-learning forecast prototype (Phase 7)

- The trained model is an academic prototype based on the Building Data Genome Project 2 (BDG2), a 2016–2017 sample of North American and European non-residential building meter data.
- Only 24 buildings with warehouse/storage or generic manufacturing/industrial categories had qualifying electricity observations for this prototype. Results and held-out metrics are exploratory and may be unstable.
- Indian facilities and industrial sectors such as cement, steel, textile, pharmaceutical and food processing are outside the demonstrated dataset coverage. The model must not be presented as validated industrial forecasting or as generalizing across India.
- The model uses facility category, floor area and calendar month internally. It does not use site climate/location, occupancy, connected load, operating schedule or process information.
- The output is average monthly electricity consumption, not peak demand, installed capacity, spare grid capacity, electrical connectivity, utility approval, legal approval or confirmed feasibility.
- Missing or unsupported inputs and missing/invalid model artifacts return an explicit unavailable ML result. The separately labeled deterministic calculation may still be available, but it is never called an ML prediction.

## Reports (later phases)

Any future PDF will repeat these limitations. Unavailable sections must stay marked unavailable rather than filled with invented values.

## Phase 8 cost and renewable screening

- Infrastructure estimates include only entered quantities and rates; a partial total is the sum of those entered items, not a complete project cost. They are preliminary scenarios, not utility quotations, tenders, DPRs, or confirmed costs. No taxes, escalation, financing or contingency are supplied by default.
- The CEA line-cost comparison is a May 2021 scenario for specific line design/conditions and must not be generalized. CERC transmission O&M norms are not capital rates. Connection fees, transformer/substation equipment, bays, switching/protection, civil work and land preparation have no default rates.
- OSM straight-line proximity is not an actual construction route and is never costed as route length. Electrical route, voltage, scope, connection point, utility charges, loading, land acquisition, geotechnical conditions and current procurement prices are unobserved.
- Rooftop PV remains unavailable without explicit usable rooftop area, capacity density and named annual yield. Facility floor area is not substituted. NIWE map values are not fetched in the current release; user-entered yields create an illustrative scenario. Monthly production is annual yield divided by 12 and ignores seasonality, shading, orientation, losses, structural suitability and hourly coincidence.
- Consumption offset compares indicative monthly PV output with deterministic declared/calculated energy. ML forecast output is excluded. Financial payback and emissions savings are omitted without tariff, cost and emissions evidence. Ground-mounted solar requires land/parcel inputs; battery sizing requires interval demand and a defined use case.

## Phase 8.1 input and migration policy

- Numeric values must be finite; non-negative cost rates/quantities and solar physical inputs are checked. Broad numeric-safety caps (cost quantity 1e12 stated units, rate INR 1e15/unit, roof area 1e9 m²) are application guardrails, not industry or design norms. Contingency is constrained by an application policy of 0–100% and requires at least one component.
- Capacity density is capped at a theoretical 1 kWp/m² ceiling from STC irradiance and 100% conversion; the 8,760 kWh/kWp/year yield ceiling is an application policy, not an Indian industry standard. Actual project assumptions still need sources, and reports preserve them.
- Phase 8 database columns are not changed by normal startup. The versioned migration requires an explicit target, an existing matching backup, successful integrity checks, and identical saved assessment data across all pre-existing columns before it applies the two nullable fields. Migration execution has not been run on production.

## Grid asset registry (Phase 3 Step 1)

The registry tables and read-only API are a storage foundation, not an authoritative or complete national asset inventory. A manual review-gated NPP CSV importer is now available, but no NPP rows were loaded. No CEA, STU, DISCOM, ISRO/SAC Energy Map, or OSM registry ingestion is implemented. Asset completeness, freshness, licensing, and coordinate accuracy are unknown until providers are authorized and records are reviewed and loaded. A transformer nameplate rating is not its current loading or spare capacity. Registry records do not establish feeder topology, electrical connectivity, connection availability, or utility approval. Conflicting source records require explicit reconciliation; similar names or coordinates are not sufficient for an automatic match.

## NPP importer (Phase 3 Step 2)

The NPP importer accepts reviewer-prepared CSV rows; it does not parse the source PDFs or XLS workbooks and does not download/schedule portal reports. A person must verify each staged row against the original report. Progress, monthly commissioning, and annual completion reports have inconsistent meanings and statuses; report-level “commissioned/ready for commissioning” wording is not proof that every listed item is energized. NPP reported capacity may describe a project, new addition, or augmentation increment rather than an individual transformer nameplate. The importer therefore keeps this value in the raw observation with its source unit and leaves normalized transformer MVA, coordinates, and owner blank. It never calculates current loading or spare capacity.

## CEA regional context (Phase 3 Step 4)

CEA Regional Electricity Context stores report values in a table separate from the grid asset registry. The current parser is tested against two supplied August 2026 revised PDFs only. The import process is dry-run by default; no automatic downloads or commits run. Footnoted rows are flagged, source-published dates are absent in the supplied PDFs, and values are rounded. These broad statistics do not supply substation identity, transformer ratings/loading, site coordinates, topology, spare capacity, or connection availability.

## Geospatial consistency advisories and reference anchors (Phase 6.5.2)

- Location consistency advisories are non-blocking checks based on straight-line geodesic distance to documented regional anchors (e.g. KIADB Peenya Phase-I, DDA Okhla Phase-I, MIDC Chakan Phase-II, GIDC Sanand-II, SIPCOT Sriperumbudur).
- Straight-line distance is not road network distance, driving distance, or proof of the actual site location.
- Passing an advisory check does **not** officially or legally verify facility coordinates.
- Valid coordinates are never rejected merely because they fall outside an arbitrary rectangular state or country bounding box.
- Overpass administrative boundary (`is_in`) signals are descriptive community-mapped references, not authoritative legal land records or municipal zoning verifications. If the lookup times out or returns incomplete data, an inconclusive/unavailable state is recorded rather than inferring a mismatch.

## Map-click overwrite protection (Phase 6.5.2)

- Clicking the interactive map registers proposed coordinates rather than immediately overwriting manually entered form coordinates.
- The user must explicitly confirm applying the proposed coordinates via the confirmation panel.
- Cancelling or ignoring the proposed coordinates preserves manually entered latitude and longitude without alteration.
- Keyboard navigation (Tab, Enter, Space, Escape) is supported across all map confirmation controls.

## Multilingual PDF generation and text extraction (Phase 6.5.2)

- Supported Indic languages: Kannada (`NotoSansKannada`), Hindi/Devanagari (`NotoSansDevanagari`), Tamil (`NotoSansTamil`), and Telugu (`NotoSansTelugu`), alongside English (`DejaVuSans`).
- Fonts and licensing: Google Noto Sans fonts are licensed under the SIL Open Font License (OFL) 1.1; DejaVu Sans is licensed under the Bitstream Vera / DejaVu Free License.
- Complex-script shaping: HarfBuzz (`uharfbuzz`) OpenType GSUB/GPOS shaping resolves conjuncts, subjoined consonants (vattus), vowel signs (matras), and pre-base signs.
- Text extraction limitations: When ReportLab generates subset fonts with shaped complex ligatures into PDF streams, it maps private glyphs into the Private Use Area (PUA `0xE000-0xF800`). While PDF visual renderers display correct glyphs and ligatures, PDF text extraction tools (such as `pypdf`) may extract PUA codepoints or line-wrapped fragments in narrow table cells.
- Unsupported scripts: Complex scripts without bundled font support (e.g., Malayalam, Gujarati, Bengali, Odia) emit an explicit non-blocking warning and Unicode codepoints (`[Warning: Contains characters from unsupported script (U+...)]`) rather than producing silent glyph drops, missing text, or null-byte substitutions (`\x00`).
