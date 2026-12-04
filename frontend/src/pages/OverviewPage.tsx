import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Zap,
  MapPin,
  ShieldCheck,
  ArrowRight,
  Activity,
  Layers,
  Building2,
  FileText,
  Compass,
} from 'lucide-react'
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
    <div className="mx-auto max-w-7xl space-y-8">
      {/* Hero Banner */}
      <div className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-teal-950/30 to-slate-900 p-8 shadow-2xl sm:p-12">
        <div className="relative z-10 max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full border border-teal-500/30 bg-teal-500/10 px-3.5 py-1 text-xs font-semibold text-teal-300">
            <ShieldCheck className="h-4 w-4" />
            <span>Deterministic Infrastructure Feasibility System</span>
          </div>

          <h1 className="text-3xl font-black tracking-tight text-white sm:text-5xl">
            Intelligent Energy, Grid & Infrastructure Screening.
          </h1>

          <p className="text-sm leading-relaxed text-slate-300 sm:text-base">
            Evaluate proposed industrial facility locations with transparent user-input energy calculations,
            geospatial electrical infrastructure mapping, and deterministic feasibility screening rules.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link
              to="/facilities/new"
              className="inline-flex items-center gap-2 rounded-xl bg-teal-500 px-5 py-3 text-sm font-semibold text-slate-950 shadow-lg shadow-teal-500/25 transition-all hover:bg-teal-400"
            >
              <span>Start Feasibility Assessment</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/map"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800/80 px-5 py-3 text-sm font-medium text-slate-200 transition-all hover:bg-slate-700"
            >
              <Compass className="h-4 w-4 text-teal-400" />
              <span>Explore Infrastructure Map</span>
            </Link>
            <Link
              to="/grid"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/80 px-4 py-3 text-sm font-medium text-slate-300 transition-all hover:bg-slate-800"
            >
              <Activity className="h-4 w-4 text-teal-400" />
              <span>Grid Analytics</span>
            </Link>
          </div>
        </div>

        {/* Ambient glow accent */}
        <div className="pointer-events-none absolute -top-12 -right-12 h-96 w-96 rounded-full bg-teal-500/10 blur-3xl" />
      </div>

      {/* System Status / Health */}
      {error ? (
        <StatusBanner tone="error" title="Backend is not reachable">
          {`${error} Start the FastAPI server on port 8000, then refresh.`}
        </StatusBanner>
      ) : (
        <StatusBanner
          tone={health?.status === 'ok' ? 'ok' : 'warn'}
          title={health ? 'API connected' : 'Checking API…'}
        >
          {health?.disclaimer}
        </StatusBanner>
      )}

      {/* Feature Pillars */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-sm">
          <div>
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-teal-500/20 bg-teal-500/10 text-teal-400">
              <Zap className="h-5 w-5" />
            </div>
            <h3 className="mb-2 text-base font-bold text-white">Traceable Energy Modeling</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              Deterministic energy calculations use submitted monthly or annual energy, or a user-provided SEC with production. No official SEC benchmark catalog is loaded.
            </p>
          </div>
          <div className="mt-4 border-t border-slate-800/80 pt-3 text-[11px] font-medium text-teal-400">
            Zero synthetic power curves
          </div>
        </div>

        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-sm">
          <div>
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-indigo-500/20 bg-indigo-500/10 text-indigo-400">
              <MapPin className="h-5 w-5" />
            </div>
            <h3 className="mb-2 text-base font-bold text-white">Geospatial Grid Screening</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              Retrieves mapped OpenStreetMap power features and calculates straight-line WGS-84 geodesic distances. Map data does not establish electrical connectivity or capacity.
            </p>
          </div>
          <div className="mt-4 border-t border-slate-800/80 pt-3 text-[11px] font-medium text-indigo-400">
            Live OpenStreetMap Overpass client
          </div>
        </div>

        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-6 shadow-sm">
          <div>
            <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-500/20 bg-emerald-500/10 text-emerald-400">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <h3 className="mb-2 text-base font-bold text-white">Deterministic Rules Engine</h3>
            <p className="text-xs leading-relaxed text-slate-400">
              Deterministic preliminary rules report available evidence and gaps. They do not perform engineering studies or confirm utility capacity.
            </p>
          </div>
          <div className="mt-4 border-t border-slate-800/80 pt-3 text-[11px] font-medium text-emerald-400">
            Strict engineering disclaimers
          </div>
        </div>
      </div>

      {/* Live System Stats */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Saved Facilities</span>
            <Building2 className="h-4 w-4 text-teal-400" />
          </div>
          <p className="mt-3 font-mono text-3xl font-bold text-teal-200">
            {error ? '—' : facilities.length}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">Persisted in local database</p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Completed Assessments</span>
            <FileText className="h-4 w-4 text-cyan-400" />
          </div>
          <p className="mt-3 font-mono text-3xl font-bold text-cyan-200">
            {error ? '—' : assessments.length}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">With saved screening results</p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Energy Atlas Integration</span>
            <Activity className="h-4 w-4 text-indigo-400" />
          </div>
          <p className="mt-3 font-mono text-xl font-bold text-indigo-200">
            {health ? (health.energy_atlas_configured ? 'Active' : 'Not configured') : '—'}
          </p>
          <p className="mt-1 text-[11px] text-slate-500">
            {health?.energy_atlas_configured
              ? 'Live regional grid monitoring'
              : 'Core assessment functions normally'}
          </p>
        </div>
      </div>

      <div className="rounded-3xl border border-slate-800 bg-slate-900/50 p-6 sm:p-8">
        <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-teal-400">
          <Layers className="h-4 w-4" />
          Energy benchmark status
        </span>
        <h2 className="mt-1 text-xl font-bold text-white">No official SEC benchmark catalog is loaded</h2>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-400">
          Energy estimates use submitted consumption data or a user-provided SEC value. The application does not apply sector benchmarks from BEE, CEA, or industry studies.
        </p>
      </div>

      {/* Recent Facilities List */}
      {facilities.length > 0 && (
        <div className="rounded-3xl border border-slate-800 bg-slate-900/50 p-6 sm:p-8">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold text-white">Recent Facilities</h3>
            <Link to="/history" className="text-xs text-teal-400 hover:underline">
              View all history →
            </Link>
          </div>
          <div className="divide-y divide-slate-800">
            {facilities.slice(0, 5).map((f) => (
              <div key={f.id} className="flex flex-col sm:flex-row sm:items-center justify-between py-3 gap-2">
                <div>
                  <Link
                    to={`/facilities/${f.id}`}
                    className="font-semibold text-slate-200 hover:text-teal-300 transition-colors"
                  >
                    {f.name}
                  </Link>
                  <p className="text-xs text-slate-500">
                    {f.industrial_sector ?? f.facility_type} • {f.state} • {f.latitude.toFixed(4)}, {f.longitude.toFixed(4)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Link
                    to={`/facilities/${f.id}`}
                    className="text-xs font-medium text-teal-400 hover:text-teal-300 px-3 py-1.5 rounded-lg border border-teal-500/20 bg-teal-500/10 transition-colors"
                  >
                    View Details
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
