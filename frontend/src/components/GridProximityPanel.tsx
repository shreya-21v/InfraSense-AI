import { AlertTriangle, MapPin, ShieldCheck } from 'lucide-react'
import type { GridProximityAsset, GridProximityResult } from '../types'

const CLASS_LABELS: Record<string, string> = {
  very_close: 'Very close (0–5 km)',
  nearby: 'Nearby (>5–10 km)',
  moderate_distance: 'Moderate distance (>10–25 km)',
  beyond_25_km: 'Beyond 25 km screening bands',
  outside_search_radius: 'Closest asset outside search radius',
  insufficient_data: 'Insufficient coordinate data',
}

const VERIFICATION_LABELS: Record<string, string> = {
  verified_official: 'Verified official',
  authorized_unverified: 'Authorized source, not independently verified',
  community_mapped_unverified: 'Community-mapped, unverified',
  pending_verification: 'Pending verification',
  conflicting_records: 'Conflicting records',
  missing_information: 'Missing information',
  unknown: 'Verification status unknown',
}

function verificationLabel(status: string) {
  return VERIFICATION_LABELS[status] ?? `${status.replaceAll('_', ' ')} (stored status)`
}

export function GridProximityPanel({ data }: { data?: GridProximityResult }) {
  if (!data || data.status === 'not_recorded') {
    return (
      <section aria-label="Registered grid infrastructure" className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="flex items-center gap-2 text-lg font-bold text-white"><MapPin className="h-4 w-4 text-teal-400" />Registered grid infrastructure</h2>
        <p className="mt-2 text-sm text-slate-300">Registered-asset proximity was not recorded for this historical assessment. This does not indicate whether infrastructure exists nearby.</p>
        <Guardrail />
      </section>
    )
  }

  const assets = Object.values(data.assets_by_category ?? {}).flat()
  const nearest = (category: string) => assets.filter((asset) => asset.category === category).sort((a, b) => a.distance_km - b.distance_km)[0]
  const closestSubstation = nearest('substation')
  const closestTransformer = nearest('power_transformer')
  const evaluated = data.status === 'evaluated'

  return (
    <section aria-label="Registered grid infrastructure" className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-bold text-white"><MapPin className="h-4 w-4 text-teal-400" />Registered grid infrastructure</h2>
          <p className="mt-1 text-xs text-slate-400">Records in the application’s registered asset inventory. This is a proximity search, not a complete area inventory.</p>
        </div>
        <span className="rounded-lg border border-teal-900 bg-teal-950/50 px-3 py-1.5 text-xs font-semibold text-teal-200">
          Proximity result: {CLASS_LABELS[data.classification] ?? 'Unclassified'}
        </span>
      </div>

      <p className="text-xs text-slate-400">Distances are straight-line geographic measurements to stored asset coordinates. They do not establish electrical connectivity, capacity or utility approval.</p>

      <div className="grid gap-3 sm:grid-cols-3">
        <Metric label="Search radius" value={data.search_radius_km == null ? 'Not recorded' : `${data.search_radius_km} km`} />
        <Metric label="Nearby registered assets" value={String(data.total_assets)} />
        <Metric label="Coordinate-valid registry assets" value={String(data.coordinate_valid_asset_count)} />
      </div>

      {!evaluated ? (
        <div className="rounded-xl border border-amber-900/70 bg-amber-950/30 p-4 text-sm text-amber-100">
          Insufficient data: this assessment has no usable registered-asset coordinates for proximity screening. The registry may be empty or records may lack usable coordinates; this does not establish that infrastructure is absent.
        </div>
      ) : null}

      <div className="grid gap-3 md:grid-cols-2">
        <Closest label="Closest registered substation" asset={closestSubstation} />
        <Closest label="Closest registered transformer" asset={closestTransformer} />
      </div>

      {assets.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Nearby asset evidence</h3>
          {assets.slice(0, 12).map((asset) => <AssetEvidence key={asset.asset_id} asset={asset} />)}
          {assets.length > 12 ? <p className="text-[11px] text-slate-500">Showing 12 of {assets.length} nearby assets; all are available from the registry API.</p> : null}
        </div>
      ) : evaluated ? <p className="text-sm text-slate-400">No coordinate-valid registered asset was returned within this search radius. This does not establish that electrical infrastructure is absent. Closest located registry asset: {data.closest_asset_distance_km == null ? 'not available' : `${data.closest_asset_distance_km.toFixed(2)} km`}, outside the search radius.</p> : null}

      <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
        <h3 className="text-xs font-semibold text-slate-300">Data limitations</h3>
        <ul className="mt-1 list-disc space-y-1 pl-4 text-[11px] text-slate-500">
          {data.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
        </ul>
      </div>
    </section>
  )
}

function Closest({ label, asset }: { label: string; asset?: GridProximityAsset }) {
  return <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
    <p className="text-[11px] text-slate-500">{label}</p>
    {asset ? <>
      <p className="mt-1 truncate text-sm font-semibold text-slate-200">{asset.name ?? 'Name not recorded'}</p>
      <p className="font-mono text-sm text-teal-300">{asset.distance_km.toFixed(2)} km</p>
      <p className="mt-1 text-[11px] text-slate-400">Stored verification status: {verificationLabel(asset.verification_status)}</p>
      <p className="text-[11px] text-slate-500">Voltage: {asset.voltage_level ?? 'Not recorded'}</p>
      <p className="text-[11px] text-slate-500">Source: {asset.source_provider ?? 'Not recorded'} · Publication date: {asset.source_publication_date ?? 'Not recorded'}</p>
      {asset.source_reference ? <a className="text-[11px] text-teal-300 underline" href={asset.source_reference} target="_blank" rel="noreferrer">View source reference</a> : <p className="text-[11px] text-slate-500">Source reference not recorded</p>}
      <p className="text-[11px] text-slate-500">Stored coordinates: {asset.latitude}, {asset.longitude} (range-valid for distance calculation; independent coordinate verification is not implied).</p>
    </> : <p className="mt-1 text-sm text-slate-500">No such registered asset within the search radius.</p>}
  </div>
}

function AssetEvidence({ asset }: { asset: GridProximityAsset }) {
  return <article className="flex flex-col gap-1 rounded-lg border border-slate-800 bg-slate-950/40 p-3 sm:flex-row sm:items-start sm:justify-between">
    <div className="min-w-0">
      <p className="truncate text-xs font-semibold text-slate-200">{asset.name ?? 'Name not recorded'} <span className="font-normal capitalize text-slate-500">· {asset.category.replaceAll('_', ' ')}</span></p>
      <p className="mt-1 text-[11px] text-slate-400">{asset.voltage_level ?? 'Voltage not recorded'} · {asset.source_provider ?? 'Source not recorded'}</p>
      <p className="text-[11px] text-slate-500">{asset.confidence_summary}</p>
      {asset.observation_conflict_detected ? <p className="mt-1 flex items-center gap-1 text-[10px] text-amber-300"><AlertTriangle className="h-3 w-3" />Conflicting source observations retained</p> : null}
      {asset.data_quality_notes.map((note, index) => <p key={`${asset.asset_id}-note-${index}`} className="text-[10px] text-slate-500">{note}</p>)}
    </div>
    <div className="shrink-0 text-right">
      <p className="font-mono text-xs text-teal-300">{asset.distance_km.toFixed(2)} km</p>
      <p className="mt-1 inline-flex items-center gap-1 text-[10px] text-slate-400"><ShieldCheck className="h-3 w-3" />{verificationLabel(asset.verification_status)}</p>
      {asset.last_observation_at ? <p className="text-[10px] text-slate-500">Observed {new Date(asset.last_observation_at).toLocaleDateString()}</p> : null}
    </div>
  </article>
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3"><p className="text-[11px] text-slate-500">{label}</p><p className="mt-1 font-mono text-lg font-semibold text-teal-200">{value}</p></div>
}

function Guardrail() {
  return <p className="mt-3 rounded-lg border border-amber-900/60 bg-amber-950/30 p-3 text-[11px] leading-relaxed text-amber-200">A nearby registered asset does not guarantee a feasible connection. This screening does not calculate spare capacity or establish electrical connectivity, power availability, connection cost, or utility approval.</p>
}
