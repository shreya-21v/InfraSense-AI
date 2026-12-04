import type { MouseEvent } from 'react'
import type { Assessment } from '../types'
import { deriveGridEvidenceOverview, finiteCount, type CeaRow, type EvidenceState } from '../services/gridEvidenceOverview'

const DETERMINATION = 'Site-specific grid feasibility has not been determined.'

function openGridDetails(event: MouseEvent<HTMLAnchorElement>) {
  const section = document.getElementById('detail-grid')
  if (section instanceof HTMLDetailsElement) section.open = true
  // Preserve normal hash navigation while ensuring the containing disclosure is open first.
  if (!section) event.preventDefault()
}

function DetailLink({ area, targetId }: { area: string; targetId: string }) {
  return <a href={`#${targetId}`} onClick={openGridDetails} className="mt-3 inline-flex rounded-md text-xs font-semibold text-teal-800 underline decoration-teal-300 underline-offset-2 hover:text-teal-950 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700" aria-label={`View ${area} details`}>View detailed grid evidence</a>
}

function stateStyle(state: EvidenceState) {
  if (state === 'failed') return 'border-red-200 bg-red-50 text-red-800'
  if (state === 'partial' || state === 'empty' || state === 'insufficient' || state === 'unavailable') return 'border-amber-200 bg-amber-50 text-amber-900'
  return 'border-slate-200 bg-slate-100 text-slate-700'
}

function State({ state, label }: { state: EvidenceState; label: string }) {
  return <span className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${stateStyle(state)}`}>{label}</span>
}

function showCount(value: number | null, label: string) {
  return value === null ? null : <p className="mt-2 text-xs text-slate-700"><span className="font-semibold">{label}:</span> {value.toLocaleString()}</p>
}

function valueOrNotRecorded(value: unknown) {
  return typeof value === 'string' && value.trim() ? value : 'Not recorded'
}

function observationPeriod(row: CeaRow) {
  const month = finiteCount(row.reporting_month)
  const year = finiteCount(row.reporting_year)
  if (month === null || year === null) return 'Reporting period not recorded'
  const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${monthNames[month - 1] ?? month} ${year}`
}

function CeaObservationDetails({ row }: { row: CeaRow }) {
  const isEnergy = row.metric_type === 'energy'
  const values: Array<[string, unknown, string]> = isEnergy
    ? [['Requirement', row.monthly_energy_requirement_mu, 'MU net'], ['Supplied', row.monthly_energy_supplied_mu, 'MU net'], ['Not supplied', row.monthly_energy_not_supplied_mu, 'MU net']]
    : [['Peak demand', row.monthly_peak_demand_mw, 'MW net'], ['Peak met', row.monthly_peak_met_mw, 'MW net'], ['Demand not met', row.monthly_demand_not_met_mw, 'MW net']]
  return <li className="rounded-lg border border-slate-200 bg-white p-2.5">
    <p className="text-xs font-semibold text-slate-800">{valueOrNotRecorded(row.geography_name)} · {observationPeriod(row)} · {valueOrNotRecorded(row.revision_status)}</p>
    <p className="mt-1 text-[11px] text-slate-600">{values.map(([label, value, unit]) => `${label}: ${typeof value === 'number' && Number.isFinite(value) ? `${value.toLocaleString()} ${unit}` : 'Not recorded'}`).join(' · ')}</p>
    <p className="mt-1 break-words text-[10px] text-slate-500">Publication date: {valueOrNotRecorded(row.source_publication_date)} · Source vintage: {valueOrNotRecorded(row.source_vintage)} · Retrieved: {valueOrNotRecorded(row.retrieved_at)}</p>
  </li>
}

export function GridEvidenceOverview({ assessment }: { assessment: Assessment }) {
  const model = deriveGridEvidenceOverview(assessment)
  const { registered, osm, cea, gaps, sourceGaps } = model
  const hasGridScreeningPanel = assessment.grid_screening !== null && typeof assessment.grid_screening === 'object'
  const target = (subsectionId: string) => hasGridScreeningPanel ? subsectionId : 'detail-grid'
  const verificationText = registered.verifications.length
    ? registered.verifications.map(([status, count]) => `${status}: ${count}`).join(' · ')
    : 'Per-asset verification details are not recorded.'

  return <section aria-labelledby="grid-evidence-overview-title" className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.14em] text-teal-800">Saved grid evidence</p>
        <h2 id="grid-evidence-overview-title" className="mt-1 text-xl font-bold text-slate-950">Grid Evidence Overview</h2>
      </div>
      <p role="note" aria-label="Grid feasibility determination" className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm font-bold leading-relaxed text-slate-950">{DETERMINATION}</p>
    </div>

    <div className="mt-4 grid gap-3 sm:grid-cols-2">
      <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Registered Grid Infrastructure</h3><State state={registered.state} label={registered.label} /></div>
        {showCount(registered.totalAssets, 'Registered assets returned')}
        {showCount(registered.coordinateValidAssets, 'Coordinate-valid assets')}
        <p className="mt-2 text-xs leading-relaxed text-slate-600">{registered.explanation}</p>
        <details className="mt-2">
          <summary className="cursor-pointer text-xs font-medium text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700">Verification status details</summary>
          <p className="mt-1 text-xs text-slate-600">{verificationText}</p>
        </details>
        <DetailLink area="registered infrastructure" targetId={target('grid-detail-registered')} />
      </article>

      <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">OpenStreetMap Observations</h3><State state={osm.state} label={osm.label} /></div>
        {showCount(osm.count, 'Mapped features')}
        <p className="mt-1 text-xs text-slate-600">Retrieved: {valueOrNotRecorded(osm.retrievedAt)}</p>
        <p className="mt-2 text-xs leading-relaxed text-slate-600">{osm.explanation}</p>
        <p className="mt-2 text-[11px] font-medium text-teal-800">{osm.source} · Community-mapped observations, not verified utility records.</p>
        <DetailLink area="OpenStreetMap observations" targetId={target('grid-detail-osm')} />
      </article>

      <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">CEA Regional Context</h3><State state={cea.state} label={cea.label} /></div>
        <p className="mt-2 text-xs text-slate-700">Requested: {valueOrNotRecorded(cea.requested)} · Matched: {valueOrNotRecorded(cea.matched)}</p>
        <p className="mt-1 text-xs text-slate-700">Saved observations: {cea.energy.length} energy · {cea.peak.length} peak</p>
        <p className="mt-2 text-xs leading-relaxed text-slate-600">Regional statistics provide context only; they are not site-specific capacity, transformer loading, spare capacity, or connectivity.</p>
        {cea.reason ? <p className="mt-2 text-xs text-amber-900">{cea.reason}</p> : null}
        {cea.energy.length + cea.peak.length > 0 ? <details className="mt-2">
          <summary className="cursor-pointer text-xs font-medium text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700">Reporting periods, revisions and sources</summary>
          <ul className="mt-2 space-y-2">{[...cea.energy, ...cea.peak].slice(0, 6).map((row, index) => <CeaObservationDetails key={`${String(row.id ?? 'observation')}-${index}`} row={row} />)}</ul>
        </details> : <p className="mt-2 text-xs text-amber-900">No saved energy or peak observation is available for this assessment.</p>}
        {cea.qualityNote ? <p className="mt-2 text-[11px] text-slate-500">{cea.qualityNote}</p> : null}
        <DetailLink area="CEA regional context" targetId={target('grid-detail-cea')} />
      </article>

      <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">Evidence Gaps</h3><span className="text-[11px] font-medium text-slate-500">Saved entries</span></div>
        {gaps.length ? <details className="mt-2" open={gaps.length <= 3}>
          <summary className="cursor-pointer text-xs font-medium text-slate-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700">View recorded gaps and actions ({gaps.length})</summary>
          <ul className="mt-2 space-y-2">{gaps.map((gap, index) => <li key={`${gap.category}-${index}`} className="text-xs leading-relaxed text-slate-700"><span className="font-semibold text-slate-800">{gap.category}: </span>{gap.text}</li>)}</ul>
        </details> : <p className="mt-2 text-xs leading-relaxed text-slate-600">No additional gap entries were recorded in this snapshot. This does not mean the site is fully assessed or feasible.</p>}
        {sourceGaps.length ? <ul className="mt-2 space-y-1 text-xs text-amber-900">{sourceGaps.map((item) => <li key={item}>{item}</li>)}</ul> : null}
        <DetailLink area="recorded evidence gaps" targetId={target('grid-detail-gaps')} />
      </article>
    </div>
  </section>
}
