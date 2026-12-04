import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AssessmentPage } from './AssessmentPage'
import { downloadUnifiedReportPdf, getAssessment, getRegulatoryDiscoveryStatus, getUnifiedReport } from '../services/api'
import type { Assessment, FeasibilityReport } from '../types'

vi.mock('../services/api', () => ({
  getAssessment: vi.fn(),
  getRegulatoryDiscoveryStatus: vi.fn(),
  getUnifiedReport: vi.fn(),
  getUnifiedReportOsmEvidence: vi.fn(),
  downloadUnifiedReportPdf: vi.fn(),
}))

vi.mock('../components/FacilityMap', () => ({
  FacilityMap: ({ registeredAssets }: { registeredAssets?: Array<{ asset_id: string; geometry_source_observation_id?: string | null; name: string | null }> }) => (
    <div data-testid="facility-map" data-assets={registeredAssets?.length ?? 0} data-geometry-id={registeredAssets?.[0]?.geometry_source_observation_id ?? ''}>
      {registeredAssets?.map((asset) => asset.name ?? asset.asset_id).join(', ') || 'Saved assessment map'}
    </div>
  ),
}))

const mockedGetAssessment = vi.mocked(getAssessment)
const mockedGetUnifiedReport = vi.mocked(getUnifiedReport)
const mockedGetRegulatoryDiscoveryStatus = vi.mocked(getRegulatoryDiscoveryStatus)
const mockedDownloadUnifiedReportPdf = vi.mocked(downloadUnifiedReportPdf)

function makeAssessment(overrides: Partial<Assessment> = {}): Assessment {
  const facility = { id: 'facility-1', name: 'Audit Facility Unit', facility_type: 'manufacturing' as const, industrial_sector: 'Electronics', country: 'India', state: 'Karnataka', city: 'Bengaluru', latitude: 13.1, longitude: 77.5, created_at: '2026-11-01', updated_at: '2026-11-01' }
  return {
    id: 'assessment-1', facility_id: 'facility-1', created_at: '2026-11-20T10:00:00Z', search_radius_m: 5000,
    facility,
    facility_snapshot: { status: 'recorded', schema_version: '1.0', captured_at: '2026-11-20T10:00:00Z', profile: facility, message: null },
    energy: { available: true, method: 'user_provided_monthly_energy', monthly_energy_mwh: 120, average_operating_power_mw: 0.288, peak_demand_mw: 1.2, peak: { input_value: 1.2, input_unit: 'MW' }, formula: 'monthly energy / hours', explanation: 'Energy from the saved monthly input.', assumptions: [], limitations: ['User input is not independently verified.'], provenance: { data_classification: 'user_provided' }, average_power: { available: true, monthly_operating_hours: 416 }, intermediate_values: {}, ml_forecast: { status: 'unavailable', available: false, prediction_kwh_per_month: null, unit: 'kWh/month', method: 'unavailable', reason: 'A supported floor area was not recorded.', limitations: ['Academic prototype.'] } },
    infrastructure_cost: { schema_version: '1.0', status: 'not_recorded', available: false, total_estimated_cost_inr: null, component_costs: [], missing_information: ['Cost rates and quantities were not recorded.'], limitations: [] },
    renewable_assessment: { schema_version: '1.0', status: 'unavailable', available: false, rooftop_solar: {}, recommendations: [], missing_information: ['Usable rooftop area'], limitations: ['No site-specific yield was assessed.'] },
    infrastructure: { available: true, lookup_status: 'success', source_name: 'OpenStreetMap', features: [], warnings: [] },
    land_suitability: undefined,
    grid_context: {},
    grid_proximity: { status: 'not_recorded', classification: 'not_recorded', classification_basis: 'No snapshot', total_assets: 0, coordinate_valid_asset_count: 0, closest_asset_distance_km: null, closest_asset_category: null, search_radius_km: null, assets_by_category: {}, limitations: [] },
    grid_screening: undefined,
    screening: { category: 'positive_preliminary_indicators', category_label: 'Preliminary screening signals present', category_reason: 'One preliminary input check passed.', disclaimer: 'Preliminary only.', rules: [], positive_indicators: ['Operating schedule is recorded.'], risks_and_uncertainties: ['Utility spare capacity is not known.'], missing_information: ['Utility confirmation'], recommended_next_steps: ['Request a capacity review from the utility.'], site_specific_capacity: { evaluated: false, confirmed_spare_capacity: false, official_approval: false, available_connection: false, message: 'Site-specific grid feasibility has not been determined.' }, distance_type: 'straight_line', distance_type_note: 'Does not prove connectivity.' },
    ...overrides,
  } as Assessment
}

function makeReport(overrides: Partial<FeasibilityReport> = {}): FeasibilityReport {
  return {
    report_schema_version: '1.1', assessment_id: 'assessment-1', assessment_created_at: '2026-11-20T10:00:00Z', assessment_created_at_timezone: 'UTC', report_generated_at: '2026-11-20T10:00:00Z', report_generated_at_timezone: 'UTC',
    determination: 'Site-specific grid feasibility has not been determined.',
    executive_summary: { coverage_status: 'available', summary: 'The saved screening is preliminary.', general_screening_label: 'Preliminary screening signals present', key_finding_ids: [], determination: 'Site-specific grid feasibility has not been determined.' },
    facility_profile: { coverage_status: 'available', captured_at: '2026-11-20T10:00:00Z', profile: null, message: null },
    osm_evidence_summary: { source_feature_count: 0, total_records: 0, included_in_report: 0, omitted_from_report: 0, exact_duplicates_deduplicated: 0, conflicting_identity_count: 0, default_detail_limit: 50, detail_endpoint: '/api/v2/assessments/assessment-1/report/osm-evidence' },
    report_quality: { exact_duplicates_deduplicated: 0, conflicting_evidence_id_count: 0, conflicting_evidence_ids: [] },
    sections: [{ section_id: 'regulatory_intelligence', title: 'Regulatory intelligence', coverage_status: 'not_implemented', summary: 'Regulatory assessment is not implemented.', findings: [], missing_information: ['No assessment-specific regulatory evidence.'], limitations: ['No compliance conclusion is produced.'], recommendations: [] }],
    evidence_register: [], technical_gaps_and_risks: [], recommended_next_actions: [], methodology_and_limitations: ['Saved snapshots only.'],
    ...overrides,
  }
}

function renderAssessmentPage() {
  return render(<MemoryRouter initialEntries={['/assessments/assessment-1']}><Routes><Route path="/assessments/:assessmentId" element={<AssessmentPage />} /></Routes></MemoryRouter>)
}

beforeEach(() => {
  mockedGetAssessment.mockResolvedValue(makeAssessment())
  mockedGetUnifiedReport.mockResolvedValue(makeReport())
  mockedGetRegulatoryDiscoveryStatus.mockResolvedValue({ status: 'no_eligible_documents', registry_document_count: 0, acquired_document_count: 0, searchable_document_count: 0, searchable_clause_count: 0, excluded_source_counts: {}, source_status_warnings: [], disclaimer: 'Exploratory document discovery — not a legal applicability determination.' })
  mockedDownloadUnifiedReportPdf.mockResolvedValue({ filename: 'assessment.pdf' })
})

afterEach(() => { cleanup(); vi.resetAllMocks() })

describe('summary-first assessment dashboard', () => {
  it('shows the preliminary category separately from the grid feasibility determination', async () => {
    renderAssessmentPage()
    expect(await screen.findByRole('heading', { name: 'Audit Facility Unit' })).toBeTruthy()
    expect(screen.getByText('Preliminary screening signals present')).toBeTruthy()
    expect(screen.getAllByText('Site-specific grid feasibility has not been determined.').length).toBeGreaterThan(0)
    expect(screen.getByText(/does not establish that a site can connect to the grid/i)).toBeTruthy()
    expect(screen.getByText('Operating schedule is recorded.')).toBeTruthy()
    expect(screen.getByText('Utility spare capacity is not known.')).toBeTruthy()
  })

  it('renders all five evidence-backed indicators and handles absent historical snapshots', async () => {
    mockedGetAssessment.mockResolvedValue(makeAssessment({
      facility: null,
      facility_snapshot: { status: 'not_recorded', schema_version: null, captured_at: null, profile: null, message: 'No historical facility profile.' },
      infrastructure_cost: null as unknown as Assessment['infrastructure_cost'],
      renewable_assessment: null as unknown as Assessment['renewable_assessment'],
    }))
    renderAssessmentPage()
    expect(await screen.findByRole('heading', { name: 'Facility profile not recorded' })).toBeTruthy()
    for (const label of ['Energy demand', 'Grid readiness', 'Regulatory requirements', 'Infrastructure cost', 'Renewable energy potential']) {
      expect(screen.getByRole('heading', { name: label })).toBeTruthy()
    }
    expect(screen.getAllByText('Not recorded').length).toBeGreaterThan(0)
    expect(screen.getByText(/does not establish that a site can connect/i)).toBeTruthy()
    expect(screen.queryByTestId('facility-map')).toBeNull()
  })

  it('keeps assessment detail sections collapsed and opens technical energy details accessibly', async () => {
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    const sectionTitles = ['Energy assessment', 'Grid and infrastructure', 'Regulatory requirements', 'Infrastructure cost', 'Renewable energy', 'Location and site information', 'Reports']
    for (const title of sectionTitles) {
      const toggle = screen.getAllByText(title).find((element) => element.closest('summary'))?.closest('summary')
      expect(toggle).toBeTruthy()
      expect(toggle?.parentElement?.hasAttribute('open')).toBe(false)
    }
    const energySummary = screen.getByText('Energy assessment').closest('summary')
    expect(energySummary?.parentElement?.hasAttribute('open')).toBe(false)
    fireEvent.click(energySummary!)
    expect(energySummary?.parentElement?.hasAttribute('open')).toBe(true)
    expect(screen.getByText('Deterministic Energy Calculation Audit Trail')).toBeTruthy()
    expect(screen.getByTestId('ml-energy-forecast').textContent).toContain('academic prototype')
    expect(screen.getByTestId('ml-energy-forecast').textContent).toContain('not validated for Indian industrial sites')
  })

  it('shows regulatory corpus availability without claiming compliance', async () => {
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    const regulatoryCard = screen.getByRole('heading', { name: 'Regulatory requirements' }).closest('article')
    expect(regulatoryCard?.textContent).toContain('Insufficient data')
    const regulatoryToggle = screen.getAllByText('Regulatory requirements').find((element) => element.closest('summary'))
    fireEvent.click(regulatoryToggle!.closest('summary')!)
    expect(screen.getByText('No eligible searchable documents are currently available.')).toBeTruthy()
    const regulatoryDetails = screen.getByText('Assessment-time regulatory coverage').closest('section')
    expect(regulatoryDetails?.textContent).toContain('Insufficient data')
    expect(screen.getByText(/not a legal applicability, compliance, tariff, or approval decision/i)).toBeTruthy()
  })

  it('opens the matching detail section from an indicator card link', async () => {
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    const link = screen.getAllByRole('link', { name: /^View details$/ }).find((item) => item.getAttribute('href') === '#detail-energy')!
    expect(link.getAttribute('href')).toBe('#detail-energy')
    fireEvent.click(link)
    expect(document.getElementById('detail-energy')?.hasAttribute('open')).toBe(true)
  })

  it('opens the detailed grid section from the overview without refreshing evidence', async () => {
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Grid Evidence Overview' })
    const gridSection = document.getElementById('detail-grid') as HTMLDetailsElement
    expect(gridSection.open).toBe(false)
    fireEvent.click(screen.getByRole('link', { name: 'View registered infrastructure details' }))
    expect(gridSection.open).toBe(true)
    expect(screen.getByRole('link', { name: 'View registered infrastructure details' }).getAttribute('href')).toBe('#detail-grid')
    expect(mockedGetAssessment).toHaveBeenCalledTimes(1)
    expect(mockedGetUnifiedReport).toHaveBeenCalledTimes(1)
  })

  it('passes only the saved proximity snapshot geometry records to the historical map', async () => {
    const savedAsset = {
      asset_id: 'snapshot-asset', name: 'Saved geometry asset', category: 'substation', state: 'Karnataka',
      latitude: 13.11, longitude: 77.51, distance_km: 1.1, source_observations: [],
      geometry_source_observation_id: 'saved-observation', geometry_lineage_status: 'resolved',
    }
    mockedGetAssessment.mockResolvedValue(makeAssessment({
      grid_proximity: {
        status: 'evaluated', classification: 'very_close', classification_basis: 'Saved scalar distance.',
        total_assets: 1, coordinate_valid_asset_count: 1, closest_asset_distance_km: 1.1,
        closest_asset_category: 'substation', search_radius_km: 25, assets_by_category: { substation: [savedAsset] }, limitations: [],
      } as unknown as Assessment['grid_proximity'],
    }))
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    fireEvent.click(screen.getByText('Location and site information').closest('summary')!)
    const map = await screen.findByTestId('facility-map')
    expect(map.getAttribute('data-assets')).toBe('1')
    expect(map.getAttribute('data-geometry-id')).toBe('saved-observation')
    expect(map.textContent).toContain('Saved geometry asset')
    expect(mockedGetAssessment).toHaveBeenCalledTimes(1)
  })

  it('handles a missing or null energy object without crashing', async () => {
    for (const energy of [undefined, null]) {
      cleanup()
      mockedGetAssessment.mockResolvedValue(makeAssessment({ energy: energy as unknown as Assessment['energy'] }))
      renderAssessmentPage()
      expect(await screen.findByRole('heading', { name: 'Audit Facility Unit' })).toBeTruthy()
      expect(screen.getByText(energy == null ? 'Energy information not recorded' : 'Energy information unavailable')).toBeTruthy()
    }
  })

  it('renders valid energy results when intermediate_values is absent', async () => {
    const energy = makeAssessment().energy
    const { intermediate_values: _intermediateValues, ...withoutIntermediateValues } = energy
    mockedGetAssessment.mockResolvedValue(makeAssessment({ energy: withoutIntermediateValues }))
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    fireEvent.click(screen.getByText('Energy assessment').closest('summary')!)
    expect(screen.getByText('Deterministic Energy Calculation Audit Trail')).toBeTruthy()
    expect(screen.getByText('120 MWh/month')).toBeTruthy()
  })

  it('shows an understandable message for malformed energy data', async () => {
    mockedGetAssessment.mockResolvedValue(makeAssessment({ energy: { available: true } as unknown as Assessment['energy'] }))
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    expect(screen.getAllByText('Energy information unavailable').length).toBeGreaterThan(0)
  })

  it('renders a clear error when the saved unified report fails to load', async () => {
    mockedGetUnifiedReport.mockRejectedValue(new Error('Saved report request failed.'))
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    fireEvent.click(screen.getByText('Reports').closest('summary')!)
    expect((await screen.findByRole('alert')).textContent).toContain('Saved report request failed.')
  })

  it('uses the saved report once and keeps the existing PDF download action', async () => {
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Audit Facility Unit' })
    await waitFor(() => expect(mockedGetUnifiedReport).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByText('Reports').closest('summary')!)
    expect(await screen.findByRole('heading', { name: 'Unified Feasibility Report' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Download PDF Report' }))
    await waitFor(() => expect(mockedDownloadUnifiedReportPdf).toHaveBeenCalledWith('assessment-1'))
    expect(screen.getByText('Methodology and limitations')).toBeTruthy()
  })

  it('renders old records without current profile substitution and reports missing historical inputs', async () => {
    mockedGetAssessment.mockResolvedValue(makeAssessment({ facility: null, facility_snapshot: { status: 'not_recorded', schema_version: null, captured_at: null, profile: null, message: 'Historical profile absent.' } }))
    renderAssessmentPage()
    await screen.findByRole('heading', { name: 'Facility profile not recorded' })
    fireEvent.click(screen.getByText('Location and site information').closest('summary')!)
    expect(screen.getByText(/Historical profile absent/)).toBeTruthy()
    expect(screen.getByText('Historical facility location unavailable')).toBeTruthy()
    expect(mockedGetAssessment).toHaveBeenCalledWith('assessment-1')
  })
})
