import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { GridProximityPanel } from './GridProximityPanel'
import type { GridProximityResult } from '../types'

const data: GridProximityResult = {
  search_location: { latitude: 12.9, longitude: 77.6 }, search_radius_km: 25, status: 'evaluated', classification: 'nearby',
  classification_basis: 'Nearest coordinate-valid registered asset', total_assets: 1, coordinate_valid_asset_count: 1,
  closest_asset_distance_km: 7.25, closest_asset_category: 'substation', limitations: ['Distance does not establish connectivity.'],
  assets_by_category: { substation: [{
    asset_id: 's1', name: 'Test Grid', category: 'substation', state: 'Karnataka', district: null, city: null,
    owner_utility: null, latitude: 12.91, longitude: 77.61, voltage_level: '220 kV', transformer_rating_mva: null, operational_status: 'unknown',
    verification_status: 'authorized_unverified', observation_conflict_detected: false, confidence_summary: 'Authorized, unverified.', source_provider: 'CEA',
    source_reference: null, source_publication_date: null, imported_at: '2026-08-01T00:00:00Z', last_observation_at: null, distance_km: 7.25,
    data_quality_notes: [], source_observations: [],
  }] },
}

describe('GridProximityPanel', () => {
  afterEach(cleanup)
  it('shows distance, classification, provenance, verification, and connection limitations', () => {
    render(<GridProximityPanel data={data} />)
    expect(screen.getByText(/Proximity result: Nearby \(>5–10 km\)/)).toBeTruthy()
    expect(screen.getAllByText('7.25 km')).toHaveLength(2)
    expect(screen.getAllByText(/Authorized source, not independently verified/i).length).toBeGreaterThan(0)
    expect(screen.getByText(/Source: CEA/)).toBeTruthy()
    expect(screen.getByText(/does not establish connectivity/)).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Registered grid infrastructure' })).toBeTruthy()
    expect(screen.getByText(/Publication date: Not recorded/)).toBeTruthy()
    expect(screen.getByText(/independent coordinate verification is not implied/i)).toBeTruthy()
  })

  it('explains an empty coordinate-valid result as inconclusive', () => {
    render(<GridProximityPanel data={{ ...data, status: 'insufficient_data', classification: 'insufficient_data', total_assets: 0, coordinate_valid_asset_count: 0, assets_by_category: {}, closest_asset_distance_km: null, closest_asset_category: null }} />)
    expect(screen.getByText(/Insufficient data: this assessment has no usable registered-asset coordinates/i)).toBeTruthy()
    expect(screen.getByText(/does not establish that infrastructure is absent/i)).toBeTruthy()
  })

  it('handles historical assessments without a snapshot', () => {
    render(<GridProximityPanel />)
    expect(screen.getByText(/was not recorded for this historical assessment/)).toBeTruthy()
  })
})
