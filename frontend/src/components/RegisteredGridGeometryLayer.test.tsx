import type { PropsWithChildren } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import type { GridProximityAsset } from '../types'
import { parseRegisteredGridAssetGeometry } from '../services/gridAssetGeometry'
import { RegisteredGridGeometryLayer } from './RegisteredGridGeometryLayer'

vi.mock('react-leaflet', () => ({
  Marker: ({ children, position }: PropsWithChildren<{ position: unknown }>) => <div data-testid="point-layer" data-position={JSON.stringify(position)}>{children}</div>,
  Polyline: ({ children, positions }: PropsWithChildren<{ positions: unknown }>) => <div data-testid="line-layer" data-positions={JSON.stringify(positions)}>{children}</div>,
  Polygon: ({ children, positions }: PropsWithChildren<{ positions: unknown }>) => <div data-testid="area-layer" data-positions={JSON.stringify(positions)}>{children}</div>,
  Popup: ({ children }: PropsWithChildren) => <div>{children}</div>,
}))

function makeAsset(id: string, type: string, geometry: unknown, overrides: Partial<GridProximityAsset> = {}): GridProximityAsset {
  return {
    asset_id: id, name: `Asset ${id}`, category: 'substation', state: 'Karnataka', district: null, city: null,
    owner_utility: null, latitude: 12, longitude: 77, voltage_level: '220 kV', transformer_rating_mva: 80,
    operational_status: 'unknown', verification_status: 'pending_verification', observation_conflict_detected: false,
    confidence_summary: 'Pending verification.', source_provider: 'Utility Register', source_reference: null,
    source_publication_date: null, imported_at: '2026-01-01T00:00:00Z', last_observation_at: null, distance_km: 2,
    data_quality_notes: [], geometry_source_observation_id: `obs-${id}`, geometry_lineage_status: 'resolved',
    geometry_type: type, geometry_validation_status: 'valid', geometry_origin: 'derived', geometry_role: 'representative_geometry',
    geometry_crs: 'EPSG:4326', geometry_verification_status: 'unverified', geometry_validation_issues: [],
    source_observations: [{
      id: `obs-${id}`, asset_id: id, source_provider: 'Utility Register', external_asset_id: null,
      source_reference: null, source_publication_date: null, retrieved_at: '2026-01-01T00:00:00Z',
      observed_name: null, observed_category: null, observed_state: null, observed_district: null,
      observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
      observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
      verification_status: 'pending_verification', data_quality_notes: [], geometry_type: type,
      geometry_json: JSON.stringify(geometry), geometry_validation_status: 'valid', geometry_origin: 'derived',
      geometry_role: 'representative_geometry', geometry_crs: 'EPSG:4326', geometry_verification_status: 'unverified',
    }],
    ...overrides,
  }
}

const polygon = { type: 'Polygon', coordinates: [[[77, 12], [78, 12], [78, 13], [77, 12]], [[77.2, 12.2], [77.3, 12.2], [77.3, 12.3], [77.2, 12.2]]] }

describe('RegisteredGridGeometryLayer', () => {
  it('renders all supported types and retains holes and multipart components', () => {
    const assets = [
      makeAsset('point', 'Point', { type: 'Point', coordinates: [78, 13] }),
      makeAsset('line', 'LineString', { type: 'LineString', coordinates: [[77, 12], [78, 13]] }),
      makeAsset('polygon', 'Polygon', polygon),
      makeAsset('multi-line', 'MultiLineString', { type: 'MultiLineString', coordinates: [[[77, 12], [78, 13]], [[79, 14], [80, 15]]] }),
      makeAsset('multi-poly', 'MultiPolygon', { type: 'MultiPolygon', coordinates: [polygon.coordinates, [[[80, 15], [81, 15], [81, 16], [80, 15]]]] }),
    ]
    const { container } = render(<RegisteredGridGeometryLayer items={assets.map(parseRegisteredGridAssetGeometry)} visible showPoints showLines showAreas />)
    expect(container.querySelectorAll('[data-testid="point-layer"]')).toHaveLength(1)
    expect(container.querySelectorAll('[data-testid="line-layer"]')).toHaveLength(3)
    expect(container.querySelectorAll('[data-testid="area-layer"]')).toHaveLength(3)
    expect(screen.getAllByText('Derived geometry').length).toBeGreaterThan(0)
    expect(container.querySelector('[data-testid="area-layer"]')?.getAttribute('data-positions')).toContain('12.2,77.2')
  })

  it('respects the overall and individual visibility switches', () => {
    const assets = [
      makeAsset('point', 'Point', { type: 'Point', coordinates: [78, 13] }),
      makeAsset('line', 'LineString', { type: 'LineString', coordinates: [[77, 12], [78, 13]] }),
      makeAsset('polygon', 'Polygon', polygon),
    ].map(parseRegisteredGridAssetGeometry)
    const { rerender, container } = render(<RegisteredGridGeometryLayer items={assets} visible showPoints={false} showLines showAreas={false} />)
    expect(container.querySelectorAll('[data-testid="point-layer"]')).toHaveLength(0)
    expect(container.querySelectorAll('[data-testid="line-layer"]')).toHaveLength(1)
    expect(container.querySelectorAll('[data-testid="area-layer"]')).toHaveLength(0)
    rerender(<RegisteredGridGeometryLayer items={assets} visible={false} showPoints showLines showAreas />)
    expect(container.querySelectorAll('[data-testid$="-layer"]')).toHaveLength(0)
  })

  it('shows safe text metadata and recorded missing-value labels in a feature popup', () => {
    const asset = makeAsset('line', 'LineString', { type: 'LineString', coordinates: [[77, 12], [78, 13]] }, {
      name: '<script>alert(1)</script>', voltage_level: null, source_provider: null,
      source_observations: [{
        ...makeAsset('line', 'LineString', { type: 'LineString', coordinates: [[77, 12], [78, 13]] }).source_observations[0],
        source_provider: 'Saved Provider', geometry_origin: 'source_reported', geometry_verification_method: 'Utility map comparison',
        geometry_verified_at: '2026-02-03T00:00:00Z', geometry_accuracy_m: 12,
        geometry_accuracy_method: 'Source metadata', geometry_verification_reference: 'Record 123',
      }],
    })
    render(<RegisteredGridGeometryLayer items={[parseRegisteredGridAssetGeometry(asset)]} visible showPoints showLines showAreas />)
    expect(screen.getByText('<script>alert(1)</script>')).toBeTruthy()
    expect(screen.getByText('Source-reported geometry')).toBeTruthy()
    expect(screen.getAllByText('Not recorded').length).toBeGreaterThan(0)
    expect(screen.getByText('Utility map comparison')).toBeTruthy()
    expect(screen.getAllByText(/does not establish electrical connectivity/).length).toBeGreaterThan(0)
  })
})
