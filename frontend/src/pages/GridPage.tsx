import { useEffect, useState } from 'react'
import { Activity, Gauge, RefreshCw, Sparkles } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { StatusBanner } from '../components/StatusBanner'
import { getGridSummary } from '../services/api'
import { CEARegionalContext } from '../components/CEARegionalContext'
import { RegisteredGridInfrastructure } from '../components/RegisteredGridInfrastructure'

const POPULAR_STATES = [
  { label: 'All India', slug: '' },
  { label: 'Gujarat', slug: 'gujarat' },
  { label: 'Maharashtra', slug: 'maharashtra' },
  { label: 'Karnataka', slug: 'karnataka' },
  { label: 'Tamil Nadu', slug: 'tamil-nadu' },
]

type EnergyAtlasSummary = {
  available: boolean
  configured?: boolean
  error?: string | null
  source_name?: string
  data_classification?: string
  retrieved_at?: string | null
  demand_latest?: {
    as_of?: string | null
    national?: { demand_mw?: number | null } | null
  } | null
  frequency_latest?: { as_of?: string | null; frequency_hz?: number | null; band?: string | null } | null
  demand_history?: { series?: Array<{ ts: string; demand_mw: number }> } | null
}

export function GridPage() {
  const [payload, setPayload] = useState<EnergyAtlasSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [stateSlug, setStateSlug] = useState('')
  const [selectedSlug, setSelectedSlug] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [busy, setBusy] = useState(true)

  useEffect(() => {
    let active = true
    getGridSummary(selectedSlug.trim() || undefined)
      .then((data) => { if (active) setPayload(data as EnergyAtlasSummary) })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'Regional grid summary request failed.')
      })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [selectedSlug, reloadKey])

  const history = payload?.demand_history?.series
  const latest = payload?.demand_latest
  function queryRegion(slug: string) {
    setBusy(true)
    setError(null)
    setPayload(null)
    setSelectedSlug(slug)
  }
  function retry() {
    setBusy(true)
    setError(null)
    setPayload(null)
    setReloadKey((value) => value + 1)
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5 sm:space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 sm:p-6">
        <div className="flex items-center gap-2">
          <Activity aria-hidden="true" className="h-6 w-6 text-teal-400" />
          <h1 className="text-xl font-bold text-white sm:text-2xl">Regional Grid Analytics &amp; Context</h1>
        </div>
        <p className="mt-2 max-w-4xl text-xs leading-relaxed text-slate-400 sm:text-sm">
          Optional regional demand and frequency context from the India Energy Atlas API. These values describe a region or the national system; they do not establish site-specific grid capacity, connectivity, or utility approval.
        </p>
        <div className="mt-4 border-t border-slate-800/80 pt-3">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-300">
            <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-teal-400" />
            Regional presets
          </p>
          <div className="flex flex-wrap gap-2" aria-label="Regional grid presets">
            {POPULAR_STATES.map((region) => (
              <button
                key={region.label}
                type="button"
                aria-pressed={selectedSlug === region.slug}
                onClick={() => {
                  setStateSlug(region.slug)
                  if (selectedSlug === region.slug) retry()
                  else queryRegion(region.slug)
                }}
                className={`min-h-9 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300 ${selectedSlug === region.slug
                  ? 'border-teal-500/50 bg-teal-500/15 text-teal-200'
                  : 'border-slate-700 bg-slate-950/70 text-slate-300 hover:bg-slate-800 hover:text-white'}`}
              >
                {region.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {busy ? <p role="status" className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm text-slate-300"><RefreshCw aria-hidden="true" className="h-4 w-4 animate-spin text-teal-300" />Loading regional grid summary…</p> : null}
      {error ? <div className="space-y-2">
        <StatusBanner tone="error" title="Regional grid summary request failed">{error}</StatusBanner>
        <button type="button" onClick={retry} className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-300">Retry regional request</button>
      </div> : null}

      {payload && payload.available === false ? (
        <StatusBanner tone="warn" title={payload.configured === false ? 'Energy Atlas API key is not configured' : 'Live regional data unavailable'}>
          {payload.configured === false
            ? 'Live regional grid data is unavailable because ENERGY_ATLAS_API_KEY is not configured. Core facility assessment remains operational without this optional integration.'
            : (payload.error || 'The Energy Atlas response did not include available regional data. No live charts are shown.')}
        </StatusBanner>
      ) : null}

      <FrequencyContext
        busy={busy}
        error={error}
        configured={payload?.configured}
        available={payload?.available}
        value={payload?.frequency_latest?.frequency_hz}
        band={payload?.frequency_latest?.band}
        asOf={payload?.frequency_latest?.as_of}
        onRetry={retry}
      />

      <form
        className="grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4 sm:grid-cols-[minmax(14rem,1fr)_auto] sm:items-end"
        onSubmit={(event) => { event.preventDefault(); queryRegion(stateSlug.trim()) }}
      >
        <label className="grid gap-1.5 text-xs font-medium text-slate-300" htmlFor="grid-state-slug">
          State slug for regional query
          <input
            id="grid-state-slug"
            className="input max-w-xl"
            placeholder="e.g. maharashtra or gujarat"
            value={stateSlug}
            onChange={(event) => setStateSlug(event.target.value)}
          />
        </label>
        <button className="btn inline-flex min-h-10 items-center justify-center gap-2 sm:min-w-48" type="submit" disabled={busy}>
          <RefreshCw aria-hidden="true" className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
          {busy ? 'Loading…' : 'Query grid summary'}
        </button>
      </form>

      {payload?.available === true ? (
        <>
          <p className="text-xs leading-relaxed text-slate-400">
            Source: {payload.source_name || 'Not recorded'} · Retrieved: {formatDateTime(payload.retrieved_at)} · Classification: {payload.data_classification || 'Not recorded'}
          </p>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            <Card label="National demand" value={latest?.national?.demand_mw != null ? `${latest.national.demand_mw.toLocaleString()} MW` : 'Not recorded'} sub={latest?.as_of ? `As of ${formatDateTime(latest.as_of)}` : 'Reporting time not recorded'} />
            <Card label="Demand series points" value={history ? history.length.toLocaleString() : 'Not recorded'} sub="Count of records returned in this response" />
          </div>

          {history?.length ? (
            <section aria-labelledby="demand-profile-title" className="rounded-2xl border border-slate-800 bg-slate-900/45 p-4 sm:p-5">
              <h2 id="demand-profile-title" className="mb-3 text-sm font-semibold text-white">Demand profile over time</h2>
              <div className="h-60 sm:h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={history} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                    <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
                    <XAxis dataKey="ts" tick={{ fill: '#cbd5e1', fontSize: 10 }} tickLine={{ stroke: '#64748b' }} axisLine={{ stroke: '#64748b' }} />
                    <YAxis tick={{ fill: '#cbd5e1', fontSize: 10 }} tickLine={{ stroke: '#64748b' }} axisLine={{ stroke: '#64748b' }} unit=" MW" width={72} />
                    <Tooltip contentStyle={{ backgroundColor: '#020617', borderColor: '#475569', borderRadius: '0.75rem', fontSize: '12px', color: '#f8fafc' }} formatter={(value) => [`${Number(value).toLocaleString()} MW`, 'Demand']} />
                    <Line type="monotone" dataKey="demand_mw" name="Demand" stroke="#2dd4bf" strokeWidth={2} dot={false} connectNulls={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>
          ) : <StatusBanner tone="info" title="No demand series returned">The current response contains no demand history to chart.</StatusBanner>}
        </>
      ) : null}

      <CEARegionalContext />
      <RegisteredGridInfrastructure />
    </div>
  )
}

function FrequencyContext({ busy, error, configured, available, value, band, asOf, onRetry }: {
  busy: boolean
  error: string | null
  configured?: boolean
  available?: boolean
  value?: number | null
  band?: string | null
  asOf?: string | null
  onRetry: () => void
}) {
  let state: 'loading' | 'error' | 'configuration_missing' | 'available' | 'unavailable'
  if (busy) state = 'loading'
  else if (error) state = 'error'
  else if (configured === false) state = 'configuration_missing'
  else if (available === false) state = 'unavailable'
  else if (value != null) state = 'available'
  else state = 'unavailable'

  return (
    <section aria-labelledby="frequency-context-title" className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
      <div className="flex items-center gap-2 text-sm font-semibold text-white"><Gauge aria-hidden="true" className="h-4 w-4 text-teal-300" /><h2 id="frequency-context-title">Grid frequency context</h2></div>
      {state === 'loading' ? <p role="status" className="mt-3 text-sm text-slate-300">Loading live frequency data…</p> : null}
      {state === 'error' ? <div className="mt-3 space-y-2"><p role="alert" className="text-sm text-rose-200">Frequency context request failed: {error}</p><button type="button" onClick={onRetry} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800">Retry request</button></div> : null}
      {state === 'configuration_missing' ? <p className="mt-3 text-sm text-amber-200">Live frequency data unavailable because the Energy Atlas API key is not configured.</p> : null}
      {state === 'unavailable' ? <p className="mt-3 text-sm text-slate-300">Live frequency data unavailable.</p> : null}
      {state === 'available' ? <>
        <p className="mt-3 font-mono text-2xl font-semibold text-cyan-200">{value!.toLocaleString(undefined, { maximumFractionDigits: 3 })} Hz</p>
        <p className="mt-1 text-xs text-slate-400">Reported band: {band || 'Not recorded'} · As of: {formatDateTime(asOf)}</p>
      </> : null}
      <p className="mt-3 text-[11px] leading-relaxed text-slate-500">Frequency is sourced from the Energy Atlas response and is not independently verified by this application. It is regional/system context, not a site-specific grid assessment.</p>
    </section>
  )
}

function formatDateTime(value?: string | null) {
  if (!value) return 'Not recorded'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not recorded'
  return `${new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'UTC' }).format(date)} UTC`
}

function Card({ label, value, sub }: { label: string; value: string; sub: string }) {
  return <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5"><p className="text-xs text-slate-400">{label}</p><p className="mt-2 break-words font-mono text-xl font-bold text-teal-200 sm:text-2xl">{value}</p><p className="mt-1 text-xs text-slate-500">{sub}</p></div>
}
