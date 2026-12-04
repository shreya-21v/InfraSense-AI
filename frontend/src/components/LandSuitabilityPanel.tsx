import type { LandIndicatorStatus, LandSuitabilityIndicator, LandSuitabilityResult } from '../types'

const INDICATORS = [
  { id: 'land_use', title: 'Mapped land-use context' },
  { id: 'road_proximity', title: 'Distance to mapped roads' },
  { id: 'flood_hazard', title: 'Flood hazard' },
  { id: 'terrain', title: 'Elevation and terrain' },
] as const

const STATUS_LABELS: Record<LandIndicatorStatus, string> = {
  evaluated: 'Evaluated',
  no_feature_found: 'No mapped feature found',
  data_unavailable: 'Data unavailable',
  lookup_failed: 'Lookup failed',
  inconclusive: 'Inconclusive',
}

const STATUS_STYLES: Record<LandIndicatorStatus, string> = {
  evaluated: 'border-teal-800 bg-teal-950/30 text-teal-200',
  no_feature_found: 'border-sky-800 bg-sky-950/30 text-sky-200',
  data_unavailable: 'border-slate-700 bg-slate-950/50 text-slate-300',
  lookup_failed: 'border-red-800 bg-red-950/30 text-red-200',
  inconclusive: 'border-amber-800 bg-amber-950/30 text-amber-200',
}

export function LandSuitabilityPanel({ data }: { data?: LandSuitabilityResult | null }) {
  const result = data ?? legacyUnavailableResult()

  return (
    <section className="space-y-4" aria-labelledby="land-suitability-heading">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-teal-400">Separate from electrical screening</p>
        <h2 id="land-suitability-heading" className="mt-1 text-xl font-bold text-white">
          Industrial land suitability indicators
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-300">{result.summary.message}</p>
        <p className="mt-2 text-xs text-slate-400">
          These are descriptive map indicators. They do not determine ownership, zoning, permission for industrial use, environmental clearance, flood safety, site access, grid capacity, or approval.
        </p>
      </header>

      <div className="grid gap-3 lg:grid-cols-2">
        {INDICATORS.map(({ id, title }) => {
          const indicator = result.indicators[id]
          return <IndicatorCard key={id} title={title} indicator={indicator} />
        })}
      </div>

      {result.limitations.length > 0 ? (
        <ul className="space-y-1 rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-xs leading-relaxed text-slate-400">
          {result.limitations.map((limitation) => <li key={limitation}>• {limitation}</li>)}
        </ul>
      ) : null}
    </section>
  )
}

function IndicatorCard({ title, indicator }: { title: string; indicator: LandSuitabilityIndicator }) {
  return (
    <article className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="font-semibold text-white">{title}</h3>
        <span className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide ${STATUS_STYLES[indicator.status]}`}>
          {STATUS_LABELS[indicator.status]}
        </span>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-slate-300">{indicator.message}</p>

      {indicator.indicator_id === 'land_use' ? <LandUseValue indicator={indicator} /> : null}
      {indicator.indicator_id === 'road_proximity' ? <RoadValue indicator={indicator} /> : null}

      {indicator.method ? <p className="mt-3 text-[11px] leading-relaxed text-slate-500">Method: {indicator.method}</p> : null}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-800 pt-2 text-[11px] text-slate-400">
        {indicator.source_name ? <span>Source: {indicator.source_name}</span> : null}
        {indicator.source_url ? (
          <a className="text-teal-400 hover:text-teal-300" href={indicator.source_url} target="_blank" rel="noreferrer">Source endpoint</a>
        ) : null}
        {indicator.source_data_timestamp ? <span>Dataset timestamp: {indicator.source_data_timestamp}</span> : null}
        {indicator.retrieved_at ? <span>Retrieved: {indicator.retrieved_at}</span> : null}
        {indicator.search_radius_m != null ? <span>Search radius: {formatRadius(indicator.search_radius_m)}</span> : null}
        {indicator.spatial_resolution ? <span>Spatial resolution: {indicator.spatial_resolution}</span> : null}
      </div>
      {indicator.license_attribution ? <p className="mt-2 text-[10px] text-slate-500">{indicator.license_attribution}</p> : null}
      {indicator.warnings.map((warning) => <p className="mt-2 text-[11px] text-amber-300" key={warning}>{warning}</p>)}
    </article>
  )
}

function LandUseValue({ indicator }: { indicator: LandSuitabilityIndicator }) {
  const areas = indicator.value?.mapped_areas ?? []
  if (!areas.length) return null
  return (
    <div className="mt-3 space-y-2">
      <p className="text-[11px] font-medium text-slate-400">Observed mapped area tags</p>
      {areas.map((area) => (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2" key={`${area.osm_type}-${area.osm_id}`}>
          {area.name ? <p className="mb-1 text-xs text-slate-200">{area.name}</p> : null}
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(area.tags).map(([key, value]) => (
              <span className="rounded bg-slate-800 px-2 py-1 font-mono text-[10px] text-slate-300" key={key}>
                {key}={value}
              </span>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function RoadValue({ indicator }: { indicator: LandSuitabilityIndicator }) {
  const road = indicator.value?.nearest_road
  if (!road) return null
  const distance = road.distance_m < 1000
    ? `${road.distance_m.toFixed(0)} m`
    : `${(road.distance_m / 1000).toFixed(2)} km`
  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
      <p className="font-medium text-slate-200">{road.name ?? `Unnamed ${road.highway} road`}</p>
      <p className="mt-1 font-mono text-teal-300">{distance} straight-line to mapped road geometry</p>
      <p className="mt-1 text-[11px] text-slate-500">OSM highway tag: {road.highway}; this is not road-network distance.</p>
    </div>
  )
}

function formatRadius(radiusM: number): string {
  return radiusM % 1000 === 0 ? `${radiusM / 1000} km` : `${(radiusM / 1000).toFixed(1)} km`
}

function legacyUnavailableResult(): LandSuitabilityResult {
  const message = 'Land-suitability results are missing from this assessment. Create a new assessment to run the available indicators.'
  const indicatorMessages: Record<string, string> = {
    land_use: 'No mapped land-use result was recorded for this assessment.',
    road_proximity: 'No road-proximity result was recorded for this assessment.',
    flood_hazard: 'No flood-hazard result was recorded for this assessment.',
    terrain: 'No terrain result was recorded for this assessment.',
  }
  const unavailable = (indicator_id: keyof typeof indicatorMessages): LandSuitabilityIndicator => ({
    indicator_id,
    status: 'data_unavailable',
    message: indicatorMessages[indicator_id],
    value: null,
    method: null,
    search_radius_m: null,
    distance_type: null,
    source_name: null,
    source_url: null,
    source_data_timestamp: null,
    retrieved_at: null,
    license_attribution: null,
    spatial_resolution: null,
    warnings: ['No land-suitability analysis was recorded for this assessment.'],
  })
  return {
    analysis_version: null,
    query_center: null,
    parameters: {},
    indicators: {
      land_use: unavailable('land_use'),
      road_proximity: unavailable('road_proximity'),
      flood_hazard: unavailable('flood_hazard'),
      terrain: unavailable('terrain'),
    },
    summary: {
      status_counts: { evaluated: 0, no_feature_found: 0, data_unavailable: 4, lookup_failed: 0, inconclusive: 0 },
      message,
      scored: false,
    },
    limitations: ['Older assessment: land-suitability indicators were not recorded.'],
  }
}
