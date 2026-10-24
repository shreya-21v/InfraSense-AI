import { useEffect, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { StatusBanner } from '../components/StatusBanner'
import { getGridSummary } from '../services/api'

export function GridPage() {
  const [payload, setPayload] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [stateSlug, setStateSlug] = useState('')

  function load(slug?: string) {
    setError(null)
    getGridSummary(slug || undefined)
      .then(setPayload)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
  }

  useEffect(() => {
    load()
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
    <div className="mx-auto max-w-6xl space-y-4">
      <header>
        <p className="text-xs tracking-[0.2em] text-teal-400 uppercase">Grid analytics</p>
        <h2 className="mt-1 text-2xl font-semibold text-white">Energy Atlas context</h2>
        <p className="mt-2 text-sm text-slate-400">
          Documented endpoints: demand/latest, frequency/latest, demand/history. Regional demand is
          not site-specific spare capacity.
        </p>
      </header>
      {error ? <StatusBanner tone="error" title="Request failed" children={error} /> : null}
      {payload && payload.available === false ? (
        <StatusBanner
          tone="warn"
          title="Live grid data unavailable"
          children={String(payload.error ?? 'Energy Atlas is not configured.')}
        />
      ) : null}
      <form
        className="flex flex-wrap gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          load(stateSlug.trim() || undefined)
        }}
      >
        <input
          className="input max-w-xs"
          placeholder="Optional state slug (e.g. maharashtra)"
          value={stateSlug}
          onChange={(e) => setStateSlug(e.target.value)}
        />
        <button className="btn" type="submit">
          Refresh
        </button>
      </form>
      {payload?.available === true ? (
        <>
          <p className="text-xs text-slate-500">
            Source: {String(payload.source_name)} · retrieved {String(payload.retrieved_at)} ·
            classification {String(payload.data_classification)}
          </p>
          <div className="grid gap-4 sm:grid-cols-3">
            <Card
              label="National demand (MW)"
              value={latest?.national?.demand_mw != null ? String(latest.national.demand_mw) : '—'}
              sub={latest?.as_of ? `as_of ${latest.as_of}` : ''}
            />
            <Card
              label="Frequency (Hz)"
              value={frequency?.frequency_hz != null ? String(frequency.frequency_hz) : '—'}
              sub={frequency?.band ? `band ${frequency.band}` : ''}
            />
            <Card label="History points" value={history ? String(history.length) : '—'} sub="hourly series" />
          </div>
          {history?.length ? (
            <div className="h-72 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={history}>
                  <CartesianGrid stroke="#1e293b" />
                  <XAxis dataKey="ts" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} unit=" MW" />
                  <Tooltip />
                  <Line type="monotone" dataKey="demand_mw" stroke="#2dd4bf" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <StatusBanner tone="info" title="No history series in this response" />
          )}
        </>
      ) : null}
    </div>
  )
}

function Card({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-2 font-mono text-2xl text-teal-200">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  )
}
