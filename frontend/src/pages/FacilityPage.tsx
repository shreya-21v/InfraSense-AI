import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Building2, ArrowRight, Play, History } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { createAssessment, getFacility, listFacilityAssessments } from '../services/api'
import type { Assessment, Facility } from '../types'

export function FacilityPage() {
  const { facilityId } = useParams()
  const navigate = useNavigate()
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
      navigate(`/assessments/${created.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed')
    } finally {
      setBusy(false)
    }
  }

  if (error) {
    return (
      <StatusBanner tone="error" title="Facility unavailable">
        {error}
      </StatusBanner>
    )
  }
  if (!facility) {
    return (
      <div className="flex items-center justify-center py-20 text-sm text-slate-400">
        <span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-teal-400 border-t-transparent" />
        Loading facility record…
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex items-center gap-2">
              <Building2 className="h-5 w-5 text-teal-400" />
              <h1 className="text-2xl font-bold text-white">{facility.name}</h1>
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span className="rounded bg-teal-500/10 px-2 py-0.5 text-teal-300 border border-teal-500/20 font-medium">
                {facility.facility_type}
              </span>
              <span>•</span>
              <span>{facility.industrial_sector ?? facility.facility_type}</span>
              <span>•</span>
              <span className="font-mono">
                {facility.latitude.toFixed(4)}°N, {facility.longitude.toFixed(4)}°E
              </span>
            </p>
          </div>

          <button
            className="btn inline-flex items-center gap-2 self-start"
            type="button"
            onClick={rerun}
            disabled={busy}
          >
            <Play className="h-4 w-4" />
            <span>{busy ? 'Running assessment…' : 'Run New Assessment'}</span>
          </button>
        </div>

        {/* Operating parameters */}
        <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-800/80 pt-4 sm:grid-cols-4">
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Operating Schedule</span>
            <p className="mt-1 font-mono text-sm font-semibold text-white">
              {facility.operating_hours_per_day ?? 16}h / {facility.operating_days_per_month ?? 26}d
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Production</span>
            <p className="mt-1 font-mono text-sm font-semibold text-teal-300">
              {facility.production_quantity ?? '—'} {facility.production_unit ?? ''}
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Known Monthly Energy</span>
            <p className="mt-1 font-mono text-sm font-semibold text-cyan-300">
              {facility.known_monthly_energy ?? '—'} {facility.known_monthly_energy_unit ?? ''}
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Known Peak Power</span>
            <p className="mt-1 font-mono text-sm font-semibold text-indigo-300">
              {facility.known_peak_power ?? '—'} {facility.known_peak_power_unit ?? 'MW'}
            </p>
          </div>
        </div>
      </header>

      {/* Assessment History for this Facility */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-teal-400" />
          <h2 className="text-base font-bold text-white">
            Historical Assessments for this Facility ({assessments.length})
          </h2>
        </div>

        <div className="divide-y divide-slate-800">
          {assessments.map((row) => (
            <div key={row.id} className="flex items-center justify-between py-3 gap-2">
              <div>
                <Link
                  className="font-medium text-teal-300 hover:underline text-sm"
                  to={`/assessments/${row.id}`}
                >
                  {row.screening.category_label}
                </Link>
                <p className="text-xs text-slate-500">
                  Assessed {new Date(row.created_at).toLocaleString()}
                </p>
              </div>

              <Link
                to={`/assessments/${row.id}`}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
              >
                <span>View</span>
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
