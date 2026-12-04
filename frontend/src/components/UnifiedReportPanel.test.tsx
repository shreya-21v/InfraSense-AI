import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { downloadUnifiedReportPdf, getUnifiedReport, getUnifiedReportOsmEvidence } from '../services/api'
import type { FeasibilityReport, ReportEvidence, ReportSection } from '../types'
import { UnifiedReportPanel } from './UnifiedReportPanel'

vi.mock('../services/api', () => ({
  downloadUnifiedReportPdf: vi.fn(),
  getUnifiedReport: vi.fn(),
  getUnifiedReportOsmEvidence: vi.fn(),
}))

const mockedDownloadUnifiedReportPdf = vi.mocked(downloadUnifiedReportPdf)
const mockedGetUnifiedReport = vi.mocked(getUnifiedReport)
const mockedGetUnifiedReportOsmEvidence = vi.mocked(getUnifiedReportOsmEvidence)

const sectionSpecs = [
  ['executive_summary', 'Executive summary'],
  ['facility_profile', 'Facility profile'],
  ['energy_demand', 'Energy demand assessment'],
  ['geographic_infrastructure', 'Geographic infrastructure'],
  ['land_context', 'Land-context assessment'],
  ['grid_evidence_screening', 'Grid Evidence Screening'],
  ['regional_electricity_context', 'Regional electricity context'],
  ['regulatory_intelligence', 'Regulatory intelligence'],
  ['technical_gaps_and_risks', 'Technical gaps and risks'],
  ['recommended_next_actions', 'Recommended next actions'],
  ['evidence_source_register', 'Evidence and source register'],
  ['methodology_and_limitations', 'Methodology and limitations'],
] as const

function makeSection(sectionId: string, title: string, overrides: Partial<ReportSection> = {}): ReportSection {
  return {
    section_id: sectionId,
    title,
    coverage_status: sectionId === 'regulatory_intelligence' ? 'not_implemented' : 'available',
    summary: sectionId === 'regulatory_intelligence'
      ? 'Regulatory document ingestion and citation are not implemented.'
      : `${title} summary from saved assessment snapshots.`,
    findings: [],
    missing_information: [],
    limitations: [],
    recommendations: [],
    ...overrides,
  }
}

function makeOsmRecord(index: number): ReportEvidence {
  return {
    evidence_id: `osm:way/${1000 + index}`,
    evidence_type: 'source_observation',
    source_name: 'OpenStreetMap via Overpass API',
    source_record_id: `way/${1000 + index}`,
    source_document_name: null,
    source_reference: 'https://overpass-api.de/api/interpreter',
    source_publication_date: null,
    retrieved_at: '2026-11-01T10:00:00Z',
    reporting_period_or_vintage: '2026-11-01T09:55:00Z',
    unit: 'm',
    revision_status: null,
    verification_status: 'community_mapped_unverified',
    quality_notes: ['Community-mapped observation; not independently verified.'],
    details: {
      osm_type: 'way',
      osm_id: 1000 + index,
      name: `Mapped Substation ${index}`,
      category: 'substation',
      power_tag: 'substation',
      latitude: 12.31,
      longitude: 76.61,
      distance_m: 1500 + index * 25,
      distance_basis: 'overpass_bbox_center',
      distance_methodology:
        'Straight-line geodesic distance to the Overpass bounding-box center. This is not a nearest-boundary or electrical-equipment distance.',
      tags: { power: 'substation', voltage: '110000' },
    },
  }
}

function makeReport(overrides: Partial<FeasibilityReport> = {}): FeasibilityReport {
  const sections: ReportSection[] = sectionSpecs.map(([id, title]) => {
    if (id === 'energy_demand') {
      return makeSection(id, title, {
        findings: [
          {
            finding_id: 'facility-energy-inputs',
            evidence_type: 'user_input',
            title: 'Recorded demand-related inputs',
            statement: 'The assessment stored these inputs for its energy calculation: known monthly energy: 120; known monthly energy unit: MWh.',
            evidence_ids: ['facility-energy-inputs'],
            source_name: 'User-provided facility inputs',
            source_record_id: 'facility-123',
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: '2026-11-17T10:00:00Z',
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: {},
          },
          {
            finding_id: 'saved-energy-result',
            evidence_type: 'calculation',
            title: 'Saved energy assessment result',
            statement: 'Saved calculation values: monthly energy mwh: 120 MWh; average operating power mw: 0.3125 MW; peak demand mw: 8 MW.',
            evidence_ids: ['saved-energy-assessment:assessment-123', 'facility-energy-inputs'],
            source_name: 'InfraSense AI energy assessment snapshot',
            source_record_id: 'assessment-123',
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: '2026-11-17T10:30:00Z',
            reporting_period_or_vintage: null,
            unit: 'monthly energy: MWh; average operating power: MW; peak demand: MW',
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: ['Monthly operating hours = 16 h/day × 24 days/month = 384 h.'],
            limitations: ['Demand inputs are user-declared.'],
            recommended_next_action: null,
            details: {},
          },
        ],
      })
    }
    if (id === 'geographic_infrastructure') {
      return makeSection(id, title, {
        findings: [
          {
            finding_id: 'osm-feature-summary',
            evidence_type: 'source_observation',
            title: 'Saved OSM infrastructure observations',
            statement: 'The saved assessment contains 1 distinct OSM observation record(s); 1 are included in the default report.',
            evidence_ids: ['osm-assessment-query', 'osm:way/1000'],
            source_name: 'OpenStreetMap via Overpass API',
            source_record_id: null,
            source_document_name: null,
            source_reference: 'https://overpass-api.de/api/interpreter',
            source_publication_date: null,
            retrieved_at: '2026-11-01T10:00:00Z',
            reporting_period_or_vintage: '2026-11-01T09:55:00Z',
            unit: null,
            revision_status: null,
            verification_status: 'community_mapped_unverified',
            quality_notes: ['Community-mapped observations; not independently verified.'],
            assumptions: [],
            limitations: [
              'Straight-line geodesic distance to the Overpass bounding-box center. This is not a nearest-boundary or electrical-equipment distance.',
              'Mapped-feature distance does not establish electrical connectivity.',
            ],
            recommended_next_action: 'Inspect detailed OSM records and independently verify any candidate.',
            details: { source_feature_count: 1, distinct_record_count: 1 },
          },
        ],
      })
    }
    if (id === 'land_context') {
      return makeSection(id, title, {
        coverage_status: 'partially_available',
        findings: [
          {
            finding_id: 'land-land_use',
            evidence_type: 'source_observation',
            title: 'Land-context indicator: Land Use',
            statement: 'Mapped land-use tags were recorded.',
            evidence_ids: ['land:land_use'],
            source_name: 'OpenStreetMap',
            source_record_id: null,
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: null,
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: { status: 'evaluated' },
          },
          {
            finding_id: 'land-road_proximity',
            evidence_type: 'source_observation',
            title: 'Land-context indicator: Road Proximity',
            statement: 'No mapped road returned in query.',
            evidence_ids: ['land:road_proximity'],
            source_name: 'OpenStreetMap',
            source_record_id: null,
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: null,
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: { status: 'no_feature_found' },
          },
          {
            finding_id: 'land-flood_hazard',
            evidence_type: 'unavailable',
            title: 'Land-context indicator: Flood Hazard',
            statement: 'No flood provider is configured.',
            evidence_ids: ['land:flood_hazard'],
            source_name: 'Unconfigured provider',
            source_record_id: null,
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: null,
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: { status: 'data_unavailable' },
          },
          {
            finding_id: 'land-terrain',
            evidence_type: 'unavailable',
            title: 'Land-context indicator: Terrain',
            statement: 'Upstream terrain lookup was inconclusive.',
            evidence_ids: ['land:terrain'],
            source_name: 'Terrain provider',
            source_record_id: null,
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: null,
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: null,
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: { status: 'inconclusive' },
          },
        ],
      })
    }
    if (id === 'grid_evidence_screening') {
      return makeSection(id, title, {
        coverage_status: 'partially_evaluated',
        findings: [
          {
            finding_id: 'registered-asset-asset-1',
            evidence_type: 'source_observation',
            title: 'Registered grid asset: Station A',
            statement: 'The stored proximity snapshot records this asset at 4.8 km with verification status conflicting_records. Conflicting observations are present.',
            evidence_ids: ['grid-asset:asset-1', 'grid-observation:obs-a', 'grid-observation:obs-b'],
            source_name: 'Multiple sources',
            source_record_id: 'asset-1',
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: '2026-11-01T10:00:00Z',
            reporting_period_or_vintage: null,
            unit: 'km',
            revision_status: null,
            verification_status: 'conflicting_records',
            quality_notes: ['Conflicting source observations are preserved and not silently reconciled.'],
            assumptions: [],
            limitations: ['Proximity does not establish connectivity or available capacity.'],
            recommended_next_action: null,
            details: {
              asset_id: 'asset-1',
              observation_conflict_detected: true,
              observation_count: 2,
            },
          },
        ],
      })
    }
    if (id === 'regional_electricity_context') {
      return makeSection(id, title, {
        findings: [
          {
            finding_id: 'cea-energy-cea-energy-1',
            evidence_type: 'source_observation',
            title: 'CEA Energy context: Karnataka',
            statement: 'Saved CEA Energy observation for state Karnataka; monthly 2026-08-01 to 2026-08-31. Monthly — Energy Requirement: 8941 MU net; Energy Supplied: 8939 MU net.',
            evidence_ids: ['cea:cea-energy-1'],
            source_name: 'CEA',
            source_record_id: 'cea-energy-1',
            source_document_name: 'Power_Supply_Position_-_Energy.pdf',
            source_reference: 'https://cea.example/energy.pdf',
            source_publication_date: '2026-09-20',
            retrieved_at: '2026-11-01T10:00:00Z',
            reporting_period_or_vintage: 'monthly 2026-08-01 to 2026-08-31; cumulative 2026-04-01 to 2026-08-31',
            unit: 'MU net',
            revision_status: 'revised',
            verification_status: null,
            quality_notes: ['Regional context only.'],
            assumptions: [],
            limitations: ['State, region, national, or system context does not establish local grid capacity.'],
            recommended_next_action: null,
            details: {},
          },
          {
            finding_id: 'cea-peak-cea-peak-1',
            evidence_type: 'source_observation',
            title: 'CEA Peak context: Karnataka',
            statement: 'Saved CEA Peak observation for state Karnataka; monthly 2026-07-01 to 2026-07-31. Monthly — Peak Demand: 16894 MW net; Peak Met: 16894 MW net.',
            evidence_ids: ['cea:cea-peak-1'],
            source_name: 'CEA',
            source_record_id: 'cea-peak-1',
            source_document_name: 'Power_Supply_Position_-_Peak.pdf',
            source_reference: 'https://cea.example/peak.pdf',
            source_publication_date: '2026-09-20',
            retrieved_at: '2026-11-01T10:00:00Z',
            reporting_period_or_vintage: 'monthly 2026-07-01 to 2026-07-31',
            unit: 'MW net',
            revision_status: 'revised',
            verification_status: null,
            quality_notes: ['Regional context only.'],
            assumptions: [],
            limitations: ['State, region, national, or system context does not establish local grid capacity.'],
            recommended_next_action: null,
            details: {},
          },
        ],
      })
    }
    return makeSection(id, title)
  })

  return {
    report_schema_version: '1.1',
    assessment_id: 'assessment-123',
    assessment_created_at: '2026-11-17T10:30:00Z',
    assessment_created_at_timezone: 'UTC',
    report_generated_at: '2026-11-18T10:30:00Z',
    report_generated_at_timezone: 'UTC',
    determination: 'Site-specific grid feasibility has not been determined.',
    executive_summary: {
      coverage_status: 'partially_evaluated',
      summary: 'Stored evidence is summarized without refreshing sources.',
      general_screening_label: 'Preliminary screening signals present',
      key_finding_ids: [],
      determination: 'Site-specific grid feasibility has not been determined.',
    },
    facility_profile: {
      coverage_status: 'available',
      captured_at: '2026-11-17T10:00:00Z',
      profile: {
        id: 'facility-123',
        name: 'Saved facility profile',
        facility_type: 'manufacturing',
        industrial_sector: 'Food processing',
        state: 'Karnataka',
        city: 'Mysuru',
        latitude: 12.3,
        longitude: 76.6,
        known_monthly_energy: 120,
        known_monthly_energy_unit: 'MWh',
        known_annual_energy: null,
      },
      message: null,
    },
    osm_evidence_summary: {
      source_feature_count: 1,
      total_records: 1,
      included_in_report: 1,
      omitted_from_report: 0,
      exact_duplicates_deduplicated: 0,
      conflicting_identity_count: 0,
      default_detail_limit: 50,
      detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
    },
    report_quality: {
      exact_duplicates_deduplicated: 0,
      conflicting_evidence_id_count: 0,
      conflicting_evidence_ids: [],
    },
    sections,
    evidence_register: [
      {
        evidence_id: 'facility-energy-inputs',
        evidence_type: 'user_input',
        source_name: 'User-provided facility energy and operating inputs',
        source_record_id: 'facility-123',
        source_document_name: null,
        source_reference: null,
        source_publication_date: null,
        retrieved_at: '2026-11-17T10:00:00Z',
        reporting_period_or_vintage: null,
        unit: null,
        revision_status: null,
        verification_status: null,
        quality_notes: [],
        details: {
          known_monthly_energy: 120,
          known_monthly_energy_unit: 'MWh',
          operating_hours_per_day: 16,
          operating_days_per_month: 24,
        },
      },
      {
        evidence_id: 'saved-energy-assessment:assessment-123',
        evidence_type: 'calculation',
        source_name: 'InfraSense AI energy assessment snapshot',
        source_record_id: 'assessment-123',
        source_document_name: null,
        source_reference: null,
        source_publication_date: null,
        retrieved_at: '2026-11-17T10:30:00Z',
        reporting_period_or_vintage: null,
        unit: 'monthly energy: MWh; average operating power: MW; peak demand: MW',
        revision_status: null,
        verification_status: null,
        quality_notes: [],
        details: {
          monthly_energy_mwh: 120,
          average_operating_power_mw: 0.3125,
          peak_demand_mw: 8,
          method: 'user_provided_monthly_energy',
          formula: 'monthly_energy_MWh = monthly_energy_input × unit_conversion_to_MWh',
          ml_forecast: {
            available: true,
            prediction_kwh_per_month: 12345.6,
            unit: 'kWh/month',
            target_definition: 'Average monthly electricity consumption across twelve calendar months.',
            model: {
              model_name: 'Linear Regression',
              model_version: '1.0.0',
              training_building_count: 18,
              heldout_building_count: 6,
              training_month_record_count: 187,
              heldout_month_record_count: 70,
              training_dataset: {
                dataset_name: 'BDG2',
                dataset_version: 'BDG2@test',
                dataset_license: 'CC BY-SA 4.0',
                source_sha256: 'abc123',
              },
              heldout_api_average_metrics: {
                mae_kwh_per_month: 100,
                rmse_kwh_per_month: 120,
                r2: 0.5,
                independent_building_count: 3,
                heldout_building_count: 6,
              },
              heldout_api_average_baselines: {
                training_global_mean: { mae_kwh_per_month: 500 },
                training_category_mean: { mae_kwh_per_month: 400 },
              },
              heldout_metrics: { mae_kwh_per_month: 200, rmse_kwh_per_month: 250, r2: 0.3 },
            },
            limitations: ['Academic prototype only.'],
          },
        },
      },
      {
        evidence_id: 'cea:cea-energy-1',
        evidence_type: 'source_observation',
        source_name: 'CEA',
        source_record_id: 'cea-energy-1',
        source_document_name: 'Power_Supply_Position_-_Energy.pdf',
        source_reference: 'https://cea.example/energy.pdf',
        source_publication_date: '2026-09-20',
        retrieved_at: '2026-11-01T10:00:00Z',
        reporting_period_or_vintage: 'monthly 2026-08-01 to 2026-08-31',
        unit: 'MU net',
        revision_status: 'revised',
        verification_status: null,
        quality_notes: ['Regional context only.'],
        details: {
          unit: 'MU net',
          monthly_energy_requirement_mu: 8941,
          monthly_energy_supplied_mu: 8939,
          monthly_energy_not_supplied_mu: 2,
          monthly_energy_not_supplied_percent: 0.02,
        },
      },
      {
        evidence_id: 'cea:cea-peak-1',
        evidence_type: 'source_observation',
        source_name: 'CEA',
        source_record_id: 'cea-peak-1',
        source_document_name: 'Power_Supply_Position_-_Peak.pdf',
        source_reference: 'https://cea.example/peak.pdf',
        source_publication_date: '2026-09-20',
        retrieved_at: '2026-11-01T10:00:00Z',
        reporting_period_or_vintage: 'monthly 2026-07-01 to 2026-07-31',
        unit: 'MW net',
        revision_status: 'revised',
        verification_status: null,
        quality_notes: ['Regional context only.'],
        details: {
          unit: 'MW net',
          monthly_peak_demand_mw: 16894,
          monthly_peak_met_mw: 16894,
          monthly_demand_not_met_mw: 0,
        },
      },
      {
        evidence_id: 'grid-asset:asset-1',
        evidence_type: 'source_observation',
        source_name: 'Registered Grid Asset Registry assessment snapshot',
        source_record_id: 'asset-1',
        source_document_name: null,
        source_reference: null,
        source_publication_date: null,
        retrieved_at: '2026-11-01T10:00:00Z',
        reporting_period_or_vintage: null,
        unit: 'km',
        revision_status: null,
        verification_status: 'conflicting_records',
        quality_notes: ['Conflicting source observations are preserved; no source is selected as authoritative.'],
        details: { asset_id: 'asset-1', name: 'Station A', distance_km: 4.8 },
      },
      {
        evidence_id: 'grid-observation:obs-a',
        evidence_type: 'source_observation',
        source_name: 'CEA station list',
        source_record_id: 'obs-a',
        source_document_name: null,
        source_reference: 'https://example.gov/a',
        source_publication_date: null,
        retrieved_at: '2026-10-30T10:00:00Z',
        reporting_period_or_vintage: null,
        unit: null,
        revision_status: null,
        verification_status: 'pending_verification',
        quality_notes: [],
        details: {
          observed_name: 'Station A',
          observed_voltage_level: '220 kV',
        },
      },
      {
        evidence_id: 'grid-observation:obs-b',
        evidence_type: 'source_observation',
        source_name: 'Utility document',
        source_record_id: 'obs-b',
        source_document_name: null,
        source_reference: 'https://example.gov/b',
        source_publication_date: null,
        retrieved_at: '2026-11-01T10:00:00Z',
        reporting_period_or_vintage: null,
        unit: null,
        revision_status: null,
        verification_status: 'authorized_unverified',
        quality_notes: ['Name differs from another source.'],
        details: {
          observed_name: 'Station A East',
          observed_voltage_level: '110 kV',
        },
      },
      makeOsmRecord(0),
    ],
    technical_gaps_and_risks: [{
      issue_type: 'technical_gap',
      description: 'Site-specific utility capacity has not been established.',
      evidence_ids: ['cea:cea-energy-1'],
    }],
    recommended_next_actions: [{
      action: 'Request site-specific information from the relevant utility.',
      rationale: 'Regional observations do not establish local capacity.',
      evidence_ids: ['cea:cea-energy-1', 'grid-asset:asset-1'],
    }],
    methodology_and_limitations: ['Only persisted assessment-time evidence is used.'],
    ...overrides,
  }
}

afterEach(() => cleanup())
beforeEach(() => vi.resetAllMocks())

describe('UnifiedReportPanel', () => {
  it('renders all 12 section headings, facility profile fields, timestamps, CEA values, energy calculations, asset conflicts, land statuses, and evidence references', async () => {
    mockedGetUnifiedReport.mockResolvedValue(makeReport())

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    expect(screen.getByText('Schema v1.1 · Assessment assessment-123')).toBeTruthy()
    expect(screen.getByText('Assessment created: 2026-11-17T10:30:00Z (timezone UTC)')).toBeTruthy()
    expect(screen.getByText('Report generated: 2026-11-18T10:30:00Z (UTC)')).toBeTruthy()
    expect(screen.getByText('Site-specific grid feasibility has not been determined.')).toBeTruthy()

    // All 12 section headings
    for (const [, heading] of sectionSpecs) {
      expect(screen.getByRole('heading', { name: heading })).toBeTruthy()
    }

    // Facility profile fields including missing/not recorded state
    expect(screen.getByText('Saved facility profile')).toBeTruthy()
    expect(screen.getByText('Food processing')).toBeTruthy()
    expect(screen.getByText('Not recorded')).toBeTruthy()

    // Energy calculation details & source inputs
    expect(screen.getByText('Saved energy calculation summary')).toBeTruthy()
    expect(screen.getByTestId('report-ml-forecast')).toBeTruthy()
    expect(screen.getByText(/12,345\.6 kWh\/month/)).toBeTruthy()
    expect(screen.getByText(/Linear Regression v1\.0\.0/)).toBeTruthy()
    expect(screen.getByText(/API-aligned average-month metrics across 3 of 6/)).toBeTruthy()
    expect(screen.getByText('120 MWh')).toBeTruthy()
    expect(screen.getByText('0.3125 MW')).toBeTruthy()
    expect(screen.getByText('8 MW')).toBeTruthy()
    expect(screen.getAllByText('monthly_energy_MWh = monthly_energy_input × unit_conversion_to_MWh').length).toBeGreaterThan(0)

    // CEA numeric values, units, document & revision
    expect(screen.getByText('8941 MU net')).toBeTruthy()
    expect(screen.getAllByText('16894 MW net').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Document: Power_Supply_Position_-_Energy\.pdf/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Revision: revised/).length).toBeGreaterThan(0)

    // Conflicting registered asset observations displayed directly
    expect(screen.getByText(/Conflicting source observations \(2\)/)).toBeTruthy()
    expect(screen.getAllByText('Station A East').length).toBeGreaterThan(0)
    expect(screen.getAllByText('110 kV').length).toBeGreaterThan(0)
    expect(screen.getAllByText('220 kV').length).toBeGreaterThan(0)
    expect(screen.getByText('Preserved without selecting an authoritative source')).toBeTruthy()

    // Individual land indicator statuses & non-unsuitability caveat
    expect(screen.getByText('Individual land-indicator statuses')).toBeTruthy()
    expect(screen.getAllByText('no mapped feature').length).toBeGreaterThan(0)
    expect(screen.getAllByText('inconclusive').length).toBeGreaterThan(0)
    expect(screen.getByText(/do not establish land unsuitability/)).toBeTruthy()

    // Evidence references from findings and actions
    const ceaLinks = screen.getAllByRole('link', { name: 'cea:cea-energy-1' })
    expect(ceaLinks.length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('Request site-specific information from the relevant utility.')).toBeTruthy()
    expect(mockedGetUnifiedReport).toHaveBeenCalledWith('assessment-123')
  }, 10_000)

  it('labels naive historical assessment timestamps with unknown timezone separately from UTC generation time', async () => {
    mockedGetUnifiedReport.mockResolvedValue(makeReport({
      assessment_created_at: '2026-10-31T09:00:00',
      assessment_created_at_timezone: 'unknown',
      report_generated_at: '2026-11-18T12:00:00Z',
    }))

    render(<UnifiedReportPanel id="assessment-naive" />)

    expect(await screen.findByText('Assessment created: 2026-10-31T09:00:00 (timezone unknown)')).toBeTruthy()
    expect(screen.getByText('Report generated: 2026-11-18T12:00:00Z (UTC)')).toBeTruthy()
  })

  it('avoids rendering thousands of OSM cards by default and allows paginated inspection of detailed OSM evidence', async () => {
    const firstPageRecords = [makeOsmRecord(0), makeOsmRecord(1)]
    const secondPageRecords = [makeOsmRecord(2), makeOsmRecord(3)]
    const report = makeReport({
      osm_evidence_summary: {
        source_feature_count: 2500,
        total_records: 2500,
        included_in_report: 2,
        omitted_from_report: 2498,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 0,
        default_detail_limit: 2,
        detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
      },
      evidence_register: [
        ...makeReport().evidence_register.filter((e) => !e.evidence_id.startsWith('osm:')),
        ...firstPageRecords,
      ],
    })
    mockedGetUnifiedReport.mockResolvedValue(report)
    mockedGetUnifiedReportOsmEvidence.mockResolvedValue({
      assessment_id: 'assessment-123',
      total: 2500,
      offset: 2,
      limit: 2,
      records: secondPageRecords,
    })

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText(/2500 saved record\(s\); 2 included in the default report/)).toBeTruthy()
    // Full OSM detail cards must NOT be rendered in the DOM by default
    expect(screen.queryByText('Mapped Substation 0')).toBeNull()

    // Expand OSM evidence explorer
    fireEvent.click(screen.getByRole('button', { name: 'Inspect detailed OSM evidence' }))
    expect((await screen.findAllByText('Mapped Substation 0')).length).toBeGreaterThan(0)
    expect(screen.getByText('Showing 1–2 of 2500')).toBeTruthy()
    expect(screen.getAllByText('12.31, 76.61').length).toBeGreaterThan(0)
    expect(screen.getAllByText('power=substation').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/not a nearest-boundary or electrical-equipment distance/).length).toBeGreaterThan(0)

    // Paginate to page 2 via the backend OSM evidence endpoint
    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect((await screen.findAllByText('Mapped Substation 2')).length).toBeGreaterThan(0)
    expect(screen.getByText('Showing 3–4 of 2500')).toBeTruthy()
    expect(mockedGetUnifiedReportOsmEvidence).toHaveBeenCalledWith('assessment-123', 2, 2)
  })

  it('surfaces duplicate evidence ID conflicts prominently in report quality banner and evidence section', async () => {
    const base = makeReport()
    const report = makeReport({
      report_quality: {
        exact_duplicates_deduplicated: 1,
        conflicting_evidence_id_count: 1,
        conflicting_evidence_ids: ['cea:cea-dup', 'cea:cea-dup#conflict-2'],
      },
      sections: base.sections.map((section) => section.section_id === 'evidence_source_register' ? {
        ...section,
        findings: [{
          finding_id: 'report-evidence-id-conflict-1',
          evidence_type: 'unavailable',
          title: 'Conflicting evidence records retained',
          statement: 'The same evidence ID (cea:cea-dup) was encountered with materially different saved content.',
          evidence_ids: ['cea:cea-dup', 'cea:cea-dup#conflict-2'],
          source_name: null,
          source_record_id: null,
          source_document_name: null,
          source_reference: null,
          source_publication_date: null,
          retrieved_at: null,
          reporting_period_or_vintage: null,
          unit: null,
          revision_status: null,
          verification_status: null,
          quality_notes: [],
          assumptions: [],
          limitations: [],
          recommended_next_action: null,
          details: { original_evidence_id: 'cea:cea-dup', variant_count: 2 },
        }],
      } : section),
    })
    mockedGetUnifiedReport.mockResolvedValue(report)

    render(<UnifiedReportPanel id="assessment-conflict" />)

    expect(await screen.findByText(/1 conflicting evidence ID group\(s\) detected/)).toBeTruthy()
    expect(screen.getByText('Conflicting evidence records retained')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'cea:cea-dup#conflict-2' })).toBeTruthy()
  })

  it('shows explicit missing facility snapshot, unavailable evidence states, and regulatory not implemented', async () => {
    const report = makeReport({
      facility_profile: {
        coverage_status: 'not_recorded',
        captured_at: null,
        profile: null,
        message: 'No facility profile snapshot was recorded for this assessment.',
      },
      evidence_register: [],
      osm_evidence_summary: {
        source_feature_count: 0,
        total_records: 0,
        included_in_report: 0,
        omitted_from_report: 0,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 0,
        default_detail_limit: 50,
        detail_endpoint: '/api/v2/assessments/assessment-legacy/report/osm-evidence',
      },
    })
    mockedGetUnifiedReport.mockResolvedValue(report)

    render(<UnifiedReportPanel id="assessment-legacy" />)

    expect(await screen.findByText('No facility profile snapshot was recorded for this assessment.')).toBeTruthy()
    expect(screen.getByText('No non-OSM evidence references were saved with this assessment.')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Regulatory intelligence' })).toBeTruthy()
    expect(screen.getByText('not implemented')).toBeTruthy()
    expect(screen.getByText('Regulatory document ingestion and citation are not implemented.')).toBeTruthy()
  })

  it('shows loading and error states', async () => {
    let rejectRequest: ((reason?: unknown) => void) | undefined
    mockedGetUnifiedReport.mockReturnValue(new Promise((_, reject) => { rejectRequest = reject }))

    const { rerender } = render(<UnifiedReportPanel id="assessment-loading" />)
    expect(screen.getByRole('status').textContent).toContain('Loading unified feasibility report')

    rejectRequest?.(new Error('Report service unavailable'))
    expect((await screen.findByRole('alert')).textContent).toContain('Report service unavailable')

    mockedGetUnifiedReport.mockRejectedValue(new Error('Timeout'))
    rerender(<UnifiedReportPanel id="assessment-error" />)
    expect((await screen.findByRole('alert')).textContent).toContain('Timeout')
  })

  it('navigates directly to an OSM record on page one without fetching extra pages', async () => {
    const firstPageRecords = [makeOsmRecord(0), makeOsmRecord(1)]
    const report = makeReport({
      osm_evidence_summary: {
        source_feature_count: 100,
        total_records: 100,
        included_in_report: 2,
        omitted_from_report: 98,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 0,
        default_detail_limit: 2,
        detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
      },
      evidence_register: [
        ...makeReport().evidence_register.filter((e) => !e.evidence_id.startsWith('osm:')),
        ...firstPageRecords,
      ],
    })
    mockedGetUnifiedReport.mockResolvedValue(report)

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    expect(screen.queryByText('Mapped Substation 0')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'osm:way/1000 (OSM evidence view)' }))

    expect((await screen.findAllByText('Mapped Substation 0')).length).toBeGreaterThan(0)
    expect(screen.getByText('Referenced record')).toBeTruthy()
    expect(screen.getByText('Showing 1–2 of 100')).toBeTruthy()
    expect(mockedGetUnifiedReportOsmEvidence).not.toHaveBeenCalled()
  })

  it('navigates directly to the page containing an OSM record on a later page without loading all records', async () => {
    const base = makeReport()
    const firstPageRecords = [makeOsmRecord(0), makeOsmRecord(1)]
    const laterPageRecords = [makeOsmRecord(74), makeOsmRecord(75)]
    const report = makeReport({
      osm_evidence_summary: {
        source_feature_count: 2500,
        total_records: 2500,
        included_in_report: 2,
        omitted_from_report: 2498,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 1,
        default_detail_limit: 2,
        detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
      },
      sections: base.sections.map((section) => section.section_id === 'geographic_infrastructure' ? {
        ...section,
        findings: [
          ...section.findings,
          {
            finding_id: 'osm-conflicting-identities',
            evidence_type: 'unavailable',
            title: 'Conflicting OSM records share an element identity',
            statement: '1 OSM element identity group has materially different saved content.',
            evidence_ids: ['osm:way/1075'],
            source_name: 'OpenStreetMap via Overpass API',
            source_record_id: null,
            source_document_name: null,
            source_reference: null,
            source_publication_date: null,
            retrieved_at: null,
            reporting_period_or_vintage: null,
            unit: null,
            revision_status: null,
            verification_status: 'community_mapped_unverified',
            quality_notes: [],
            assumptions: [],
            limitations: [],
            recommended_next_action: null,
            details: { conflicting_identity_count: 1 },
          },
        ],
      } : section),
      evidence_register: [
        ...base.evidence_register.filter((e) => !e.evidence_id.startsWith('osm:')),
        ...firstPageRecords,
      ],
    })
    mockedGetUnifiedReport.mockResolvedValue(report)
    mockedGetUnifiedReportOsmEvidence.mockResolvedValue({
      assessment_id: 'assessment-123',
      total: 2500,
      offset: 74,
      limit: 2,
      records: laterPageRecords,
    })

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    expect(screen.queryByText('Mapped Substation 75')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'osm:way/1075 (OSM evidence view)' }))

    expect((await screen.findAllByText('Mapped Substation 75')).length).toBeGreaterThan(0)
    expect(screen.getByText('Showing 75–76 of 2500')).toBeTruthy()
    expect(screen.getByText('Referenced record')).toBeTruthy()
    expect(mockedGetUnifiedReportOsmEvidence).toHaveBeenCalledTimes(1)
    expect(mockedGetUnifiedReportOsmEvidence).toHaveBeenCalledWith('assessment-123', 0, 2, 'osm:way/1075')
  })

  it('handles missing OSM evidence records gracefully without wiping the explorer', async () => {
    const base = makeReport()
    const firstPageRecords = [makeOsmRecord(0), makeOsmRecord(1)]
    const report = makeReport({
      osm_evidence_summary: {
        source_feature_count: 100,
        total_records: 100,
        included_in_report: 2,
        omitted_from_report: 98,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 0,
        default_detail_limit: 2,
        detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
      },
      sections: base.sections.map((section) => section.section_id === 'geographic_infrastructure' ? {
        ...section,
        findings: [{
          ...section.findings[0],
          evidence_ids: ['osm-assessment-query', 'osm:way/999999'],
        }],
      } : section),
      evidence_register: [
        ...base.evidence_register.filter((e) => !e.evidence_id.startsWith('osm:')),
        ...firstPageRecords,
      ],
    })
    mockedGetUnifiedReport.mockResolvedValue(report)
    mockedGetUnifiedReportOsmEvidence.mockResolvedValue({
      assessment_id: 'assessment-123',
      total: 100,
      offset: 0,
      limit: 2,
      records: [],
    })

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'osm:way/999999 (OSM evidence view)' }))

    expect(
      await screen.findByText('Referenced OSM evidence record osm:way/999999 was not found in the saved OSM snapshot.'),
    ).toBeTruthy()
    // Page one records remain intact and usable
    expect(screen.getAllByText('Mapped Substation 0').length).toBeGreaterThan(0)
    expect(mockedGetUnifiedReportOsmEvidence).toHaveBeenCalledWith('assessment-123', 0, 2, 'osm:way/999999')
  })

  it('shows loading and error states during deep OSM evidence navigation', async () => {
    const base = makeReport()
    const firstPageRecords = [makeOsmRecord(0), makeOsmRecord(1)]
    const report = makeReport({
      osm_evidence_summary: {
        source_feature_count: 100,
        total_records: 100,
        included_in_report: 2,
        omitted_from_report: 98,
        exact_duplicates_deduplicated: 0,
        conflicting_identity_count: 0,
        default_detail_limit: 2,
        detail_endpoint: '/api/v2/assessments/assessment-123/report/osm-evidence',
      },
      sections: base.sections.map((section) => section.section_id === 'geographic_infrastructure' ? {
        ...section,
        findings: [{
          ...section.findings[0],
          evidence_ids: ['osm-assessment-query', 'osm:way/1075'],
        }],
      } : section),
      evidence_register: [
        ...base.evidence_register.filter((e) => !e.evidence_id.startsWith('osm:')),
        ...firstPageRecords,
      ],
    })
    mockedGetUnifiedReport.mockResolvedValue(report)

    let rejectLookup: ((reason?: unknown) => void) | undefined
    mockedGetUnifiedReportOsmEvidence.mockReturnValue(
      new Promise((_, reject) => { rejectLookup = reject }),
    )

    render(<UnifiedReportPanel id="assessment-123" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'osm:way/1075 (OSM evidence view)' }))

    expect(await screen.findByText('Locating osm:way/1075…')).toBeTruthy()

    rejectLookup?.(new Error('OSM evidence lookup failed'))
    expect((await screen.findByRole('alert')).textContent).toContain('OSM evidence lookup failed')
  })

  it('renders Download PDF Report button and triggers download with loading state', async () => {
    const report = makeReport({ assessment_id: 'assessment-pdf-1' })
    mockedGetUnifiedReport.mockResolvedValue(report)

    let resolveDownload: ((value: { filename: string }) => void) | undefined
    mockedDownloadUnifiedReportPdf.mockReturnValue(
      new Promise((resolve) => { resolveDownload = resolve }),
    )

    render(<UnifiedReportPanel id="assessment-pdf-1" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    const downloadBtn = screen.getByRole('button', { name: 'Download PDF Report' }) as HTMLButtonElement
    expect(downloadBtn).toBeTruthy()
    expect(downloadBtn.disabled).toBe(false)

    // Trigger download
    fireEvent.click(downloadBtn)
    expect(mockedDownloadUnifiedReportPdf).toHaveBeenCalledTimes(1)
    expect(mockedDownloadUnifiedReportPdf).toHaveBeenCalledWith('assessment-pdf-1')

    // While downloading: loading text and disabled state
    const loadingBtn = screen.getByRole('button', { name: 'Downloading PDF…' }) as HTMLButtonElement
    expect(loadingBtn).toBeTruthy()
    expect(loadingBtn.disabled).toBe(true)
    expect(loadingBtn.getAttribute('aria-busy')).toBe('true')

    // Duplicate clicks during download should be prevented
    fireEvent.click(loadingBtn)
    expect(mockedDownloadUnifiedReportPdf).toHaveBeenCalledTimes(1)

    // Resolve download
    resolveDownload?.({ filename: 'infrasense-feasibility-report-assessment-pdf-1.pdf' })
    const resolvedBtn = (await screen.findByRole('button', { name: 'Download PDF Report' })) as HTMLButtonElement
    expect(resolvedBtn.disabled).toBe(false)
  })

  it('displays an error alert when PDF download fails and allows dismissing it', async () => {
    const report = makeReport({ assessment_id: 'assessment-pdf-fail' })
    mockedGetUnifiedReport.mockResolvedValue(report)
    mockedDownloadUnifiedReportPdf.mockRejectedValue(new Error('Assessment not found.'))

    render(<UnifiedReportPanel id="assessment-pdf-fail" />)

    expect(await screen.findByText('Unified Feasibility Report')).toBeTruthy()
    const downloadBtn = screen.getByRole('button', { name: 'Download PDF Report' })

    fireEvent.click(downloadBtn)

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('PDF download failed')
    expect(alert.textContent).toContain('Assessment not found.')

    // Button is re-enabled
    const reEnabledBtn = screen.getByRole('button', { name: 'Download PDF Report' }) as HTMLButtonElement
    expect(reEnabledBtn.disabled).toBe(false)

    // Dismiss error
    const dismissBtn = screen.getByRole('button', { name: 'Dismiss PDF download error' })
    fireEvent.click(dismissBtn)
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
