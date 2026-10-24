import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { getAssessment, getReport } from '../services/api'
import type { Assessment } from '../types'

export function AssessmentPage() {
  const { assessmentId } = useParams()
  const [data, setData] = useState<Assessment | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'summary' | 'map' | 'energy' | 'report'>('summary')

  useEffect(() => {
    if (!assessmentId) return
    getAssessment(assessmentId)
      .then(setData)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed to load'))
  }, [assessmentId])

  if (error) return <StatusBanner tone="error" title="Assessment unavailable" children={error} />
  if (!data) return <p className="text-slate-400">Loading assessment…</p>

  const screening = data.screening
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <p className="text-xs tracking-[0.2em] text-teal-400 uppercase">Assessment</p>
        <h2 className="mt-1 text-2xl font-semibold text-white">{data.facility.name}</h2>
        <p className="mt-1 text-sm text-slate-400">
          {data.facility.latitude.toFixed(5)}, {data.facility.longitude.toFixed(5)} · saved{' '}
          {new Date(data.created_at).toLocaleString()}
        </p>
        <Link className="text-sm text-teal-300" to={`/facilities/${data.facility_id}`}>
          Facility record
        </Link>
      </header>

      <StatusBanner tone="warn" title={screening.category_label} children={screening.disclaimer} />

      <div className="flex flex-wrap gap-2">
        {(['summary', 'map', 'energy', 'report'] as const).map((item) => (
          <button
            key={item}
            className={`rounded-lg px-3 py-2 text-sm ${tab === item ? 'bg-teal-400/15 text-teal-100' : 'bg-slate-800 text-slate-300'}`}
            onClick={() => setTab(item)}
            type="button"
          >
            {item}
          </button>
        ))}
      </div>

      {tab === 'summary' ? <Summary data={data} /> : null}
      {tab === 'map' ? (
        <div className="space-y-3">
          {!data.infrastructure.available ? (
            <StatusBanner
              tone="warn"
              title="Mapped infrastructure unavailable"
              children={data.infrastructure.error ?? 'No features returned. Nothing was invented to fill the map.'}
            />
          ) : (
            <StatusBanner
              tone="info"
              title={`${data.infrastructure.features.length} mapped OSM power features`}
              children={data.infrastructure.license_attribution}
            />
          )}
          <FacilityMap
            latitude={data.facility.latitude}
            longitude={data.facility.longitude}
            features={data.infrastructure.features}
          />
          <FeatureTable features={data.infrastructure.features} />
        </div>
      ) : null}
      {tab === 'energy' ? <EnergyPanel energy={data.energy} /> : null}
      {tab === 'report' ? <ReportPanel id={data.id} /> : null}
    </div>
  )
}

function Summary({ data }: { data: Assessment }) {
  const s = data.screening
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <h3 className="text-sm font-semibold text-white">Why this category</h3>
        <p className="mt-2 text-sm leading-6 text-slate-300">{s.category_reason}</p>
        <p className="mt-3 text-xs text-slate-500">{s.distance_type_note}</p>
        <div className="mt-4 rounded-lg border border-amber-900/60 bg-amber-950/30 p-3 text-sm text-amber-100">
          {s.site_specific_capacity.message}
        </div>
      </section>
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <h3 className="text-sm font-semibold text-white">Rules evaluated</h3>
        <ul className="mt-3 space-y-2">
          {s.rules.map((rule) => (
            <li key={rule.id} className="text-sm text-slate-300">
              <span className="font-mono text-xs text-teal-300">{rule.status}</span> · {rule.title}
              <p className="text-xs text-slate-500">{rule.summary}</p>
            </li>
          ))}
        </ul>
      </section>
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <h3 className="text-sm font-semibold text-white">Missing information</h3>
        <ul className="mt-2 list-disc pl-5 text-sm text-slate-300">
          {(s.missing_information.filter(Boolean) as string[]).map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
        <h3 className="text-sm font-semibold text-white">Recommended next steps</h3>
        <ul className="mt-2 list-disc pl-5 text-sm text-slate-300">
          {s.recommended_next_steps.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function FeatureTable({ features }: { features: Assessment['infrastructure']['features'] }) {
  if (!features.length) return <p className="text-sm text-slate-500">No mapped features to list.</p>
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-800">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-900 text-slate-400">
          <tr>
            <th className="px-3 py-2">Name</th>
            <th className="px-3 py-2">power</th>
            <th className="px-3 py-2">km (straight-line)</th>
            <th className="px-3 py-2">voltage</th>
            <th className="px-3 py-2">flags</th>
          </tr>
        </thead>
        <tbody>
          {features.map((feature) => (
            <tr key={`${feature.osm_type}-${feature.osm_id}`} className="border-t border-slate-800">
              <td className="px-3 py-2 text-slate-200">{feature.name ?? 'Unnamed'}</td>
              <td className="px-3 py-2">{feature.power_tag}</td>
              <td className="px-3 py-2 font-mono">
                {feature.distance_m != null ? (feature.distance_m / 1000).toFixed(2) : '—'}
              </td>
              <td className="px-3 py-2">{feature.voltage_raw ?? '—'}</td>
              <td className="px-3 py-2 text-xs text-slate-500">{feature.quality_flags.join(', ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function EnergyPanel({ energy }: { energy: Assessment['energy'] }) {
  if (!energy.available) {
    return (
      <StatusBanner
        tone="warn"
        title="Energy estimate unavailable"
        children={energy.explanation ?? energy.limitations.join(' ')}
      />
    )
  }
  return (
    <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
      <p className="text-sm text-slate-300">{energy.explanation}</p>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Monthly energy" value={`${energy.monthly_energy_mwh?.toFixed(3)} MWh`} />
        <Stat
          label="Average operating power"
          value={
            energy.average_operating_power_mw != null
              ? `${energy.average_operating_power_mw.toFixed(3)} MW`
              : 'Unavailable'
          }
        />
        <Stat
          label="Peak demand"
          value={energy.peak_demand_mw != null ? `${energy.peak_demand_mw.toFixed(3)} MW` : 'Unavailable'}
        />
      </div>
      <p className="font-mono text-xs text-teal-200">{energy.formula}</p>
      <p className="text-xs text-slate-500">
        Method: {energy.method} · classification:{' '}
        {String(energy.provenance?.data_classification ?? 'n/a')}
      </p>
      <ul className="list-disc pl-5 text-sm text-slate-400">
        {energy.assumptions.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-slate-800 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 font-mono text-lg text-white">{value}</p>
    </div>
  )
}

function ReportPanel({ id }: { id: string }) {
  const [text, setText] = useState<string>('Loading JSON report…')
  useEffect(() => {
    getReport(id)
      .then((report) => setText(JSON.stringify(report, null, 2)))
      .catch((err: unknown) => setText(err instanceof Error ? err.message : 'Failed'))
  }, [id])
  return (
    <div className="space-y-3">
      <StatusBanner
        tone="info"
        title="Phase 1 report format is JSON"
        children="PDF download is planned for Phase 3. This JSON is the actual assessment payload, not a decorative sample."
      />
      <pre className="max-h-[480px] overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-4 text-xs text-slate-300">
        {text}
      </pre>
    </div>
  )
}
