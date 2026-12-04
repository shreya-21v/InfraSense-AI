import type { Assessment } from '../types'

export type EvidenceState = 'available' | 'partial' | 'empty' | 'failed' | 'not_recorded' | 'insufficient' | 'unavailable'

type RegisteredSummary = {
  state: EvidenceState
  label: string
  totalAssets: number | null
  coordinateValidAssets: number | null
  verifications: Array<[string, number]>
  explanation: string
}

type OsmSummary = {
  state: EvidenceState
  label: string
  count: number | null
  retrievedAt: string | null
  source: string
  explanation: string
}

export type CeaRow = Record<string, unknown>

type CeaSummary = {
  state: EvidenceState
  label: string
  requested: string | null
  matched: string | null
  reason: string | null
  energy: CeaRow[]
  peak: CeaRow[]
  qualityNote: string | null
}

type Gap = { category: string; text: string }

export type GridEvidenceOverviewModel = {
  registered: RegisteredSummary
  osm: OsmSummary
  cea: CeaSummary
  sourceGaps: string[]
  gaps: Gap[]
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)

export const finiteCount = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null

const strings = (value: unknown): string[] =>
  Array.isArray(value)
    ? value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
    : []

const rows = (value: unknown): CeaRow[] =>
  Array.isArray(value) ? value.filter(isRecord) : []

function deduplicate(values: Array<{ category: string; text: string }>): Gap[] {
  const seen = new Set<string>()
  const result: Gap[] = []
  for (const item of values) {
    const text = item.text.trim()
    const key = text.toLocaleLowerCase().replace(/\s+/g, ' ')
    if (!key || seen.has(key)) continue
    seen.add(key)
    result.push({ category: item.category, text })
  }
  return result
}

function verificationCounts(snapshot: unknown): Array<[string, number]> {
  if (!isRecord(snapshot) || !isRecord(snapshot.assets_by_category)) return []
  const counts = new Map<string, number>()
  for (const categoryAssets of Object.values(snapshot.assets_by_category)) {
    if (!Array.isArray(categoryAssets)) continue
    for (const asset of categoryAssets) {
      if (!isRecord(asset) || typeof asset.verification_status !== 'string' || !asset.verification_status.trim()) continue
      const status = asset.verification_status.replaceAll('_', ' ')
      counts.set(status, (counts.get(status) ?? 0) + 1)
    }
  }
  return [...counts.entries()].sort(([left], [right]) => left.localeCompare(right))
}

function registeredSummary(assessment: Assessment): RegisteredSummary {
  const screening = isRecord(assessment.grid_screening) ? assessment.grid_screening : null
  const primaryPresent = screening !== null && Object.prototype.hasOwnProperty.call(screening, 'registered_asset_proximity')
  const primary = screening && isRecord(screening.registered_asset_proximity)
    ? screening.registered_asset_proximity
    : null

  // An explicit primary status, including not_recorded or malformed/null data, must not be
  // replaced by a legacy value. The legacy snapshot is only a fallback when the field is absent.
  const status = primaryPresent
    ? primary?.status
    : isRecord(assessment.grid_proximity) ? assessment.grid_proximity.status : undefined
  const snapshotValue = primaryPresent ? primary?.snapshot : assessment.grid_proximity
  const snapshot = isRecord(snapshotValue) ? snapshotValue : null
  const totalAssets = status === 'not_recorded' ? null : finiteCount(snapshot?.total_assets)
  const coordinateValidAssets = status === 'not_recorded' ? null : finiteCount(snapshot?.coordinate_valid_asset_count)
  const verifications = status === 'not_recorded' ? [] : verificationCounts(snapshot)

  if (status === 'not_recorded' || (!primaryPresent && !assessment.grid_proximity)) {
    return {
      state: 'not_recorded', label: 'Not recorded', totalAssets, coordinateValidAssets, verifications,
      explanation: 'The historical registered grid proximity snapshot was not recorded. This does not indicate whether infrastructure exists nearby.',
    }
  }
  if (status === 'insufficient_data') {
    return {
      state: 'insufficient', label: 'Insufficient data', totalAssets, coordinateValidAssets, verifications,
      explanation: 'The saved snapshot had insufficient usable coordinate data for proximity screening. This does not establish that infrastructure is absent.',
    }
  }
  if (status === 'evaluated') {
    return {
      state: totalAssets === 0 ? 'empty' : 'available',
      label: 'Evaluated', totalAssets, coordinateValidAssets, verifications,
      explanation: totalAssets === 0
        ? 'No registered assets were returned within the saved search. This does not prove infrastructure is absent.'
        : 'These are registered inventory records returned by the saved proximity search; proximity does not establish connectivity or available capacity.',
    }
  }
  return {
    state: 'unavailable', label: 'Status unavailable', totalAssets, coordinateValidAssets, verifications,
    explanation: 'The saved registered grid status is incomplete or unrecognized; no status has been inferred.',
  }
}

function osmSummary(assessment: Assessment): OsmSummary {
  const screening = isRecord(assessment.grid_screening) ? assessment.grid_screening : null
  const primaryPresent = screening !== null && Object.prototype.hasOwnProperty.call(screening, 'osm_infrastructure_observations')
  const primary = screening && isRecord(screening.osm_infrastructure_observations)
    ? screening.osm_infrastructure_observations
    : null

  if (primaryPresent) {
    const status = primary?.status
    const features = Array.isArray(primary?.features) ? primary.features : null
    const count = features ? features.length : null
    const retrievedAt = typeof primary?.retrieved_at === 'string' && primary.retrieved_at ? primary.retrieved_at : null
    if (status === 'not_recorded') return { state: 'not_recorded', label: 'Not recorded', count: null, retrievedAt, source: 'OpenStreetMap', explanation: 'The historical OSM snapshot was not recorded.' }
    if (status === 'failed') return { state: 'failed', label: 'Request failed', count, retrievedAt, source: 'OpenStreetMap', explanation: 'The saved lookup failed. A failed request does not show whether infrastructure exists.' }
    if (status === 'successful_empty') return { state: 'empty', label: 'Search completed with no results', count, retrievedAt, source: 'OpenStreetMap', explanation: 'The saved search returned no mapped observations. This does not prove infrastructure is absent.' }
    if (status === 'partial') return { state: 'partial', label: 'Partially available', count, retrievedAt, source: 'OpenStreetMap', explanation: 'The saved lookup returned partial community-mapped observations; these are not verified utility records.' }
    if (status === 'available') return { state: 'available', label: 'Available', count, retrievedAt, source: 'OpenStreetMap', explanation: 'Community-mapped observations are not verified utility records and do not establish connectivity or capacity.' }
    return { state: 'unavailable', label: 'Status unavailable', count, retrievedAt, source: 'OpenStreetMap', explanation: 'The saved OSM status is incomplete or unrecognized; no status has been inferred.' }
  }

  const legacy = isRecord(assessment.infrastructure) ? assessment.infrastructure : null
  if (!legacy) return { state: 'not_recorded', label: 'Not recorded', count: null, retrievedAt: null, source: 'OpenStreetMap', explanation: 'No historical OSM snapshot was recorded for this assessment.' }

  const features = Array.isArray(legacy.features) ? legacy.features : null
  const count = features ? features.length : null
  const retrievedAt = typeof legacy.retrieved_at === 'string' && legacy.retrieved_at ? legacy.retrieved_at : null
  const lookupStatus = legacy.lookup_status
  const legacyStatus = lookupStatus === 'partial' ? 'partial'
    : lookupStatus === 'unavailable' ? 'failed'
      : lookupStatus === 'success' ? (count === 0 ? 'successful_empty' : 'available')
        : legacy.available === true ? (count === 0 ? 'successful_empty' : 'available')
          : legacy.available === false ? 'failed' : null
  if (legacyStatus === 'partial') return { state: 'partial', label: 'Partially available', count, retrievedAt, source: typeof legacy.source_name === 'string' ? legacy.source_name : 'OpenStreetMap', explanation: 'Legacy snapshot reports a partial lookup. These are community-mapped observations, not verified utility records.' }
  if (legacyStatus === 'failed') return { state: 'failed', label: 'Request failed', count, retrievedAt, source: typeof legacy.source_name === 'string' ? legacy.source_name : 'OpenStreetMap', explanation: 'The saved lookup was unavailable. A failed request does not show whether infrastructure exists.' }
  if (legacyStatus === 'successful_empty') return { state: 'empty', label: 'Search completed with no results', count, retrievedAt, source: typeof legacy.source_name === 'string' ? legacy.source_name : 'OpenStreetMap', explanation: 'The saved search returned no mapped observations. This does not prove infrastructure is absent.' }
  if (legacyStatus === 'available') return { state: 'available', label: 'Available', count, retrievedAt, source: typeof legacy.source_name === 'string' ? legacy.source_name : 'OpenStreetMap', explanation: 'Community-mapped observations are not verified utility records and do not establish connectivity or capacity.' }
  return { state: 'unavailable', label: 'Status unavailable', count, retrievedAt, source: typeof legacy.source_name === 'string' ? legacy.source_name : 'OpenStreetMap', explanation: 'The legacy OSM fields do not support a defensible retrieval status.' }
}

function ceaSummary(assessment: Assessment): CeaSummary {
  const screening = isRecord(assessment.grid_screening) ? assessment.grid_screening : null
  const regional = screening && isRecord(screening.regional_electricity_context)
    ? screening.regional_electricity_context
    : null
  const energy = rows(regional?.energy_observations)
  const peak = rows(regional?.peak_observations)
  const status = regional?.status
  const label = status === 'available' ? 'Available'
    : status === 'partially_available' ? 'Partially available'
      : status === 'unavailable' ? 'Unavailable'
        : 'Not recorded'
  const state: EvidenceState = status === 'available' ? 'available'
    : status === 'partially_available' ? 'partial'
      : status === 'unavailable' ? 'unavailable' : 'not_recorded'
  return {
    state,
    label,
    requested: typeof regional?.requested_state === 'string' && regional.requested_state ? regional.requested_state : null,
    matched: typeof regional?.matched_state === 'string' && regional.matched_state ? regional.matched_state : null,
    reason: typeof regional?.unavailable_reason === 'string' && regional.unavailable_reason ? regional.unavailable_reason : null,
    energy,
    peak,
    qualityNote: typeof regional?.quality_note === 'string' && regional.quality_note ? regional.quality_note : null,
  }
}

export function deriveGridEvidenceOverview(assessment: Assessment): GridEvidenceOverviewModel {
  const screening = isRecord(assessment.grid_screening) ? assessment.grid_screening : null
  const gapEntries = [
    ...strings(screening?.missing_information).map((text) => ({ category: 'Missing information', text })),
    ...strings(screening?.limitations).map((text) => ({ category: 'Limitations', text })),
    ...strings(screening?.recommended_next_actions).map((text) => ({ category: 'Recorded next action', text })),
  ]
  if (Array.isArray(screening?.findings)) {
    for (const finding of screening.findings) {
      if (!isRecord(finding)) continue
      if (!['unavailable', 'conflicting', 'not_established'].includes(String(finding.outcome))) continue
      if (typeof finding.summary === 'string' && finding.summary.trim()) {
        gapEntries.push({ category: 'Recorded finding', text: finding.summary })
      }
    }
  }
  const gaps = deduplicate(gapEntries)
  const registered = registeredSummary(assessment)
  const osm = osmSummary(assessment)
  const cea = ceaSummary(assessment)
  const sourceGaps = [
    registered.state === 'insufficient' || registered.state === 'not_recorded' ? `Registered Grid Infrastructure: ${registered.label}.` : null,
    ['partial', 'empty', 'failed', 'not_recorded'].includes(osm.state) ? `OpenStreetMap Observations: ${osm.label}.` : null,
    ['partial', 'unavailable', 'not_recorded'].includes(cea.state) ? `CEA Regional Context: ${cea.label}.` : null,
  ].filter((item): item is string => item !== null)
  return {
    registered,
    osm,
    cea,
    sourceGaps,
    gaps,
  }
}

