# Phase 5.2 — Authoritative Grid Asset Verification Pilot

Generated: 2026-11-12T11:33:20+00:00

## Scope and result

Read-only pilot against the existing OSM candidate review CSV. No registry, CEA, or assessment records were changed. Outcomes are pilot investigation labels, not official verification statuses; no candidate is approved for automatic import.

Selected 10 candidates, all OSM substation features. No transformer candidate was selected: the 110 transformer candidates contain only two with names (DT0 and Power House), and neither has voltage information adequate for a meaningful equipment match.

## Geographic distribution and selection

The 330 candidate rows have no state/district fields. Their stored coordinates range from 28.3957253–28.7802584°N and 77.1239043–77.4098039°E, a compact Delhi/NCR cluster. No candidate fell in a Bengaluru-area coordinate check, and no Karnataka candidate was available for KPTCL verification. Geographic screening uses only stored OSM coordinates; it does not assign a state to the full dataset. The selected ten are identified by official DTL/POWERGRID sources as Delhi stations.

Selection prioritized valid coordinates, names, voltage tags and repeat observations. Seven of ten occur in both populated snapshots; three occur once. Repeated observations are from the same OSM/Overpass stream on different retrieval dates, not independent verification.

All selected features are OSM ways with geometry_type polygon. The existing Overpass query uses out center; stored coordinates are representative, centroid-like points, not surveyed asset coordinates. Decimal places do not represent positional accuracy.

## Pilot outcomes

| Outcome | Count |
|---|---:|
| corroborated_identity | 9 |
| partially_corroborated | 1 |
| conflicting_evidence | 0 |
| insufficient_evidence | 0 |
| not_found_in_authoritative_sources | 0 |

Nine station identities are corroborated at the named-site level. Badarpur Thermal Power Station is partially corroborated because DTL identifies a 220 kV switchyard within the broader plant complex but does not link the exact OSM polygon. For all ten, identity and coordinate verification are separate: no official source supplied exact coordinates or an OSM-ID crosswalk.

| OSM identity | OSM name | OSM voltage tag | Outcome | Evidence summary | Remaining issue |
|---|---|---|---|---|---|
| way/265866413 | Geeta Colony | 220000 | corroborated_identity | CEA identifies 220 kV Geeta Colony of DTL; DTL lists same locality. | No official coordinates or polygon crosswalk. A separately proposed Geeta Colony (New)/additional project must not be merged. |
| way/76842477 | Gazipur | 220000 | corroborated_identity | DTL lists 220 kV Gazipur station at matching locality. | No coordinates or official asset ID to link the listing to this OSM polygon. |
| way/70255404 | I.P.Station | 220000 | corroborated_identity | DTL lists Indraprastha at IP Station, matching OSM alias. | No coordinate crosswalk; official alias supports station identity but not exact OSM geometry. |
| way/176492791 | Lodhi Road | 220000 | corroborated_identity | DTL lists Lodhi Road near CGO Complex. | No official coordinates or OSM-ID crosswalk; a 2025 cable outage involving Lodhi Road is not evidence about this station polygon. |
| way/458301236 | Maharanibagh | 400000;220000 | corroborated_identity | CTUIL/POWERGRID identify 400/220 kV Maharani Bagh (PG); DTL also lists a distinct local station. | Co-located DTL and POWERGRID assets must remain distinct. No official coordinates; historical loading is not spare capacity. |
| way/379883517 | Masjid Moth | 220000 | corroborated_identity | DTL lists 220 kV Masjid Moth station at matching locality. | No exact coordinates or OSM-ID crosswalk. |
| way/190261103 | Okhla | 220000;66000 | corroborated_identity | DTL lists 220 kV Okhla; 2025 OCC report confirms 220/66 kV station. | No official coordinates or polygon crosswalk; 2025 equipment/failure detail is time-specific, not current availability. |
| way/1044787680 | Tughlakabad | 400000;220000 | corroborated_identity | POWERGRID lists Tughlakabad GIS; DTL references 400 kV circuits and 220 kV station. | No official coordinates or feature crosswalk; nearby/collocated DTL and POWERGRID assets may be distinct. |
| way/296571992 | Harsh Vihar Substation | 400000 | corroborated_identity | DTL lists 400 kV Harsh Vihar; OCC minutes identify station ICT. | No exact coordinates or OSM-ID crosswalk; equipment outage is specific and time-bounded. |
| way/65462590 | Badarpur Thermal Power Station | 220000 | partially_corroborated | DTL lists BTPS 220 kV switchyard in plant complex; exact polygon uncertain. | Exact polygon identity and boundary unresolved. Full plan PDF was too large for web-reader retrieval; verify before relying on plan details. |

### Candidates for further manual review

- Strongest station-level evidence: Geeta Colony, Maharani Bagh, Okhla, Tughlakabad and Harsh Vihar. Request utility GIS/asset IDs or a controlled coordinate crosswalk.
- DTL directory-supported identities: Gazipur, Indraprastha/IP Station, Lodhi Road and Masjid Moth. Obtain exact geometry confirmation before registry review.
- Hold BTPS pending full DTL plan inspection and utility confirmation of the switchyard boundary corresponding to the OSM polygon.
- Keep all ten outside the official registry until a human resolves the exact mapped feature, location, source vintage and utility asset identity. The other 320 candidates were not individually investigated and have no pilot outcome.

### Official name and source-reported location comparison

| OSM identity | Official station name/label | Official source-reported location | Official coordinate precision/type |
|---|---|---|---|
| way/265866413 | Geeta Colony | DTL: Near Sai Memorial Public School, Geeta Colony, Delhi-110031; CEA report names Geeta Colony, DTL. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/76842477 | Gazipur | DTL: Village Gazipur, Near DDA Janta Flat, Delhi-110096. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/70255404 | Indraprastha (IP Station) | DTL: IP Station, Delhi-110002. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/176492791 | Lodhi Road | DTL: Near CGO Complex, Lodhi Road, New Delhi-110003. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/458301236 | Maharani Bagh (PG); separate Maharani Bagh (DTL) station | DTL address: Maharani Bagh, Opp. Sarai Kale Khan ISBT, Behlolpur Khadar, Delhi-110013; POWERGRID gives Delhi but no address. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/379883517 | Masjid Moth | DTL: Masjid Moth, Outer Ring Road, G.K.-I Near Chirag Delhi Flyover, Delhi-110048. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/190261103 | Okhla | DTL: Opp. Pocket A-13, Kalkaji Extension, New Delhi-110019. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/1044787680 | TUGLAKABAD (POWERGRID GIS) | POWERGRID: State Delhi; no address published in listing. DTL line names use Tughlaqabad. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/296571992 | Harsh Vihar | DTL: Harsh Vihar, Loni Road (Near Bhopura Chowk), Delhi-110094. | No exact official coordinates published in the sources reviewed; locality/address only. |
| way/65462590 | BTPS / 220 kV substation | DTL: Badarpur Thermal Power Station Complex, Badarpur, New Delhi-110044. | No exact official coordinates published in the sources reviewed; locality/address only. |

## Official source inventory

| Organization | Document/page and date | URL | Use and limitation |
|---|---|---|---|
| DTL | [List of Substations](https://www.dtl.gov.in/content/326_1_ListofSubstations.aspx), updated 14 May 2025 | https://www.dtl.gov.in/content/326_1_ListofSubstations.aspx | Names, address text and 220/400 kV section; no coordinates or stable asset IDs. |
| POWERGRID | [Sub-Stations](https://www.powergrid.in/en/substation), page date not shown; accessed 12 Nov 2026 | https://www.powergrid.in/en/substation | Delhi station names and AIS/GIS type; no voltage or coordinates. |
| CTUIL | [34th CMETS Northern Region minutes](https://www.ctuil.in/uploads/ists_consultation_meeting/minutes/172838877090Minutes%20of%20meeting%2034th%20CMETS%20NR%20Meeting%20held%20on%2020-9-24.pdf), meeting 20 Sep 2024, agenda B.6, pp. 45–47 | https://www.ctuil.in/uploads/ists_consultation_meeting/minutes/172838877090Minutes%20of%20meeting%2034th%20CMETS%20NR%20Meeting%20held%20on%2020-9-24.pdf | Maharani Bagh (PG) identity and 400/220 kV. Time-specific loading is not used as spare capacity. |
| CEA | [Geeta Colony transformer investigation](https://www.cea.nic.in/api/dashboardReports/view-pdf/en/338289d5-8836-4f12-bcc7-db443537dbd1), describes Feb 2016 events, §§1.1–2.3 | https://www.cea.nic.in/api/dashboardReports/view-pdf/en/338289d5-8836-4f12-bcc7-db443537dbd1 | Geeta Colony/DTL station and historical equipment; no coordinates. Publication date not observed. |
| CEA / DTL | [Power Map of Delhi, p. 37](https://www.cea.nic.in/api/dashboardReports/view-pdf/en/6ae49798-a9f6-42fc-ae4e-89125f7db6b3), marked Jan 2024 | https://www.cea.nic.in/api/dashboardReports/view-pdf/en/6ae49798-a9f6-42fc-ae4e-89125f7db6b3 | Existing/proposed network context; map is not to scale, so not coordinate evidence. |
| DTL | [Lines - 400 KV](https://dtl.gov.in/content/160_1_Lines400KV.aspx), updated 18 Sep 2024 | https://dtl.gov.in/content/160_1_Lines400KV.aspx | Maharani Bagh and Tughlakabad line references; not transformer ratio or site coordinates. |
| DTL | [5th Delhi OCC minutes](https://dtl.gov.in/WriteReadData/userfiles/file/MOM%20of%20OCC%20meeting%20for%20AUGUST-2025%28PDF%29.pdf), meeting 26 Aug 2025, pp. 4–5 | https://dtl.gov.in/WriteReadData/userfiles/file/MOM%20of%20OCC%20meeting%20for%20AUGUST-2025%28PDF%29.pdf | Okhla, Harsh Vihar and Tughlakabad station/equipment evidence; time-specific status. |
| DTL | [15th Business Plan](https://dtl.gov.in/WriteReadData/userfiles/file/Approved%20_DTL_15th%20_Business%20_Plan.pdf), 2027–28 to 2031–32; indexed p. 48 | https://dtl.gov.in/WriteReadData/userfiles/file/Approved%20_DTL_15th%20_Business%20_Plan.pdf | BTPS existing switchyard/future proposal context. Full PDF could not be fetched by web reader due to size; treat as limited evidence. |

KPTCL was not used to assign/verify candidates because the dataset contains no Karnataka locations. CTUIL evidence was found for Maharani Bagh; the other selected Delhi stations were checked against the relevant DTL/POWERGRID sources. No commercial listings, Google Maps or OSM were treated as authoritative evidence.

## Method and interpretation

1. Read all 330 candidate rows and selected ten with valid coordinates, names, voltage tags and strongest documentary verification potential.
2. Compared exact/official alias names and locality/address text plus station category and voltage class. No match was made by proximity alone.
3. Used corroborated_identity only where official material names the same station (including direct alias Indraprastha/IP Station) in a compatible locality. Used partially_corroborated where a broader complex name does not resolve the exact switchyard polygon.
4. Reported identity, coordinates, voltage, operator, and operational/project status separately. A station match does not automatically verify the OSM geometry, all voltage levels, exact ownership of a polygon, or current condition.
5. No nameplate capacity, actual loading, spare capacity, connectivity or feasibility was calculated or inferred.

## Limitations and recommendation

- DTL/POWERGRID directories provide names, some address text and station class, but no stable official asset IDs or coordinate dataset for crosswalking OSM elements.
- None of the ten official references provides precise candidate coordinates. All candidate coordinates are Overpass representative centers for OSM polygons.
- The CEA map is not to scale and includes proposed infrastructure. Proposed facilities must not be merged into existing features.
- CTUIL/CEA/DTL project and equipment reports are time-bounded and do not establish present condition or spare capacity.
- Maharani Bagh has separate DTL and POWERGRID facilities; preserve them distinctly. BTPS may refer to the wider generation-site complex rather than a specific switchyard polygon.
- Outcomes apply only to ten selected candidates. The remaining 320 were not investigated.

Recommendation: keep all ten out of grid_assets and grid_asset_observations pending human review. Obtain an official asset-ID/coordinate crosswalk for the five strongest candidates and written DTL confirmation for BTPS. No evidence in this pilot supports spare-capacity, connectivity, or connection-feasibility claims.

## Integrity checks

The source candidate CSV SHA-256 and production database SHA-256 were compared before/after. SQLite integrity_check returned ok; final counts were 4 assessments, 0 grid assets, 0 grid observations and 85 CEA observations. The unchanged database hash confirms that assessment snapshots and all other database records remained byte-for-byte unchanged. No database or source candidate record was written.

## Output files

- Pilot CSV: data/osm_candidate_review/phase_5_2_verification_pilot.csv
- Report: data/osm_candidate_review/phase_5_2_verification_report.md
