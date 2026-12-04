import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { History, Building2, ArrowRight, Zap } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { PreliminaryScreeningDisclaimer, ScreeningCategoryBadge } from '../components/ScreeningClarity'
import { listAssessments } from '../services/api'
import type { Assessment } from '../types'

export function HistoryPage() {
  const [rows, setRows] = useState<Assessment[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listAssessments()
      .then(setRows)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
  }, [])

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex items-center gap-2">
          <History className="h-6 w-6 text-teal-400" />
          <h1 className="text-2xl font-bold text-white">Assessment History Repository</h1>
        </div>
        <p className="mt-2 text-xs text-slate-400 sm:text-sm">
          Historical preliminary screening assessments persisted in the local SQLite database.
        </p>
        <div className="mt-4"><PreliminaryScreeningDisclaimer /></div>
      </header>

      {error ? (
        <StatusBanner tone="error" title="Could not load history">
          {error}
        </StatusBanner>
      ) : null}

      {!error && rows.length === 0 ? (
        <StatusBanner tone="info" title="No assessments saved yet">
          Register a facility to record the first screening assessment.
        </StatusBanner>
      ) : null}

      <div className="grid gap-4">
        {rows.map((row) => {
          return (
            <div
              key={row.id}
              className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 transition-all hover:border-slate-700 hover:bg-slate-900 sm:flex-row sm:items-center"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2.5">
                  <Building2 className="h-4 w-4 text-teal-400 shrink-0" />
                  <Link
                    to={`/assessments/${row.id}`}
                    className="text-base font-bold text-white hover:text-teal-300 transition-colors"
                  >
                    {row.facility?.name ?? 'Facility profile not recorded'}
                  </Link>
                  <ScreeningCategoryBadge category={row.screening.category} categoryLabel={row.screening.category_label} />
                </div>

                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-400">
                  {row.facility ? (
                    <>
                      <span>{row.facility.industrial_sector ?? row.facility.facility_type}</span>
                      <span>•</span>
                      <span>{row.facility.state}</span>
                      <span>•</span>
                      <span className="font-mono">
                        {row.facility.latitude.toFixed(4)}°N, {row.facility.longitude.toFixed(4)}°E
                      </span>
                    </>
                  ) : (
                    <span>{row.facility_snapshot?.message ?? 'Historical facility profile not recorded.'}</span>
                  )}
                  <span>•</span>
                  <span>{new Date(row.created_at).toLocaleString()}</span>
                </div>
              </div>

              <div className="flex items-center gap-3">
                {row.energy.monthly_energy_mwh != null && (
                  <div className="hidden sm:block text-right">
                    <p className="text-[11px] text-slate-500 flex items-center justify-end gap-1">
                      <Zap className="h-3 w-3 text-teal-400" />
                      Monthly Energy
                    </p>
                    <p className="font-mono text-sm font-semibold text-teal-300">
                      {row.energy.monthly_energy_mwh.toFixed(1)} MWh
                    </p>
                  </div>
                )}

                <Link
                  to={`/assessments/${row.id}`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-teal-500/30 bg-teal-500/15 px-3.5 py-2 text-xs font-semibold text-teal-300 transition-all hover:bg-teal-500/25"
                >
                  <span>View Assessment</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
