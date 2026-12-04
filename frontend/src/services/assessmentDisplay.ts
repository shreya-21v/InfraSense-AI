import type { InfraFeature } from '../types'
import { findNearestInfrastructureByCategory } from './infrastructure'

export const PRELIMINARY_SCREENING_DISCLAIMER =
  'These results indicate preliminary geographic and energy screening signals only. They do not establish grid feasibility, electrical connectivity, spare capacity, or utility approval.'

export function screeningCategoryLabel(category: string, categoryLabel: string): string {
  if (
    category === 'positive_preliminary_indicators' ||
    categoryLabel === 'Positive preliminary indicators' ||
    categoryLabel === 'Supported Positive Indicators'
  ) {
    return 'Preliminary screening signals present'
  }
  return categoryLabel
}

export function isPreliminaryScreeningSignal(category: string, categoryLabel: string): boolean {
  return screeningCategoryLabel(category, categoryLabel) === 'Preliminary screening signals present'
}

export function distanceBasisDescription(feature: Pick<InfraFeature, 'osm_type' | 'distance_basis'>): string {
  const basis = feature.distance_basis ?? (feature.osm_type === 'node' ? 'osm_node_coordinate' : 'overpass_bbox_center')
  return basis === 'osm_node_coordinate'
    ? 'Straight-line geodesic distance to the OSM node coordinate.'
    : 'Straight-line geodesic distance to the Overpass bounding-box center.'
}

export function geometryDistanceBasisDescription(
  feature: Pick<InfraFeature, 'geometry_distance_basis' | 'geometry_fallback_reason'>
): string | null {
  return feature.geometry_distance_basis ?? feature.geometry_fallback_reason ?? null
}

/** Select the closest mapped substation with a usable distance. */
export function findNearestSubstation(features: InfraFeature[]): InfraFeature | null {
  return findNearestInfrastructureByCategory(features).substation
}
