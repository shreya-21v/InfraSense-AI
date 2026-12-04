import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { StatusBanner } from './StatusBanner'
import { getCEARegionalObservations } from '../services/api'
import type { CEARegionalObservation } from '../types'

type MetricRequest = {
  status: 'loading' | 'available' | 'failed'
  rows: CEARegionalObservation[]
  error?: string
}

const loadingRequest = (): MetricRequest => ({ status: 'loading', rows: [] })

export function CEARegionalContext() {
  const [energyRequest, setEnergyRequest] = useState<MetricRequest>(loadingRequest)
  const [peakRequest, setPeakRequest] = useState<MetricRequest>(loadingRequest)
  const [geography, setGeography] = useState('')
  const [period, setPeriod] = useState('')
  const [cumulative, setCumulative] = useState(false)
  const [energyRetryCount, setEnergyRetryCount] = useState(0)
  const [peakRetryCount, setPeakRetryCount] = useState(0)

  useEffect(() => {
    let active = true
    getCEARegionalObservations('energy')
      .then((rows) => {
        if (!active) return
        setEnergyRequest({ status: 'available', rows })
        if (rows.length) {
          const firstGeography = rows.find((row) => row.geography_name === 'All India') ?? rows[0]
          setGeography((current) => current || `${firstGeography.geography_type}:${firstGeography.geography_name}:${firstGeography.parent_region ?? ''}`)
          setPeriod((current) => current || `${rows[0].reporting_year}-${rows[0].reporting_month}|${rows[0].revision_status}`)
        }
      })
      .catch((reason: unknown) => {
        if (active) setEnergyRequest({
          status: 'failed',
          rows: [],
          error: reason instanceof Error ? reason.message : 'Unable to load CEA energy statistics.',
        })
      })
    return () => { active = false }
  }, [energyRetryCount])

  useEffect(() => {
    let active = true
    getCEARegionalObservations('peak')
      .then((rows) => {
        if (!active) return
        setPeakRequest({ status: 'available', rows })
        if (rows.length) {
          setGeography((current) => current || `${rows[0].geography_type}:${rows[0].geography_name}:${rows[0].parent_region ?? ''}`)
          setPeriod((current) => current || `${rows[0].reporting_year}-${rows[0].reporting_month}|${rows[0].revision_status}`)
        }
      })
      .catch((reason: unknown) => {
        if (active) setPeakRequest({
          status: 'failed',
          rows: [],
          error: reason instanceof Error ? reason.message : 'Unable to load CEA peak statistics.',
        })
      })
    return () => { active = false }
  }, [peakRetryCount])

  const energy = energyRequest.rows
  const peak = peakRequest.rows
  const busy = energyRequest.status === 'loading' || peakRequest.status === 'loading'
  const failed = energyRequest.status === 'failed' || peakRequest.status === 'failed'

  const geographies = useMemo(() => {
    const unique = new Map<string, { key: string; label: string }>()
    for (const row of [...energy, ...peak]) {
      const key = `${row.geography_type}:${row.geography_name}:${row.parent_region ?? ''}`
      const parentLabel = row.parent_region ? ` — ${row.parent_region}` : ''
      unique.set(key, { key, label: `${row.geography_name}${parentLabel} (${row.geography_type})` })
    }
    return [...unique.values()].sort((a, b) => a.label.localeCompare(b.label))
  }, [energy, peak])
  const periods = useMemo(() => [...new Map([...energy, ...peak].map((row) => {
    const key = `${row.reporting_year}-${row.reporting_month}|${row.revision_status}`
    return [key, `${row.reporting_year}-${row.reporting_month}|${row.revision_status}`] as const
  })).keys()].sort((a, b) => b.localeCompare(a)), [energy, peak])
  const selected = (rows: CEARegionalObservation[]) => rows.find((row) => `${row.geography_type}:${row.geography_name}:${row.parent_region ?? ''}` === geography && `${row.reporting_year}-${row.reporting_month}|${row.revision_status}` === period)
  const energyRow = selected(energy)
  const peakRow = selected(peak)
  const energyData = energyRow ? [{
    label: cumulative ? `April–${formatPeriod(`${energyRow.reporting_year}-${energyRow.reporting_month}`)}` : formatPeriod(`${energyRow.reporting_year}-${energyRow.reporting_month}`),
    Requirement: cumulative ? energyRow.cumulative_energy_requirement_mu : energyRow.monthly_energy_requirement_mu,
    Supplied: cumulative ? energyRow.cumulative_energy_supplied_mu : energyRow.monthly_energy_supplied_mu,
  }] : []
  const peakData = peakRow ? [{
    label: cumulative ? `April–${formatPeriod(`${peakRow.reporting_year}-${peakRow.reporting_month}`)}` : formatPeriod(`${peakRow.reporting_year}-${peakRow.reporting_month}`),
    Demand: cumulative ? peakRow.cumulative_peak_demand_mw : peakRow.monthly_peak_demand_mw,
    Met: cumulative ? peakRow.cumulative_peak_met_mw : peakRow.monthly_peak_met_mw,
  }] : []
  function formatPeriod(value: string) {
    const [year, month] = value.split('-').map(Number)
    return new Intl.DateTimeFormat('en', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(year, month - 1, 1)))
  }

  return (
    <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/45 p-5" aria-labelledby="cea-context-title">
      <div>
        <h2 id="cea-context-title" className="text-lg font-semibold text-white">CEA regional electricity statistics</h2>
        <p className="mt-1 text-xs text-slate-400">State, region, and national supply statistics from CEA reports. This is regional context, not site-specific grid capacity, transformer loading, spare capacity, or connectivity.</p>
      </div>
      {busy ? <p role="status" className="text-sm text-slate-400">Loading available CEA statistics…</p> : null}
      {energyRequest.status === 'failed' ? <StatusBanner tone="error" title="Energy statistics request failed">{energyRequest.error ?? 'The energy request did not return data.'}</StatusBanner> : null}
      {peakRequest.status === 'failed' ? <StatusBanner tone="error" title="Peak statistics request failed">{peakRequest.error ?? 'The peak request did not return data.'}</StatusBanner> : null}
      {energyRequest.status === 'available' && peakRequest.status === 'available' && energy.length === 0 && peak.length === 0 ? <StatusBanner tone="info" title="No CEA observations recorded">No regional CEA energy or peak observations are currently available.</StatusBanner> : null}
      {failed ? <button type="button" onClick={() => {
        if (energyRequest.status === 'failed') {
          setEnergyRequest(loadingRequest())
          setEnergyRetryCount((count) => count + 1)
        }
        if (peakRequest.status === 'failed') {
          setPeakRequest(loadingRequest())
          setPeakRetryCount((count) => count + 1)
        }
      }} className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800">Retry failed CEA requests</button> : null}
      {geographies.length > 0 || busy || failed ? <>
        {geographies.length > 0 ? <div className="flex flex-wrap gap-3">
          <label className="grid gap-1 text-xs text-slate-400">State / region / system
            <select aria-label="State or region" className="input min-w-56" value={geography} onChange={(event) => setGeography(event.target.value)}>
              {geographies.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-xs text-slate-400">Reporting period
            <select aria-label="Reporting period" className="input min-w-44" value={period} onChange={(event) => setPeriod(event.target.value)}>
              {periods.map((item) => {
                const [dateKey, revision] = item.split('|')
                return <option key={item} value={item}>{formatPeriod(dateKey)} · {revision}</option>
              })}
            </select>
          </label>
          <label className="grid gap-1 text-xs text-slate-400">Values
            <select aria-label="Value period" className="input min-w-36" value={cumulative ? 'cumulative' : 'monthly'} onChange={(event) => setCumulative(event.target.value === 'cumulative')}>
              <option value="monthly">Monthly</option><option value="cumulative">Cumulative</option>
            </select>
          </label>
        </div> : null}
        <div className="grid gap-4 lg:grid-cols-2">
          <Chart title={`Energy requirement vs supplied (${energyRow?.unit ?? 'MU net'})`} data={energyData} first="Requirement" second="Supplied" unit={energyRow?.unit ?? 'MU net'} request={energyRequest} loadingLabel="energy" />
          <Chart title={`Peak demand vs met (${peakRow?.unit ?? 'MW net'})`} data={peakData} first="Demand" second="Met" unit={peakRow?.unit ?? 'MW net'} request={peakRequest} loadingLabel="peak" />
        </div>
        {!energyRow && !peakRow && !failed ? <StatusBanner tone="info" title="No observations for this selection" /> : null}
        <div className="grid gap-3 sm:grid-cols-2">
          <StatGroup title="Energy shortfall">
            <Stat label="Energy not supplied" value={energyRow ? formatNullable(cumulative ? energyRow.cumulative_energy_not_supplied_mu : energyRow.monthly_energy_not_supplied_mu, ' MU net') : 'Not recorded'} />
            <Stat label="Energy not supplied (%)" value={energyRow ? formatNullable(cumulative ? energyRow.cumulative_energy_not_supplied_percent : energyRow.monthly_energy_not_supplied_percent, '%') : 'Not recorded'} />
          </StatGroup>
          <StatGroup title="Peak shortfall">
            <Stat label="Peak demand not met" value={peakRow ? formatNullable(cumulative ? peakRow.cumulative_demand_not_met_mw : peakRow.monthly_demand_not_met_mw, ' MW net') : 'Not recorded'} />
            <Stat label="Peak demand not met (%)" value={peakRow ? formatNullable(cumulative ? peakRow.cumulative_demand_not_met_percent : peakRow.monthly_demand_not_met_percent, '%') : 'Not recorded'} />
          </StatGroup>
        </div>
        <div className="grid gap-3 lg:grid-cols-2">
          {energyRow ? <ObservationSource row={energyRow} /> : null}
          {peakRow ? <ObservationSource row={peakRow} /> : null}
        </div>
      </> : null}
    </section>
  )
}

function formatNullable(value: number | null | undefined, suffix: string) {
  return value == null ? 'Not recorded' : `${value.toLocaleString()}${suffix}`
}

function StatGroup({ title, children }: { title: string; children: ReactNode }) {
  return <section className="rounded-xl border border-slate-800 bg-slate-950/55 p-3" aria-label={title}>
    <h3 className="mb-2 text-xs font-semibold text-slate-300">{title}</h3>
    <div className="grid gap-2 sm:grid-cols-2">{children}</div>
  </section>
}

function Stat({ label, value }: { label: string; value: string }) {
  return <div className="rounded-lg border border-slate-800 bg-slate-900/55 p-2.5"><p className="text-[11px] text-slate-400">{label}</p><p className="mt-1 text-sm font-semibold text-slate-100">{value}</p></div>
}

function ObservationSource({ row }: { row: CEARegionalObservation }) {
  return <section className="rounded-xl border border-slate-800 bg-slate-950/55 p-3 text-xs" aria-label={`${row.metric_type} source metadata`}>
    <h3 className="mb-2 font-semibold text-slate-200">{row.metric_type === 'energy' ? 'Energy source metadata' : 'Peak source metadata'}</h3>
    <dl className="grid gap-x-3 gap-y-1.5 sm:grid-cols-2">
      <Metadata label="Source organization" value={row.source_provider || 'Not recorded'} />
      <Metadata label="Source document" value={row.source_document_name || 'Not recorded'} />
      <Metadata label="Reporting period" value={row.source_reporting_month || `${formatMonthYear(row.reporting_month, row.reporting_year)}`} />
      <Metadata label="Revision" value={row.revision_status || 'Not recorded'} />
      <Metadata label="Source vintage / hash" value={row.source_vintage || 'Not recorded'} />
      <Metadata label="Retrieved" value={formatDateTime(row.retrieved_at)} />
      <Metadata label="Publication date" value={formatPublicationDate(row.source_publication_date)} />
      <div><dt className="text-slate-500">Source document link</dt><dd className="mt-0.5 break-words">{row.source_reference ? <a href={row.source_reference} target="_blank" rel="noreferrer" className="text-cyan-300 underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300">Open source document</a> : <span className="text-slate-300">Not recorded</span>}</dd></div>
    </dl>
  </section>
}

function Metadata({ label, value }: { label: string; value: string }) {
  return <div><dt className="text-slate-500">{label}</dt><dd className="mt-0.5 break-words text-slate-300">{value}</dd></div>
}

function formatMonthYear(month: number, year: number) {
  return new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(year, month - 1, 1)))
}

function formatDateTime(value?: string | null) {
  if (!value) return 'Not recorded'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not recorded'
  return `${new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'UTC' }).format(date)} UTC`
}

function formatPublicationDate(value?: string | null) {
  if (!value) return 'Publication date not recorded'
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) return 'Publication date not recorded'
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date)
}

function Chart({ title, data, first, second, unit, request, loadingLabel }: { title: string; data: Array<Record<string, string | number | null>>; first: string; second: string; unit: string; request: MetricRequest; loadingLabel: string }) {
  const hasValue = data.some((row) => typeof row[first] === 'number' || typeof row[second] === 'number')
  const hasMissing = data.some((row) => row[first] == null || row[second] == null)
  return <div className="rounded-xl border border-slate-800 bg-slate-950/55 p-4">
    <h3 className="mb-3 text-sm font-medium text-slate-200">{title}</h3>
    {request.status === 'loading' ? <p role="status" className="py-12 text-center text-sm text-slate-400">Loading {loadingLabel} statistics…</p>
      : request.status === 'failed' ? <p role="alert" className="py-12 text-center text-sm text-rose-200">This request failed. No empty result is inferred.</p>
        : hasValue ? <>
      {hasMissing ? <p className="mb-2 text-[11px] text-amber-200">One or more values were not recorded and are not plotted as zero.</p> : null}
      <div className="h-56 sm:h-64">
      <ResponsiveContainer width="100%" height="100%"><BarChart data={data}>
        <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
        <XAxis dataKey="label" tick={{ fill: '#cbd5e1', fontSize: 11 }} tickLine={{ stroke: '#64748b' }} axisLine={{ stroke: '#64748b' }} />
        <YAxis tick={{ fill: '#cbd5e1', fontSize: 10 }} tickLine={{ stroke: '#64748b' }} axisLine={{ stroke: '#64748b' }} width={70} />
        <Tooltip contentStyle={{ backgroundColor: '#020617', borderColor: '#475569', borderRadius: '0.75rem', fontSize: '12px', color: '#f8fafc' }} formatter={(value, name) => [value == null ? 'Not recorded' : `${Number(value).toLocaleString()} ${unit}`, name]} />
        <Bar dataKey={first} name={first} fill="#2dd4bf" radius={[4, 4, 0, 0]} />
        <Bar dataKey={second} name={second} fill="#818cf8" radius={[4, 4, 0, 0]} />
      </BarChart></ResponsiveContainer>
      </div>
      </> : <p className="py-12 text-center text-sm text-slate-500">No numeric values recorded for this metric and selection.</p>}
  </div>
}
