# CEA Regional Electricity Context (Phase 3 Step 4)

## Sources inspected

The importer accepts the two provided one-page, text-extractable PDFs in `data/cea/`:

| File | Title printed in PDF | Reporting period | Revision | Unit |
|---|---|---|---|---|
| `Power_Supply_Position_-_Energy.pdf` | Energy Power Supply Position Report (Revised) | August 2026; cumulative April–August 2026 | Revised | MU net |
| `Power_Supply_Position_-_Peak.pdf` | Peak Power Supply Position Report (Revised) | August 2026; cumulative April–August 2026 | Revised | MW net |

Both reports say values were compiled from State Utilities/Electricity Departments and rounded to the nearest whole MU or MW. They contain state/system/region rows, five regional aggregates, and All India. `DVC` and `Others` are retained as `system` geography rather than misclassified as a state. The reports do not give coordinates or local asset identifiers. No report publication date is printed; the importer leaves it null. PDF metadata creation timestamps are not treated as official publication dates.

The reports' own footnotes and their text are preserved. These include the July 2026 missing-data caveat for Andaman–Nicobar (`(**)`), the standalone-system caveat (`#`), the directly connected ISTS entities included in regional totals (`##`), and the Bangladesh exclusion (`*`). Values are never recomputed from component rows or reconciled with displayed percentages. The Andaman–Nicobar row keeps August report context, records June 2026 as substituted data vintage under `(**)`, and remains on hold pending review of its monthly/cumulative interpretation. Footnote markers are excluded from normalized geography names and retained in provenance.

The generated dry-run review file `data/cea/cea_context_dry_run.json` contains 43 Energy rows and 44 Peak rows: 87 accepted, 85 eligible, 2 held for review, 0 rejected, 0 duplicates, 21 source-flagged rows, and 0 imported. Each report includes one All India row, five region rows, 35 state/UT rows, and source-defined system rows (two in Energy, three in Peak). Peak `Others` records retain their original label and are keyed separately by parent region (Western Region and North-Eastern Region).

Karnataka values verified against the source tables:

| Metric | August 2026 | April–August 2026 |
|---|---:|---:|
| Energy requirement | 8,941 MU | 45,673 MU |
| Energy supplied | 8,939 MU | 45,653 MU |
| Energy not supplied | 2 MU | 21 MU |
| Peak demand | 16,894 MW | 18,514 MW |
| Peak met | 16,894 MW | 18,478 MW |
| Demand not met | 0 MW | 36 MW |

## Storage and provenance

`cea_regional_observations` is separate from `grid_assets` and its observations. One row represents one source geography, parent region where applicable, metric, reporting month/year, and report revision. `parent_region` is part of the normalized identity for system rows with repeated names. Actual data-vintage month/year/status are stored separately from the report's reporting month/year. Monthly start/end dates and cumulative April-to-report-month start/end dates are separate. Energy and peak have separate named columns; only the columns for the row's metric are populated. Monthly figures and cumulative April-to-report-month figures remain distinct. Units are stored as `MU net` or `MW net`. Revision, source filename, local source reference, report month, retrieval time, content hash vintage, source title and quality/provenance notes are retained. No publication date or public document URL is fabricated.

The unique import fingerprint makes repeat imports of identical report rows idempotent. The PDF hash is part of that fingerprint, so a changed source vintage is retained. Exact duplicates, same-file identity collisions, and differing existing observations are reported. Conflicting or held rows are not imported automatically. Revised observations are not overwritten. Similar names are not reconciled. This module does not write grid assets, calculate spare capacity, assess a site's grid feasibility, or claim connectivity.

The startup migration only creates the regional context table if it does not exist. It does not drop, rewrite, or merge existing project tables or records.

## Import and API

Run from `backend`:

```powershell
python -m app.cli.import_cea_context `
  --energy ..\data\cea\Power_Supply_Position_-_Energy.pdf `
  --peak ..\data\cea\Power_Supply_Position_-_Peak.pdf `
  --output ..\data\cea\cea_context_dry_run.json
```

For a read-only application-data check, omit `--commit` and inspect `data/cea/cea_context_dry_run.json`; this is the exact command already used to produce that report.

This is a dry run. Each observation preview includes the original row, normalized source/geography names, parent region, reporting and cumulative date ranges, parsed values, unit, revision, source vintage, footnotes, quality notes, eligibility and review reason. It extracts only when title, period, unit heading, table shape and row labels are recognized. Parsing issues fail the report closed. Source-reviewed footnotes can remain eligible with their caveats; Andaman–Nicobar is held. Persistence requires adding `--commit`, and only eligible rows can be written. For safety, the CLI wraps both reports in one outer transaction and rolls both back if either report has parsing issues or an exception occurs. Dry-run is not a manual review substitute.

- `GET /api/cea-context/periods`
- `GET /api/cea-context/energy`
- `GET /api/cea-context/peak`

Energy and peak endpoints accept `geography_name`, `geography_type`, `reporting_month`, `reporting_year`, `revision_status`, `limit`, and `offset`. System rows such as DVC and Others are exposed with geography type `system` and their `parent_region` when identified by source table section.

Manual read verification after a reviewer explicitly chooses to commit:

```powershell
cd backend
python -m app.cli.import_cea_context `
  --energy ..\data\cea\Power_Supply_Position_-_Energy.pdf `
  --peak ..\data\cea\Power_Supply_Position_-_Peak.pdf `
  --output ..\data\cea\cea_context_import.json `
  --commit
uvicorn app.main:app --reload
```

Then open `http://127.0.0.1:8000/docs` or query `http://127.0.0.1:8000/api/cea-context/periods`, `http://127.0.0.1:8000/api/cea-context/energy?geography_name=Karnataka&geography_type=state&reporting_month=8&reporting_year=2026&revision_status=revised`, and the corresponding `/peak` route. Omit `--commit` for a dry run; do not issue it unless persistence of the reviewed source rows is intended.

## Limitations

- These are broad state/system/region supply statistics, not substation measurements or asset capacity.
- The values are rounded, and report footnotes indicate matching/capping rules. The importer preserves report values as printed.
- The report has no site coordinates, asset identifiers, transformer ratings, transformer loading, spare capacity, feeder topology, or local electrical connectivity.
- A revised report does not itself state a publication date in the supplied PDF; retrieval time and file hash are kept instead.
- PDF parsing is intentionally constrained to the two inspected report layouts. An unfamiliar title, period, unit heading or ambiguous geography blocks import until reviewed and supported.
- No records have been committed by the development verification run; see the generated dry-run report for extracted, eligible, held, rejected, duplicate, and conflict counts.
