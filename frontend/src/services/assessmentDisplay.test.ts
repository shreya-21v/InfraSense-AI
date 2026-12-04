import { describe, expect, it } from 'vitest'
import {
  distanceBasisDescription,
  findNearestSubstation,
  geometryDistanceBasisDescription,
  screeningCategoryLabel,
} from './assessmentDisplay'
import type { InfraFeature } from '../types'

const feature = (power_tag: string, distance_m: number, osm_id: number): InfraFeature => ({
  osm_type: 'node',
  osm_id,
  power_tag,
  distance_m,
  quality_flags: [],
})

describe('findNearestSubstation', () => {
  it('selects the nearest substation when infrastructure types are mixed', () => {
    const selected = findNearestSubstation([
      feature('line', 100, 1),
      feature('substation', 800, 2),
      feature('transformer', 200, 3),
      feature('substation', 1200, 4),
    ])

    expect(selected?.osm_id).toBe(2)
  })

  it('does not treat a closer power line as a substation', () => {
    const selected = findNearestSubstation([
      feature('line', 10, 1),
      feature('substation', 1000, 2),
    ])

    expect(selected?.power_tag).toBe('substation')
    expect(selected?.osm_id).toBe(2)
  })

  it('returns null when no substation is available', () => {
    expect(findNearestSubstation([feature('line', 100, 1)])).toBeNull()
  })

  it('returns null for empty infrastructure results', () => {
    expect(findNearestSubstation([])).toBeNull()
  })
})

describe('screening wording and OSM distance basis', () => {
  it('maps legacy preliminary wording to the approved display label', () => {
    expect(screeningCategoryLabel('positive_preliminary_indicators', 'Positive preliminary indicators')).toBe('Preliminary screening signals present')
  })

  it('describes node and way distances using their actual coordinate basis', () => {
    expect(distanceBasisDescription({ osm_type: 'node' })).toBe('Straight-line geodesic distance to the OSM node coordinate.')
    expect(distanceBasisDescription({ osm_type: 'way' })).toBe('Straight-line geodesic distance to the Overpass bounding-box center.')
  })

  it('describes supplementary geometry distance basis and fallback reasons', () => {
    expect(
      geometryDistanceBasisDescription({
        geometry_distance_basis: 'Minimum straight-line distance to linestring in local WGS84 AEQD projection',
        geometry_fallback_reason: null,
      })
    ).toBe('Minimum straight-line distance to linestring in local WGS84 AEQD projection')

    expect(
      geometryDistanceBasisDescription({
        geometry_distance_basis: null,
        geometry_fallback_reason: 'Way vertex count (2500) exceeds configured limit (2000); bounding-box center geodesic distance is preserved.',
      })
    ).toBe('Way vertex count (2500) exceeds configured limit (2000); bounding-box center geodesic distance is preserved.')

    expect(
      geometryDistanceBasisDescription({
        geometry_distance_basis: null,
        geometry_fallback_reason: null,
      })
    ).toBeNull()
  })
})
