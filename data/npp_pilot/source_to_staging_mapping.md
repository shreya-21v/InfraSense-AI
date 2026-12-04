# NPP pilot source-to-staging mapping

Source file: [`trans6-2026-03.xls`](trans6-2026-03.xls), downloaded from the Excel link on the [NPP published reports page](https://www.npp.gov.in/publishedReports) on 4 November 2026. Report period: March 2026; workbook states “As on 31-Mar-26”.

Workbook sheet: `ss_competed_monthly` (NPP spelling as stored in the file).

| Source column / report metadata | Staging CSV field | Mapping decision |
|---|---|---|
| `Sl No` | `NPP Serial No` | Copy serial values 1–5 from the inspected sample. |
| `Name of Sub Stations` | `Name of Sub Stations` | Copy cell text verbatim, including project, transformer and SPV wording. Values are descriptive report labels and may not be canonical substation names. |
| `Voltage Ratio (kV/kV)` | `Voltage Ratio (kV/kV)` | Copy `400/220` verbatim for all five rows. |
| `Capacity (MW/MVA)` | `Reported Capacity Value`, `Reported Capacity Unit` | Copy numeric cell text as shown: 500, 500, 1000, 1500, 1500. Unit copied from the header exactly as `MW/MVA`. No conversion or transformer-rating normalization. |
| `Executing Agency` | `Executing Agency` | Copy `PGCIL`; not promoted to registry owner/utility. |
| `ISTS / Intra State` | No staging column | All five inspected cells read `ISTS`. Retained here for review; the current importer staging schema has no field for this source column and does not persist it. |
| Report title in A2: `Sub-Stations (220 kV and above) Commissioned/Ready for commissioning During -MAR 2026` | `NPP Status` | Set accepted CLI status `commissioned_or_ready_for_commissioning`, preserving the exact title here. It is a report-bucket interpretation, not a row-specific proof of commissioning. |
| Workbook date in E3: `As on 31-Mar-26`; month embedded in report title | CLI `--reporting-date 2026-03-31` | Store as reporting/as-of date. `Month of Completion` left blank because rows do not provide a distinct completion date and the report category includes ready-for-commissioning entries. |
| No external asset identifier in inspected columns | `Internal Asset ID` | Leave blank. No existing record was matched by name or location. |
| No state/district/city coordinate columns | No staging fields | Leave location fields absent. Any place/state text embedded in descriptive names remains unparsed. |

The paired [PDF report](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2026/MAR/trans6-2026-03.pdf) states that it was generated through NPP on **30 April 2026 at 15:12:18**. The Excel workbook itself provides the as-of date but no separate publication timestamp in the inspected rows. Retrieval date is **4 November 2026**; the CLI dry-run records a separate UTC retrieval timestamp.
