import { describe, expect, it } from 'vitest'
import type { GridProximityAsset } from '../types'
import { parseRegisteredGridAssetGeometry } from './gridAssetGeometry'

function asset(geometry: unknown, type: string, extra: Partial<GridProximityAsset> = {}): GridProximityAsset {
  return {
    asset_id: 'asset-1', name: 'Substation A', category: 'substation', state: 'Karnataka', district: null, city: null,
    owner_utility: null, latitude: 12.5, longitude: 77.5, voltage_level: '220 kV', transformer_rating_mva: null,
    operational_status: 'unknown', verification_status: 'pending_verification', observation_conflict_detected: false,
    confidence_summary: 'Pending.', source_provider: 'Registry', source_reference: null, source_publication_date: null,
    imported_at: '2026-01-01T00:00:00Z', last_observation_at: null, distance_km: 1,
    data_quality_notes: [], geometry_source_observation_id: 'selected', geometry_lineage_status: 'resolved',
    geometry_type: type, geometry_validation_status: 'valid', geometry_origin: 'source_reported',
    source_observations: [
      {
        id: 'other', asset_id: 'asset-1', source_provider: 'Other', external_asset_id: null,
        source_reference: null, source_publication_date: null, retrieved_at: '2026-01-01T00:00:00Z',
        observed_name: null, observed_category: null, observed_state: null, observed_district: null,
        observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
        observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'pending_verification', data_quality_notes: [],
        geometry_type: 'Point', geometry_validation_status: 'valid',
        geometry_json: '{"type":"Point","coordinates":[0,0]}',
      },
      {
        id: 'selected', asset_id: 'asset-1', source_provider: 'Registry', external_asset_id: null,
        source_reference: null, source_publication_date: null, retrieved_at: '2026-01-01T00:00:00Z',
        observed_name: null, observed_category: null, observed_state: null, observed_district: null,
        observed_city: null, observed_owner_utility: null, observed_latitude: null, observed_longitude: null,
        observed_voltage_level: null, observed_transformer_rating_mva: null, observed_operational_status: null,
        verification_status: 'pending_verification', data_quality_notes: [], geometry_type: type,
        geometry_validation_status: 'valid', geometry_origin: 'source_reported', geometry_role: 'exact_boundary',
        geometry_crs: 'EPSG:4326', geometry_json: JSON.stringify(geometry),
      },
    ],
    ...extra,
  }
}

describe('registered grid geometry parser', () => {
  it.each([
    ['Point', { type: 'Point', coordinates: [77.5, 12.5] }, { type: 'Point', coordinates: [12.5, 77.5] }],
    ['LineString', { type: 'LineString', coordinates: [[77.5, 12.5], [77.6, 12.6]] }, { type: 'LineString', coordinates: [[12.5, 77.5], [12.6, 77.6]] }],
    ['Polygon', { type: 'Polygon', coordinates: [[[77, 12], [78, 12], [78, 13], [77, 12]], [[77.2, 12.2], [77.3, 12.2], [77.3, 12.3], [77.2, 12.2]]] }, { type: 'Polygon', coordinates: [[[12, 77], [12, 78], [13, 78], [12, 77]], [[12.2, 77.2], [12.2, 77.3], [12.3, 77.3], [12.2, 77.2]]] }],
    ['MultiLineString', { type: 'MultiLineString', coordinates: [[[77, 12], [78, 13]], [[79, 14], [80, 15]]] }, { type: 'MultiLineString', coordinates: [[[12, 77], [13, 78]], [[14, 79], [15, 80]]] }],
    ['MultiPolygon', { type: 'MultiPolygon', coordinates: [[[[77, 12], [78, 12], [78, 13], [77, 12]], [[77.2, 12.2], [77.3, 12.2], [77.3, 12.3], [77.2, 12.2]]], [[[80, 15], [81, 15], [81, 16], [80, 15]]]] }, { type: 'MultiPolygon', coordinates: [[[[12, 77], [12, 78], [13, 78], [12, 77]], [[12.2, 77.2], [12.2, 77.3], [12.3, 77.3], [12.2, 77.2]]], [[[15, 80], [15, 81], [16, 81], [15, 80]]]] }],
  ] as const)('converts %s coordinates and preserves multipart and polygon ring structure', (type, input, expected) => {
    expect(parseRegisteredGridAssetGeometry(asset(input, type)).geometry).toEqual(expected)
  })

  it('parses only the observation linked by the asset and does not mutate input', () => {
    const record = asset({ type: 'Point', coordinates: [77.5, 12.5] }, 'Point')
    const before = structuredClone(record)
    const parsed = parseRegisteredGridAssetGeometry(record)
    expect(parsed.observation?.id).toBe('selected')
    expect(parsed.geometry).toEqual({ type: 'Point', coordinates: [12.5, 77.5] })
    expect(record).toEqual(before)
  })

  it.each([
    ['unknown', { type: 'GeometryCollection', geometries: [] }, 'Unknown'],
    ['malformed JSON', '{broken', 'Point'],
    ['empty coordinates', { type: 'LineString', coordinates: [] }, 'LineString'],
    ['non-finite coordinates', { type: 'Point', coordinates: [Number.NaN, 12] }, 'Point'],
    ['out-of-range coordinates', { type: 'Point', coordinates: [181, 12] }, 'Point'],
    ['wrong ring closure', { type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 1]]] }, 'Polygon'],
  ])('does not draw %s', (label, geometry, type) => {
    const encoded = typeof geometry === 'string' ? geometry : JSON.stringify(geometry)
    const parsed = parseRegisteredGridAssetGeometry(asset(null, type, {
      source_observations: asset(null, type).source_observations.map((observation) => observation.id === 'selected'
        ? { ...observation, geometry_json: encoded }
        : observation),
    }))
    expect(parsed.geometry, label).toBeNull()
  })

  it('reports missing, unresolved, cross-asset, invalid, unvalidated and mismatched records', () => {
    const point = { type: 'Point', coordinates: [77.5, 12.5] }
    expect(parseRegisteredGridAssetGeometry(asset(point, 'Point', { geometry_source_observation_id: null })).status).toBe('not_recorded')
    expect(parseRegisteredGridAssetGeometry(asset(point, 'Point', { source_observations: [] })).status).toBe('unresolved')
    expect(parseRegisteredGridAssetGeometry(asset(point, 'Point', {
      source_observations: asset(point, 'Point').source_observations.map((observation) => observation.id === 'selected' ? { ...observation, asset_id: 'other-asset' } : observation),
    })).status).toBe('unresolved')
    expect(parseRegisteredGridAssetGeometry(asset(point, 'Point', { geometry_validation_status: 'invalid' })).status).toBe('invalid')
    expect(parseRegisteredGridAssetGeometry(asset(point, 'Point', { geometry_validation_status: 'not_validated' })).status).toBe('not_validated')
    expect(parseRegisteredGridAssetGeometry(asset(point, 'LineString')).status).toBe('mismatch')
  })
})
