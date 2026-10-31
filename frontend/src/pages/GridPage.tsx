import { useEffect, useState } from 'react'
import { Activity, Gauge, Sparkles, RefreshCw } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { StatusBanner } from '../components/StatusBanner'
import { getGridSummary } from '../services/api'

const POPULAR_STATES = [
  { label: 'All India', slug: '' },
  { label: 'Gujarat', slug: 'gujarat' },
  { label: 'Maharashtra', slug: 'maharashtra' },
  { label: 'Karnataka', slug: 'karnataka' },
  { label: 'Tamil Nadu', slug: 'tamil-nadu' },
]

export function GridPage() {
  const [payload, setPayload] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [stateSlug, setStateSlug] = useState('')
  const [busy, setBusy] = useState(false)

  function load(slug?: string) {
    setBusy(true)
    setError(null)
    getGridSummary(slug || undefined)
      .then(setPayload)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
      .finally(() => setBusy(false))
  }

  useEffect(() => {
    let active = true
    getGridSummary()
      .then((data) => {
        if (active) setPayload(data)
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Failed')
      })
    return () => {
      active = false
    }
  }, [])

  const history = (
    payload?.demand_history as { series?: Array<{ ts: string; demand_mw: number }> } | null
  )?.series
  const latest = payload?.demand_latest as
    | { as_of?: string; national?: { demand_mw?: number; frequency_hz?: number } }
    | null
  const frequency = payload?.frequency_latest as
    | { as_of?: string; frequency_hz?: number; band?: string }
    | null

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex items-center gap-2">
          <Activity className="h-6 w-6 text-teal-400" />
          <h1 className="text-2xl font-bold text-white">Regional Grid Analytics & Context</h1>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-400 sm:text-sm">
          Integrates with the India Energy Atlas API (`api.energymap.in`). Tracks national demand and operating frequency according to the Indian Electricity Grid Code (IEGC). Regional demand provides macro grid context and does not guarantee site-level capacity.
        </p>

        {/* Popular States */}
        <div className="mt-4 border-t border-slate-800/80 pt-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-300">
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            <span>Regional Presets:</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {POPULAR_STATES.map((s) => (
              <button
                key={s.label}
                type="button"
                onClick={() => {
                  setStateSlug(s.slug)
                  load(s.slug)
                }}
                className={`rounded-lg px-3 py-1 text-xs font-medium transition-colors ${
                  stateSlug === s.slug
                    ? 'border border-teal-500/40 bg-teal-500/15 text-teal-300'
                    : 'border border-slate-800 bg-slate-950/80 text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {error ? (
        <StatusBanner tone="error" title="Request failed">
          {error}
        </StatusBanner>
      ) : null}

      {payload && payload.available === false ? (
        <StatusBanner tone="warn" title="Live regional grid data unconfigured">
          {String(payload.error ?? 'ENERGY_ATLAS_API_KEY is not configured in .env. Core facility assessment operates normally without this optional key.')}
        </StatusBanner>
      ) : null}

      {/* Query Form */}
      <form
        className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4"
        onSubmit={(event) => {
          event.preventDefault()
          load(stateSlug.trim() || undefined)
        }}
      >
        <input
          className="input max-w-xs"
          placeholder="State slug (e.g. maharashtra, gujarat)"
          value={stateSlug}
          onChange={(e) => setStateSlug(e.target.value)}
        />
        <button className="btn flex items-center gap-2" type="submit" disabled={busy}>
          <RefreshCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
          <span>{busy ? 'Loading…' : 'Query Grid Summary'}</span>
        </button>
      </form>

      {/* Grid Cards & Charts */}
      {payload?.available === true ? (
        <>
          <p className="text-xs text-slate-500">
            Source: {String(payload.source_name)} · Retrieved {String(payload.retrieved_at)} ·
            Classification: {String(payload.data_classification)}
          </p>

          <div className="grid gap-4 sm:grid-cols-3">
            <Card
              label="National Demand"
              value={latest?.national?.demand_mw != null ? `${latest.national.demand_mw.toLocaleString()} MW` : '—'}
              sub={latest?.as_of ? `As of ${latest.as_of}` : 'Live snapshot'}
              color="text-teal-300"
            />
            <Card
              label="Grid Operating Frequency"
              value={frequency?.frequency_hz != null ? `${frequency.frequency_hz.toFixed(2)} Hz` : '—'}
              sub={frequency?.band ? `Band: ${frequency.band} (IEGC 49.90 - 50.05 Hz)` : 'Standard band'}
              color="text-cyan-300"
            />
            <Card
              label="Demand Series Data Points"
              value={history ? String(history.length) : '0'}
              sub="Hourly regional load profile"
              color="text-indigo-300"
            />
          </div>

          {history?.length ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-5 shadow-sm">
              <h3 className="mb-4 text-sm font-semibold text-white">Demand Profile Over Time</h3>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={history}>
                    <CartesianGrid stroke="#1e293b" />
                    <XAxis dataKey="ts" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} unit=" MW" />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#020617', borderColor: '#334155', borderRadius: '0.75rem', fontSize: '12px' }}
                    />
                    <Line type="monotone" dataKey="demand_mw" stroke="#2dd4bf" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          ) : (
            <StatusBanner tone="info" title="No historical series returned in this response" />
          )}
        </>
      ) : null}

      {/* IEGC Standards Context Card */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
        <div className="flex items-center gap-2 text-white font-semibold text-sm">
          <Gauge className="h-4 w-4 text-teal-400" />
          <span>IEGC Operating Standards Reference</span>
        </div>
        <p className="text-xs leading-relaxed text-slate-400">
          The Central Electricity Regulatory Commission (Indian Electricity Grid Code) mandates that the grid frequency be maintained in the operating band of <strong>49.90 Hz to 50.05 Hz</strong>. Deviations trigger Automatic Generation Control (AGC) and deviation settlement mechanisms.
        </p>
      </div>
    </div>
  )
}

function Card({
  label,
  value,
  sub,
  color = 'text-teal-200',
}: {
  label: string
  value: string
  sub: string
  color?: string
}) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
      <p className="text-xs text-slate-400">{label}</p>
      <p className={`mt-2 font-mono text-2xl font-bold ${color}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  )
}
