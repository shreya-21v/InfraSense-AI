import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { StatusBanner } from '../components/StatusBanner'
import { createAssessment, getFacility, listFacilityAssessments } from '../services/api'
import type { Assessment, Facility } from '../types'

export function FacilityPage() {
  const { facilityId } = useParams()
  const [facility, setFacility] = useState<Facility | null>(null)
  const [assessments, setAssessments] = useState<Assessment[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!facilityId) return
    Promise.all([getFacility(facilityId), listFacilityAssessments(facilityId)])
      .then(([f, a]) => {
        setFacility(f)
        setAssessments(a)
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
  }, [facilityId])

  async function rerun() {
    if (!facilityId) return
    setBusy(true)
    try {
      const created = await createAssessment(facilityId)
      window.location.href = `/assessments/${created.id}`
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed')
    } finally {
      setBusy(false)
    }
  }

  if (error) return <StatusBanner tone="error" title="Facility unavailable" children={error} />
  if (!facility) return <p className="text-slate-400">Loading…</p>

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h2 className="text-2xl font-semibold text-white">{facility.name}</h2>
      <p className="text-sm text-slate-400">
        {facility.facility_type} · {facility.latitude}, {facility.longitude}
      </p>
      <button className="btn" type="button" onClick={rerun} disabled={busy}>
        {busy ? 'Re-running…' : 'Run a new assessment'}
      </button>
      <ul className="space-y-2">
        {assessments.map((row) => (
          <li key={row.id}>
            <Link className="text-teal-300" to={`/assessments/${row.id}`}>
              {row.screening.category_label} — {new Date(row.created_at).toLocaleString()}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
