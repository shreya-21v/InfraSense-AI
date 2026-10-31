import { describe, expect, it, afterEach, vi } from 'vitest'
import { render, cleanup } from '@testing-library/react'
import { FacilityMap } from './FacilityMap'
import { getMapTileConfig } from '../services/mapConfig'
import type { InfraFeature } from '../types'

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
})
