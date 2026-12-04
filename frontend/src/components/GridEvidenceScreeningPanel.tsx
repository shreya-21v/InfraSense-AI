import { AlertTriangle, Info, MapPin, ShieldAlert, Zap } from 'lucide-react'
import { GridProximityPanel } from './GridProximityPanel'
import { distanceBasisDescription } from '../services/assessmentDisplay'
import type { CEARegionalObservation, GridProximityAsset, GridScreeningResult } from '../types'

const DETERMINATION = 'Site-specific grid feasibility has not been determined.'

const STATUS_LABELS: Record<GridScreeningResult['status'], string> = {
  not_evaluated: 'Not evaluated',
  insufficient_data: 'Insufficient data',
  partially_evaluated: 'Partially evaluated',
  evaluated: 'Evidence checks evaluated',
}

function value(value: number | null | undefined, unit: string) {
  return value == null ? 'Unavailable' : `${value.toLocaleString()} ${unit}`
}

function period(row: CEARegionalObservation) {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${months[row.reporting_month - 1] ?? row.reporting_month} ${row.reporting_year}`
}

function retrievalLabel(status: GridScreeningResult['osm_infrastructure_observations']['status']) {
  switch (status) {
    case 'available': return 'Available'
    case 'partial': return 'Partially available'
    case 'successful_empty': return 'Search completed with no results'
    case 'failed': return 'Request failed'
    case 'not_recorded': return 'Historical snapshot not recorded'
  }
}

function regionalLabel(status: GridScreeningResult['regional_electricity_context']['status']) {
  if (status === 'available') return 'Available'
  if (status === 'partially_available') return 'Partially available'
  return 'Unavailable'
}

function CEAObservation({ row }: { row: CEARegionalObservation }) {
  const energy = row.metric_type === 'energy'
  const monthly = energy
    ? [
        ['Requirement', row.monthly_energy_requirement_mu, 'MU net'],
        ['Supplied', row.monthly_energy_supplied_mu, 'MU net'],
        ['Not supplied', row.monthly_energy_not_supplied_mu, 'MU net'],
      ] as const
    : [
        ['Demand', row.monthly_peak_demand_mw, 'MW net'],
        ['Met', row.monthly_peak_met_mw, 'MW net'],
        ['Not met', row.monthly_demand_not_met_mw, 'MW net'],
      ] as const
  const cumulative = energy
    ? [
        ['Requirement', row.cumulative_energy_requirement_mu, 'MU net'],
        ['Supplied', row.cumulative_energy_supplied_mu, 'MU net'],
        ['Not supplied', row.cumulative_energy_not_supplied_mu, 'MU net'],
      ] as const
    : [
        ['Demand', row.cumulative_peak_demand_mw, 'MW net'],
        ['Met', row.cumulative_peak_met_mw, 'MW net'],
        ['Not met', row.cumulative_demand_not_met_mw, 'MW net'],
      ] as const

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold text-slate-200">
          {row.geography_name} · {period(row)} · {row.revision_status}
        </p>
        <span className="font-mono text-[10px] text-slate-400">{row.unit}</span>
      </div>
      <div className="mt-2 grid gap-3 sm:grid-cols-2">
        <MetricGroup title={`Monthly (${row.reporting_period_start} to ${row.reporting_period_end})`} values={monthly} />
        <MetricGroup title={`Cumulative (${row.cumulative_period_start} to ${row.cumulative_period_end})`} values={cumulative} />
      </div>
      <p className="mt-2 break-words text-[10px] text-slate-500">
        {row.source_document_name} · Actual data vintage: {row.actual_data_vintage_year && row.actual_data_vintage_month
          ? `${row.actual_data_vintage_year}-${String(row.actual_data_vintage_month).padStart(2, '0')}`
          : row.actual_data_vintage_status ?? 'Unknown'}
        {' · Retrieved '}{row.retrieved_at ? new Date(row.retrieved_at).toLocaleString() : 'Not recorded'}
      </p>
      <p className="mt-1 break-words text-[10px] text-slate-500">Source: {row.source_provider} · Revision: {row.revision_status} · Publication date: {row.source_publication_date ?? 'Publication date not recorded'} · Source vintage: {row.source_vintage || 'Not recorded'}</p>
      {row.source_reference ? (
        <a href={row.source_reference} target="_blank" rel="noreferrer" className="mt-1 inline-block text-[10px] text-cyan-300 underline">
          CEA source document
        </a>
      ) : null}
      {row.quality_notes ? <p className="mt-1 text-[10px] text-amber-200/80">{row.quality_notes}</p> : null}
    </div>
  )
}

function MetricGroup({ title, values }: {
  title: string
  values: ReadonlyArray<readonly [string, number | null, string]>
}) {
  return (
    <div>
      <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-slate-500">{title}</p>
      <div className="space-y-1">
        {values.map(([label, amount, unit]) => (
          <div key={label} className="flex justify-between gap-2 text-[11px]">
            <span className="text-slate-400">{label}</span>
            <span className="font-mono text-slate-200">{value(amount, unit)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function closestAssets(data: GridScreeningResult): GridProximityAsset[] {
  return Object.values(data.registered_asset_proximity.snapshot.assets_by_category ?? {})
    .flat()
    .sort((a, b) => a.distance_km - b.distance_km)
}

function StatusPill({ status }: { status: GridScreeningResult['status'] }) {
  const style = status === 'evaluated'
    ? 'border-cyan-800 bg-cyan-950/50 text-cyan-200'
    : status === 'partially_evaluated'
      ? 'border-amber-800 bg-amber-950/40 text-amber-200'
      : 'border-slate-700 bg-slate-950 text-slate-300'
  return <span className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold ${style}`}>{STATUS_LABELS[status]}</span>
}

export function GridEvidenceScreeningPanel({ data }: { data?: GridScreeningResult }) {
  if (!data) {
    return (
      <section aria-label="Grid Evidence Screening" className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="flex items-center gap-2 text-lg font-bold text-white"><ShieldAlert className="h-4 w-4 text-amber-300" />Grid Evidence Screening</h2>
        <p className="mt-3 rounded-xl border border-amber-900/60 bg-amber-950/30 p-3 text-xs text-amber-100">{DETERMINATION}</p>
        <p className="mt-2 text-xs text-slate-400">No grid-screening snapshot was returned for this assessment.</p>
      </section>
    )
  }

  const power = data.facility_power_context
  const regional = data.regional_electricity_context
  const registered = data.registered_asset_proximity
  const osm = data.osm_infrastructure_observations
  const assets = closestAssets(data)
  const conflicts = assets.filter((asset) => asset.observation_conflict_detected).length

  return (
    <section aria-label="Grid Evidence Screening" className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-lg font-bold text-white"><ShieldAlert className="h-4 w-4 text-cyan-300" />Grid Evidence Screening</h2>
        <StatusPill status={data.status} />
      </header>

      <div className="flex items-start gap-2 rounded-xl border border-amber-900/60 bg-amber-950/30 p-3 text-xs leading-relaxed text-amber-100">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
        <div><strong>{data.determination}</strong><div className="mt-1 text-amber-100/80">This is evidence aggregation only. Proximity, regional supply, and nameplate ratings do not establish connectivity or available capacity.</div></div>
      </div>

      <div className="grid gap-3 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/45 p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><Zap className="h-4 w-4 text-cyan-300" />Facility power-demand context</h3>
          <p className="mt-1 text-[10px] text-slate-500">{power.quality_note}</p>
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
            <Metric label="Energy estimate" value={value(power.monthly_energy_mwh, 'MWh/month')} />
            <Metric label="Average operating power" value={value(power.average_operating_power_mw, 'MW')} />
            <Metric label="Peak demand" value={value(power.peak_demand_mw, 'MW')} />
            <Metric label="Peak input" value={power.user_declared_peak_value == null ? 'Not supplied' : value(power.user_declared_peak_value, power.user_declared_peak_unit ?? '')} />
          </div>
          <p className="mt-2 text-[10px] text-slate-500">Method: {power.energy_method ?? 'Unavailable'} · Classification: {power.energy_data_classification ?? 'Unavailable'}</p>
        </div>

        <div id="grid-detail-cea" className="rounded-xl border border-slate-800 bg-slate-950/45 p-4">
          <h3 className="text-sm font-semibold text-slate-100">CEA regional electricity statistics</h3>
          <p className="mt-1 text-[10px] text-slate-500">
            Status: {regionalLabel(regional.status)} · {regional.matched_state ? `State-level context for ${regional.matched_state}; not site-specific capacity or grid readiness.` : regional.unavailable_reason ?? 'No matching regional observation is available.'}
          </p>
          <div className="mt-3 space-y-2">
            {regional.energy_observations.map((row) => <CEAObservation key={row.id} row={row} />)}
            {regional.peak_observations.map((row) => <CEAObservation key={row.id} row={row} />)}
            {!regional.energy_observations.length && !regional.peak_observations.length ? (
              <p className="rounded-lg border border-slate-800 p-3 text-xs text-slate-400">No state-matched Energy or Peak observation is available.</p>
            ) : null}
          </div>
          <p className="mt-2 text-[10px] text-slate-500">{regional.quality_note}</p>
        </div>

        <div id="grid-detail-registered" className="rounded-xl border border-slate-800 bg-slate-950/45 p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100"><MapPin className="h-4 w-4 text-cyan-300" />Registered grid infrastructure</h3>
          <p className="mt-1 text-[10px] text-slate-500">Records in the application’s registered asset inventory. Status: {registered.status === 'not_recorded' ? 'Historical snapshot not recorded' : registered.status === 'insufficient_data' ? 'Insufficient coordinate data' : 'Proximity evaluated'}. {registered.quality_note}</p>
          <div className="mt-3 flex flex-wrap gap-2 text-[11px]">
            <Metric label="In-radius assets" value={String(registered.snapshot.total_assets)} />
            <Metric label="Coordinate-valid records" value={String(registered.snapshot.coordinate_valid_asset_count)} />
            <Metric label="Search radius" value={registered.snapshot.search_radius_km == null ? 'Not recorded' : `${registered.snapshot.search_radius_km} km`} />
            <Metric label="Conflicting nearby records" value={String(conflicts)} />
          </div>
          {assets.slice(0, 2).map((asset) => (
            <div key={asset.asset_id} className="mt-2 rounded-lg border border-slate-800/70 p-2.5">
              <p className="text-xs text-slate-300">
                  {asset.name ?? 'Name not recorded'} · {asset.category.replaceAll('_', ' ')} · {asset.distance_km.toFixed(2)} km · Stored status: {asset.verification_status.replaceAll('_', ' ')} · {asset.source_provider ?? 'Source not recorded'}
              </p>
              {asset.source_observations.length ? asset.source_observations.map((observation) => (
                <div key={observation.id} className="mt-1 text-[10px] text-slate-500">
                  <p>{observation.source_provider} · published {observation.source_publication_date ?? 'date not recorded'} · retrieved {new Date(observation.retrieved_at).toLocaleString()}</p>
                  {observation.source_reference ? <a href={observation.source_reference} target="_blank" rel="noreferrer" className="text-cyan-300 underline">Source record</a> : <span>Source reference not recorded</span>}
                  {observation.data_quality_notes.map((note, index) => <p key={`${observation.id}-${index}`} className="text-amber-200/80">{note}</p>)}
                </div>
              )) : (
                <p className="mt-1 text-[10px] text-slate-500">
                  Source date: {asset.source_publication_date ?? 'not recorded'} · last observation: {asset.last_observation_at ? new Date(asset.last_observation_at).toLocaleString() : 'not recorded'}
                  {asset.source_reference ? <> · <a href={asset.source_reference} target="_blank" rel="noreferrer" className="text-cyan-300 underline">Source record</a></> : ' · source reference not recorded'}
                </p>
              )}
            </div>
          ))}
          {!assets.length ? <p className="mt-2 text-xs text-slate-400">No nearby registered grid assets are available in the stored snapshot. This is not a complete area inventory and does not establish that infrastructure is absent.</p> : null}
        </div>

        <div id="grid-detail-osm" className="rounded-xl border border-slate-800 bg-slate-950/45 p-4">
          <h3 className="text-sm font-semibold text-slate-100">OpenStreetMap observations</h3>
          <p className="mt-1 text-[10px] text-slate-500">Community-mapped; not automatically verified utility assets. Status: {retrievalLabel(osm.status)} ({osm.status}) · Retrieved: {osm.retrieved_at ? new Date(osm.retrieved_at).toLocaleString() : 'Not recorded'}.</p>
          <p className="mt-1 text-[10px] text-slate-500">© OpenStreetMap contributors (ODbL). Proximity does not establish electrical connectivity or available capacity.</p>
          {osm.features.slice(0, 3).map((feature) => (
            <div key={`${feature.osm_type}/${feature.osm_id}`} className="mt-2 text-xs text-slate-300">
              {feature.name ?? 'Name not recorded'} · {feature.category ?? feature.power_tag ?? 'Category not recorded'} · {feature.distance_m == null ? 'Distance unavailable' : `${(feature.distance_m / 1000).toFixed(2)} km`} · {feature.osm_type}/{feature.osm_id}
              <span className="block text-[10px] text-slate-500">{distanceBasisDescription(feature)}</span>
              {feature.geometry_distance_m != null ? (
                <span className="block text-[10px] text-slate-400">
                  Supplementary geometry distance: {(feature.geometry_distance_m / 1000).toFixed(2)} km
                  {feature.geometry_is_contained ? ' (site inside polygon)' : ''}
                </span>
              ) : null}
              {feature.quality_flags.length ? <span className="block text-[10px] text-amber-200/80">{feature.quality_flags.join(', ')}</span> : null}
              {feature.tags && Object.keys(feature.tags).length > 0 ? <details className="mt-1"><summary className="cursor-pointer text-[10px] text-cyan-300">Raw OSM tags</summary><pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap break-words text-[10px] text-slate-400">{JSON.stringify(feature.tags, null, 2)}</pre></details> : <span className="block text-[10px] text-slate-500">Raw tags not recorded.</span>}
            </div>
          ))}
          {!osm.features.length ? <p className="mt-2 text-xs text-slate-400">{osm.status === 'successful_empty' ? 'The search completed successfully with no returned observations. This does not prove infrastructure is absent.' : osm.status === 'failed' ? `${osm.error ?? 'The request did not return usable data.'} A failed request does not show whether infrastructure is present.` : osm.status === 'not_recorded' ? 'The historical OSM snapshot was not recorded.' : 'No OSM observations are present in this snapshot.'}</p> : null}
          <p className="mt-2 text-[10px] text-slate-500">Source: {osm.source_name ?? 'OpenStreetMap'}{osm.source_url ? <> · <a className="text-cyan-300 underline" href={osm.source_url} target="_blank" rel="noreferrer">Overpass endpoint</a></> : ''} · Source data timestamp: {osm.source_data_timestamp ?? 'Not recorded'} · {osm.distance_basis_note ?? 'Straight-line geodesic distance to the Overpass bounding-box center for ways and relations; nodes use the OSM node coordinate.'}</p>
        </div>
      </div>

      <div id="grid-detail-gaps" className="grid gap-3 lg:grid-cols-2">
        <List title="Missing information" items={data.missing_information} empty="No additional missing fields were reported." />
        <List title="Recommended next actions" items={data.recommended_next_actions} empty="No next actions were recorded." />
      </div>

      <details className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
        <summary className="cursor-pointer text-xs font-semibold text-cyan-200">Registered proximity details and evidence limitations</summary>
        <div className="mt-3 space-y-3">
          <GridProximityPanel data={registered.snapshot} />
          <div className="rounded-xl border border-slate-800 p-3">
            <p className="mb-2 flex items-center gap-1 text-xs font-semibold text-slate-200"><Info className="h-3.5 w-3.5 text-amber-300" />Limitations and source status</p>
            <List title="Limitations" items={data.limitations} empty="No limitations were recorded." />
          </div>
        </div>
      </details>
    </section>
  )
}

function Metric({ label, value: metricValue }: { label: string; value: string }) {
  return <div className="rounded-lg border border-slate-800 bg-slate-900/50 px-2.5 py-2"><p className="text-[10px] text-slate-500">{label}</p><p className="mt-0.5 font-mono text-[11px] text-slate-200">{metricValue}</p></div>
}

function List({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-3">
    <h3 className="text-xs font-semibold text-slate-200">{title}</h3>
    {items.length ? <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-slate-400">{items.map((item, index) => <li key={`${index}-${item}`}>• {item}</li>)}</ul> : <p className="mt-2 text-[11px] text-slate-500">{empty}</p>}
  </div>
}
