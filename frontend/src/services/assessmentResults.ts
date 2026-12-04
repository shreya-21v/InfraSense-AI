import type { Assessment, EnergyResult, FeasibilityReport, ReportSection } from '../types'

export type DisplayStatus =
  | 'Estimated'
  | 'Available'
  | 'Verified'
  | 'Insufficient data'
  | 'Not recorded'
  | 'Unavailable'
  | 'Further verification required'
  | 'Not implemented'

export type Indicator = {
  id: 'energy' | 'grid' | 'regulatory' | 'cost' | 'renewables'
  title: string
  status: DisplayStatus
  value: string
  explanation: string
  details: string[]
}

export type AssessmentAction = {
  action: string
  reasons: string[]
  sources: string[]
}

export type AssessmentSummary = {
  facilityName: string
  assessmentDate: string
  category: string
  categoryExplanation: string
  explanation: string
  positiveFindings: string[]
  unresolvedIssues: string[]
  limitations: string[]
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value)

const asRecord = (value: unknown): Record<string, unknown> => isRecord(value) ? value : {}

const strings = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0) : []

const finiteNumber = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null

export function isEnergyResult(value: unknown): value is EnergyResult {
  if (!isRecord(value)) return false
  return typeof value.available === 'boolean'
    && typeof value.method === 'string'
    && (value.monthly_energy_mwh === null || finiteNumber(value.monthly_energy_mwh) !== null)
    && (value.average_operating_power_mw === null || finiteNumber(value.average_operating_power_mw) !== null)
    && (value.peak_demand_mw === null || finiteNumber(value.peak_demand_mw) !== null)
    && isRecord(value.peak)
    && Array.isArray(value.assumptions)
    && Array.isArray(value.limitations)
    && (value.intermediate_values === undefined || isRecord(value.intermediate_values))
}

export function deriveRegulatoryStatus(
  sectionCoverage: string | null | undefined,
  corpusStatus: string | null | undefined,
): DisplayStatus {
  if (corpusStatus === 'corpus_unavailable' || sectionCoverage === 'unavailable' || sectionCoverage === 'failed') return 'Unavailable'
  if (corpusStatus === 'no_eligible_documents') return 'Insufficient data'
  if (sectionCoverage === 'not_implemented') return 'Not implemented'
  if (['insufficient_data', 'successful_empty', 'partial', 'partially_available', 'not_evaluated', 'partially_evaluated'].includes(sectionCoverage ?? '')) return 'Insufficient data'
  if (corpusStatus === 'available') return 'Further verification required'
  if (sectionCoverage === 'available') return 'Available'
  return 'Not recorded'
}

const reportSection = (report: FeasibilityReport | null | undefined, id: string): ReportSection | undefined =>
  report?.sections?.find((section) => section.section_id === id)

const unique = (values: string[], limit = Number.POSITIVE_INFINITY): string[] => {
  const seen = new Set<string>()
  const result: string[] = []
  for (const value of values) {
    const normalized = value.trim().replace(/\s+/g, ' ').toLocaleLowerCase()
    if (!normalized || seen.has(normalized)) continue
    seen.add(normalized)
    result.push(value.trim())
    if (result.length >= limit) break
  }
  return result
}

export function deriveAssessmentSummary(
  assessment: Assessment,
  report?: FeasibilityReport | null,
): AssessmentSummary {
  const snapshotStatus = assessment.facility_snapshot?.status
  const facility = snapshotStatus === 'not_recorded' || snapshotStatus === 'unavailable'
    ? null
    : assessment.facility_snapshot?.profile ?? assessment.facility
  const screening = asRecord(assessment.screening)
  const category = typeof screening.category_label === 'string' && screening.category_label.trim()
    ? screening.category_label
    : typeof screening.category === 'string' && screening.category.trim()
      ? screening.category.replaceAll('_', ' ')
      : 'Preliminary screening not recorded'
  const categoryExplanation = typeof screening.category_reason === 'string'
    ? screening.category_reason
    : ''
  const positiveFindings = unique(strings(screening.positive_indicators), 4)
  const unresolvedIssues = unique([
    ...strings(screening.missing_information),
    ...strings(screening.risks_and_uncertainties),
    ...strings(assessment.grid_screening?.missing_information),
    ...(report?.technical_gaps_and_risks ?? []).map((item) => item.description),
  ], 4)
  const limitations = unique([
    ...(typeof screening.disclaimer === 'string' ? [screening.disclaimer] : []),
    ...strings(assessment.energy?.limitations),
    ...strings(assessment.grid_screening?.limitations),
    ...strings(report?.methodology_and_limitations),
  ], 3)

  return {
    facilityName: facility?.name ?? 'Facility profile not recorded',
    assessmentDate: assessment.created_at,
    category,
    categoryExplanation,
    explanation: categoryExplanation
      ? 'The category describes preliminary screening checks. It does not establish that a site can connect to the grid.'
      : 'This is a preliminary review of the information saved with this assessment. It does not determine whether a site can connect to the grid.',
    positiveFindings,
    unresolvedIssues,
    limitations,
  }
}

function energyIndicator(assessment: Assessment): Indicator {
  if (assessment.energy == null) {
    return {
      id: 'energy', title: 'Energy demand', status: 'Not recorded', value: 'Not recorded',
      explanation: 'Energy information was not recorded in the saved assessment.',
      details: ['Monthly energy demand is not available.', 'No separate ML forecast was saved.'],
    }
  }
  if (!isEnergyResult(assessment.energy)) {
    return {
      id: 'energy', title: 'Energy demand', status: 'Unavailable', value: 'Energy information unavailable',
      explanation: 'The saved energy information is incomplete or malformed.',
      details: ['No fallback energy values are inferred from the facility profile.'],
    }
  }
  const energy = asRecord(assessment.energy)
  const amount = finiteNumber(energy.monthly_energy_mwh)
  const method = typeof energy.method === 'string' ? energy.method : ''
  const provenance = isRecord(energy.provenance) ? energy.provenance : {}
  const classification = typeof provenance.data_classification === 'string' ? provenance.data_classification : ''
  const ml = isRecord(energy.ml_forecast) ? energy.ml_forecast : null
  let source = 'Source not recorded'
  let status: DisplayStatus = 'Unavailable'
  if (amount !== null) {
    if (method === 'user_provided_monthly_energy') source = 'User-declared monthly consumption'
    else if (method === 'user_provided_annual_energy') source = 'Calculated monthly value from user-declared annual consumption'
    else if (method.includes('specific_energy')) source = 'Calculated from production and user-provided specific energy consumption'
    else if (method && method !== 'unavailable') source = 'Calculated from saved assessment inputs'
    else if (classification.includes('user')) source = 'User-provided energy input'
    status = method === 'user_provided_monthly_energy' ? 'Available' : 'Estimated'
  } else if (energy.available === false || method === 'unavailable') {
    status = 'Insufficient data'
  } else {
    status = 'Not recorded'
  }
  const mlStatus = ml
    ? ml.available === true && finiteNumber(ml.prediction_kwh_per_month) !== null
      ? `Separate BDG2 academic forecast: ${finiteNumber(ml.prediction_kwh_per_month)?.toLocaleString()} kWh/month; not validated for Indian industrial facilities.`
      : `Separate BDG2 academic forecast unavailable${typeof ml.reason === 'string' ? `: ${ml.reason}` : '.'}`
    : 'No separate ML forecast was saved.'
  return {
    id: 'energy', title: 'Energy demand', status,
    value: amount === null ? 'Not available' : `${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })} MWh/month`,
    explanation: amount === null ? (typeof energy.explanation === 'string' ? energy.explanation : 'A monthly energy value was not recorded.') : source,
    details: [
      `Calculation method: ${method || 'not recorded'}`,
      `Peak demand: ${finiteNumber(energy.peak_demand_mw) === null ? 'Not recorded' : `${finiteNumber(energy.peak_demand_mw)} MW`}`,
      mlStatus,
    ],
  }
}

function gridIndicator(assessment: Assessment): Indicator {
  const grid = asRecord(assessment.grid_screening)
  const proximity = isRecord(grid.registered_asset_proximity) ? grid.registered_asset_proximity : {}
  const snapshot = isRecord(proximity.snapshot) ? proximity.snapshot : assessment.grid_proximity
  const assetsCount = finiteNumber(snapshot?.total_assets) ?? 0
  const coverage = typeof grid.status === 'string' ? grid.status.replaceAll('_', ' ') : 'not recorded'
  const proximityStatus = typeof proximity.status === 'string' ? proximity.status : assessment.grid_proximity?.status
  const missing = unique([
    ...strings(grid.missing_information),
    ...(proximityStatus === 'not_recorded' ? ['Registered grid asset proximity was not recorded for this assessment.'] : []),
  ], 3)
  return {
    id: 'grid', title: 'Grid readiness',
    status: grid.status === 'not_evaluated' || (!grid.status && proximityStatus === 'not_recorded') ? 'Not recorded'
      : grid.status === 'insufficient_data' ? 'Insufficient data'
        : grid.status || assetsCount > 0 ? 'Further verification required' : 'Not recorded',
    value: `Evidence coverage: ${coverage}`,
    explanation: assetsCount > 0
      ? `${assetsCount} registered grid asset record(s) are in the saved proximity snapshot.`
      : 'No registered grid asset information is recorded in the saved proximity snapshot.',
    details: [
      ...missing,
      'Nearby infrastructure and regional electricity data do not prove electrical connectivity or site-specific spare capacity.',
      'Site-specific grid feasibility has not been determined.',
    ],
  }
}

function regulatoryIndicator(report: FeasibilityReport | null | undefined, corpusStatus?: string | null): Indicator {
  const section = reportSection(report, 'regulatory_intelligence')
  const rawStatus = section?.coverage_status ?? 'not_recorded'
  const status = deriveRegulatoryStatus(rawStatus, corpusStatus)
  const searchable = typeof corpusStatus === 'string'
    ? corpusStatus === 'available' ? 'Eligible searchable documents are available in the current document corpus.'
      : corpusStatus === 'no_eligible_documents' ? 'No eligible searchable documents are available.'
        : corpusStatus === 'corpus_unavailable' ? 'The searchable document corpus is unavailable.'
          : 'Searchable document status was not recorded.'
    : 'Eligible searchable-document status is not recorded for this assessment.'
  return {
    id: 'regulatory', title: 'Regulatory requirements', status,
    value: rawStatus === 'not_implemented' ? 'Regulatory assessment not implemented' : searchable,
    explanation: 'Document discovery is not a legal applicability or compliance determination.',
    details: unique([
      searchable,
      ...strings(section?.missing_information),
      ...strings(section?.limitations),
      'Applicable regulations, tariffs, permissions, and utility requirements require independent verification.',
    ], 4),
  }
}

function costIndicator(assessment: Assessment): Indicator {
  const cost = asRecord(assessment.infrastructure_cost)
  const state = typeof cost.status === 'string' ? cost.status : 'not_recorded'
  const total = cost.available === true ? finiteNumber(cost.total_estimated_cost_inr) : null
  const entries = Array.isArray(cost.component_costs) ? cost.component_costs.filter(isRecord) : []
  const rateBases = unique(entries.map((entry) => typeof entry.rate_basis === 'string' ? entry.rate_basis.replaceAll('_', ' ') : '').filter(Boolean))
  const missing = strings(cost.missing_information)
  const status: DisplayStatus = state === 'not_recorded' ? 'Not recorded'
    : state === 'unavailable' ? 'Unavailable'
      : cost.available !== true ? 'Insufficient data'
      : state.startsWith('partial') ? 'Insufficient data'
        : state === 'benchmark_based' ? 'Estimated'
          : state === 'illustrative' ? 'Estimated'
            : state ? 'Estimated' : 'Not recorded'
  return {
    id: 'cost', title: 'Infrastructure cost', status,
    value: total === null ? (state === 'not_recorded' ? 'Not recorded' : 'No total available') : `₹${total.toLocaleString('en-IN')}`,
    explanation: state === 'not_recorded' ? 'No cost snapshot was saved with this assessment.'
      : missing.length === 0 && total !== null ? 'All listed categories are entered; the estimate remains preliminary and scope-dependent.'
        : typeof cost.uncertainty_explanation === 'string' ? cost.uncertainty_explanation
        : state.startsWith('partial') ? 'Partial estimate from entered components.' : 'Preliminary estimate from saved inputs.',
    details: unique([
      entries.length ? `Rate basis recorded: ${rateBases.join(', ') || 'not specified'}.` : 'No cost components were recorded.',
      ...missing,
      ...strings(cost.limitations),
    ], 4),
  }
}

function renewableIndicator(assessment: Assessment): Indicator {
  const renewable = asRecord(assessment.renewable_assessment)
  const solar = isRecord(renewable.rooftop_solar) ? renewable.rooftop_solar : {}
  const capacity = finiteNumber(solar.capacity_kwp)
  const annual = finiteNumber(solar.generation_annual_kwh)
  const offset = finiteNumber(solar.demand_offset_percent)
  const resourceProvenance = asRecord(solar.resource_provenance)
  const hasResourceProvenance = Object.keys(resourceProvenance).length > 0
  const state = typeof renewable.status === 'string' ? renewable.status : 'not_recorded'
  const usableCapacity = renewable.available === true ? capacity : null
  const status: DisplayStatus = state === 'not_recorded' ? 'Not recorded'
    : state === 'unavailable' ? 'Insufficient data'
      : usableCapacity !== null ? 'Estimated' : 'Insufficient data'
  const values = [
    usableCapacity === null ? null : `${usableCapacity.toLocaleString()} kWp estimated rooftop capacity`,
    annual === null || usableCapacity === null ? null : `${annual.toLocaleString()} kWh/year estimated generation`,
    offset === null || usableCapacity === null ? null : `${offset.toLocaleString()}% estimated energy offset`,
  ].filter((value): value is string => value !== null)
  return {
    id: 'renewables', title: 'Renewable energy potential', status,
    value: values[0] ?? (state === 'not_recorded' ? 'Not recorded' : 'Estimate unavailable'),
    explanation: 'Illustrative screening estimate only; not a validated engineering design or generation prediction.',
    details: unique([
      ...values.slice(1),
      solar.capacity_density_kwp_per_sqm == null ? 'Rooftop capacity density was not recorded.' : `Rooftop capacity uses the entered density assumption: ${solar.capacity_density_kwp_per_sqm} kWp/m².`,
      hasResourceProvenance ? `Solar yield provenance: ${String(resourceProvenance.classification ?? 'source classification not recorded')}${typeof resourceProvenance.source_name === 'string' ? ` · ${resourceProvenance.source_name}` : ''}.` : 'Solar yield source or user assumption is not recorded.',
      ...strings(renewable.missing_information),
      ...strings(renewable.limitations),
    ], 4),
  }
}

export function deriveAssessmentIndicators(
  assessment: Assessment,
  report?: FeasibilityReport | null,
  regulatoryCorpusStatus?: string | null,
  regulatoryCorpusUnavailable = false,
): Indicator[] {
  return [
    energyIndicator(assessment),
    gridIndicator(assessment),
    regulatoryIndicator(report, regulatoryCorpusStatus ?? (regulatoryCorpusUnavailable ? 'corpus_unavailable' : null)),
    costIndicator(assessment),
    renewableIndicator(assessment),
  ]
}

export function deriveAssessmentActions(
  assessment: Assessment,
  report?: FeasibilityReport | null,
): AssessmentAction[] {
  const actionMap = new Map<string, AssessmentAction>()
  const add = (action: string, source: string, reason?: string | null) => {
    const normalized = action.trim().replace(/\s+/g, ' ').toLocaleLowerCase()
    if (!normalized) return
    const existing = actionMap.get(normalized)
    if (existing) {
      if (!existing.sources.includes(source)) existing.sources.push(source)
      if (reason && !existing.reasons.includes(reason)) existing.reasons.push(reason)
    } else {
      actionMap.set(normalized, { action: action.trim(), sources: [source], reasons: reason ? [reason] : [] })
    }
  }
  for (const action of strings(assessment.screening?.recommended_next_steps)) add(action, 'Preliminary screening')
  for (const missing of strings(assessment.screening?.missing_information)) add(missing, 'Preliminary screening', 'Information recorded as missing by preliminary screening.')
  for (const action of strings(assessment.grid_screening?.recommended_next_actions)) add(action, 'Grid evidence screening')
  if (assessment.energy?.monthly_energy_mwh == null && typeof assessment.energy?.explanation === 'string') {
    add(assessment.energy.explanation, 'Energy assessment', 'Monthly energy is unavailable in the saved assessment.')
  }
  for (const action of strings(assessment.infrastructure_cost?.missing_information)) add(action, 'Cost estimate', 'Information needed to complete the saved cost estimate.')
  for (const action of strings(assessment.renewable_assessment?.missing_information)) add(action, 'Renewable screening', 'Information needed for the saved renewable estimate.')
  for (const action of strings(assessment.grid_screening?.missing_information)) add(action, 'Grid evidence screening', 'Missing evidence recorded by the grid assessment.')
  for (const section of report?.sections ?? []) {
    for (const missing of strings(section.missing_information)) add(missing, section.title, 'Missing information recorded in the saved report section.')
  }
  for (const issue of report?.technical_gaps_and_risks ?? []) {
    if (issue.issue_type === 'technical_gap') add(issue.description, 'Technical gaps and risks')
    else if (issue.issue_type === 'risk') add(`Review: ${issue.description}`, 'Recorded risk', issue.description)
  }
  for (const item of report?.recommended_next_actions ?? []) add(item.action, item.origin ?? 'Assessment report', item.rationale)
  return [...actionMap.values()]
}

export function getReportSection(report: FeasibilityReport | null | undefined, id: string): ReportSection | undefined {
  return reportSection(report, id)
}
