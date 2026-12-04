import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Database, MapPin, RefreshCw } from 'lucide-react'
import { getGridAssetRegistrySummary, getGridAssets } from '../services/api'
import type { GridAsset, GridAssetCategory, GridAssetRegistrySummary, GridAssetVerificationStatus } from '../types'

const CATEGORIES: Array<{ value: GridAssetCategory | ''; label: string }> = [
  { value: '', label: 'All categories' },
  { value: 'substation', label: 'Substation' },
  { value: 'power_transformer', label: 'Power transformer' },
  { value: 'transmission_line', label: 'Transmission line' },
  { value: 'distribution_feeder', label: 'Distribution feeder' },
  { value: 'other_grid_asset', label: 'Other grid asset' },
]

const VERIFICATION: Array<{ value: GridAssetVerificationStatus | ''; label: string }> = [
  { value: '', label: 'All verification statuses' },
  { value: 'verified_official', label: 'Verified official' },
  { value: 'authorized_unverified', label: 'Authorized, unverified' },
  { value: 'community_mapped_unverified', label: 'Community-mapped, unverified' },
  { value: 'pending_verification', label: 'Pending verification' },
  { value: 'conflicting_records', label: 'Conflicting records' },
  { value: 'missing_information', label: 'Missing information' },
]

function label(value: string) {
  return value.replaceAll('_', ' ')
}

function statusLabel(value?: string | null) {
  if (!value) return 'Not recorded'
  const normalized = value.toLowerCase()
  if (normalized === 'invalid' || normalized === 'invalid_geometry' || normalized === 'mismatch' || normalized === 'coordinates_mismatch' || normalized === 'cross_asset' || normalized === 'unresolved') return `Invalid or unresolved · ${label(value)}`
  if (normalized === 'unavailable') return 'Unavailable'
  if (normalized === 'not_validated') return 'Not validated'
  if (normalized.startsWith('pending')) return `Pending verification · ${label(value)}`
  if (normalized.startsWith('verified')) return `Verified · ${label(value)}`
  return label(value)
}

function findLinkedObservation(asset: GridAsset, id?: string | null) {
  return id ? asset.observations?.find((observation) => observation.id === id) ?? null : null
}

function GeometryDistribution({ title, values }: { title: string; values?: Record<string, number> }) {
  const entries = Object.entries(values ?? {}).sort(([left], [right]) => left.localeCompare(right))
  return <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
    <h4 className="text-xs font-semibold text-slate-300">{title}</h4>
    {entries.length ? <ul className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-400 sm:grid-cols-3">{entries.map(([key, count]) => <li key={key}>{label(key)}: <span className="text-slate-200">{count.toLocaleString()}</span></li>)}</ul> : <p className="mt-2 text-[11px] text-slate-500">No resolved geometry observations recorded.</p>}
  </div>
}

function AssetDetails({ asset }: { asset: GridAsset }) {
  const coordinateObservation = findLinkedObservation(asset, asset.coordinate_source_observation_id)
  const geometryObservation = findLinkedObservation(asset, asset.geometry_source_observation_id)
  const coordinates = asset.latitude != null && asset.longitude != null
    ? `${asset.latitude}, ${asset.longitude}`
    : 'Not recorded'
  const geometryValidation = geometryObservation?.geometry_validation_status
  const geometryLineage = asset.geometry_lineage_status
  const geometryState = !asset.geometry_source_observation_id || !geometryObservation
    ? 'Not recorded or unavailable'
    : geometryLineage && geometryLineage !== 'resolved'
      ? statusLabel(geometryLineage)
      : geometryValidation === 'invalid'
        ? 'Invalid'
        : geometryValidation === 'unavailable'
          ? 'Unavailable'
          : geometryValidation === 'not_validated'
            ? 'Not validated'
            : geometryValidation === 'valid' ? 'Recorded · Validated' : 'Not recorded'

  return <details className="min-w-64 rounded-lg border border-slate-700 bg-slate-950/70 p-2.5">
    <summary className="cursor-pointer text-xs font-semibold text-teal-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300">View asset details</summary>
    <dl className="mt-3 grid gap-x-3 gap-y-2 sm:grid-cols-2">
      <Detail label="Location coordinates" value={coordinates} />
      <Detail label="Owner utility" value={asset.owner_utility || 'Not recorded'} />
      <Detail label="General asset verification" value={statusLabel(asset.verification_status)} />
      <Detail label="Coordinate origin" value={coordinateObservation?.coordinate_origin || 'Not recorded'} />
      <Detail label="Coordinate role / CRS" value={[coordinateObservation?.coordinate_role, coordinateObservation?.coordinate_crs].filter(Boolean).join(' · ') || 'Not recorded'} />
      <Detail label="Coordinate verification" value={statusLabel(coordinateObservation?.coordinate_verification_status)} />
      <Detail label="Coordinate verification method" value={coordinateObservation?.coordinate_verification_method || 'Not recorded'} />
      <Detail label="Coordinate accuracy" value={coordinateObservation?.coordinate_accuracy_m == null ? 'Not recorded' : `${coordinateObservation.coordinate_accuracy_m} m${coordinateObservation.coordinate_accuracy_method ? ` · ${coordinateObservation.coordinate_accuracy_method}` : ''}`} />
      <Detail label="Geometry type" value={geometryObservation?.geometry_type || 'Not recorded'} />
      <Detail label="Geometry origin / role" value={[geometryObservation?.geometry_origin, geometryObservation?.geometry_role].filter(Boolean).join(' · ') || 'Not recorded'} />
      <Detail label="Geometry CRS" value={geometryObservation?.geometry_crs || 'Not recorded'} />
      <Detail label="Geometry validation" value={geometryState} />
      <Detail label="Geometry verification" value={statusLabel(geometryObservation?.geometry_verification_status)} />
      <Detail label="Geometry accuracy" value={geometryObservation?.geometry_accuracy_m == null ? 'Not recorded' : `${geometryObservation.geometry_accuracy_m} m${geometryObservation.geometry_accuracy_method ? ` · ${geometryObservation.geometry_accuracy_method}` : ''}`} />
      <Detail label="Operational status" value={statusLabel(asset.operational_status)} />
      <Detail label="Source publication date" value={asset.source_publication_date ? formatDate(asset.source_publication_date) : 'Not recorded'} />
    </dl>
    {geometryObservation?.geometry_validation_issues?.length ? <div className="mt-3 rounded-md border border-amber-800/70 bg-amber-950/20 p-2 text-[11px] text-amber-100"><p className="font-semibold">Geometry validation issues</p><ul className="mt-1 list-disc space-y-1 pl-4">{geometryObservation.geometry_validation_issues.map((issue, index) => <li key={`${asset.id}-issue-${index}`}>{issue}</li>)}</ul></div> : null}
    {asset.data_quality_notes?.length ? <div className="mt-3 text-[11px] text-slate-400"><p className="font-semibold text-slate-300">Recorded data quality notes</p><ul className="mt-1 list-disc space-y-1 pl-4">{asset.data_quality_notes.map((note, index) => <li key={`${asset.id}-note-${index}`}>{note}</li>)}</ul></div> : null}
  </details>
}

function Detail({ label: title, value }: { label: string; value: string }) {
  return <div className="min-w-0"><dt className="text-[10px] text-slate-500">{title}</dt><dd className="break-words text-[11px] text-slate-200">{value}</dd></div>
}

function formatDate(value: string) {
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? 'Not recorded' : new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(parsed)
}

export function RegisteredGridInfrastructure() {
  const [assets, setAssets] = useState<GridAsset[]>([])
  const [summary, setSummary] = useState<GridAssetRegistrySummary | null>(null)
  const [category, setCategory] = useState<GridAssetCategory | ''>('')
  const [verification, setVerification] = useState<GridAssetVerificationStatus | ''>('')
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState<string | null>(null)

  function fetchRegistry() {
    return Promise.all([
      getGridAssets({ limit: 500 }),
      getGridAssetRegistrySummary(),
    ])
  }

  async function load() {
    setBusy(true)
    setError(null)
    try {
      const [assetRows, assetSummary] = await fetchRegistry()
      setAssets(assetRows)
      setSummary(assetSummary)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Grid asset registry is unavailable.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    fetchRegistry()
      .then(([assetRows, assetSummary]) => {
        if (!active) return
        setAssets(assetRows)
        setSummary(assetSummary)
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Grid asset registry is unavailable.')
      })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [])

  const visibleAssets = useMemo(() => assets.filter((asset) =>
    (!category || asset.category === category) &&
    (!verification || asset.verification_status === verification),
  ), [assets, category, verification])

  return (
    <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6" aria-label="Registered Grid Infrastructure">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-teal-300">
            <Database className="h-4 w-4" />
            <h2 className="text-lg font-bold text-white">Registered Grid Infrastructure</h2>
          </div>
          <p className="mt-1 max-w-3xl text-xs leading-relaxed text-slate-400">
            This report measures registered record coverage and metadata completeness only. It does not determine grid feasibility, site connectivity, available capacity, or utility approval. CEA regional statistics and OSM features are not included in the registered asset inventory.
          </p>
        </div>
        <button type="button" onClick={() => void load()} disabled={busy} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50">
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error ? <div role="alert" className="rounded-lg border border-rose-900 bg-rose-950/30 p-3 text-xs text-rose-200">Grid registry request failed: {error}</div> : null}
      {busy && !summary ? <p role="status" className="text-xs text-slate-400">Loading registered grid assets…</p> : null}

      {summary ? (
        <div className="space-y-4">
          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Registered asset inventory</h3>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
              <Stat label="Total assets" value={summary.total_registered_assets} />
              <Stat label="Substations" value={summary.substation_count} />
              <Stat label="Transformers" value={summary.transformer_count} />
              <Stat label="Transmission lines" value={summary.transmission_line_count} />
              <Stat label="Distribution feeders" value={summary.distribution_feeder_count} />
              <Stat label="Other / unknown category" value={summary.other_or_unknown_category_count} />
            </div>
          </div>

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Metadata coverage</h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
              <CoverageStat label="Coordinates" present_count={summary.coordinate_coverage.valid_count} missing_count={summary.coordinate_coverage.missing_count} denominator={summary.coordinate_coverage.denominator} percentage={summary.coordinate_coverage.percentage} detail={`${summary.coordinate_coverage.invalid_count} invalid`} icon={<MapPin className="h-3 w-3" />} />
              <CoverageStat label="Voltage information" {...summary.voltage_coverage} detail="A recorded value is not independently validated." />
              <CoverageStat label="Source provider" {...summary.source_provider_coverage} />
              <CoverageStat label="Source reference" {...summary.source_reference_coverage} />
              <CoverageStat label="Source publication date" {...summary.source_publication_date_coverage} detail={summary.source_publication_date_coverage.missing_count ? 'Source publication date not recorded for some assets.' : undefined} />
              <CoverageStat label="Asset name" {...summary.asset_name_coverage} />
            </div>
          </div>

          <section aria-label="Geometry coverage" className="space-y-3">
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Geometry coverage</h3>
              {summary.total_registered_assets === 0 ? (
                <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">No registered assets. Geometry coverage is not applicable.</div>
              ) : (
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                  <Stat label="Assets with resolved geometry" value={summary.assets_with_geometry ?? summary.geometry_coverage?.present_count ?? 0} />
                  <Stat label="Without resolved geometry" value={summary.geometry_coverage?.missing_count ?? Math.max(0, summary.total_registered_assets - (summary.assets_with_geometry ?? 0))} />
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5"><p className="text-[10px] text-slate-500">Resolved geometry coverage</p><p className="mt-1 font-mono text-lg font-semibold text-teal-200">{summary.geometry_coverage?.percentage == null ? 'Not available' : `${summary.geometry_coverage.percentage}%`}</p></div>
                </div>
              )}
              {summary.total_registered_assets > 0 ? <p className="mt-2 text-[11px] text-slate-500">Coverage means geometry lineage resolved in the registry response. It is not a measure of geometry accuracy or independent verification. Invalid and missing geometry remain distinct in each asset’s details.</p> : null}
            </div>
            {summary.total_registered_assets > 0 ? <div className="grid gap-2 lg:grid-cols-3">
              <GeometryDistribution title="Geometry type distribution" values={summary.geometry_type_counts} />
              <GeometryDistribution title="Geometry validation status" values={summary.geometry_validation_status_counts} />
              <GeometryDistribution title="Geometry verification status" values={summary.geometry_verification_status_counts} />
            </div> : null}
          </section>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <h3 className="text-xs font-semibold text-slate-300">Verification status recorded</h3>
              <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-400 sm:grid-cols-3">
                {Object.entries(summary.verification_status_counts).filter(([status]) => status !== 'unknown').map(([status, count]) => <p key={status}>{label(status)}: <span className="text-slate-200">{count.toLocaleString()}</span></p>)}
                <p>Unknown: <span className="text-slate-200">{summary.unknown_verification_status_count.toLocaleString()}</span></p>
              </div>
              {summary.unknown_verification_status_count > 0 ? <p className="mt-2 text-[11px] text-amber-300">Verification status unknown for some assets.</p> : null}
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <h3 className="text-xs font-semibold text-slate-300">Source observations</h3>
              <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400">
                <p>Total observation records: <span className="text-slate-200">{summary.observation_coverage.total_observations.toLocaleString()}</span></p>
                <p>Assets with multiple observations: <span className="text-slate-200">{summary.observation_coverage.assets_with_multiple_observations.toLocaleString()}</span></p>
                <p>Assets with recorded conflicts: <span className="text-slate-200">{summary.observation_coverage.assets_with_conflicting_observations.toLocaleString()}</span></p>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">Observations are source records and do not count as independent verification.</p>
              {Object.keys(summary.observation_coverage.counts_by_source_provider).length > 0 ? <p className="mt-2 text-[11px] text-slate-400">By provider: {Object.entries(summary.observation_coverage.counts_by_source_provider).map(([provider, count]) => `${provider} ${count}`).join(' · ')}</p> : null}
            </div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
            <h3 className="text-xs font-semibold text-slate-300">Missing metadata</h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-400">Coordinates missing or invalid: {summary.missing_metadata_counts.coordinates}; voltage: {summary.missing_metadata_counts.voltage}; source provider: {summary.missing_metadata_counts.source_provider}; source reference: {summary.missing_metadata_counts.source_reference}; source publication date: {summary.missing_metadata_counts.source_publication_date}; asset name: {summary.missing_metadata_counts.asset_name}. Assets marked incomplete by existing registry rules: {summary.incomplete_assets}.</p>
          </div>
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <label className="text-[11px] text-slate-400">Category
          <select aria-label="Grid asset category filter" className="input ml-2 py-1 text-xs" value={category} onChange={(event) => setCategory(event.target.value as GridAssetCategory | '')}>
            {CATEGORIES.map((item) => <option key={item.value || 'all'} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        <label className="text-[11px] text-slate-400">Verification
          <select aria-label="Grid asset verification filter" className="input ml-2 py-1 text-xs" value={verification} onChange={(event) => setVerification(event.target.value as GridAssetVerificationStatus | '')}>
            {VERIFICATION.map((item) => <option key={item.value || 'all'} value={item.value}>{item.label}</option>)}
          </select>
        </label>
      </div>

      {!busy && summary?.total_registered_assets === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 p-5 text-sm text-slate-300">
          No registered grid assets available. Coordinate and metadata coverage percentages are unavailable because the registry contains no assets. OSM map features and regional CEA observations are not counted as registry assets.
        </div>
      ) : null}
      {!busy && summary && summary.total_registered_assets > assets.length ? (
        <p className="text-[11px] text-amber-300">Showing the first {assets.length} of {summary.total_registered_assets} records. Use API filters for additional pages.</p>
      ) : null}

      {visibleAssets.length > 0 ? (
        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="min-w-full text-left text-xs">
            <thead className="bg-slate-950 text-slate-400"><tr><th className="px-3 py-2">Asset</th><th className="px-3 py-2">Category</th><th className="px-3 py-2">Voltage / rating</th><th className="px-3 py-2">Asset verification</th><th className="px-3 py-2">Source</th><th className="px-3 py-2">Details</th></tr></thead>
            <tbody className="divide-y divide-slate-800">
              {visibleAssets.map((asset) => (
                <tr key={asset.id} className="bg-slate-900/40">
                  <td className="px-3 py-2 text-slate-200">{asset.name ?? 'Name not available'}<span className="block text-[10px] text-slate-500">{[asset.city, asset.district, asset.state].filter(Boolean).join(', ') || 'Location details unavailable'}</span></td>
                  <td className="px-3 py-2 capitalize text-slate-300">{label(asset.category)}</td>
                  <td className="px-3 py-2 text-slate-300">{asset.voltage_level ?? 'Not recorded'}{asset.transformer_rating_mva != null ? <span className="block text-[10px] text-slate-500">Nameplate: {asset.transformer_rating_mva} MVA</span> : null}</td>
                  <td className="px-3 py-2 text-slate-300">{statusLabel(asset.verification_status)}</td>
                  <td className="px-3 py-2 text-slate-400">{asset.source_provider ?? 'Source not recorded'}{asset.source_reference ? <a className="ml-1 text-teal-400 underline" href={asset.source_reference} target="_blank" rel="noreferrer">Reference</a> : null}</td>
                  <td className="px-3 py-2"><AssetDetails asset={asset} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {!busy && assets.length > 0 && visibleAssets.length === 0 ? <p className="text-xs text-slate-400">No registry records match both selected filters.</p> : null}
      <p className="text-[10px] leading-relaxed text-slate-500">A nameplate rating is not actual transformer loading or spare capacity. Conflicting source observations are retained in each asset’s detail record.</p>
    </section>
  )
}

function Stat({ label, value, icon }: { label: string; value: number; icon?: ReactNode }) {
  return <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5"><div className="flex items-center gap-1 text-[10px] text-slate-500">{icon}{label}</div><p className="mt-1 font-mono text-lg font-semibold text-teal-200">{value.toLocaleString()}</p></div>
}

function CoverageStat({ label: title, present_count, missing_count, denominator, percentage, detail, icon }: {
  label: string
  present_count: number
  missing_count: number
  denominator: number
  percentage: number | null
  detail?: string
  icon?: ReactNode
}) {
  return <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
    <div className="flex items-center justify-between gap-2"><h4 className="flex items-center gap-1 text-xs font-medium text-slate-300">{icon}{title}</h4><span className="text-xs font-semibold text-teal-200">{percentage == null ? 'Not available' : `${percentage}%`}</span></div>
    <p className="mt-1 text-[11px] text-slate-400">{present_count.toLocaleString()} recorded · {missing_count.toLocaleString()} missing of {denominator.toLocaleString()} assets</p>
    {detail ? <p className="mt-1 text-[10px] leading-relaxed text-slate-500">{detail}</p> : null}
  </div>
}
