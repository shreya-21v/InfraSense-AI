import { describe, expect, it } from 'vitest'
import type { InfraFeature } from '../types'
import {
  findNearestInfrastructureByCategory,
  getInfrastructureCategory,
  hasValidFeatureCoordinates,
} from './infrastructure'

const feature = (
  power_tag: string,
  distance_m: number | null,
  osm_id: number,
): InfraFeature => ({
  osm_type: 'way',
  osm_id,
  power_tag,
  distance_m,
  quality_flags: [],
})

describe('infrastructure category normalization', () => {
  it.each([
    ['substation', 'substation'],
    ['transformer', 'transformer'],
    ['line', 'line'],
    ['minor_line', 'line'],
    ['cable', 'line'],
    ['tower', 'other'],
    ['plant', 'plant'],
    ['generator', 'plant'],
    ['unknown', 'other'],
  ])('normalizes power tag %s to %s', (tag, category) => {
    expect(getInfrastructureCategory(feature(tag, 100, 1))).toBe(category)
  })

  it('uses the API category when available and finds nearest per category', () => {
    const candidates = [
      { ...feature('line', 50, 1), category: 'substation' as const },
      feature('line', 100, 2),
      feature('line', 400, 3),
      feature('plant', null, 4),
    ]
    const nearest = findNearestInfrastructureByCategory(candidates)

    expect(nearest.substation?.osm_id).toBe(1)
    expect(nearest.line?.osm_id).toBe(2)
    expect(nearest.plant).toBeNull()
    expect(nearest.transformer).toBeNull()
  })

  it('rejects missing, non-finite, and out-of-range marker coordinates', () => {
    expect(hasValidFeatureCoordinates({ ...feature('substation', 1, 1), latitude: 28, longitude: 77 })).toBe(true)
    expect(hasValidFeatureCoordinates({ ...feature('substation', 1, 2), latitude: 91, longitude: 77 })).toBe(false)
    expect(hasValidFeatureCoordinates({ ...feature('substation', 1, 3), latitude: Number.NaN, longitude: 77 })).toBe(false)
    expect(hasValidFeatureCoordinates(feature('substation', 1, 4))).toBe(false)
  })
})
