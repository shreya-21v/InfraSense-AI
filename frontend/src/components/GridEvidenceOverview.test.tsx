import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { GridEvidenceOverview } from './GridEvidenceOverview'
import { deriveGridEvidenceOverview } from '../services/gridEvidenceOverview'
import type { Assessment, GridScreeningResult } from '../types'

const determination = 'Site-specific grid feasibility has not been determined.'

function makeAssessment(overrides: Record<string, unknown> = {}): Assessment {
  const gridScreening: Partial<GridScreeningResult> = {
    schema_version: '1.0',
    status: 'partially_evaluated',
    evaluated_at: '2026-11-20T10:00:00Z',
    determination,
    facility_power_context: {} as GridScreeningResult['facility_power_context'],
    regional_electricity_context: {
      status: 'available', requested_state: 'Karnataka', matched_state: 'Karnataka',
      energy_observations: [], peak_observations: [], unavailable_reason: null, quality_note: 'Saved regional observations.',
    },
    registered_asset_proximity: {
      status: 'evaluated', quality_note: 'Saved registered asset proximity.',
      snapshot: {
        status: 'evaluated', classification: 'very_close', classification_basis: 'Saved distance band.',
        total_assets: 1, coordinate_valid_asset_count: 1, search_radius_km: 25,
        closest_asset_distance_km: 4, closest_asset_category: 'substation', assets_by_category: {
          substation: [{ verification_status: 'verified_official' }],
        }, limitations: [],
      } as unknown as GridScreeningResult['registered_asset_proximity']['snapshot'],
    },
    osm_infrastructure_observations: {
      status: 'available', source_name: 'OpenStreetMap via Overpass', source_url: null, data_classification: null,
      lookup_status: 'success', retrieved_at: '2026-11-20T09:00:00Z', requested_at: null,
      source_data_timestamp: null, search_radius_m: 5000, distance_type: null, distance_basis: null,
      distance_basis_note: null,
      features: [{ osm_type: 'node', osm_id: 12 }, { osm_type: 'way', osm_id: 14 }] as unknown as GridScreeningResult['osm_infrastructure_observations']['features'],
      warnings: [], error: null, quality_flags: [],
    },
    findings: [], missing_information: [], limitations: [], recommended_next_actions: [],
  }
  const defaultAssessment = {
    grid_screening: gridScreening,
    grid_proximity: undefined,
    infrastructure: undefined,
  }
  return { ...defaultAssessment, ...overrides } as unknown as Assessment
}

function renderOverview(assessment: Assessment) {
  return render(<GridEvidenceOverview assessment={assessment} />)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('GridEvidenceOverview', () => {
  it('summarizes saved registered assets, verification, and OSM features', () => {
    renderOverview(makeAssessment())
    expect(screen.getByRole('heading', { name: 'Grid Evidence Overview' })).toBeTruthy()
    expect(screen.getByText(determination)).toBeTruthy()
    const registeredCard = screen.getByRole('heading', { name: 'Registered Grid Infrastructure' }).closest('article')
    const osmCard = screen.getByRole('heading', { name: 'OpenStreetMap Observations' }).closest('article')
    expect(registeredCard?.textContent).toContain('Registered assets returned: 1')
    expect(osmCard?.textContent).toContain('Mapped features: 2')
    expect(screen.getByText(/verified official: 1/)).toBeTruthy()
    expect(screen.getAllByText(/Community-mapped observations, not verified utility records/).length).toBeGreaterThan(0)
    expect(screen.getByText(/does not establish connectivity or available capacity/i)).toBeTruthy()
  })

  it('distinguishes evaluated zero, insufficient coordinates, and explicit historical not recorded', () => {
    const base = makeAssessment()
    const registered = base.grid_screening!.registered_asset_proximity
    const zero = makeAssessment({ grid_screening: {
      ...base.grid_screening,
      registered_asset_proximity: { ...registered, snapshot: { ...registered.snapshot, total_assets: 0, coordinate_valid_asset_count: 0, assets_by_category: {} } },
    } })
    const insufficient = makeAssessment({ grid_screening: {
      ...base.grid_screening,
      registered_asset_proximity: { ...registered, status: 'insufficient_data', snapshot: { ...registered.snapshot, total_assets: 0, coordinate_valid_asset_count: 0, assets_by_category: {} } },
    } })
    const notRecorded = makeAssessment({
      grid_screening: { ...base.grid_screening, registered_asset_proximity: { ...registered, status: 'not_recorded' } },
      grid_proximity: { status: 'evaluated', total_assets: 9, coordinate_valid_asset_count: 9, assets_by_category: {} },
    })

    expect(deriveGridEvidenceOverview(zero).registered).toMatchObject({ state: 'empty', totalAssets: 0 })
    expect(deriveGridEvidenceOverview(zero).registered.explanation).toMatch(/does not prove infrastructure is absent/i)
    expect(deriveGridEvidenceOverview(insufficient).registered).toMatchObject({ state: 'insufficient', label: 'Insufficient data' })
    expect(deriveGridEvidenceOverview(notRecorded).registered).toMatchObject({ state: 'not_recorded', totalAssets: null })
  })

  it('uses legacy registered proximity only when the primary field is absent', () => {
    const legacy = makeAssessment({ grid_screening: undefined, grid_proximity: {
      status: 'evaluated', total_assets: 3, coordinate_valid_asset_count: 3, assets_by_category: {},
    } })
    expect(deriveGridEvidenceOverview(legacy).registered).toMatchObject({ state: 'available', totalAssets: 3 })
    const explicitNull = makeAssessment({ grid_screening: { registered_asset_proximity: null }, grid_proximity: {
      status: 'evaluated', total_assets: 3, coordinate_valid_asset_count: 3, assets_by_category: {},
    } })
    expect(deriveGridEvidenceOverview(explicitNull).registered.state).toBe('unavailable')
  })

  it('handles missing per-asset verification and OSM retrieval provenance without inventing values', () => {
    const base = makeAssessment()
    const registry = base.grid_screening!.registered_asset_proximity
    const snapshot = { ...registry.snapshot, assets_by_category: { substation: [{}] } }
    const osm = base.grid_screening!.osm_infrastructure_observations
    const assessment = makeAssessment({ grid_screening: {
      ...base.grid_screening,
      registered_asset_proximity: { ...registry, snapshot },
      osm_infrastructure_observations: { ...osm, retrieved_at: null, features: [] },
    } })
    renderOverview(assessment)
    expect(screen.getByText('Per-asset verification details are not recorded.')).toBeTruthy()
    expect(screen.getByText(/Retrieved: Not recorded/)).toBeTruthy()
  })

  it.each([
    ['available', 'available', 'Available'],
    ['successful_empty', 'empty', 'Search completed with no results'],
    ['partial', 'partial', 'Partially available'],
    ['failed', 'failed', 'Request failed'],
    ['not_recorded', 'not_recorded', 'Not recorded'],
  ] as const)('preserves the saved OSM status %s', (status, state, label) => {
    const base = makeAssessment()
    const screening = base.grid_screening!
    const assessment = makeAssessment({ grid_screening: {
      ...screening,
      osm_infrastructure_observations: {
        ...screening.osm_infrastructure_observations,
        status,
        features: status === 'successful_empty' || status === 'failed' || status === 'not_recorded' ? [] : screening.osm_infrastructure_observations.features,
      },
    } })
    expect(deriveGridEvidenceOverview(assessment).osm).toMatchObject({ state, label })
    renderOverview(assessment)
    expect(screen.getAllByText(label).length).toBeGreaterThan(0)
  })

  it('uses legacy infrastructure status only without the primary OSM snapshot and never adds both counts', () => {
    const current = makeAssessment()
    const legacyScreening = { ...current.grid_screening }
    delete legacyScreening.osm_infrastructure_observations
    const fallback = makeAssessment({
      grid_screening: legacyScreening,
      infrastructure: { lookup_status: 'partial', available: true, features: [{}, {}, {}], retrieved_at: '2026-11-19T00:00:00Z' },
    })
    expect(deriveGridEvidenceOverview(fallback).osm).toMatchObject({ state: 'partial', count: 3 })
    const primaryWins = makeAssessment({ infrastructure: { lookup_status: 'success', available: true, features: Array.from({ length: 20 }, () => ({})) } })
    expect(deriveGridEvidenceOverview(primaryWins).osm.count).toBe(2)
  })

  it('shows CEA energy and peak counts, reporting periods, revisions, null metrics, and missing source metadata', () => {
    const base = makeAssessment()
    const energy = { id: 'energy-1', metric_type: 'energy', geography_name: 'Karnataka', reporting_month: 8, reporting_year: 2026, revision_status: 'revised', monthly_energy_requirement_mu: null, monthly_energy_supplied_mu: 42, monthly_energy_not_supplied_mu: null }
    const peak = { id: 'peak-1', metric_type: 'peak', geography_name: 'Karnataka', reporting_month: 8, reporting_year: 2026, revision_status: 'provisional', monthly_peak_demand_mw: 100, monthly_peak_met_mw: null, monthly_demand_not_met_mw: null, source_publication_date: null, source_vintage: null }
    renderOverview(makeAssessment({ grid_screening: {
      ...base.grid_screening,
      regional_electricity_context: { ...base.grid_screening!.regional_electricity_context, energy_observations: [energy], peak_observations: [peak] },
    } }))
    expect(screen.getByText('Saved observations: 1 energy · 1 peak')).toBeTruthy()
    fireEvent.click(screen.getByText('Reporting periods, revisions and sources'))
    expect(screen.getByText(/Karnataka · Aug 2026 · revised/)).toBeTruthy()
    expect(screen.getByText(/Requirement: Not recorded · Supplied: 42 MU net/)).toBeTruthy()
    expect(screen.getAllByText(/Publication date: Not recorded · Source vintage: Not recorded/).length).toBeGreaterThan(0)
  })

  it('preserves partial and unavailable CEA states and handles missing observation metadata', () => {
    const base = makeAssessment()
    const partial = makeAssessment({ grid_screening: {
      ...base.grid_screening,
      regional_electricity_context: { status: 'partially_available', requested_state: null, matched_state: null, energy_observations: [], peak_observations: [], unavailable_reason: 'Peak data unavailable.', quality_note: '' },
    } })
    expect(deriveGridEvidenceOverview(partial).cea).toMatchObject({ state: 'partial', label: 'Partially available', reason: 'Peak data unavailable.' })
    const unavailable = makeAssessment({ grid_screening: {
      ...base.grid_screening,
      regional_electricity_context: { status: 'unavailable', energy_observations: [], peak_observations: [] },
    } })
    renderOverview(unavailable)
    expect(screen.getByText('Unavailable')).toBeTruthy()
    expect(screen.getByText(/Requested: Not recorded · Matched: Not recorded/)).toBeTruthy()
    expect(screen.getByText(/No saved energy or peak observation/)).toBeTruthy()
  })

  it('deduplicates recorded gaps and findings without inventing actions', () => {
    const assessment = makeAssessment({ grid_screening: {
      missing_information: ['Peak demand missing', 'Peak demand missing '],
      limitations: ['Regional data is not site-specific'],
      recommended_next_actions: ['Ask utility for written response'],
      findings: [{ outcome: 'unavailable', summary: 'Peak demand missing' }, { outcome: 'observed', summary: 'Not a gap' }],
    } })
    const model = deriveGridEvidenceOverview(assessment)
    expect(model.gaps.map((gap) => gap.text)).toEqual(['Peak demand missing', 'Regional data is not site-specific', 'Ask utility for written response'])
    renderOverview(assessment)
    expect(screen.getByText('Ask utility for written response')).toBeTruthy()
    expect(screen.getByText('Recorded next action:')).toBeTruthy()
    expect(screen.queryByText(/Not a gap/)).toBeNull()
  })

  it('handles missing gap arrays and reports no entries without implying feasibility', () => {
    const assessment = makeAssessment({ grid_screening: {} })
    renderOverview(assessment)
    expect(screen.getByText(/No additional gap entries were recorded in this snapshot/)).toBeTruthy()
    expect(screen.getByText(/does not mean the site is fully assessed or feasible/)).toBeTruthy()
  })

  it('does not make requests or mutate the supplied assessment and avoids score or approval claims', () => {
    const assessment = makeAssessment()
    const original = structuredClone(assessment)
    const fetchSpy = vi.fn()
    vi.stubGlobal('fetch', fetchSpy)
    renderOverview(assessment)
    expect(fetchSpy).not.toHaveBeenCalled()
    expect(assessment).toEqual(original)
    expect(screen.queryByText(/feasibility score|readiness score|approved|approval status/i)).toBeNull()
  })

  it('provides keyboard-operable navigation links to the existing grid section', async () => {
    const details = document.createElement('details')
    details.id = 'detail-grid'
    document.body.append(details)
    renderOverview(makeAssessment())
    const link = screen.getByRole('link', { name: 'View registered infrastructure details' })
    expect(link.getAttribute('href')).toBe('#grid-detail-registered')
    link.focus()
    expect(document.activeElement).toBe(link)
    await userEvent.setup().keyboard('{Enter}')
    expect(details.open).toBe(true)
    details.remove()
  })

  it('uses a responsive two-column desktop grid and light card styling', () => {
    const { container } = renderOverview(makeAssessment())
    const overview = screen.getByRole('region', { name: 'Grid Evidence Overview' })
    const grid = overview.querySelector('.sm\\:grid-cols-2')
    expect(grid).toBeTruthy()
    expect(container.querySelector('.bg-white')).toBeTruthy()
    expect(container.querySelector('.bg-slate-50')).toBeTruthy()
  })
})
