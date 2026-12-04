import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { RegisteredGridInfrastructure } from './RegisteredGridInfrastructure'

vi.mock('../services/api', () => ({
  getGridAssets: vi.fn(),
  getGridAssetRegistrySummary: vi.fn(),
}))

const assets = [
  {
    id: 'sub-1', name: 'North Substation', category: 'substation', state: 'Karnataka', district: null, city: null,
    voltage_level: '220/66 kV', transformer_rating_mva: null, verification_status: 'verified_official',
    source_provider: 'CEA', source_reference: 'https://cea.nic.in/source.pdf', data_quality_notes: [],
  },
  {
    id: 'tr-1', name: 'Mapped Transformer', category: 'power_transformer', state: 'Karnataka', district: null, city: null,
    voltage_level: null, transformer_rating_mva: 40, verification_status: 'community_mapped_unverified',
    source_provider: 'OpenStreetMap', source_reference: null, data_quality_notes: [],
  },
] as Array<Record<string, unknown>>

const summary = {
  total_registered_assets: 2, substation_count: 1, transformer_count: 1,
  assets_with_valid_coordinates: 1, verified_assets: 1, unverified_assets: 1,
  conflicting_assets: 0, incomplete_assets: 1,
  transmission_line_count: 3, distribution_feeder_count: 4, other_or_unknown_category_count: 1,
  coordinate_coverage: { valid_count: 1, missing_count: 1, invalid_count: 0, denominator: 2, percentage: 50 },
  voltage_coverage: { present_count: 1, missing_count: 1, denominator: 2, percentage: 50 },
  source_provider_coverage: { present_count: 2, missing_count: 0, denominator: 2, percentage: 100 },
  source_reference_coverage: { present_count: 1, missing_count: 1, denominator: 2, percentage: 50 },
  source_information_coverage: { present_count: 2, missing_count: 0, denominator: 2, percentage: 100 },
  source_publication_date_coverage: { present_count: 1, missing_count: 1, denominator: 2, percentage: 50 },
  asset_name_coverage: { present_count: 2, missing_count: 0, denominator: 2, percentage: 100 },
  verification_status_counts: { verified_official: 1, community_mapped_unverified: 1, unknown: 0 },
  unknown_verification_status_count: 0,
  observation_coverage: { total_observations: 1, counts_by_source_provider: { CEA: 1 }, assets_with_multiple_observations: 0, assets_with_conflicting_observations: 0 },
  missing_metadata_counts: { coordinates: 1, voltage: 1, source_provider: 0, source_reference: 1, source_information: 0, source_publication_date: 1, asset_name: 0 },
}

describe('RegisteredGridInfrastructure', () => {
  afterEach(cleanup)
  beforeEach(async () => {
    vi.clearAllMocks()
    const api = await import('../services/api')
    vi.mocked(api.getGridAssets).mockResolvedValue(assets as never)
    vi.mocked(api.getGridAssetRegistrySummary).mockResolvedValue(summary)
  })

  it('loads registry counts and provenance, then filters by category and verification', async () => {
    render(<RegisteredGridInfrastructure />)
    expect(await screen.findByText('North Substation')).toBeTruthy()
    expect(screen.getByText('OpenStreetMap')).toBeTruthy()
    expect(screen.getByText(/Nameplate: 40 MVA/)).toBeTruthy()
    expect(screen.getByText('Transmission lines')).toBeTruthy()
    expect(screen.getByText('Transmission lines').parentElement?.textContent).toContain('3')
    expect(screen.getAllByText('50%').length).toBeGreaterThan(0)
    expect(screen.getByText(/Total observation records:/)).toBeTruthy()
    expect(screen.getByText(/does not determine grid feasibility/)).toBeTruthy()
    expect(screen.getByText(/Coordinates missing or invalid: 1/)).toBeTruthy()
    fireEvent.change(screen.getByRole('combobox', { name: 'Grid asset category filter' }), { target: { value: 'power_transformer' } })
    expect(screen.queryByText('North Substation')).toBeNull()
    expect(screen.getByText('Mapped Transformer')).toBeTruthy()
    fireEvent.change(screen.getByRole('combobox', { name: 'Grid asset verification filter' }), { target: { value: 'verified_official' } })
    expect(screen.getByText(/No registry records match both selected filters/)).toBeTruthy()
  })

  it('shows an empty state when the registry contains no assets', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getGridAssets).mockResolvedValueOnce([])
    vi.mocked(api.getGridAssetRegistrySummary).mockResolvedValueOnce({
      ...summary,
      total_registered_assets: 0, substation_count: 0, transformer_count: 0,
      assets_with_valid_coordinates: 0, verified_assets: 0, unverified_assets: 0,
      incomplete_assets: 0, transmission_line_count: 0, distribution_feeder_count: 0,
      other_or_unknown_category_count: 0,
      assets_with_geometry: 0,
      geometry_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      coordinate_coverage: { valid_count: 0, missing_count: 0, invalid_count: 0, denominator: 0, percentage: null },
      voltage_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      source_provider_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      source_reference_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      source_information_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      source_publication_date_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      asset_name_coverage: { present_count: 0, missing_count: 0, denominator: 0, percentage: null },
      verification_status_counts: { verified_official: 0, unknown: 0 },
      unknown_verification_status_count: 0,
      observation_coverage: { total_observations: 0, counts_by_source_provider: {}, assets_with_multiple_observations: 0, assets_with_conflicting_observations: 0 },
      missing_metadata_counts: { coordinates: 0, voltage: 0, source_provider: 0, source_reference: 0, source_information: 0, source_publication_date: 0, asset_name: 0 },
    })
    render(<RegisteredGridInfrastructure />)
    expect(await screen.findByText(/No registered grid assets available/)).toBeTruthy()
    expect(screen.getByText(/Geometry coverage is not applicable/)).toBeTruthy()
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0)
  })

  it('shows geometry coverage distributions and keeps geometry, coordinate, and asset verification distinct', async () => {
    const api = await import('../services/api')
    const validPoint = {
      id: 'valid-point', asset_id: 'sub-1', source_provider: 'Registry', external_asset_id: 'asset-1', source_reference: null,
      source_publication_date: null, retrieved_at: '2026-11-04T10:00:00Z', observed_name: 'North Substation', observed_category: 'substation',
      observed_state: 'Karnataka', observed_district: null, observed_city: null, observed_owner_utility: null, observed_latitude: 12.1, observed_longitude: 77.1,
      observed_voltage_level: '220 kV', observed_transformer_rating_mva: null, observed_operational_status: null, verification_status: 'verified_official', data_quality_notes: [],
      coordinate_origin: 'source_reported', coordinate_role: 'asset_point', coordinate_crs: 'EPSG:4326', coordinate_verification_status: 'verified_exact', coordinate_verification_method: 'Source map comparison',
      geometry_type: 'Point', geometry_json: '{"type":"Point","coordinates":[77.1,12.1]}', geometry_origin: 'source_reported', geometry_role: 'asset_point', geometry_crs: 'EPSG:4326',
      geometry_validation_status: 'valid', geometry_verification_status: 'unverified', geometry_accuracy_m: null,
    }
    const invalidPolygon = {
      ...validPoint, id: 'invalid-polygon', asset_id: 'tr-1', geometry_type: 'Polygon', geometry_json: '{bad', geometry_origin: 'derived', geometry_role: 'representative_geometry',
      geometry_validation_status: 'invalid', geometry_verification_status: 'pending_review', geometry_validation_issues: ['ring is not closed'], coordinate_verification_status: 'unverified',
    }
    vi.mocked(api.getGridAssets).mockResolvedValueOnce([
      { ...assets[0], coordinate_source_observation_id: 'valid-point', geometry_source_observation_id: 'valid-point', geometry_lineage_status: 'resolved', observations: [validPoint] },
      { ...assets[1], coordinate_source_observation_id: 'invalid-polygon', geometry_source_observation_id: 'invalid-polygon', geometry_lineage_status: 'invalid_geometry', observations: [invalidPolygon] },
      { ...assets[1], id: 'missing-geometry', name: 'No geometry record', geometry_source_observation_id: null, geometry_lineage_status: 'not_recorded', observations: [] },
    ] as never)
    vi.mocked(api.getGridAssetRegistrySummary).mockResolvedValueOnce({
      ...summary,
      total_registered_assets: 3,
      assets_with_geometry: 1,
      geometry_coverage: { present_count: 1, missing_count: 2, denominator: 3, percentage: 33.33 },
      geometry_type_counts: { Point: 1 },
      geometry_validation_status_counts: { valid: 1 },
      geometry_verification_status_counts: { unverified: 1 },
    })
    render(<RegisteredGridInfrastructure />)

    expect(await screen.findByText('North Substation')).toBeTruthy()
    expect(screen.getAllByText('Resolved geometry coverage', { selector: 'p' }).some((item) => item.parentElement?.textContent?.includes('33.33%'))).toBe(true)
    expect(screen.getByText('Geometry type distribution').parentElement?.textContent).toContain('Point: 1')
    expect(screen.getByText('Geometry validation status').parentElement?.textContent).toContain('valid: 1')
    expect(screen.getByText('Geometry verification status').parentElement?.textContent).toContain('unverified: 1')

    const details = screen.getAllByText('View asset details')
    fireEvent.click(details[0])
    fireEvent.click(details[1])
    fireEvent.click(details[2])
    expect(screen.getByText('Verified · verified exact')).toBeTruthy()
    expect(screen.getAllByText('unverified').length).toBeGreaterThan(0)
    expect(screen.getByText(/Invalid or unresolved/)).toBeTruthy()
    expect(screen.getByText('Not recorded or unavailable')).toBeTruthy()
    expect(screen.getByText('ring is not closed')).toBeTruthy()
  })

  it('shows API failure with an accessible alert', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getGridAssets).mockRejectedValueOnce(new Error('API unavailable'))
    render(<RegisteredGridInfrastructure />)
    expect((await screen.findByRole('alert')).textContent).toContain('API unavailable')
  })

  it('shows an accessible loading state while registry requests are pending', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getGridAssets).mockReturnValueOnce(new Promise(() => {}) as never)
    vi.mocked(api.getGridAssetRegistrySummary).mockReturnValueOnce(new Promise(() => {}) as never)
    render(<RegisteredGridInfrastructure />)
    expect(screen.getByRole('status').textContent).toContain('Loading registered grid assets')
  })

  it('shows unknown verification separately from unverified statuses', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getGridAssetRegistrySummary).mockResolvedValueOnce({
      ...summary,
      unknown_verification_status_count: 1,
      verification_status_counts: { verified_official: 1, pending_verification: 0, unknown: 1 },
    })
    render(<RegisteredGridInfrastructure />)
    expect(await screen.findByText(/Verification status unknown for some assets/)).toBeTruthy()
    expect(screen.getByText((_, node) => node?.textContent === 'Unknown: 1')).toBeTruthy()
  })
})
