import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { LandSuitabilityPanel } from './LandSuitabilityPanel'
import type { LandIndicatorStatus, LandSuitabilityIndicator, LandSuitabilityResult } from '../types'

afterEach(cleanup)

function indicator(
  indicator_id: string,
  status: LandIndicatorStatus,
  message: string,
  value: LandSuitabilityIndicator['value'] = null,
): LandSuitabilityIndicator {
  return {
    indicator_id,
    status,
    message,
    value,
    method: 'Test method, descriptive only.',
    search_radius_m: indicator_id === 'road_proximity' ? 5000 : null,
    distance_type: indicator_id === 'road_proximity' ? 'straight_line_to_road_geometry' : null,
    source_name: 'OpenStreetMap via Overpass API',
    source_url: 'https://overpass.example/interpreter',
    source_data_timestamp: '2026-10-31T09:45:00Z',
    retrieved_at: '2026-10-31T10:00:00+00:00',
    license_attribution: '© OpenStreetMap contributors (ODbL).',
    spatial_resolution: null,
    warnings: [],
  }
}

type IndicatorStatuses = Record<'land_use' | 'road_proximity' | 'flood_hazard' | 'terrain', LandIndicatorStatus>

function result(statuses: IndicatorStatuses): LandSuitabilityResult {
  const indicators = {
    land_use: indicator('land_use', statuses.land_use, 'Mapped land-use tags returned.'),
    road_proximity: indicator('road_proximity', statuses.road_proximity, 'Mapped road distance returned.', {
      nearest_road: {
        osm_type: 'way',
        osm_id: 55,
        highway: 'primary',
        name: 'Test Road',
        distance_m: 1200,
        distance_type: 'straight_line_to_road_geometry',
      },
    }),
    flood_hazard: indicator('flood_hazard', statuses.flood_hazard, 'Flood provider not configured.'),
    terrain: indicator('terrain', statuses.terrain, 'Terrain provider not configured.'),
  }
  return {
    analysis_version: '1',
    query_center: { latitude: 28.61, longitude: 77.21 },
    parameters: { road_search_radius_m: 5000 },
    indicators,
    summary: {
      status_counts: {
        evaluated: Object.values(statuses).filter((status) => status === 'evaluated').length,
        no_feature_found: Object.values(statuses).filter((status) => status === 'no_feature_found').length,
        data_unavailable: Object.values(statuses).filter((status) => status === 'data_unavailable').length,
        lookup_failed: Object.values(statuses).filter((status) => status === 'lookup_failed').length,
        inconclusive: Object.values(statuses).filter((status) => status === 'inconclusive').length,
      },
      message: '2 indicators evaluated; 2 data sources are unavailable. No combined land-suitability score or approval is produced.',
      scored: false,
    },
    limitations: ['Mapped tags do not establish land-use permission.'],
  }
}

describe('LandSuitabilityPanel', () => {
  it('renders observed OSM tags, straight-line road distance, and provenance without a score', () => {
    const data = result({
      land_use: 'evaluated',
      road_proximity: 'evaluated',
      flood_hazard: 'data_unavailable',
      terrain: 'data_unavailable',
    })
    data.indicators.land_use.value = {
      mapped_areas: [{ osm_type: 'area', osm_id: 123, name: 'Mapped zone', tags: { landuse: 'industrial' } }],
    }
    render(<LandSuitabilityPanel data={data} />)

    expect(screen.getByText('Industrial land suitability indicators')).toBeTruthy()
    expect(screen.getByText('landuse=industrial')).toBeTruthy()
    expect(screen.getByText('1.20 km straight-line to mapped road geometry')).toBeTruthy()
    expect(screen.getAllByText(/Dataset timestamp: 2026-10-31T09:45:00Z/)).toHaveLength(4)
    expect(screen.getByText(/No combined land-suitability score/)).toBeTruthy()
    expect(screen.getAllByText('Data unavailable')).toHaveLength(2)
  })

  it('keeps no-feature, failed, inconclusive, and unavailable states distinct', () => {
    const data = result({
      land_use: 'no_feature_found',
      road_proximity: 'lookup_failed',
      flood_hazard: 'inconclusive',
      terrain: 'data_unavailable',
    })
    data.indicators.road_proximity.message = 'Overpass request timed out.'
    render(<LandSuitabilityPanel data={data} />)

    expect(screen.getByText('No mapped feature found')).toBeTruthy()
    expect(screen.getByText('Lookup failed')).toBeTruthy()
    expect(screen.getByText('Inconclusive')).toBeTruthy()
    expect(screen.getByText('Data unavailable')).toBeTruthy()
    expect(screen.getByText('Overpass request timed out.')).toBeTruthy()
  })

  it('shows an explicit not-recorded state for an older assessment', () => {
    render(<LandSuitabilityPanel />)

    expect(screen.getByText(/missing from this assessment/i)).toBeTruthy()
    expect(screen.getAllByText('Data unavailable')).toHaveLength(4)
    expect(screen.getByText(/Older assessment/)).toBeTruthy()
  })
})
