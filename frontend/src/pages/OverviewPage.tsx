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

const BENCHMARK_SHOWCASE = [
  {
    sector: 'Cement Manufacturing',
    subsector: 'Dry Process Clinker & PPC Grinding',
    sec: '0.078 MWh/t',
    source: 'BEE PAT Cycle VI Targets',
    pill: 'Statutory Baseline',
  },
  {
    sector: 'Secondary Steel',
    subsector: 'Induction Furnace & TMT Re-rolling',
    sec: '0.620 MWh/t',
    source: 'Ministry of Steel / BEE Norms',
    pill: 'Statutory Baseline',
  },
  {
    sector: 'Textile Manufacturing',
    subsector: 'Cotton Yarn Spinning (40s Count)',
    sec: '2.85 MWh/t',
    source: 'SITRA & BEE Textile Guidelines',
    pill: 'Industry Benchmark',
  },
  {
    sector: 'Light Engineering',
    subsector: 'Automotive Components & Machining',
    sec: '0.45 MWh/t',
    source: 'BEE Cluster Energy Audits',
    pill: 'Industry Benchmark',
  },
  {
    sector: 'Pharmaceuticals',
    subsector: 'Oral Solid Dosage & Formulation',
    sec: '0.85 MWh / 100k units',
    source: 'Pharma Sector Energy Studies',
    pill: 'Process Reference',
  },
  {
    sector: 'Hyperscale Data Center',
    subsector: 'Tier III/IV Enterprise Colocation',
    sec: '1.35 PUE Target',
    source: 'CEA Data Center Energy Guidelines',
    pill: 'Design Guideline',
  },
]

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
            Evaluate proposed industrial facility locations with transparent Specific Energy Consumption (SEC) benchmarks,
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
              Transparent multi-tier estimation prioritizing metered consumption and Bureau of Energy Efficiency (BEE) benchmarks. Every kilowatt is mathematically audited without hallucinated load curves.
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
              Queries real electrical substations (11kV to 765kV) and transmission corridors using WGS-84 geodesic calculations on OpenStreetMap data with reliable error handling.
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
              8 deterministic preliminary screening rules that enforce power engineering safety boundaries. Never confuses geographic distance with confirmed spare utility capacity.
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
          <p className="mt-1 text-[11px] text-slate-500">With full rule audit trail</p>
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

      {/* SEC Benchmark Reference Cards Showcase */}
      <div className="rounded-3xl border border-slate-800 bg-slate-900/50 p-6 sm:p-8">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div>
            <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-teal-400">
              <Layers className="h-4 w-4" />
              Verified SEC Benchmark Catalog
            </span>
            <h2 className="mt-1 text-xl font-bold text-white">
              Official Indian Industrial Energy Standards
            </h2>
          </div>
          <span className="text-xs text-slate-400">
            Grounded in BEE PAT Cycles & Sectoral Studies
          </span>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {BENCHMARK_SHOWCASE.map((b) => (
            <div
              key={b.sector}
              className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4 transition-all hover:border-slate-700 hover:bg-slate-900/90"
            >
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-bold text-white">{b.sector}</span>
                <span className="rounded bg-teal-500/10 px-2 py-0.5 text-[10px] font-semibold text-teal-400 border border-teal-500/20">
                  {b.pill}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-400">{b.subsector}</p>
              <div className="mt-3 flex items-baseline justify-between border-t border-slate-800/80 pt-2">
                <span className="text-[11px] text-slate-500">SEC Baseline</span>
                <span className="font-mono text-sm font-semibold text-teal-300">{b.sec}</span>
              </div>
              <p className="mt-1.5 text-[10px] text-slate-500 truncate" title={b.source}>
                Source: {b.source}
              </p>
            </div>
          ))}
        </div>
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
