import type {
  AssessmentOptionalInputs,
  Assessment,
  CEARegionalObservation,
  EnergyForecastResult,
  FeasibilityReport,
  Facility,
  FacilityPayload,
  GridAsset,
  GridAssetCategory,
  GridAssetRegistrySummary,
  GridAssetVerificationStatus,
  GridProximityResult,
  InfrastructureResult,
  OSMEvidencePage,
  RegulatoryClauseSearchResponse,
  RegulatoryDiscoveryStatus,
} from '../types'

export function getRegulatoryDiscoveryStatus() {
  return request<RegulatoryDiscoveryStatus>('/api/regulatory/discovery/status')
}

export function searchRegulatoryClauses(query: string, limit = 20) {
  const params = new URLSearchParams({ query, limit: String(limit) })
  return request<RegulatoryClauseSearchResponse>(`/api/regulatory/search?${params.toString()}`)
}

export function postEnergyForecast(payload: {
  facility_type: FacilityPayload['facility_type']
  area_value?: number | null
  area_unit?: string | null
}) {
  return request<EnergyForecastResult>('/api/energy/forecast', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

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

export function createAssessment(facilityId: string, radiusM?: number, assumptions?: AssessmentOptionalInputs) {
  return request<Assessment>('/api/assessments', {
    method: 'POST',
    body: JSON.stringify({ facility_id: facilityId, radius_m: radiusM, ...assumptions }),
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

export function getUnifiedReport(id: string) {
  return request<FeasibilityReport>(`/api/v2/assessments/${id}/report`)
}

export function getUnifiedReportOsmEvidence(
  id: string,
  offset = 0,
  limit = 50,
  evidenceId?: string,
) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(limit) })
  if (evidenceId) params.set('evidence_id', evidenceId)
  return request<OSMEvidencePage>(`/api/v2/assessments/${id}/report/osm-evidence?${params}`)
}

export function extractPdfFilename(contentDisposition: string | null, fallbackId: string): string {
  const safeFallbackId = fallbackId
    .replace(/[^a-zA-Z0-9_-]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 64) || 'report'
  const defaultFilename = `infrasense-feasibility-report-${safeFallbackId}.pdf`
  if (!contentDisposition) return defaultFilename

  // 1. Try RFC 5987 / RFC 6266 filename*=UTF-8''...
  const starMatch = /filename\*=(?:UTF-8''|utf-8'')([^;]+)/i.exec(contentDisposition)
  if (starMatch && starMatch[1]) {
    try {
      const decoded = decodeURIComponent(starMatch[1].trim().replace(/^["']|["']$/g, ''))
      const sanitized = decoded.replace(/[/\\?%*:|"<>]/g, '_').trim()
      if (sanitized) {
        return sanitized.toLowerCase().endsWith('.pdf') ? sanitized : `${sanitized}.pdf`
      }
    } catch {
      // Fall through to standard filename matching
    }
  }

  // 2. Try quoted filename="foo.pdf"
  const quotedMatch = /filename="([^"]+)"/i.exec(contentDisposition)
  if (quotedMatch && quotedMatch[1]) {
    const sanitized = quotedMatch[1].replace(/[/\\?%*:|"<>]/g, '_').trim()
    if (sanitized) {
      return sanitized.toLowerCase().endsWith('.pdf') ? sanitized : `${sanitized}.pdf`
    }
  }

  // 3. Try unquoted filename=foo.pdf
  const unquotedMatch = /filename=([^;\s]+)/i.exec(contentDisposition)
  if (unquotedMatch && unquotedMatch[1]) {
    const sanitized = unquotedMatch[1].replace(/[/\\?%*:|"<>]/g, '_').trim()
    if (sanitized) {
      return sanitized.toLowerCase().endsWith('.pdf') ? sanitized : `${sanitized}.pdf`
    }
  }

  return defaultFilename
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob)
  try {
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = filename
    anchor.style.display = 'none'
    document.body.appendChild(anchor)
    anchor.click()
    document.body.removeChild(anchor)
  } finally {
    window.URL.revokeObjectURL(url)
  }
}

export async function getUnifiedReportPdfBlob(
  assessmentId: string,
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(`/api/v2/assessments/${encodeURIComponent(assessmentId)}/report/pdf`, {
    headers: {
      Accept: 'application/pdf',
    },
  })
  if (!response.ok) {
    throw new Error(await parseError(response))
  }
  const blob = await response.blob()
  const contentDisposition = response.headers.get('content-disposition')
  const filename = extractPdfFilename(contentDisposition, assessmentId)
  return { blob, filename }
}

export async function downloadUnifiedReportPdf(
  assessmentId: string,
): Promise<{ filename: string }> {
  const { blob, filename } = await getUnifiedReportPdfBlob(assessmentId)
  triggerBlobDownload(blob, filename)
  return { filename }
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

export function getGridAssets(filters: {
  state?: string
  category?: GridAssetCategory
  verification_status?: GridAssetVerificationStatus
  limit?: number
} = {}) {
  const params = new URLSearchParams()
  if (filters.state) params.set('state', filters.state)
  if (filters.category) params.set('category', filters.category)
  if (filters.verification_status) params.set('verification_status', filters.verification_status)
  params.set('limit', String(filters.limit ?? 500))
  return request<GridAsset[]>(`/api/grid/assets?${params}`)
}

export function getGridAssetRegistrySummary() {
  return request<GridAssetRegistrySummary>('/api/grid/assets/summary')
}

export function getGridProximity(latitude: number, longitude: number, radiusKm?: number) {
  const params = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude) })
  if (radiusKm != null) params.set('radius_km', String(radiusKm))
  return request<GridProximityResult>(`/api/grid/proximity?${params}`)
}

export function getCEARegionalObservations(metric: 'energy' | 'peak') {
  return request<CEARegionalObservation[]>(`/api/cea-context/${metric}?limit=2000`)
}
