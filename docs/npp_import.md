# NPP substation report investigation and controlled import

Reviewed 4 November 2026. Portal listing and report links can change; this records the specific public examples inspected and does not imply the reports are current asset inventory.

## Reports inspected

The [National Power Portal published reports page](https://www.npp.gov.in/publishedReports) listed the Transformation Capacity report category. At review time it showed a transmission-report vintage of **AS ON MAR-2026**. The monthly and yearly report entries displayed PDF and XLS downloads. The progress report entry did not show active PDF/XLS downloads in the listing reviewed; the archived PDF below was publicly accessible. NPP calls the spreadsheet format XLS; it was not parsed in this step.

| Report category and inspected document | Publication/reporting date | Contents and extraction findings |
|---|---|---|
| Progress Status of Sub Station — [March 2025 PDF](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2025/MAR/trans5-2025-03.pdf), “REPORT INDICATING STATUS OF CONSTRUCTION OF SUB STATIONS (220 kV & ABOVE)” | As on 31 Mar 2025; generated 8 Apr 2025; 62 pages | Columns include serial number, substation name, voltage ratio (kV/kV), capacity (`No. x MVA`), award date, land/civil/materials/equipment progress percentages, capacity tested/commissioned (MVA), original/revised/anticipated commissioning dates, and remarks. Records can be planned, under construction, partly progressed, tested/commissioned, yet to be awarded, or described by free text. Project capacity and tested/commissioned capacity are separate columns. No coordinates; geography sometimes appears in names/remarks rather than dedicated state/district columns. The report title says 220 kV and above but visible entries include lower voltage facilities, so the title is not a safe row-level validation rule. |
| Sub Station Commissioned Monthly — [March 2025 PDF](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2025/MAR/trans6-2025-03.pdf), “Sub-Stations (220 kV and above) Commissioned/Ready for commissioning During -MAR 2025” | As on 31 Mar 2025; generated 8 Apr 2025; 4 pages | Columns include serial number, substation name, voltage ratio, executing agency, and capacity (MW/MVA); report includes sector/agency groupings. Title combines commissioned and ready-for-commissioning. Rows can describe a new facility or augmentation/replacement; an augmentation value may be only the increase (for example, enhancement from 100 MVA to 160 MVA represented as a 60 MVA addition), not total installed transformer nameplate. No coordinates. |
| Sub Station Commissioned Yearly — [FY 2024–25 PDF](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2025/MAR/trans7-2025-03.pdf), “Sub-Stations Completed During FY - 2024-25” | As on 31 Mar 2025; generated 8 Apr 2025; 17 pages | Columns include serial number, substation name, voltage ratio (kV/kV), capacity (MW/MVA), executing agency, and month of completion. Grouped sector/agency totals and entries reported late may occur. Completion can include capacity additions or augmentation; no coordinates or dedicated reliable state/district fields. |

An earlier monthly report was also inspected as a format check: [June 2022 monthly PDF](https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2022/JUN/trans6-2022-06.pdf), as on 30 Jun 2022. Its heading likewise described commissioned/ready-for-commissioning during that month and its columns included name, voltage ratio, executing agency and capacity (MW/MVA). These example vintages are historical and must not be represented as current inventory.

## Supported data and unavailable fields

The report rows can carry a source substation name and voltage ratio. Depending on report type, they can also carry reported project/period capacity and unit, executing agency, report status/remarks/progress, and a reporting or completion date. None of the inspected tables supplied coordinates. State, district and city were not dependable dedicated row fields; text embedded in names or comments is not auto-parsed. The documents do not provide per-transformer nameplate identity, current transformer loading, available spare capacity, site connection availability, or feeder topology.

The capacity values are intentionally not normalized into `transformer_rating_mva`: progress report values may be project capacity or capacity tested/commissioned, and monthly/yearly entries can state commissioned-period additions or augmentation increments. `MW`, `MVA`, `MW/MVA`, and `No. x MVA` must remain distinct as source-reported units/expressions. They cannot be substituted for actual loading or available capacity.

## Controlled import workflow

The importer accepts a human-reviewed CSV, not the source PDF/XLS. Reviewers should verify every staged row against the original report and select a reviewed status. It supports report types `progress_status`, `commissioned_monthly`, and `commissioned_yearly`; the exact source row values, report title/type, reporting date, source URL and capacity semantics are stored in the observation raw payload. Retrieval timestamp is stored independently. The NPP executing agency remains in raw source values and is not asserted as normalized asset owner.

The CSV has these exact headers:

```text
NPP Serial No,Name of Sub Stations,Voltage Ratio (kV/kV),Reported Capacity Value,Reported Capacity Unit,Executing Agency,Month of Completion,NPP Status,Internal Asset ID
```

Allowed reviewed status values are `planned`, `under_construction`, `tested`, `commissioned`, `ready_for_commissioning`, `commissioned_or_ready_for_commissioning`, `completed_during_fy`, `cancelled`, and `unknown`. Status is not inferred from percentages or remarks. The existing normalized operational-status field only maps planned and under-construction directly; all other values remain exact on the provider observation and normalize to `unknown` so report wording does not overstate operational status.

Run from `backend`:

```powershell
..\.venv\Scripts\python.exe -m app.cli.import_npp_substations `
  --input .\reviewed-npp-rows.csv `
  --report-type commissioned_monthly `
  --report-title "Sub-Stations Commissioned/Ready for commissioning During -MAR 2025" `
  --source-url "https://npp.gov.in/public-reports/cea/monthly/transmission/tc/2025/MAR/trans6-2025-03.pdf" `
  --reporting-date 2025-03-31 `
  --review-output .\npp-import-review.json
```

The default is dry-run. Inspect the JSON report; persistence requires rerunning the reviewed command with `--commit`. CSV parsing and row validation errors stop the batch. A database failure rolls back the batch. Dry-run reports proposed row actions but persists no records. No records were imported while implementing this step.

### Idempotency and reconciliation

An observation is considered an exact duplicate only when provider, source URL and canonical raw row payload match. Duplicate imports are skipped. A new source record is not linked based on name or proximity. A reviewer may explicitly set `Internal Asset ID` to attach an observation to an existing substation; linking a different asset category or unknown ID is rejected. Source observations are retained independently. If an explicitly linked same-reporting-date NPP observation differs in name, voltage ratio, or reported capacity expression/value/unit, the normalized asset is marked `conflicting_records` and the new observation is retained. This flags a discrepancy for review; it does not decide which source value is correct.

NPP data is marked `authorized_unverified`, not independently verified. The importer does not set `verified_official`, add coordinates or owner details that are absent, calculate loading/spare capacity, assert connectivity, or make engineering recommendations. The raw source payload is internal and is not exposed through the grid asset read API.

## Current limitations

- Human transcription/CSV preparation is required; no PDF/XLS parser, portal downloader, or scheduler is included.
- Reviewed staging classifications can still contain human error. The importer validates field shape and controlled values, not the correctness of the transcription or interpretation.
- Source rows do not consistently identify a single transformer or distinguish total transformer nameplate from capacity addition.
- NPP publications are reports, not a complete current geospatial asset registry. Their dates and categories differ and may include reporting delays.
- No NPP rows were committed; the registry continues to contain only pre-existing records.
