import type {
  GridAsset,
  GridAssetObservation,
  GridProximityAsset,
  LeafletPosition,
  RegisteredGridGeometry,
  RegisteredGridGeometryType,
} from '../types'

export type RegisteredGeometryAsset = GridAsset | GridProximityAsset
export type GridGeometryDisplayStatus =
  | 'ready'
  | 'not_recorded'
  | 'unresolved'
  | 'cross_asset'
  | 'invalid'
  | 'unavailable'
  | 'not_validated'
  | 'mismatch'
  | 'unsupported'

export type ParsedGridAssetGeometry<T extends RegisteredGeometryAsset = RegisteredGeometryAsset> = {
  asset: T
  observation: GridAssetObservation | null
  geometry: RegisteredGridGeometry | null
  status: GridGeometryDisplayStatus
  issues: string[]
}

const SUPPORTED_TYPES = new Set<RegisteredGridGeometryType>([
  'Point', 'LineString', 'Polygon', 'MultiLineString', 'MultiPolygon',
])
const MAX_GEOMETRY_BYTES = 1024 * 1024

function getAssetId(asset: RegisteredGeometryAsset): string {
  return 'asset_id' in asset ? asset.asset_id : asset.id
}

function getObservations(asset: RegisteredGeometryAsset): GridAssetObservation[] {
  const observations = 'source_observations' in asset ? asset.source_observations : asset.observations
  return Array.isArray(observations) ? observations : []
}

export function getLinkedGridGeometryObservation(asset: RegisteredGeometryAsset): GridAssetObservation | null {
  const observationId = asset.geometry_source_observation_id
  if (!observationId) return null
  const observation = getObservations(asset).find((item) => item.id === observationId) ?? null
  return observation && (observation.asset_id == null || observation.asset_id === getAssetId(asset))
    ? observation
    : null
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function position(value: unknown): LeafletPosition | null {
  if (!Array.isArray(value) || value.length < 2) return null
  if (!value.every((coordinate) => typeof coordinate === 'number' && Number.isFinite(coordinate))) return null
  const [longitude, latitude] = value as number[]
  if (longitude < -180 || longitude > 180 || latitude < -90 || latitude > 90) return null
  // GeoJSON is [longitude, latitude]; Leaflet expects [latitude, longitude].
  return [latitude, longitude]
}

function line(value: unknown): LeafletPosition[] | null {
  if (!Array.isArray(value) || value.length < 2) return null
  const points = value.map(position)
  return points.every((point): point is LeafletPosition => point !== null) ? points : null
}

function ring(value: unknown): LeafletPosition[] | null {
  const points = line(value)
  if (!points || points.length < 4) return null
  const [firstLat, firstLon] = points[0]
  const [lastLat, lastLon] = points[points.length - 1]
  return firstLat === lastLat && firstLon === lastLon ? points : null
}

function polygon(value: unknown): LeafletPosition[][] | null {
  if (!Array.isArray(value) || value.length === 0) return null
  const rings = value.map(ring)
  return rings.every((item): item is LeafletPosition[] => item !== null) ? rings : null
}

function parseGeoJSON(value: unknown, declaredType: string | null | undefined): RegisteredGridGeometry | null {
  if (!isRecord(value) || typeof value.type !== 'string' || !SUPPORTED_TYPES.has(value.type as RegisteredGridGeometryType)) {
    return null
  }
  if (!declaredType || value.type !== declaredType) return null
  const coordinates = value.coordinates

  switch (value.type) {
    case 'Point': {
      const pointValue = position(coordinates)
      return pointValue ? { type: 'Point', coordinates: pointValue } : null
    }
    case 'LineString': {
      const lineValue = line(coordinates)
      return lineValue ? { type: 'LineString', coordinates: lineValue } : null
    }
    case 'Polygon': {
      const polygonValue = polygon(coordinates)
      return polygonValue ? { type: 'Polygon', coordinates: polygonValue } : null
    }
    case 'MultiLineString': {
      if (!Array.isArray(coordinates) || coordinates.length === 0) return null
      const lines = coordinates.map(line)
      return lines.every((item): item is LeafletPosition[] => item !== null)
        ? { type: 'MultiLineString', coordinates: lines }
        : null
    }
    case 'MultiPolygon': {
      if (!Array.isArray(coordinates) || coordinates.length === 0) return null
      const polygons = coordinates.map(polygon)
      return polygons.every((item): item is LeafletPosition[][] => item !== null)
        ? { type: 'MultiPolygon', coordinates: polygons }
        : null
    }
  }
  return null
}

function unique(values: Array<string | null | undefined>): string[] {
  return [...new Set(values.filter((value): value is string => Boolean(value?.trim())))];
}

export function parseRegisteredGridAssetGeometry<T extends RegisteredGeometryAsset>(asset: T): ParsedGridAssetGeometry<T> {
  const geometryValidationIssues = 'geometry_validation_issues' in asset ? asset.geometry_validation_issues ?? [] : []
  const unavailableReason = 'geometry_unavailable_reason' in asset ? asset.geometry_unavailable_reason : null
  if (!asset.geometry_source_observation_id) {
    return { asset, observation: null, geometry: null, status: 'not_recorded', issues: [] }
  }

  // Select only the explicitly linked observation. Never inspect another observation or raw source geometry.
  const observation = getLinkedGridGeometryObservation(asset)
  if (!observation) {
    return {
      asset, observation, geometry: null, status: 'unresolved',
      issues: unique([...geometryValidationIssues, unavailableReason, 'Linked geometry observation is missing or belongs to another asset.']),
    }
  }

  const issues = unique([
    ...geometryValidationIssues,
    ...(observation.geometry_validation_issues ?? []),
    unavailableReason,
  ])
  const lineage = asset.geometry_lineage_status
  if (lineage !== 'resolved') {
    const status: GridGeometryDisplayStatus = lineage === 'not_recorded' ? 'not_recorded'
      : lineage === 'cross_asset' ? 'cross_asset'
        : lineage === 'invalid_geometry' ? 'invalid'
          : lineage === 'mismatch' ? 'mismatch' : 'unresolved'
    return { asset, observation, geometry: null, status, issues }
  }

  const assetValidationStatus = 'geometry_validation_status' in asset ? asset.geometry_validation_status : undefined
  const validationStatuses = [assetValidationStatus, observation.geometry_validation_status]
    .filter((status): status is string => status != null)
  if (validationStatuses.some((status) => status === 'invalid')) {
    return { asset, observation, geometry: null, status: 'invalid', issues }
  }
  if (validationStatuses.some((status) => status === 'unavailable')) {
    return { asset, observation, geometry: null, status: 'unavailable', issues }
  }
  if (validationStatuses.some((status) => status !== 'valid') || validationStatuses.length === 0) {
    return { asset, observation, geometry: null, status: 'not_validated', issues }
  }

  const type = observation.geometry_type
  if (!type || !SUPPORTED_TYPES.has(type as RegisteredGridGeometryType)) {
    return { asset, observation, geometry: null, status: 'unsupported', issues: unique([...issues, `Unsupported geometry type: ${type ?? 'Not recorded'}.`]) }
  }
  const source = observation.geometry_json
  if (!source?.trim()) {
    return { asset, observation, geometry: null, status: 'invalid', issues: unique([...issues, 'Normalized geometry is empty.']) }
  }
  if (new TextEncoder().encode(source).length > MAX_GEOMETRY_BYTES) {
    return { asset, observation, geometry: null, status: 'invalid', issues: unique([...issues, 'Geometry exceeds the 1 MiB display safety limit.']) }
  }

  let parsed: unknown
  try {
    parsed = JSON.parse(source) as unknown
  } catch {
    return { asset, observation, geometry: null, status: 'invalid', issues: unique([...issues, 'Normalized geometry is not valid JSON.']) }
  }
  if (!isRecord(parsed) || parsed.type !== type) {
    return { asset, observation, geometry: null, status: 'mismatch', issues: unique([...issues, 'Parsed GeoJSON type does not match the declared geometry type.']) }
  }
  const geometry = parseGeoJSON(parsed, type)
  if (!geometry) {
    return { asset, observation, geometry: null, status: 'invalid', issues: unique([...issues, 'Geometry coordinates are empty, malformed, non-finite, out of range, or structurally invalid.']) }
  }

  return { asset, observation, geometry, status: 'ready', issues }
}

export function formatGeometryValue(value: string | null | undefined): string {
  return value?.trim() || 'Not recorded'
}
