import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { GridEvidenceScreeningPanel } from './GridEvidenceScreeningPanel'
import type { GridProximityAsset, GridScreeningResult } from '../types'

const data: GridScreeningResult = {
  schema_version: '1.0',
  status: 'partially_evaluated',
  evaluated_at: '2026-11-12T10:00:00Z',
  determination: 'Site-specific grid feasibility has not been determined.',
  facility_power_context: {
    status: 'partially_available', energy_status: 'available', peak_status: 'unavailable',
    monthly_energy_mwh: 80, average_operating_power_mw: 0.31, peak_demand_mw: null,
    user_declared_peak_value: null, user_declared_peak_unit: null, energy_method: 'user_provided_monthly_energy',
    energy_data_classification: 'user_provided', energy_provenance: {}, inputs_used: {}, quality_note: 'User declared; not independently validated.',
  },
  regional_electricity_context: {
    status: 'available', requested_state: 'Karnataka', matched_state: 'Karnataka',
    energy_observations: [{
      id: 'cea-energy-1', geography_type: 'state', geography_name: 'Karnataka', parent_region: 'Southern Region', metric_type: 'energy',
      reporting_month: 8, reporting_year: 2026, actual_data_vintage_month: 8, actual_data_vintage_year: 2026, actual_data_vintage_status: 'reported',
      reporting_period_start: '2026-08-01', reporting_period_end: '2026-08-31', cumulative_period_start: '2026-04-01', cumulative_period_end: '2026-08-31',
      monthly_energy_requirement_mu: 8941, monthly_energy_supplied_mu: 8939, monthly_energy_not_supplied_mu: 2, monthly_energy_not_supplied_percent: 0,
      cumulative_energy_requirement_mu: 45673, cumulative_energy_supplied_mu: 45653, cumulative_energy_not_supplied_mu: 21, cumulative_energy_not_supplied_percent: 0,
      monthly_peak_demand_mw: null, monthly_peak_met_mw: null, monthly_demand_not_met_mw: null, monthly_demand_not_met_percent: null,
      cumulative_peak_demand_mw: null, cumulative_peak_met_mw: null, cumulative_demand_not_met_mw: null, cumulative_demand_not_met_percent: null,
      unit: 'MU net', revision_status: 'revised', source_provider: 'CEA', source_document_name: 'Energy August Revised.pdf',
      source_reference: 'https://cea.example/energy.pdf', source_reporting_month: 'August', source_publication_date: null, source_vintage: '2026-08',
      retrieved_at: '2026-11-01T10:00:00Z', provenance_notes: 'Source table', quality_notes: 'Rounded figures',
    }],
    peak_observations: [], unavailable_reason: null, quality_note: 'Freshness is not certified.',
  },
  registered_asset_proximity: {
    status: 'insufficient_data',
    snapshot: {
      search_location: { latitude: 12.97, longitude: 77.59 }, search_radius_km: 25, status: 'insufficient_data',
      classification: 'insufficient_data', classification_basis: 'No coordinate-valid assets', total_assets: 0,
      coordinate_valid_asset_count: 0, closest_asset_distance_km: null, closest_asset_category: null,
      assets_by_category: {}, limitations: ['No registered assets available.'],
    },
    quality_note: 'No coordinate-valid registered assets were available.',
  },
  osm_infrastructure_observations: {
    status: 'available', source_name: 'OpenStreetMap via Overpass API', source_url: 'https://overpass.example/interpreter',
    data_classification: 'community_mapped_unverified', lookup_status: 'success', retrieved_at: '2026-11-01T10:00:00Z',
    requested_at: '2026-11-01T09:59:00Z', source_data_timestamp: '2026-10-31T09:45:00Z', search_radius_m: 15000,
    distance_type: 'straight_line_geodesic', distance_basis: 'node_coordinate_or_overpass_bbox_center',
    distance_basis_note: 'Straight-line geodesic distance to the Overpass bounding-box center for ways and relations; for nodes, distance is to the OSM node coordinate.',
    features: [{ osm_type: 'node', osm_id: 901, power_tag: 'substation', category: 'substation', name: 'Mapped station', operator: null,
      voltage_raw: '110000', voltage_kv: [110], geometry_type: 'point', latitude: 12.9716, longitude: 77.5946, distance_m: 800,
      distance_type: 'straight_line_geodesic', tags: { power: 'substation' }, quality_flags: ['mapped_substation_not_proof_of_connection'],
      retrieved_at: '2026-11-01T10:00:00Z', source_name: 'OpenStreetMap', source_identifier: 'node/901' }],
    warnings: [], error: null, quality_flags: [],
  },
  findings: [],
  missing_information: ['Site-specific peak demand or sanctioned contract demand was not supplied.'],
  limitations: ['Regional context is not local capacity.'],
  recommended_next_actions: ['Ask the utility for a written site-specific connection response.'],
}

describe('GridEvidenceScreeningPanel', () => {
  afterEach(cleanup)
  it('shows evidence coverage, demand, separate CEA context, OSM provenance, and the persistent disclaimer', () => {
    const { container } = render(<GridEvidenceScreeningPanel data={data} />)
    expect(screen.getByRole('heading', { name: 'Grid Evidence Screening' })).toBeTruthy()
    expect(screen.getByText('Partially evaluated')).toBeTruthy()
    expect(screen.getAllByText('Site-specific grid feasibility has not been determined.').length).toBeGreaterThan(0)
    expect(screen.getByText('80 MWh/month')).toBeTruthy()
    expect(screen.getByText('Monthly (2026-08-01 to 2026-08-31)')).toBeTruthy()
    expect(screen.getByText('Cumulative (2026-04-01 to 2026-08-31)')).toBeTruthy()
    expect(screen.getByText('8,941 MU net')).toBeTruthy()
    expect(screen.getByText('OpenStreetMap observations')).toBeTruthy()
    expect(screen.getByText('CEA regional electricity statistics')).toBeTruthy()
    expect(screen.getByText(/Publication date: Publication date not recorded/)).toBeTruthy()
    expect(screen.getByText(/Community-mapped; not automatically verified utility assets/)).toBeTruthy()
    expect(screen.getByText(/do not establish connectivity or available capacity/)).toBeTruthy()
    expect(screen.getByText(/Straight-line geodesic distance to the OSM node coordinate\./)).toBeTruthy()
    expect(container.querySelector('[aria-label="Grid Evidence Screening"]')?.className).not.toContain('text-emerald')
  })

  it('renders unavailable CEA, empty registry, failed OSM, missing fields, and next actions', () => {
    const empty: GridScreeningResult = {
      ...data,
      status: 'insufficient_data',
      regional_electricity_context: {
        ...data.regional_electricity_context, status: 'unavailable', matched_state: null,
        energy_observations: [], peak_observations: [], unavailable_reason: 'No exact state match.',
      },
      osm_infrastructure_observations: { ...data.osm_infrastructure_observations, status: 'failed', features: [], error: 'Overpass timeout' },
    }
    render(<GridEvidenceScreeningPanel data={empty} />)
    expect(screen.getByText('Insufficient data')).toBeTruthy()
    expect(screen.getByText(/Status: Unavailable · No exact state match/)).toBeTruthy()
    expect(screen.getAllByText(/No nearby registered grid assets are available in the stored snapshot/).length).toBeGreaterThan(0)
    expect(screen.getByText(/Overpass timeout/)).toBeTruthy()
    expect(screen.getByText(/Request failed \(failed\)/)).toBeTruthy()
    expect(screen.getByText(/failed request does not show whether infrastructure is present/i)).toBeTruthy()
    expect(screen.getAllByText(/sanctioned contract demand/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Ask the utility/).length).toBeGreaterThan(0)
  })

  it('handles historical assessments without a grid-screening snapshot', () => {
    render(<GridEvidenceScreeningPanel />)
    expect(screen.getByText('No grid-screening snapshot was returned for this assessment.')).toBeTruthy()
    expect(screen.getAllByText('Site-specific grid feasibility has not been determined.').length).toBeGreaterThan(0)
  })

  it('shows registered source observation provenance without resolving its verification status', () => {
    const asset: GridProximityAsset = {
      asset_id: 'asset-1', name: 'Candidate Station', category: 'substation',
      state: 'Karnataka', district: null, city: null, owner_utility: null, latitude: 12.97, longitude: 77.59,
      voltage_level: '110 kV', transformer_rating_mva: null, operational_status: 'unknown',
      source_provider: 'KPTCL', source_reference: 'https://utility.example/station.pdf',
      source_publication_date: '2026-09-30', imported_at: '2026-10-02T10:00:00Z',
      verification_status: 'authorized_unverified', data_quality_notes: ['Coordinates not independently verified.'],
      observation_conflict_detected: false, confidence_summary: 'Authorized source; not independently verified.',
      last_observation_at: '2026-10-02T10:00:00Z', distance_km: 4.2,
      source_observations: [{
        id: 'observation-1', source_provider: 'KPTCL', external_asset_id: null,
        source_reference: 'https://utility.example/station.pdf', source_publication_date: '2026-09-30',
        retrieved_at: '2026-10-02T10:00:00Z', observed_name: 'Candidate Station', observed_category: 'substation',
        observed_state: 'Karnataka', observed_district: null, observed_city: null, observed_owner_utility: null,
        observed_latitude: 12.97, observed_longitude: 77.59, observed_voltage_level: '110 kV',
        observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'authorized_unverified', data_quality_notes: ['Coordinates not independently verified.'],
      }],
    }
    const withAsset: GridScreeningResult = {
      ...data,
      registered_asset_proximity: {
        ...data.registered_asset_proximity,
        status: 'evaluated',
        snapshot: {
          ...data.registered_asset_proximity.snapshot,
          status: 'evaluated', classification: 'very_close', classification_basis: 'Project screening band.',
          total_assets: 1, coordinate_valid_asset_count: 1, closest_asset_distance_km: 4.2,
          closest_asset_category: 'substation', assets_by_category: { substation: [asset] },
        },
      },
    }
    render(<GridEvidenceScreeningPanel data={withAsset} />)
    expect(screen.getAllByText(/Candidate Station/).length).toBeGreaterThan(0)
    expect(screen.getByText(/published 2026-09-30/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Source record' }).getAttribute('href')).toBe('https://utility.example/station.pdf')
    expect(screen.getAllByText(/authorized unverified/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Coordinates not independently verified/).length).toBeGreaterThan(0)
  })
})
