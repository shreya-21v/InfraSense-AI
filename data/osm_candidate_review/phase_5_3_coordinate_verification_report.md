# Phase 5.3 — Authoritative Grid Asset Coordinate Verification

Generated: 2026-11-12T11:47:08+00:00

## Result

All ten Phase 5.2 candidates were investigated. No candidate-specific official latitude/longitude pair or geospatial boundary was accessible in the public sources reviewed, so no geodesic difference was calculated. The official latitude/longitude and distance columns are blank. No coordinate was inferred, geocoded, or taken from OSM as independent verification.

Phase 5.2 identity outcomes are preserved separately from coordinate outcomes. Nine candidates have identity-level official evidence but unverified coordinates. Badarpur has insufficient location evidence because DTL identifies a switchyard inside the wider plant complex without linking that footprint to the OSM polygon.

| Coordinate verification outcome | Count |
|---|---:|
| exact_coordinates_corroborated | 0 |
| approximate_location_corroborated | 0 |
| identity_only_coordinates_unverified | 9 |
| conflicting_location_evidence | 0 |
| insufficient_location_evidence | 1 |
| source_unavailable | 0 |

No record is classified approximate_location_corroborated: official locality/address text is available, but it is not a georeferenced point or boundary and was not converted into one. No conflicting coordinate evidence was found.

## Candidate summary

| OSM identity | OSM candidate | Official station name | Phase 5.2 identity | Coordinate outcome | Location evidence / limitation |
|---|---|---|---|---|---|
| way/265866413 | Geeta Colony | Geeta Colony | corroborated_identity | identity_only_coordinates_unverified | DTL/CEA identify Geeta Colony and the station locality; no official point or boundary. |
| way/76842477 | Gazipur | Gazipur | corroborated_identity | identity_only_coordinates_unverified | DTL lists 220 kV Gazipur and a Gazipur locality address; this does not verify the OSM point. |
| way/70255404 | I.P.Station | Indraprastha (IP Station) | corroborated_identity | identity_only_coordinates_unverified | DTL lists Indraprastha at IP Station; alias/address supports identity but not coordinates. |
| way/176492791 | Lodhi Road | Lodhi Road | corroborated_identity | identity_only_coordinates_unverified | DTL lists Lodhi Road near CGO Complex; no numeric coordinate or geospatial boundary. |
| way/458301236 | Maharanibagh | Maharani Bagh (PG); separate Maharani Bagh (DTL) station | corroborated_identity | identity_only_coordinates_unverified | CTUIL/POWERGRID support Maharani Bagh (PG); DTL lists a separate local facility. Neither footprint has official coordinates. |
| way/379883517 | Masjid Moth | Masjid Moth | corroborated_identity | identity_only_coordinates_unverified | DTL lists Masjid Moth and locality address; no coordinate comparison. |
| way/190261103 | Okhla | Okhla | corroborated_identity | identity_only_coordinates_unverified | DTL lists Okhla and OCC minutes identify the station, but neither gives OSM polygon coordinates. |
| way/1044787680 | Tughlakabad | TUGLAKABAD (POWERGRID GIS) | corroborated_identity | identity_only_coordinates_unverified | POWERGRID/DTL identify Tughlakabad and POWERGRID has a postal address; no point coordinate. |
| way/296571992 | Harsh Vihar Substation | Harsh Vihar | corroborated_identity | identity_only_coordinates_unverified | DTL lists Harsh Vihar and locality; OCC equipment record is not a coordinate. |
| way/65462590 | Badarpur Thermal Power Station | BTPS / 220 kV substation | partially_corroborated | insufficient_location_evidence | DTL confirms a 220 kV BTPS switchyard inside the wider complex, but no geometry links that switchyard to the OSM polygon. |

## Official source investigation

| Source | Accessed information | Coordinate limitation |
|---|---|---|
| DTL [List of Substations](https://www.dtl.gov.in/content/326_1_ListofSubstations.aspx) | Names and locality/postal addresses; page content says last updated 14 May 2025. | No lat/lon, CRS, point/boundary type or positional precision. |
| POWERGRID [Sub-Stations](https://www.powergrid.in/en/substation) | Delhi station names and AIS/GIS type, including Maharani Bagh and Tughlakabad. | No coordinate fields or geometry. |
| POWERGRID [Tughlakabad bid PDF](https://apps.powergrid.in/pgciltenders/Files/0c73a405-785d-4427-9674-821922c1c63f/Final_published_GeM-Bidding-5408917.pdf) | PDF p. 5/9 gives postal address for Tughlakabad GIS substation. | Address only; no numeric coordinates. |
| CTUIL [Tentative Coordinates of RE PS](https://ctuil.in/Tentative-Coordinates-of-RE-PS) | Public index links coordinate documents for named RE pooling stations. | None of the ten station names appears in the list; no coordinate source for this pilot. |
| CEA [Power Map of Delhi, p. 37](https://www.cea.nic.in/api/dashboardReports/view-pdf/en/6ae49798-a9f6-42fc-ae4e-89125f7db6b3) | January 2024 220 kV-and-above existing/proposed network map. | Representative/not to scale; no coordinate table or CRS. |
| SAC/ISRO [Energy Map About](https://vedas.sac.gov.in/energymap/site/about.html?lang=english) and [portal](https://vedas.sac.gov.in/energymap/view/powergis.jsp) | Public layer/metadata access for substation and line layers. | Actual spatial features require authorized login. |
| SAC/ISRO [User Guide](https://vedas.sac.gov.in/powergis_main/site/content/geospatial_energy_map_India_user_guide.pdf) | Shows Substations fields including utility, owner, voltage, latitude/longitude, transformer, district and village. | Specific records, CRS, coordinate type/precision and current vintage not publicly accessible. |

The Phase 5.2 DTL, CEA, CTUIL and POWERGRID references were also rechecked. They corroborate names, utility, voltage class or localities, but do not provide the selected candidates' exact coordinates. No public DTL GIS export/API or POWERGRID coordinate table was found in the pages inspected.

### Access status

- Successfully accessed public DTL station listings, POWERGRID station listing and Tughlakabad bid PDF, CTUIL coordinate index, CEA map and SAC/ISRO public portal metadata/user guide.
- SAC/ISRO Energy Map feature data are restricted to authorized users. No credentials were used and no restricted data were accessed.
- Candidate-specific CTUIL coordinate files were not found. Public DTL/POWERGRID pages inspected did not expose downloadable candidate GIS geometry.
- source_unavailable outcome count is zero because official identity/location text was available; the restricted coordinate layer is reflected as unverified/insufficient, not as an identity-source failure.

## Coordinate reference and comparison

All ten stored OSM features are OSM ways with polygon geometry. The assessment snapshot uses the Overpass out-center representative point for each way, a centroid-like display point rather than a surveyed coordinate. The snapshot does not record a CRS or positional accuracy. The existing application uses WGS84 geodesic calculations, but no conversion was performed in this audit.

No official coordinate pair was obtained. Therefore official CRS, coordinate type, precision, expected positional uncertainty, conversion method and geodesic difference are not established. An arbitrary distance threshold was not applied.

## Badarpur special review

OSM way/65462590 is named Badarpur Thermal Power Station, has power=substation, and is stored as a polygon. DTL lists a 220 kV BTPS substation within the Badarpur Thermal Power Station complex and planning material refers to a switchyard. The official sources establish a grid switchyard in the complex, but do not prove that the OSM polygon is the switchyard rather than the wider plant/complex boundary or another electrical installation. No official coordinate/boundary crosswalk was available. Keep it excluded pending DTL geospatial confirmation.

## Recommendations

1. Seek authorized read-only access to the SAC/ISRO Energy Map substation layer through its documented nodal-officer route. Request feature ID, geometry, CRS, source utility/owner, voltage, update date and geometry/coordinate method.
2. Request DTL and POWERGRID coordinate or GIS crosswalks for their respective facilities. Preserve distinct co-located DTL and POWERGRID assets at Maharani Bagh.
3. For any future coordinate comparison, retain the source geometry and CRS, document conversion, and calculate a geodesic distance only if both official and OSM coordinate pairs are available and refer to comparable points.
4. The nine identity-corroborated sites may proceed to manual source follow-up, but none is coordinate-verified. Keep Badarpur excluded until the mapped polygon is resolved.

## Database and input integrity

The three input-file SHA-256 values and production database SHA-256 were recorded before and after. SQLite was opened read-only; integrity_check returned ok and table counts remained unchanged. The original candidate CSV, Phase 5.2 CSV/report and database were not written. No assets or observations were inserted.

## Output files

- Coordinate verification CSV: data/osm_candidate_review/phase_5_3_coordinate_verification.csv
- This report: data/osm_candidate_review/phase_5_3_coordinate_verification_report.md
