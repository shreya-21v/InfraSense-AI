import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { StatusBanner } from '../components/StatusBanner'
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
    <div className="mx-auto max-w-6xl space-y-4">
      <h2 className="text-2xl font-semibold text-white">Assessment history</h2>
      {error ? <StatusBanner tone="error" title="Could not load history" children={error} /> : null}
      {!error && rows.length === 0 ? (
        <StatusBanner tone="info" title="No assessments saved yet" children="Create a facility to store the first result in SQLite." />
      ) : null}
      <ul className="space-y-3">
        {rows.map((row) => (
          <li key={row.id} className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
            <Link className="text-teal-300" to={`/assessments/${row.id}`}>
              {row.facility.name}
            </Link>
            <p className="text-xs text-slate-500">
              {row.screening.category_label} · {new Date(row.created_at).toLocaleString()}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
