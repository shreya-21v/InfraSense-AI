import type {
  Assessment,
  Facility,
  FacilityPayload,
  InfrastructureResult,
} from '../types'

async function parseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: unknown
    }
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((item) => {
          if (typeof item === 'string') return item
          if (item && typeof item === 'object' && 'msg' in item) {
            return String((item as { msg: string }).msg)
          }
          return JSON.stringify(item)
        })
        .join(' ')
    }
    return `Request failed (${response.status})`
  } catch {
    return `Request failed (${response.status})`
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })
  if (!response.ok) {
    throw new Error(await parseError(response))
  }
  return (await response.json()) as T
}

export function getHealth() {
  return request<{
    status: string
    energy_atlas_configured: boolean
    disclaimer: string
  }>('/health')
}

export function createFacility(payload: FacilityPayload) {
  return request<Facility>('/api/facilities', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function listFacilities() {
  return request<Facility[]>('/api/facilities')
}

export function getFacility(id: string) {
  return request<Facility>(`/api/facilities/${id}`)
}

export function createAssessment(facilityId: string, radiusM?: number) {
  return request<Assessment>('/api/assessments', {
    method: 'POST',
    body: JSON.stringify({ facility_id: facilityId, radius_m: radiusM }),
  })
}

export function getAssessment(id: string) {
  return request<Assessment>(`/api/assessments/${id}`)
}

export function listAssessments() {
  return request<Assessment[]>('/api/assessments')
}

export function listFacilityAssessments(facilityId: string) {
  return request<Assessment[]>(`/api/facilities/${facilityId}/assessments`)
}

export function getReport(id: string) {
  return request<Assessment & { report_format: string; limitations: string[] }>(
    `/api/assessments/${id}/report`,
  )
}

export function getNearbyInfrastructure(
  latitude: number,
  longitude: number,
  radiusM?: number,
) {
  const params = new URLSearchParams({
    latitude: String(latitude),
    longitude: String(longitude),
  })
  if (radiusM) params.set('radius_m', String(radiusM))
  return request<InfrastructureResult>(`/api/infrastructure/nearby?${params}`)
}

export function getGridSummary(state?: string, hours = 24) {
  const params = new URLSearchParams({ hours: String(hours) })
  if (state) params.set('state', state)
  return request<Record<string, unknown>>(`/api/grid/summary?${params}`)
}
