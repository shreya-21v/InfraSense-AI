import type { InfraFeature, InfrastructureCategory } from '../types'

export const INFRASTRUCTURE_CATEGORIES: Exclude<InfrastructureCategory, 'other'>[] = [
  'substation',
  'line',
  'plant',
  'transformer',
]

const CATEGORY_LABELS: Record<InfrastructureCategory, string> = {
  substation: 'Substation',
  line: 'Power line',
  plant: 'Power plant / generator',
  transformer: 'Transformer',
  other: 'Other power feature',
}

export function infrastructureCategoryLabel(category: InfrastructureCategory): string {
  return CATEGORY_LABELS[category]
}

export function getInfrastructureCategory(feature: InfraFeature): InfrastructureCategory {
  if (feature.category) return feature.category
  const tag = (feature.power_tag ?? '').toLowerCase()
  if (tag === 'substation') return 'substation'
  if (tag === 'transformer') return 'transformer'
  if (['line', 'minor_line', 'cable'].includes(tag)) return 'line'
  if (['plant', 'generator'].includes(tag)) return 'plant'
  return 'other'
}

export function findNearestInfrastructureByCategory(
  features: InfraFeature[],
): Record<Exclude<InfrastructureCategory, 'other'>, InfraFeature | null> {
  const nearest: Record<Exclude<InfrastructureCategory, 'other'>, InfraFeature | null> = {
    substation: null,
    line: null,
    plant: null,
    transformer: null,
  }

  for (const feature of features) {
    const category = getInfrastructureCategory(feature)
    const distance = feature.distance_m
    if (category === 'other' || distance == null || !Number.isFinite(distance)) continue
    const current = nearest[category]
    if (current == null || distance < (current.distance_m ?? Infinity)) {
      nearest[category] = feature
    }
  }
  return nearest
}

export function hasValidFeatureCoordinates(
  feature: InfraFeature,
): feature is InfraFeature & { latitude: number; longitude: number } {
  const { latitude, longitude } = feature
  return (
    latitude != null &&
    longitude != null &&
    Number.isFinite(latitude) &&
    Number.isFinite(longitude) &&
    latitude >= -90 &&
    latitude <= 90 &&
    longitude >= -180 &&
    longitude <= 180
  )
}
