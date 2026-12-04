import { describe, expect, it, afterEach, vi } from 'vitest'
import { render, cleanup, fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FacilityMap } from './FacilityMap'
import { getMapTileConfig } from '../services/mapConfig'
import type { GridProximityAsset, InfraFeature } from '../types'

function gridAsset(overrides: Partial<GridProximityAsset> = {}): GridProximityAsset {
  return {
    asset_id: 'grid-1', name: 'Registry Substation', category: 'substation', state: 'Karnataka', district: null, city: null,
    owner_utility: null, latitude: 28.614, longitude: 77.21, voltage_level: '220 kV', transformer_rating_mva: null,
    operational_status: 'unknown', verification_status: 'authorized_unverified', observation_conflict_detected: false,
    confidence_summary: 'Authorized but not independently verified.', source_provider: 'CEA', source_reference: null,
    source_publication_date: null, imported_at: '2026-08-01T00:00:00Z', last_observation_at: null, distance_km: 1.2,
    data_quality_notes: [], source_observations: [], ...overrides,
  }
}

describe('FacilityMap tile configuration and component', () => {

  afterEach(() => {
    cleanup()
    vi.unstubAllEnvs()
  })

  it('defaults to OpenStreetMap tiles without requiring an API key', () => {
    vi.stubEnv('VITE_CARTO_API_KEY', '')
    vi.stubEnv('VITE_MAP_TILE_URL', '')
    vi.stubEnv('VITE_MAP_ATTRIBUTION', '')

    const config = getMapTileConfig()
    expect(config.url).toBe('https://tile.openstreetmap.org/{z}/{x}/{y}.png')
    expect(config.attribution).toContain('OpenStreetMap')
    expect(config.attribution).not.toContain('CARTO')
    expect(config.maxZoom).toBe(19)
  })

  it('uses CARTO endpoint when VITE_CARTO_API_KEY is provided', () => {
    vi.stubEnv('VITE_CARTO_API_KEY', 'test-carto-key-123')
    vi.stubEnv('VITE_MAP_TILE_URL', '')

    const config = getMapTileConfig()
    expect(config.url).toContain('cartocdn.com')
    expect(config.url).toContain('key=test-carto-key-123')
    expect(config.attribution).toContain('CARTO')
    expect(config.attribution).toContain('OpenStreetMap')
  })

  it('uses custom tile URL when VITE_MAP_TILE_URL is specified', () => {
    vi.stubEnv('VITE_MAP_TILE_URL', 'https://custom-tiles.example.com/{z}/{x}/{y}.png')
    vi.stubEnv('VITE_MAP_ATTRIBUTION', '&copy; Custom Provider')

    const config = getMapTileConfig()
    expect(config.url).toBe('https://custom-tiles.example.com/{z}/{x}/{y}.png')
    expect(config.attribution).toBe('&copy; Custom Provider')
  })

  it('renders MapContainer with proposed facility marker and feature popups', () => {
    const features: InfraFeature[] = [
      {
        osm_type: 'node',
        osm_id: 12345,
        latitude: 28.614,
        longitude: 77.21,
        power_tag: 'substation',
        name: 'Delhi North Substation',
        distance_m: 500,
        quality_flags: [],
      },
    ]

    const onMove = vi.fn()
    const { container } = render(
      <FacilityMap
        latitude={28.6139}
        longitude={77.209}
        features={features}
        onMove={onMove}
      />
    )

    // Leaflet map container should be present
    expect(container.querySelector('.leaflet-container')).not.toBeNull()
  })

  it('keeps OSM identity and original tags visible in the map popup without changing the category', async () => {
    const tags = {
      frequency: '50', location: 'indoor', name: 'Kanteerava Stadium', operator: 'KPTCL',
      power: 'substation', rating: '63 MVA', ref: '1101014EF', start_date: '2014-01-10',
      substation: 'distribution', voltage: '66000;11000',
    }
    const feature: InfraFeature = {
      osm_type: 'way', osm_id: 1097058965, latitude: 12.976, longitude: 77.599,
      power_tag: 'substation', category: 'substation', name: 'Kanteerava Stadium', tags,
      distance_basis: 'overpass_bbox_center', distance_m: 370, quality_flags: ['mapped_substation_not_proof_of_connection'],
    }
    const { container } = render(<FacilityMap latitude={12.97} longitude={77.59} features={[feature]} />)
    fireEvent.click(container.querySelectorAll('.leaflet-marker-icon')[1])
    expect(await screen.findByText('OSM way/1097058965')).toBeTruthy()
    expect(screen.getByText('Original OSM tags')).toBeTruthy()
    expect(screen.getByText(/"substation": "distribution"/)).toBeTruthy()
    expect(screen.getAllByText('substation').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('Straight-line geodesic distance to the Overpass bounding-box center.')).toBeTruthy()
  })

  it('renders filters and legend when features are provided', () => {
    const features: InfraFeature[] = [
      {
        osm_type: 'node',
        osm_id: 101,
        latitude: 28.61,
        longitude: 77.21,
        power_tag: 'substation',
        name: 'Okhla Grid Substation',
        voltage_kv: [220],
        distance_m: 1200,
        quality_flags: [],
      },
      {
        osm_type: 'node',
        osm_id: 102,
        latitude: 28.62,
        longitude: 77.22,
        power_tag: 'transformer',
        name: 'Step-down Unit T1',
        voltage_kv: [33],
        distance_m: 2400,
        quality_flags: [],
      },
      {
        osm_type: 'way',
        osm_id: 103,
        latitude: 28.63,
        longitude: 77.23,
        power_tag: 'line',
        name: '220kV Feeder Line',
        voltage_kv: [220],
        distance_m: 800,
        quality_flags: [],
      },
    ]

    const { getByText } = render(
      <FacilityMap
        latitude={28.6139}
        longitude={77.209}
        features={features}
      />
    )

    expect(getByText(/Infrastructure Filters & Legend/i)).not.toBeNull()
    expect(getByText(/Showing 3 of 3/i)).not.toBeNull()
    expect(getByText(/Substations \(1\)/i)).not.toBeNull()
    expect(getByText(/Transformers \(1\)/i)).not.toBeNull()
    expect(getByText(/Lines \(1\)/i)).not.toBeNull()
  })

  it('keeps towers out of the power-line category and excludes invalid coordinates from markers', () => {
    const features: InfraFeature[] = [
      {
        osm_type: 'node', osm_id: 201, latitude: 28.61, longitude: 77.21,
        power_tag: 'tower', distance_m: 500, quality_flags: [],
      },
      {
        osm_type: 'way', osm_id: 202, latitude: 28.62, longitude: 77.22,
        power_tag: 'line', distance_m: 700, quality_flags: [],
      },
      {
        osm_type: 'node', osm_id: 203, latitude: 95, longitude: 77.23,
        power_tag: 'substation', distance_m: null, quality_flags: ['invalid_coordinates'],
      },
    ]

    const { container, getByText } = render(
      <FacilityMap latitude={28.6139} longitude={77.209} features={features} />,
    )

    expect(getByText(/Lines \(1\)/i)).not.toBeNull()
    expect(getByText(/Other \(1\)/i)).not.toBeNull()
    expect(getByText(/Showing 2 of 3/i)).not.toBeNull()
    // One marker is the facility; only the two geographically valid features are displayed.
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(3)
  })

  it('plots registered coordinates, supports verification filters, and opens an attributed asset popup', async () => {
    const asset = gridAsset()
    const { container } = render(<FacilityMap latitude={28.61} longitude={77.20} registeredAssets={[asset]} />)
    expect(screen.getByText(/Registered assets: showing 1 of 1/)).toBeTruthy()
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(2) // proposed site + real registry coordinate
    fireEvent.change(screen.getByRole('combobox', { name: 'Registered asset verification filter' }), { target: { value: 'verified_official' } })
    expect(screen.getByText('No registry markers match these filters.')).toBeTruthy()
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(1)

    fireEvent.change(screen.getByRole('combobox', { name: 'Registered asset verification filter' }), { target: { value: 'authorized_unverified' } })
    const markers = container.querySelectorAll('.leaflet-marker-icon')
    fireEvent.click(markers[1])
    expect(await screen.findByText('Registered grid asset records at this coordinate')).toBeTruthy()
    expect(screen.getByText(/Verification: authorized unverified/)).toBeTruthy()
    expect(screen.getByText(/Distance: 1.20 km/)).toBeTruthy()
  })

  it('avoids duplicate map markers for co-located OSM and registry records', () => {
    const asset = gridAsset()
    const feature: InfraFeature = { osm_type: 'node', osm_id: 456, latitude: 28.614, longitude: 77.21, power_tag: 'substation', name: 'Mapped Point', distance_m: 1300, quality_flags: [] }
    const { container } = render(<FacilityMap latitude={28.61} longitude={77.20} features={[feature]} registeredAssets={[asset]} />)
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(2)
  })

  it('adds accessible registered geometry layer toggles and proximity scope context', async () => {
    const user = userEvent.setup()
    const asset = gridAsset({
      geometry_source_observation_id: 'obs-geometry', geometry_lineage_status: 'resolved', geometry_type: 'LineString',
      geometry_validation_status: 'valid', geometry_origin: 'source_reported', geometry_role: 'centerline', geometry_crs: 'EPSG:4326',
      source_observations: [{
        id: 'obs-geometry', asset_id: 'grid-1', source_provider: 'Registry', external_asset_id: null,
        source_reference: null, source_publication_date: null, retrieved_at: '2026-08-01T00:00:00Z',
        observed_name: null, observed_category: null, observed_state: null, observed_district: null,
        observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
        observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'authorized_unverified', data_quality_notes: [], geometry_json: '{"type":"LineString","coordinates":[[77.21,28.614],[77.22,28.62]]}',
        geometry_type: 'LineString', geometry_origin: 'source_reported', geometry_role: 'centerline', geometry_crs: 'EPSG:4326', geometry_validation_status: 'valid',
      }],
    })
    render(<FacilityMap latitude={28.61} longitude={77.20} registeredAssets={[asset]} />)
    expect(screen.getByRole('checkbox', { name: 'Show registered geometry' })).toBeTruthy()
    const lineToggle = screen.getByRole('checkbox', { name: 'Show registered line geometries' }) as HTMLInputElement
    lineToggle.focus()
    await user.keyboard(' ')
    expect(lineToggle.checked).toBe(false)
    expect(screen.getByText(/limited to registered assets returned by this proximity response/i)).toBeTruthy()
    expect(screen.getByRole('generic', { name: 'Map legend' })).toBeTruthy()
    expect(screen.getByRole('checkbox', { name: 'Show registered point geometries' })).toBeTruthy()
  })

  it('reuses a matching scalar marker for a point geometry and shows missing geometry neutrally', async () => {
    const asset = gridAsset({
      geometry_source_observation_id: 'obs-point', geometry_lineage_status: 'resolved', geometry_type: 'Point',
      geometry_validation_status: 'valid', geometry_origin: 'source_reported', geometry_role: 'asset_point', geometry_crs: 'EPSG:4326',
      source_observations: [{
        id: 'obs-point', asset_id: 'grid-1', source_provider: 'Registry', external_asset_id: null,
        source_reference: null, source_publication_date: null, retrieved_at: '2026-08-01T00:00:00Z',
        observed_name: null, observed_category: null, observed_state: null, observed_district: null,
        observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
        observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'authorized_unverified', data_quality_notes: [], geometry_json: JSON.stringify({ type: 'Point', coordinates: [77.21, 28.614] }),
        geometry_type: 'Point', geometry_origin: 'source_reported', geometry_role: 'asset_point', geometry_crs: 'EPSG:4326', geometry_validation_status: 'valid',
      }],
    })
    const { container } = render(<FacilityMap latitude={28.61} longitude={77.20} registeredAssets={[asset]} />)
    // Facility + the existing scalar registered marker; matching GeoJSON point is represented by that marker.
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(2)
    fireEvent.click(container.querySelectorAll('.leaflet-marker-icon')[1])
    expect(await screen.findByText(/represented by this registered coordinate marker/)).toBeTruthy()

    cleanup()
    const legacyAsset = gridAsset({ geometry_source_observation_id: null, geometry_lineage_status: 'not_recorded' })
    render(<FacilityMap latitude={28.61} longitude={77.20} registeredAssets={[legacyAsset]} />)
    const notDrawnDetails = screen.getByText(/Geometry not drawn \(1\)/).closest('details')
    expect(notDrawnDetails?.textContent).toContain('Geometry not recorded')
    expect(screen.getByText(/not complete registry coverage/i)).toBeTruthy()
  })

  it('renders a distinct geometry point when its location differs from the scalar asset coordinate', () => {
    const asset = gridAsset({
      geometry_source_observation_id: 'obs-point', geometry_lineage_status: 'resolved', geometry_type: 'Point',
      geometry_validation_status: 'valid', geometry_origin: 'derived', geometry_role: 'representative_geometry', geometry_crs: 'EPSG:4326',
      source_observations: [{
        id: 'obs-point', asset_id: 'grid-1', source_provider: 'Registry', external_asset_id: null,
        source_reference: null, source_publication_date: null, retrieved_at: '2026-08-01T00:00:00Z',
        observed_name: null, observed_category: null, observed_state: null, observed_district: null,
        observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
        observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'authorized_unverified', data_quality_notes: [], geometry_json: '{"type":"Point","coordinates":[78,13]}',
        geometry_type: 'Point', geometry_origin: 'derived', geometry_role: 'representative_geometry', geometry_crs: 'EPSG:4326', geometry_validation_status: 'valid',
      }],
    })
    const { container } = render(<FacilityMap latitude={28.61} longitude={77.20} registeredAssets={[asset]} />)
    expect(container.querySelectorAll('.leaflet-marker-icon')).toHaveLength(3)
  })
})
