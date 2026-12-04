import { StatusBanner } from './StatusBanner'
import type { InfrastructureResult } from '../types'
import {
  findNearestInfrastructureByCategory,
  infrastructureCategoryLabel,
  INFRASTRUCTURE_CATEGORIES,
} from '../services/infrastructure'

export function InfrastructureSummary({ data }: { data: InfrastructureResult }) {
  const status = data.lookup_status ?? (data.available ? 'success' : 'unavailable')
  const nearest = data.nearest_by_category ?? findNearestInfrastructureByCategory(data.features)
  const featureWord = data.features.length === 1 ? 'feature' : 'features'
  const statusLabel = status === 'unavailable'
    ? 'Request failed'
    : status === 'partial'
      ? 'Partially available'
      : data.features.length === 0
        ? 'Search completed with no results'
        : 'Available'
  const title =
    status === 'unavailable'
      ? 'OpenStreetMap observations · Request failed'
      : status === 'partial'
        ? `OpenStreetMap observations · Partially available (${data.features.length} mapped ${featureWord})`
        : data.features.length === 0
          ? 'OpenStreetMap observations · Search completed with no results'
          : `OpenStreetMap observations · ${data.features.length} mapped features available`

  return (
    <div className="space-y-3">
      <StatusBanner
        tone={status === 'unavailable' ? 'warn' : status === 'partial' ? 'warn' : 'info'}
        title={title}
      >
        {status === 'unavailable'
          ? `${data.error ?? 'The external lookup did not return usable data.'} A failed request does not show whether infrastructure is present.`
          : status === 'partial'
            ? `${(data.warnings ?? []).join(' ') || 'Some upstream elements could not be processed.'} These are community-mapped observations, not verified utility records.`
            : data.features.length === 0
              ? `The search completed within ${formatRadius(data.search_radius_m)} and returned no matching community-mapped observations. This does not prove infrastructure is absent.`
              : `The search completed within ${formatRadius(data.search_radius_m)}. These are community-mapped observations, not verified utility records.`}
      </StatusBanner>

      <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
        <h3 className="font-semibold text-slate-200">OpenStreetMap observations</h3>
        <p className="mt-1 text-slate-300">Status: <span className="font-medium">{statusLabel}</span>. Community-mapped observations are not automatically verified utility assets.</p>
        <p className="mt-1 text-slate-400">
          {data.distance_basis_note ?? 'Straight-line geodesic distance to the Overpass bounding-box center. This applies to ways and relations; nodes use the OSM node coordinate. This is not a nearest-boundary or electrical-equipment distance, a road distance, an electrical path, or a measure of electrical connectivity.'}
        </p>
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-slate-400">
          <span>Source: {data.source_name ?? 'OpenStreetMap via Overpass'}</span>
          {data.retrieved_at && isTimestamp(data.retrieved_at) ? (
            <span>Retrieved: {new Date(data.retrieved_at).toLocaleString()}</span>
          ) : null}
          {data.source_data_timestamp ? (
            <span>OSM data timestamp: {data.source_data_timestamp}</span>
          ) : null}
          {data.search_radius_m != null ? (
            <span>Search radius: {formatRadius(data.search_radius_m)}</span>
          ) : null}
          {data.source_url ? (
            <a className="text-teal-400 hover:text-teal-300" href={data.source_url} target="_blank" rel="noreferrer">
              Overpass endpoint
            </a>
          ) : null}
        </div>
        <p className="mt-2 text-[11px] text-slate-500">{data.license_attribution ?? '© OpenStreetMap contributors (ODbL).'}</p>
        <p className="mt-1 text-[11px] text-slate-500">Nearby mapped features do not establish electrical connectivity, available capacity or utility approval.</p>
      </section>

      {data.available ? (
        <section className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4" aria-label="Nearest mapped feature by category">
          {INFRASTRUCTURE_CATEGORIES.map((category) => {
            const feature = nearest[category]
            return (
              <div key={category} className="rounded-xl border border-slate-800 bg-slate-900/50 p-3 text-xs">
                <p className="text-slate-400">Nearest mapped {infrastructureCategoryLabel(category)}</p>
                {feature ? (
                  <>
                    <p className="mt-1 truncate font-medium text-slate-200" title={feature.name ?? undefined}>
                      {feature.name ?? `Unnamed ${infrastructureCategoryLabel(category).toLowerCase()}`}
                    </p>
                    <p className="mt-1 font-mono text-teal-300">
                      {feature.distance_m != null ? `${(feature.distance_m / 1000).toFixed(2)} km straight-line` : 'Distance unavailable'}
                    </p>
                    <p className="text-[10px] text-slate-500">{feature.osm_type === 'node' ? 'OSM node coordinate' : 'Overpass bounding-box center'}</p>
                  </>
                ) : (
                  <p className="mt-1 text-slate-500">No matching feature with a usable distance</p>
                )}
              </div>
            )
          })}
        </section>
      ) : null}

      {data.available && data.features.length > 0 ? (
        <details className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs">
          <summary className="cursor-pointer font-medium text-slate-300">Observation details and raw tags ({data.features.length})</summary>
          <div className="mt-3 space-y-3">
            {data.features.map((feature) => (
              <article key={`${feature.osm_type}/${feature.osm_id}`} className="rounded-lg border border-slate-800 p-3">
                <h4 className="font-semibold text-slate-200">{feature.name ?? feature.category ?? 'Unnamed power feature'}</h4>
                <p className="mt-1 text-slate-400">Element: {feature.osm_type}/{feature.osm_id} · {feature.geometry_type ?? 'Geometry type not recorded'}</p>
                <p className="text-slate-400">Coordinate basis: {feature.distance_basis === 'osm_node_coordinate' || feature.osm_type === 'node' ? 'OSM node coordinate' : 'Overpass bounding-box representative point for this way or relation'}</p>
                {feature.latitude != null && feature.longitude != null ? <p className="text-slate-400">Returned point: {feature.latitude}, {feature.longitude}</p> : <p className="text-slate-400">Returned coordinates not recorded</p>}
                <p className="text-slate-400">Voltage tag: {feature.voltage_raw ?? 'Not recorded'}{feature.distance_m != null ? ` · ${ (feature.distance_m / 1000).toFixed(2)} km straight-line` : ''}</p>
                {feature.geometry_distance_m != null ? (
                  <p className="text-slate-400">
                    Supplementary geometry distance: {(feature.geometry_distance_m / 1000).toFixed(2)} km
                    {feature.geometry_is_contained ? ' (site inside polygon)' : ''}
                    {feature.geometry_distance_basis ? ` · ${feature.geometry_distance_basis}` : ''}
                  </p>
                ) : feature.geometry_fallback_reason ? (
                  <p className="text-slate-500">Supplementary geometry note: {feature.geometry_fallback_reason}</p>
                ) : null}
                {feature.source_identifier ? <p className="text-slate-400">Source identifier: {feature.source_identifier}</p> : null}
                {feature.tags && Object.keys(feature.tags).length > 0 ? <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded bg-slate-950 p-2 font-mono text-[10px] text-slate-400">{JSON.stringify(feature.tags, null, 2)}</pre> : <p className="mt-2 text-slate-500">Raw tags not recorded.</p>}
              </article>
            ))}
          </div>
        </details>
      ) : null}

      {data.diagnostics?.attempts?.length ? (
        <details className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
          <summary className="cursor-pointer font-medium text-slate-300">Lookup attempt diagnostics</summary>
          <ul className="mt-2 space-y-1">
            {data.diagnostics.attempts.map((attempt, index) => (
              <li key={`${attempt.endpoint ?? 'attempt'}-${index}`}>
                {attempt.endpoint ?? 'Configured endpoint'} — {attempt.status_code ?? attempt.error_type ?? 'No response'}: {attempt.message ?? 'No additional detail'}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  )
}

function formatRadius(radiusM: number | undefined): string {
  return radiusM == null ? 'configured radius' : `${(radiusM / 1000).toFixed(radiusM % 1000 === 0 ? 0 : 1)} km radius`
}

function isTimestamp(value: string): boolean {
  return Number.isFinite(Date.parse(value))
}
