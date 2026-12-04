import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { InfrastructureSummary } from './InfrastructureSummary'
import type { InfrastructureResult } from '../types'

const base: InfrastructureResult = {
  available: true,
  lookup_status: 'success',
  source_name: 'OpenStreetMap via Overpass API',
  retrieved_at: '2026-10-31T10:00:00+00:00',
  source_data_timestamp: '2026-10-31T09:45:00Z',
  search_radius_m: 15000,
  features: [],
  nearest_by_category: {
    substation: null,
    line: null,
    plant: null,
    transformer: null,
  },
}

describe('InfrastructureSummary', () => {
  afterEach(cleanup)

  it('distinguishes a successful empty lookup from a failed lookup', () => {
    render(<InfrastructureSummary data={base} />)

    expect(screen.getByText(/OpenStreetMap observations · Search completed with no results/i)).toBeTruthy()
    expect(screen.getByText(/does not prove infrastructure is absent/i)).toBeTruthy()
    expect(screen.getByText(/returned no matching community-mapped observations/i)).toBeTruthy()
    expect(screen.getByText(/Search radius: 15 km/i)).toBeTruthy()
    expect(screen.getByText(/OpenStreetMap via Overpass API/i)).toBeTruthy()
    expect(screen.getByText(/OSM data timestamp: 2026-10-31T09:45:00Z/i)).toBeTruthy()
  })

  it('shows mapped nearest categories and Overpass bounding-box-center distance context', () => {
    const data: InfrastructureResult = {
      ...base,
      features: [],
      nearest_by_category: {
        substation: {
          osm_type: 'node',
          osm_id: 10,
          category: 'substation',
          power_tag: 'substation',
          name: 'Mapped station',
          distance_m: 1200,
          quality_flags: [],
        },
        line: null,
        plant: null,
        transformer: null,
      },
    }
    render(<InfrastructureSummary data={data} />)

    expect(screen.getByText('Mapped station')).toBeTruthy()
    expect(screen.getByText('1.20 km straight-line')).toBeTruthy()
    expect(screen.getByText(/not a nearest-boundary or electrical-equipment distance/i)).toBeTruthy()
  })

  it('renders unavailable status and preserves endpoint diagnostics', () => {
    const data: InfrastructureResult = {
      ...base,
      available: false,
      lookup_status: 'unavailable',
      retrieved_at: null,
      source_data_timestamp: null,
      features: [],
      error: 'Overpass timed out',
      diagnostics: {
        attempts: [{ endpoint: 'https://overpass.example/interpreter', error_type: 'timeout', message: 'Request timed out.' }],
      },
    }
    render(<InfrastructureSummary data={data} />)

    expect(screen.getByText('OpenStreetMap observations · Request failed')).toBeTruthy()
    expect(screen.getByText(/Overpass timed out/)).toBeTruthy()
    expect(screen.getByText(/failed request does not show whether infrastructure is present/i)).toBeTruthy()
    expect(screen.queryByText(/Retrieved:/i)).toBeNull()
    expect(screen.getByText(/Request timed out/i)).toBeTruthy()
  })

  it('shows partial status and raw tags in expandable observation details', () => {
    render(<InfrastructureSummary data={{
      ...base,
      lookup_status: 'partial',
      features: [{
        osm_type: 'way', osm_id: 77, name: 'Community mapped station', category: 'substation',
        geometry_type: 'way', distance_basis: 'overpass_bbox_center', latitude: 12.3, longitude: 77.4,
        tags: { power: 'substation', voltage: '110000' }, quality_flags: [],
      }],
      warnings: ['Some elements were skipped.'],
    }} />)

    expect(screen.getByText(/Partially available \(1 mapped feature\)/i)).toBeTruthy()
    expect(screen.getByText(/© OpenStreetMap contributors \(ODbL\)/)).toBeTruthy()
    expect(screen.getByText(/not verified utility records/i)).toBeTruthy()
    expect(screen.getByText(/Overpass bounding-box representative point/i)).toBeTruthy()
    fireEvent.click(screen.getByText(/Observation details and raw tags/))
    expect(screen.getByText(/"power": "substation"/)).toBeTruthy()
    expect(screen.getByText(/"voltage": "110000"/)).toBeTruthy()
  })

  it('displays supplementary geometry distance and containment when present', () => {
    render(<InfrastructureSummary data={{
      ...base,
      lookup_status: 'success',
      features: [{
        osm_type: 'way', osm_id: 88, name: 'Detailed Substation Area', category: 'substation',
        geometry_type: 'polygon', distance_basis: 'overpass_bbox_center', latitude: 12.3, longitude: 77.4,
        distance_m: 1500, geometry_distance_m: 450, geometry_is_contained: false,
        geometry_distance_basis: 'Minimum straight-line distance to polygon boundary in local WGS84 AEQD projection',
        tags: { power: 'substation' }, quality_flags: [],
      }],
    }} />)

    fireEvent.click(screen.getByText(/Observation details and raw tags/))
    expect(screen.getByText(/Supplementary geometry distance: 0.45 km/i)).toBeTruthy()
    expect(screen.getByText(/Minimum straight-line distance to polygon boundary in local WGS84 AEQD projection/i)).toBeTruthy()
  })
})
