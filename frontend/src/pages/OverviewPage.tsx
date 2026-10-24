import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { StatusBanner } from '../components/StatusBanner'
import { getHealth, listAssessments, listFacilities } from '../services/api'
import type { Assessment, Facility } from '../types'

export function OverviewPage() {
  const [health, setHealth] = useState<{
    status: string
    energy_atlas_configured: boolean
    disclaimer: string
  } | null>(null)
  const [facilities, setFacilities] = useState<Facility[]>([])
  const [assessments, setAssessments] = useState<Assessment[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([getHealth(), listFacilities(), listAssessments()])
      .then(([h, f, a]) => {
        setHealth(h)
        setFacilities(f)
        setAssessments(a)
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Backend unreachable.')
      })
  }, [])

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <p className="text-xs tracking-[0.2em] text-teal-400 uppercase">Overview</p>
        <h2 className="mt-1 text-3xl font-semibold text-white">InfraSense AI</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-400">
          Intelligent energy, grid-context, and legal-feasibility screening for proposed enterprise
          locations. Counts below come from the local database, not from invented dashboard statistics.
        </p>
      </header>

      {error ? (
        <StatusBanner
          tone="error"
          title="Backend is not reachable"
          children={`${error} Start the FastAPI server on port 8000, then refresh.`}
        />
      ) : (
        <StatusBanner
          tone={health?.status === 'ok' ? 'ok' : 'warn'}
          title={health ? 'API connected' : 'Checking API…'}
          children={health?.disclaimer}
        />
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Saved facilities" value={error ? '—' : String(facilities.length)} />
        <Stat label="Saved assessments" value={error ? '—' : String(assessments.length)} />
        <Stat
          label="Energy Atlas key"
          value={health ? (health.energy_atlas_configured ? 'Configured' : 'Not set') : '—'}
        />
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <h3 className="text-sm font-semibold text-white">Start an assessment</h3>
        <p className="mt-2 text-sm text-slate-400">
          Register a facility, then the backend estimates energy (when inputs exist), queries
          OpenStreetMap for nearby mapped power features, and runs transparent screening rules.
        </p>
        <Link to="/facilities/new" className="btn mt-4 inline-flex">
          New facility
        </Link>
      </div>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-2 font-mono text-2xl text-teal-200">{value}</p>
    </div>
  )
}
