# Manual review report — NPP March 2026 monthly substation pilot

## Source and scope

- Official source: [National Power Portal published reports](https://www.npp.gov.in/publishedReports), Transformation Capacity → Sub Station Commissioned Monthly.
- Exact Excel URL: <https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2026/MAR/trans6-2026-03.xls>
- Downloaded: 4 November 2026 (17,920 bytes; legacy OLE `.xls`; opened locally in Excel Compatibility Mode).
- Retrieval timestamp in the dry-run report: 4 November 2026, 13:37:38 UTC (`2026-11-04T13:37:38.179574+00:00`).
- Workbook sheet: `ss_competed_monthly`.
- Report title: `Sub-Stations (220 kV and above) Commissioned/Ready for commissioning During -MAR 2026`.
- Reporting/as-of date: 31 March 2026.
- Paired [NPP PDF report](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2026/MAR/trans6-2026-03.pdf) generated timestamp: 30 April 2026, 15:12:18 (the Excel workbook has no separate publication timestamp in the inspected rows).
- Source rows inspected: the report headers, central-sector group heading, and five individual records (source serials 1–5; sheet rows 7–11).
- Staging records prepared: 5. No records were written to the database.

## Review outcome

| Outcome | Count | Details |
|---|---:|---|
| CLI dry-run accepted/proposed | 5 | Each row has a source serial, descriptive substation label, voltage ratio, reported capacity value/unit and executing agency. |
| Rejected by importer validation | 0 | The staging fields satisfy existing importer validation. “Accepted” means staging validation only, not engineering or asset verification. |
| Flagged for human review | 5 | Status and capacity semantics are ambiguous; names are project/equipment descriptions; no coordinates or reliable row-level state/district fields; source `ISTS / Intra State` column is not stored by the importer. |

## Per-record flags

| Source serial | Source name/location clue | Reported value | Review flag |
|---:|---|---|---|
| 1 | Kotputli PG; Rajasthan/Bikaner project text | `500` `MW/MVA` | Reported aggregate corresponds to a label containing `1x500 MVA`, but whether report value is MW or MVA and whether the row represents total transformer nameplate is not established by the report header. Combined commissioning/ready category. |
| 2 | Navsari (New); Gujarat project text | `500` `MW/MVA` | Label contains `1x500 MVA`; reported unit remains ambiguous as `MW/MVA`. Combined commissioning/ready category. |
| 3 | Fatehgarh-III; Rajasthan project text | `1000` `MW/MVA` | Label contains `2x500MVA`; report value may represent the reported addition/project entry. Not normalized as transformer rating. Combined commissioning/ready category. |
| 4 | Bhadla-III; Rajasthan project text | `1500` `MW/MVA` | Label contains `3x500 MVA`; report value is not independently established as total nameplate. Combined commissioning/ready category. |
| 5 | Ananthpuram / Ananthapur and Kurnool, Andhra Pradesh project text | `1500` `MW/MVA` | Label contains `3x500 MVA`; project text also mentions solar-zone MW values, increasing risk of conflating project and transformer capacity. Combined commissioning/ready category. |

## Missing or ambiguous information

- The report title groups **commissioned** and **ready for commissioning**; there is no row-level field that distinguishes the two. The staging status `commissioned_or_ready_for_commissioning` represents only that source bucket.
- Capacity column is explicitly `Capacity (MW/MVA)`. Values are copied exactly and kept with that ambiguous unit. Text in names mentions transformer quantities and MVA but is not sufficient to change the column unit or assert total installed nameplate capacity.
- These records describe monthly commissioning/ready entries or capacity additions, not current transformer loading or available spare capacity.
- `ISTS / Intra State` is `ISTS` in all five inspected rows but is not supported by the current staging/importer schema; retained in this report only.
- Executing agency is `PGCIL`, but the importer stores it only in source raw values and does not identify normalized asset owner.
- No coordinates. State/city clues within project/descriptive labels were not parsed into normalized location fields.
- No row-level completion date is provided; `Month of Completion` remains empty. March 2026 is kept as report period metadata.
- No external asset IDs. `Internal Asset ID` remains empty; no approximate name matching or merging was done.
- The report concerns 220 kV-and-above infrastructure by title; no independent voltage criteria were applied to staged rows.

## Data handling

The staging file preserves the five source name, voltage-ratio, executing-agency, serial and capacity values. The source report title is kept as CLI metadata; status uses the importer’s accepted combined bucket. No capacity is mapped to `transformer_rating_mva`; no location, owner or asset ID was invented. Dry-run only.
