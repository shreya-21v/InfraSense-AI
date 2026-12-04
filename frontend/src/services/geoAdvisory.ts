/**
 * Geospatial consistency advisory service.
 *
 * Provides non-blocking reference-distance advisories comparing user-entered
 * coordinates with documented industrial corridor and city reference anchors.
 */

export type ReferenceAnchor = {
  anchorId: string
  name: string
  state: string
  city: string
  alternateNames: string[]
  latitude: number
  longitude: number
  source: string
  geographicScope: string
  thresholdKm: number
}

export const INDUSTRIAL_REFERENCE_ANCHORS: ReferenceAnchor[] = [
  {
    anchorId: 'peenya_bengaluru',
    name: 'Bangalore / Peenya Industrial Estate',
    state: 'Karnataka',
    city: 'Bengaluru',
    alternateNames: ['bangalore', 'bengaluru', 'peenya', 'karnataka'],
    latitude: 13.028,
    longitude: 77.518,
    source: 'Karnataka Industrial Areas Development Board (KIADB) / Peenya Phase-I',
    geographicScope: 'Bangalore Urban & Rural Metropolitan Area and KIADB Peenya industrial clusters',
    thresholdKm: 75.0,
  },
  {
    anchorId: 'okhla_delhi',
    name: 'NCR / Okhla Industrial Area',
    state: 'Delhi',
    city: 'South Delhi',
    alternateNames: ['ncr', 'delhi', 'new delhi', 'south delhi', 'okhla'],
    latitude: 28.528,
    longitude: 77.279,
    source: 'Delhi Development Authority (DDA) / Master Plan of Delhi / Okhla Phase-I',
    geographicScope: 'National Capital Region (NCR) industrial corridor (Delhi, Noida, Gurugram, Faridabad)',
    thresholdKm: 75.0,
  },
  {
    anchorId: 'chakan_pune',
    name: 'Pune / Chakan MIDC Corridor',
    state: 'Maharashtra',
    city: 'Pune',
    alternateNames: ['pune', 'chakan', 'midc', 'maharashtra'],
    latitude: 18.756,
    longitude: 73.854,
    source: 'Maharashtra Industrial Development Corporation (MIDC) Chakan Phase-II',
    geographicScope: 'Pune Metropolitan Region and Chakan-Talegaon automobile and fabrication belt',
    thresholdKm: 75.0,
  },
  {
    anchorId: 'sanand_gujarat',
    name: 'Gujarat / Sanand Industrial Zone',
    state: 'Gujarat',
    city: 'Ahmedabad',
    alternateNames: ['ahmedabad', 'sanand', 'gidc', 'gujarat'],
    latitude: 22.986,
    longitude: 72.378,
    source: 'Gujarat Industrial Development Corporation (GIDC) Sanand-II',
    geographicScope: 'Ahmedabad Metropolitan Area and Sanand GIDC engineering and automotive zone',
    thresholdKm: 75.0,
  },
  {
    anchorId: 'sriperumbudur_chennai',
    name: 'Chennai / Sriperumbudur Corridor',
    state: 'Tamil Nadu',
    city: 'Kanchipuram',
    alternateNames: ['chennai', 'sriperumbudur', 'kanchipuram', 'tamil nadu', 'sipcot'],
    latitude: 12.968,
    longitude: 79.942,
    source: 'State Industries Promotion Corporation of Tamil Nadu (SIPCOT) Sriperumbudur Industrial Park',
    geographicScope: 'Chennai Metropolitan Area and Sriperumbudur-Oragadam industrial cluster',
    thresholdKm: 75.0,
  },
]

export const LOCATION_ADVISORY_DISCLAIMER =
  'This location consistency check is an advisory based on straight-line distance to documented reference anchors, ' +
  'not road distance or proof of the actual site location. Valid coordinates are not blocked merely because they fall ' +
  'outside an arbitrary rectangular boundary, and OpenStreetMap administrative boundaries are not authoritative legal verification.'

export type LocationAdvisoryResult = {
  status: 'valid' | 'mismatch_advisory' | 'consistent' | 'no_anchor' | 'invalid_coordinates'
  warning: boolean
  advisoryMessage?: string
  referenceAnchor?: ReferenceAnchor
  straightLineDistanceKm?: number
  thresholdKm?: number
  disclaimer: string
  isBlocking: boolean
}

/**
 * Calculates straight-line geodesic (great-circle) distance in kilometres using the Haversine formula.
 */
export function calculateGeodesicDistanceKm(
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number,
): number {
  const R = 6371.0 // Mean Earth radius in km
  const toRad = (deg: number) => (deg * Math.PI) / 180.0
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) * Math.sin(dLon / 2)
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  return R * c
}

export function findMatchingAnchor(state?: string | null, city?: string | null): ReferenceAnchor | undefined {
  const tokens: string[] = []
  if (city && city.trim()) {
    tokens.push(...city.trim().toLowerCase().split(/\s+/))
  }
  if (state && state.trim()) {
    tokens.push(...state.trim().toLowerCase().split(/\s+/))
  }

  if (tokens.length === 0) return undefined

  return INDUSTRIAL_REFERENCE_ANCHORS.find((anchor) => {
    return tokens.some(
      (token) =>
        anchor.alternateNames.includes(token) ||
        anchor.alternateNames.some((alt) => alt.includes(token) || token.includes(alt)),
    )
  })
}

/**
 * Evaluates coordinates against WGS84 limits and documented reference anchors.
 * Returns a non-blocking advisory result.
 */
export function checkLocationAdvisory(
  latitude: number,
  longitude: number,
  state?: string | null,
  city?: string | null,
): LocationAdvisoryResult {
  // 1. WGS84 limits validation
  if (
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude) ||
    latitude < -90 ||
    latitude > 90 ||
    longitude < -180 ||
    longitude > 180
  ) {
    return {
      status: 'invalid_coordinates',
      warning: true,
      advisoryMessage: 'Coordinates must be valid numbers within WGS84 limits (-90 to +90 latitude, -180 to +180 longitude).',
      disclaimer: LOCATION_ADVISORY_DISCLAIMER,
      isBlocking: true,
    }
  }

  // 2. Reference anchor matching
  const anchor = findMatchingAnchor(state, city)

  if (!anchor) {
    return {
      status: 'no_anchor',
      warning: false,
      advisoryMessage: 'Coordinates are within valid WGS84 bounds. No specific industrial corridor anchor matched.',
      disclaimer: LOCATION_ADVISORY_DISCLAIMER,
      isBlocking: false,
    }
  }

  const distKm = Math.round(calculateGeodesicDistanceKm(latitude, longitude, anchor.latitude, anchor.longitude) * 10) / 10

  if (distKm > anchor.thresholdKm) {
    return {
      status: 'mismatch_advisory',
      warning: true,
      referenceAnchor: anchor,
      straightLineDistanceKm: distKm,
      thresholdKm: anchor.thresholdKm,
      advisoryMessage:
        `The entered coordinates (${latitude.toFixed(4)}°N, ${longitude.toFixed(4)}°E) are approximately ` +
        `${distKm.toLocaleString()} km straight-line distance from the selected ${anchor.name} reference anchor ` +
        `(${anchor.latitude.toFixed(4)}°N, ${anchor.longitude.toFixed(4)}°E), which exceeds the expected ` +
        `${anchor.thresholdKm} km radius. Please verify your coordinates before proceeding.`,
      disclaimer: LOCATION_ADVISORY_DISCLAIMER,
      isBlocking: false,
    }
  }

  return {
    status: 'consistent',
    warning: false,
    referenceAnchor: anchor,
    straightLineDistanceKm: distKm,
    thresholdKm: anchor.thresholdKm,
    advisoryMessage: `Coordinates are within ${distKm} km of the documented ${anchor.name} reference anchor.`,
    disclaimer: LOCATION_ADVISORY_DISCLAIMER,
    isBlocking: false,
  }
}
