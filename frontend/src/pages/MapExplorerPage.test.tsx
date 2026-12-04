import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MapExplorerPage } from './MapExplorerPage'

vi.mock('../services/api', () => ({
  getNearbyInfrastructure: vi.fn().mockResolvedValue({ available: true, features: [], nearest_by_category: {}, search_radius_m: 15000, diagnostics: [] }),
  getGridProximity: vi.fn().mockResolvedValue({
    search_location: { latitude: 18.756, longitude: 73.854 }, search_radius_km: 25, status: 'insufficient_data',
    classification: 'insufficient_data', classification_basis: 'No registered assets with coordinates.', total_assets: 0,
    coordinate_valid_asset_count: 0, closest_asset_distance_km: null, closest_asset_category: null,
    assets_by_category: {}, limitations: ['Distance does not establish connectivity.'],
  }),
}))

describe('MapExplorerPage', () => {
  beforeEach(() => vi.clearAllMocks())
  afterEach(() => cleanup())

  it('uses the selected hub coordinates for both map data requests', async () => {
    const api = await import('../services/api')
    render(<MapExplorerPage />)
    fireEvent.click(screen.getAllByRole('button').find((button) => button.textContent?.includes('Pune / Chakan MIDC'))!)
    await waitFor(() => expect(api.getGridProximity).toHaveBeenLastCalledWith(18.756, 73.854))
    expect(api.getNearbyInfrastructure).toHaveBeenLastCalledWith(18.756, 73.854)
    expect(screen.getByText(/Center: 18.7560°N, 73.8540°E/)).toBeTruthy()
  })

  it('passes live proximity assets to the geometry layer and explains radius-limited coverage', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getGridProximity).mockResolvedValueOnce({
      search_location: { latitude: 18.756, longitude: 73.854 }, search_radius_km: 25, status: 'evaluated',
      classification: 'nearby', classification_basis: 'Scalar coordinate proximity.', total_assets: 1,
      coordinate_valid_asset_count: 1, closest_asset_distance_km: 4, closest_asset_category: 'substation', limitations: [],
      assets_by_category: {
        substation: [{
          asset_id: 'grid-live', name: 'Live proximity asset', category: 'substation', state: 'Maharashtra', district: null, city: null,
          owner_utility: null, latitude: 18.8, longitude: 73.9, voltage_level: null, transformer_rating_mva: null,
          operational_status: 'unknown', verification_status: 'pending_verification', observation_conflict_detected: false,
          confidence_summary: 'Pending.', source_provider: 'Registry', source_reference: null, source_publication_date: null,
          imported_at: '2026-01-01T00:00:00Z', last_observation_at: null, distance_km: 4, data_quality_notes: [],
          geometry_source_observation_id: 'obs-live', geometry_lineage_status: 'resolved', geometry_type: 'LineString',
          geometry_validation_status: 'valid', geometry_origin: 'source_reported', geometry_role: 'centerline', geometry_crs: 'EPSG:4326',
          source_observations: [{
            id: 'obs-live', asset_id: 'grid-live', source_provider: 'Registry', external_asset_id: null,
            source_reference: null, source_publication_date: null, retrieved_at: '2026-01-01T00:00:00Z',
            observed_name: null, observed_category: null, observed_state: null, observed_district: null, observed_city: null,
            observed_owner_utility: null, observed_latitude: null, observed_longitude: null, observed_voltage_level: null,
            observed_transformer_rating_mva: null, observed_operational_status: null, verification_status: 'pending_verification',
            data_quality_notes: [], geometry_type: 'LineString', geometry_validation_status: 'valid',
            geometry_json: '{"type":"LineString","coordinates":[[73.9,18.8],[73.91,18.81]]}', geometry_origin: 'source_reported',
            geometry_role: 'centerline', geometry_crs: 'EPSG:4326',
          }],
        }],
      },
    })
    render(<MapExplorerPage />)
    fireEvent.click(screen.getAllByRole('button').find((button) => button.textContent?.includes('Pune / Chakan MIDC'))!)
    expect(await screen.findByRole('checkbox', { name: 'Show registered geometry' })).toBeTruthy()
    expect(screen.getByText(/limited to registered assets returned by this proximity response/i)).toBeTruthy()
    expect(screen.getByText(/Registered assets: showing 1 of 1/)).toBeTruthy()
  })
})
