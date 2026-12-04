import { describe, expect, it } from 'vitest'
import type { Assessment, FeasibilityReport } from '../types'
import { deriveAssessmentActions, deriveAssessmentIndicators, deriveAssessmentSummary, deriveRegulatoryStatus } from './assessmentResults'

function makeAssessment(overrides: Partial<Assessment> = {}): Assessment {
  return {
    id: 'assessment-1', facility_id: 'facility-1', created_at: '2026-11-20T10:00:00Z', search_radius_m: 5000,
    facility: { id: 'facility-1', name: 'Example Works', facility_type: 'manufacturing', latitude: 12, longitude: 77, created_at: '', updated_at: '' },
    facility_snapshot: { status: 'recorded', schema_version: '1.0', captured_at: '2026-11-20T10:00:00Z', profile: { id: 'facility-1', name: 'Example Works', facility_type: 'manufacturing', latitude: 12, longitude: 77, created_at: '', updated_at: '' }, message: null },
    energy: { available: true, method: 'user_provided_monthly_energy', monthly_energy_mwh: 120, average_operating_power_mw: null, peak_demand_mw: null, peak: {}, assumptions: [], limitations: [], provenance: { data_classification: 'user_provided' } },
    infrastructure_cost: { schema_version: '1.0', status: 'unavailable', available: false, total_estimated_cost_inr: null, missing_information: [], limitations: [] },
    renewable_assessment: { schema_version: '1.0', status: 'unavailable', available: false, rooftop_solar: {}, missing_information: [], limitations: [] },
    infrastructure: { available: true, features: [], warnings: [] },
    grid_context: {},
    screening: { category: 'positive_preliminary_indicators', category_label: 'Preliminary screening signals present', category_reason: 'A screening criterion was met.', disclaimer: 'Preliminary only.', rules: [], positive_indicators: ['A mapped asset is nearby.'], risks_and_uncertainties: ['Spare capacity is unknown.'], missing_information: ['Peak demand record'], recommended_next_steps: ['Ask utility to confirm capacity.'], site_specific_capacity: { evaluated: false, confirmed_spare_capacity: false, official_approval: false, available_connection: false, message: 'Not determined.' }, distance_type: 'straight-line', distance_type_note: 'Not connectivity.' },
    ...overrides,
  } as Assessment
}

function makeReport(overrides: Partial<FeasibilityReport> = {}): FeasibilityReport {
  return {
    report_schema_version: '1.1', assessment_id: 'assessment-1', assessment_created_at: '2026-11-20T10:00:00Z', assessment_created_at_timezone: 'UTC', report_generated_at: '2026-11-20T10:00:00Z', determination: 'Site-specific grid feasibility has not been determined.',
    executive_summary: { coverage_status: 'available', summary: 'Saved screening label and evidence coverage.', general_screening_label: 'Preliminary screening signals present', key_finding_ids: [], determination: 'Site-specific grid feasibility has not been determined.' },
    facility_profile: { coverage_status: 'available', captured_at: null, profile: null, message: null },
    osm_evidence_summary: { source_feature_count: 0, total_records: 0, included_in_report: 0, omitted_from_report: 0, exact_duplicates_deduplicated: 0, conflicting_identity_count: 0, default_detail_limit: 50, detail_endpoint: '' },
    sections: [], evidence_register: [], technical_gaps_and_risks: [], recommended_next_actions: [], methodology_and_limitations: [],
    ...overrides,
  }
}

describe('assessment results selectors', () => {
  it('maps regulatory coverage and corpus states to evidence-specific statuses', () => {
    expect(deriveRegulatoryStatus('not_implemented', null)).toBe('Not implemented')
    expect(deriveRegulatoryStatus('not_implemented', 'no_eligible_documents')).toBe('Insufficient data')
    expect(deriveRegulatoryStatus('available', 'corpus_unavailable')).toBe('Unavailable')
    expect(deriveRegulatoryStatus('insufficient_data', null)).toBe('Insufficient data')
    expect(deriveRegulatoryStatus('not_recorded', 'available')).toBe('Further verification required')
    expect(deriveRegulatoryStatus('available', null)).toBe('Available')
  })

  it('keeps preliminary screening separate from the grid determination', () => {
    const summary = deriveAssessmentSummary(makeAssessment(), makeReport())
    expect(summary.category).toBe('Preliminary screening signals present')
    expect(summary.explanation).toContain('does not establish')
    expect(makeReport().determination).toBe('Site-specific grid feasibility has not been determined.')
    expect(summary.positiveFindings).toContain('A mapped asset is nearby.')
    expect(summary.unresolvedIssues).toContain('Spare capacity is unknown.')
  })

  it('derives all five indicator cards without treating mapped evidence as capacity confirmation', () => {
    const assessment = makeAssessment({
      grid_screening: { status: 'partially_evaluated', registered_asset_proximity: { status: 'evaluated', snapshot: { total_assets: 2 } }, missing_information: ['Utility capacity records'] } as Assessment['grid_screening'],
      infrastructure_cost: { schema_version: '1.0', status: 'not_recorded', available: false } as Assessment['infrastructure_cost'],
      renewable_assessment: { schema_version: '1.0', status: 'scenario', available: true, estimate_type: 'illustrative_scenario', rooftop_solar: { capacity_kwp: 100, generation_annual_kwh: 120000, demand_offset_percent: 8, capacity_density_kwp_per_sqm: 0.15, resource_provenance: { classification: 'user_provided_assumption', source_name: 'User assumption' } } } as Assessment['renewable_assessment'],
    })
    const indicators = deriveAssessmentIndicators(assessment, makeReport({ sections: [{ section_id: 'regulatory_intelligence', title: 'Regulatory intelligence', coverage_status: 'not_implemented', summary: 'No assessment-level intelligence.', findings: [], missing_information: ['Applicable documents'], limitations: ['No legal conclusion'], recommendations: [] }] }), 'no_eligible_documents')
    expect(indicators.map((indicator) => indicator.id)).toEqual(['energy', 'grid', 'regulatory', 'cost', 'renewables'])
    expect(indicators[0].explanation).toBe('User-declared monthly consumption')
    expect(indicators[1].status).toBe('Further verification required')
    expect(indicators[1].details.join(' ')).toContain('do not prove')
    expect(indicators[2].status).toBe('Insufficient data')
    expect(indicators[2].details.join(' ')).toContain('No eligible searchable documents')
    expect(indicators[3].status).toBe('Not recorded')
    expect(indicators[3].value).toBe('Not recorded')
    expect(indicators[4].status).toBe('Estimated')
    expect(indicators[4].details.join(' ')).toContain('user_provided_assumption')
  })

  it('distinguishes calculated monthly energy, regional context, and unavailable forecasts', () => {
    const assessment = makeAssessment({
      energy: { available: true, method: 'user_provided_annual_energy', monthly_energy_mwh: 90, average_operating_power_mw: null, peak_demand_mw: null, peak: {}, assumptions: [], limitations: [], ml_forecast: { status: 'unavailable', available: false, prediction_kwh_per_month: null, unit: 'kWh/month', method: 'unavailable', reason: 'Area not recorded', limitations: [] } },
    })
    const energy = deriveAssessmentIndicators(assessment)[0]
    expect(energy.status).toBe('Estimated')
    expect(energy.explanation).toContain('user-declared annual')
    expect(energy.details.join(' ')).toContain('forecast unavailable: Area not recorded')
  })

  it('retains sourced cost-rate bases without promoting an estimate to verified', () => {
    const assessment = makeAssessment({
      infrastructure_cost: {
        schema_version: '1.0', status: 'benchmark_based', available: true, total_estimated_cost_inr: 2500000,
        component_costs: [
          { component: 'transformer', amount_inr: 1500000, rate_basis: 'official_rate' },
          { component: 'line_extension', amount_inr: 1000000, rate_basis: 'sourced_benchmark' },
        ], missing_information: [], limitations: ['Preliminary only.'],
      },
    })
    const cost = deriveAssessmentIndicators(assessment)[3]
    expect(cost.status).toBe('Estimated')
    expect(cost.value).toContain('25,00,000')
    expect(cost.details.join(' ')).toContain('official rate, sourced benchmark')
    expect(cost.status).not.toBe('Verified')
  })

  it('handles absent snapshots without substituting facility values or inventing estimates', () => {
    const assessment = makeAssessment({
      facility_snapshot: { status: 'not_recorded', schema_version: null, captured_at: null, profile: null, message: 'Historical profile absent.' },
      infrastructure_cost: null as unknown as Assessment['infrastructure_cost'],
      renewable_assessment: null as unknown as Assessment['renewable_assessment'],
      energy: { available: false, method: 'unavailable', monthly_energy_mwh: null, average_operating_power_mw: null, peak_demand_mw: null, peak: {}, explanation: 'Monthly demand unavailable.', assumptions: [], limitations: [] },
    })
    const summary = deriveAssessmentSummary(assessment)
    const indicators = deriveAssessmentIndicators(assessment)
    expect(summary.facilityName).toBe('Facility profile not recorded')
    expect(indicators[0].status).toBe('Insufficient data')
    expect(indicators[3].status).toBe('Not recorded')
    expect(indicators[3].value).toBe('Not recorded')
    expect(indicators[4].status).toBe('Not recorded')
  })

  it('deduplicates actions while retaining their sources and reasons', () => {
    const assessment = makeAssessment({ screening: { ...makeAssessment().screening, recommended_next_steps: ['Confirm spare capacity', '  confirm   spare capacity  '] } })
    const report = makeReport({ recommended_next_actions: [{ action: 'Confirm spare capacity', rationale: 'Grid evidence is incomplete.', evidence_ids: [], origin: 'Grid screening' }] })
    const actions = deriveAssessmentActions(assessment, report)
    const match = actions.find((action) => action.action.toLowerCase() === 'confirm spare capacity')
    expect(match).toBeDefined()
    expect(match?.sources).toContain('Preliminary screening')
    expect(match?.sources).toContain('Grid screening')
    expect(match?.reasons).toContain('Grid evidence is incomplete.')
  })
})
