import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ShieldCheck,
  MapPin,
  Zap,
  FileText,
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Building2,
  Compass,
  ArrowUpRight,
  ExternalLink,
  Cpu,
  Sun,
  Scale,
  Activity,
  Layers,
  Info,
} from 'lucide-react'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { getAssessment, getReport } from '../services/api'
import type { Assessment, InfraFeature } from '../types'

function getCeaVoltageGuideline(powerMw: number | null): {
  voltage: string
  label: string
  note: string
} {
  if (powerMw == null || powerMw <= 0) {
    return {
      voltage: 'Pending Load Determination',
      label: 'Unknown',
      note: 'Requires verified peak demand (MW/kVA) or sanctioned contract demand.',
    }
  }
  const kw = powerMw * 1000
  if (kw < 50) {
    return {
      voltage: '415 V (Low Tension, 3-Phase)',
      label: 'LT (< 50 kW)',
      note: 'Standard CEA supply voltage guideline for loads under 50 kW.',
    }
  }
  if (kw <= 1500) {
    return {
      voltage: '11 kV (High Tension, 3-Phase)',
      label: 'HT (50 kW – 1.5 MW)',
      note: 'Standard CEA supply voltage guideline for industrial loads from 50 kW to 1.5 MW.',
    }
  }
  if (kw <= 5000) {
    return {
      voltage: '33 kV (High Tension, 3-Phase)',
      label: 'HT (1.5 MW – 5.0 MW)',
      note: 'Standard CEA supply voltage guideline for industrial loads from 1.5 MW to 5.0 MW.',
    }
  }
  return {
    voltage: '66 kV / 132 kV / 220 kV (Extra High Tension)',
    label: 'EHT (> 5.0 MW)',
    note: 'Standard CEA supply voltage guideline for heavy industrial loads exceeding 5.0 MW.',
  }
}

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

  if (error) {
    return (
      <StatusBanner tone="error" title="Assessment unavailable">
        {error}
      </StatusBanner>
    )
  }
  if (!data) {
    return (
      <div className="flex items-center justify-center py-20 text-sm text-slate-400">
        <span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-teal-400 border-t-transparent" />
        Loading facility assessment…
      </div>
    )
  }

  const screening = data.screening
  const energy = data.energy
  const nearestFeature = data.infrastructure.features[0]
  const nearestKm =
    nearestFeature?.distance_m != null
      ? `${(nearestFeature.distance_m / 1000).toFixed(2)} km`
      : 'None in perimeter'

  // Intermediate values
  const intermediate = (energy.intermediate_values ?? {}) as Record<string, unknown>
  const monthlyHours =
    typeof intermediate.monthly_operating_hours === 'number'
      ? intermediate.monthly_operating_hours
      : null

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-widest text-teal-400">
                Site-Feasibility Assessment Result
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-400">
                ID: {data.id.slice(0, 8)}
              </span>
            </div>
            <h1 className="mt-1 text-2xl font-bold text-white sm:text-3xl">
              {data.facility.name}
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span className="font-medium text-slate-300">
                {data.facility.industrial_sector ?? data.facility.facility_type}
              </span>
              <span>•</span>
              <span>{data.facility.city ? `${data.facility.city}, ` : ''}{data.facility.state ?? 'State unspecified'}</span>
              <span>•</span>
              <span className="font-mono">
                {data.facility.latitude.toFixed(4)}°N, {data.facility.longitude.toFixed(4)}°E
              </span>
              <span>•</span>
              <span>Assessed {new Date(data.created_at).toLocaleDateString()}</span>
            </p>
          </div>

          <Link
            to={`/facilities/${data.facility_id}`}
            className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors hover:bg-slate-700"
          >
            <Building2 className="h-4 w-4 text-teal-400" />
            <span>Facility Record</span>
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* Top Key Metrics Banner with Honest Statuses & Explanations */}
        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 border-t border-slate-800/80 pt-4">
          {/* Card 1: Monthly Energy */}
          <div className="rounded-xl bg-slate-950/60 p-3.5 border border-slate-800/70">
            <span className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
              <Zap className="h-3.5 w-3.5 text-teal-400" />
              Monthly Energy
            </span>
            <p className="mt-1 font-mono text-base font-bold text-teal-300">
              {energy.monthly_energy_mwh != null
                ? `${energy.monthly_energy_mwh.toFixed(1)} MWh`
                : 'Unavailable'}
            </p>
            <p className="mt-1 text-[10.5px] leading-tight text-slate-400">
              {energy.monthly_energy_mwh != null
                ? `Calculated via: ${energy.method}`
                : 'Requires monthly energy input OR (monthly production × specific energy consumption).'}
            </p>
          </div>

          {/* Card 2: Avg Operating Power */}
          <div className="rounded-xl bg-slate-950/60 p-3.5 border border-slate-800/70">
            <span className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
              <Activity className="h-3.5 w-3.5 text-cyan-400" />
              Avg Operating Power
            </span>
            <p className="mt-1 font-mono text-base font-bold text-cyan-300">
              {energy.average_operating_power_mw != null
                ? `${energy.average_operating_power_mw.toFixed(3)} MW`
                : 'Unavailable'}
            </p>
            <p className="mt-1 text-[10.5px] leading-tight text-slate-400">
              {energy.average_operating_power_mw != null
                ? `Derived from ${monthlyHours ?? 'stated'} monthly operating hours`
                : 'Requires operating hours/day × operating days/month to calculate operating hours.'}
            </p>
          </div>

          {/* Card 3: Peak Demand */}
          <div className="rounded-xl bg-slate-950/60 p-3.5 border border-slate-800/70">
            <span className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
              <Cpu className="h-3.5 w-3.5 text-indigo-400" />
              Peak Demand
            </span>
            <p className="mt-1 font-mono text-base font-bold text-indigo-300">
              {energy.peak_demand_mw != null
                ? `${energy.peak_demand_mw.toFixed(2)} MW`
                : 'Unknown'}
            </p>
            <p className="mt-1 text-[10.5px] leading-tight text-slate-400">
              {energy.peak_demand_mw != null
                ? `Supplied peak load (${energy.peak.input_value ?? ''} ${energy.peak.input_unit ?? ''})`
                : 'Requires measured interval peak demand or sanctioned contract load. Not inferred from average power.'}
            </p>
          </div>

          {/* Card 4: Nearest Substation */}
          <div className="rounded-xl bg-slate-950/60 p-3.5 border border-slate-800/70">
            <span className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
              <Compass className="h-3.5 w-3.5 text-amber-400" />
              Nearest Substation
            </span>
            <p className="mt-1 font-mono text-base font-bold text-amber-300">{nearestKm}</p>
            <p className="mt-1 text-[10.5px] leading-tight text-slate-400">
              Straight-line geodesic distance. Does not establish electrical connectivity or spare capacity.
            </p>
          </div>
        </div>
      </header>

      {/* Main Status Category Callout */}
      <StatusBanner
        tone={screening.category_label.toLowerCase().includes('positive') ? 'ok' : 'warn'}
        title={screening.category_label}
      >
        {screening.disclaimer}
      </StatusBanner>

      {/* Tab Controls with Icons */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
        <button
          onClick={() => setTab('summary')}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors ${
            tab === 'summary'
              ? 'border border-teal-500/30 bg-teal-500/15 text-teal-300'
              : 'bg-slate-900/60 text-slate-400 hover:bg-slate-800 hover:text-white'
          }`}
          type="button"
        >
          <ShieldCheck className="h-4 w-4" />
          <span>Screening Rules & Summary</span>
        </button>

        <button
          onClick={() => setTab('map')}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors ${
            tab === 'map'
              ? 'border border-teal-500/30 bg-teal-500/15 text-teal-300'
              : 'bg-slate-900/60 text-slate-400 hover:bg-slate-800 hover:text-white'
          }`}
          type="button"
        >
          <MapPin className="h-4 w-4" />
          <span>Infrastructure Map ({data.infrastructure.features.length})</span>
        </button>

        <button
          onClick={() => setTab('energy')}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors ${
            tab === 'energy'
              ? 'border border-teal-500/30 bg-teal-500/15 text-teal-300'
              : 'bg-slate-900/60 text-slate-400 hover:bg-slate-800 hover:text-white'
          }`}
          type="button"
        >
          <Zap className="h-4 w-4" />
          <span>Energy Formula Audit</span>
        </button>

        <button
          onClick={() => setTab('report')}
          className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors ${
            tab === 'report'
              ? 'border border-teal-500/30 bg-teal-500/15 text-teal-300'
              : 'bg-slate-900/60 text-slate-400 hover:bg-slate-800 hover:text-white'
          }`}
          type="button"
        >
          <FileText className="h-4 w-4" />
          <span>JSON Audit Report</span>
        </button>
      </div>

      {tab === 'summary' ? <Summary data={data} /> : null}

      {tab === 'map' ? (
        <div className="space-y-4">
          {!data.infrastructure.available ? (
            <StatusBanner tone="warn" title="Mapped infrastructure unavailable">
              {data.infrastructure.error ?? 'No features returned. Nothing was invented to fill the map.'}
            </StatusBanner>
          ) : (
            <StatusBanner
              tone="info"
              title={`${data.infrastructure.features.length} mapped OpenStreetMap power features in radius`}
            >
              {data.infrastructure.license_attribution}
            </StatusBanner>
          )}

          <FacilityMap
            latitude={data.facility.latitude}
            longitude={data.facility.longitude}
            features={data.infrastructure.features}
            heightClass="h-[500px]"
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
  const f = data.facility
  const e = data.energy
  const nearestFeature = data.infrastructure.features[0]
  const nearestKm =
    nearestFeature?.distance_m != null
      ? `${(nearestFeature.distance_m / 1000).toFixed(2)} km`
      : 'None in perimeter'

  const powerForGuideline = e.peak_demand_mw ?? e.average_operating_power_mw
  const ceaGuideline = getCeaVoltageGuideline(powerForGuideline)

  return (
    <div className="space-y-6">
      {/* Primary Engineering Guardrail Alert */}
      <div className="rounded-2xl border border-amber-900/60 bg-amber-950/30 p-5 text-xs leading-relaxed text-amber-200">
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-sm text-amber-300">
              Engineering Boundary Guardrail & Assessment Basis:
            </p>
            <p className="mt-1 text-slate-300 leading-relaxed">{s.category_reason}</p>
            <p className="mt-1.5 font-mono text-amber-300/90">{s.site_specific_capacity.message}</p>
            <p className="mt-1 text-slate-400 font-mono text-[11px]">{s.distance_type_note}</p>
          </div>
        </div>
      </div>

      {/* 4 Core Feasibility Pillars */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Pillar 1: Verified Inputs & Supported Findings */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            1. Verified Inputs & Supported Findings
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Data points verified directly from submitted facility profile or authoritative external records:
          </p>

          <div className="space-y-2 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <span className="text-slate-400 font-medium">Facility Profile:</span>
              <p className="mt-1 text-slate-200 font-semibold">{f.name}</p>
              <p className="text-slate-400">
                Sector: <span className="text-teal-300">{f.industrial_sector ?? f.facility_type}</span> • Location: {f.city ? `${f.city}, ` : ''}{f.state ?? 'State unspecified'} ({f.latitude.toFixed(4)}°N, {f.longitude.toFixed(4)}°E)
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <span className="text-slate-400 font-medium">Operating Schedule Inputs:</span>
              <div className="mt-1 grid grid-cols-2 gap-2 text-slate-300">
                <div>
                  <span className="text-slate-500">Operating Hours: </span>
                  <span className="font-mono text-slate-200">
                    {f.operating_hours_per_day ? `${f.operating_hours_per_day} hrs/day` : 'Not provided'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">Operating Days: </span>
                  <span className="font-mono text-slate-200">
                    {f.operating_days_per_month ? `${f.operating_days_per_month} days/mo` : 'Not provided'}
                  </span>
                </div>
                <div className="col-span-2">
                  <span className="text-slate-500">Monthly Production: </span>
                  <span className="font-mono text-slate-200">
                    {f.production_quantity
                      ? `${f.production_quantity.toLocaleString()} ${f.production_unit ?? 'units'}/month`
                      : 'Not provided'}
                  </span>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <span className="text-slate-400 font-medium">Energy Input Basis:</span>
              <p className="mt-1 text-slate-300">
                {f.known_monthly_energy
                  ? `Direct user-provided consumption: ${f.known_monthly_energy} ${f.known_monthly_energy_unit ?? 'MWh'}`
                  : f.user_sec_value
                    ? `Specific energy consumption: ${f.user_sec_value} (${f.user_sec_basis ?? 'User SEC'})`
                    : 'No direct monthly energy consumption or SEC value provided'}
              </p>
              <p className="mt-0.5 text-slate-400 text-[11px]">
                Mapped Assets in Radius: <span className="font-mono text-teal-300">{data.infrastructure.features.length}</span> recorded power assets via OpenStreetMap.
              </p>
            </div>
          </div>
        </div>

        {/* Pillar 2: Preliminary Engineering & Geographic Indicators */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <Compass className="h-4 w-4 text-teal-400" />
            2. Preliminary Geographic & Engineering Indicators
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Indicative engineering signals derived from spatial proximity and preliminary load estimation:
          </p>

          <div className="space-y-2 text-xs">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between">
                <span className="text-slate-400 font-medium">Nearest Substation Distance:</span>
                <span className="font-mono font-bold text-amber-300">{nearestKm}</span>
              </div>
              <p className="mt-1 text-slate-400 text-[11px]">
                Asset: {nearestFeature?.name ?? 'Unnamed mapped substation'} ({nearestFeature?.voltage_raw ?? 'Voltage unspecified'}).
                Straight-line geodesic distance; physical route length will exceed this.
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between">
                <span className="text-slate-400 font-medium">Preliminary Supply Voltage Bracket:</span>
                <span className="rounded bg-teal-500/20 px-2 py-0.5 font-semibold text-teal-300 text-[11px]">
                  {ceaGuideline.label}
                </span>
              </div>
              <p className="mt-1 font-semibold text-slate-200">{ceaGuideline.voltage}</p>
              <p className="mt-0.5 text-slate-400 text-[11px]">{ceaGuideline.note}</p>
            </div>

            {s.positive_indicators.length > 0 && (
              <div className="rounded-xl border border-emerald-900/40 bg-emerald-950/20 p-3">
                <span className="font-semibold text-emerald-400 text-[11px] uppercase tracking-wider">
                  Supported Positive Indicators ({s.positive_indicators.length}):
                </span>
                <ul className="mt-1.5 space-y-1 text-slate-300">
                  {s.positive_indicators.map((ind, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <span className="text-emerald-400">✔</span>
                      <span>{ind}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>

        {/* Pillar 3: Missing Critical Information */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <AlertTriangle className="h-4 w-4 text-amber-400" />
            3. Missing Critical Information
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Essential engineering data not yet established that is strictly required before connection feasibility can be determined:
          </p>

          <ul className="space-y-2 text-xs">
            {s.missing_information.map((item, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded-xl border border-amber-900/40 bg-amber-950/20 p-3 text-slate-300"
              >
                <span className="text-amber-400 font-bold shrink-0">⚠</span>
                <span>{item}</span>
              </li>
            ))}

            <li className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-slate-300">
              <span className="text-slate-400 font-bold shrink-0">•</span>
              <span>
                <strong>Substation Spare Capacity & Fault Level:</strong> OpenStreetMap records physical existence only. Actual MVA transformer headroom and bus short-circuit capacity (kA) must be verified with the utility.
              </span>
            </li>

            <li className="flex items-start gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-slate-300">
              <span className="text-slate-400 font-bold shrink-0">•</span>
              <span>
                <strong>Right-of-Way & Route Alignment:</strong> Physical distribution line routing requires ground-truth corridor inspection across roads, railways, and private parcels.
              </span>
            </li>
          </ul>
        </div>

        {/* Pillar 4: Actionable Recommended Next Steps */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-teal-400" />
            4. Recommended Next Engineering Steps
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Sequence of technical and administrative actions required to advance site feasibility:
          </p>

          <ul className="space-y-2 text-xs text-slate-300">
            {s.recommended_next_steps.map((step, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2.5 rounded-xl border border-slate-800/80 bg-slate-950/60 p-3"
              >
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-teal-500/20 text-teal-300 font-mono text-[10px] font-bold">
                  {idx + 1}
                </span>
                <span className="leading-relaxed">{step}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Engineering Subsystem Feasibility Modules (Step 4 Integration) */}
      <div className="space-y-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
          <Layers className="h-4 w-4 text-teal-400" />
          Preliminary Subsystem Feasibility & Capabilities
        </h3>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {/* Subsystem 1: Grid Interconnection */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-white">
                <Compass className="h-4 w-4 text-amber-400" />
                Grid Interconnection
              </span>
              <span className="rounded bg-amber-500/10 border border-amber-500/30 px-1.5 py-0.5 text-[10px] text-amber-300">
                Provisional
              </span>
            </div>
            <p className="text-xs text-slate-300">
              Nearest mapped substation at <strong className="text-amber-300">{nearestKm}</strong> straight-line.
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Standard CEA Interconnection Guideline: <strong className="text-slate-200">{ceaGuideline.label}</strong>. Requires DISCOM load sanction and feeder allocation.
            </p>
          </div>

          {/* Subsystem 2: Transformer Sizing */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-white">
                <Cpu className="h-4 w-4 text-indigo-400" />
                Transformer Sizing
              </span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                {e.peak_demand_mw ? 'Calculated' : 'Unavailable'}
              </span>
            </div>
            <p className="text-xs text-slate-300">
              {e.peak_demand_mw
                ? `Provisional Sizing: ~${((e.peak_demand_mw * 1000) / 0.85).toFixed(0)} kVA (at 0.85 PF baseline)`
                : 'Transformer rating requires measured peak demand'}
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Final transformer rating depends on inductive motor starting inrush currents and utility standard sizes (e.g. 500 kVA, 1000 kVA, 1600 kVA).
            </p>
          </div>

          {/* Subsystem 3: Electricity Cost & Tariff */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-white">
                <Scale className="h-4 w-4 text-emerald-400" />
                Electricity Tariff & Cost
              </span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                Tariff Order Required
              </span>
            </div>
            <p className="text-xs text-slate-300">
              {e.monthly_energy_mwh != null
                ? `Energy baseline: ${e.monthly_energy_mwh.toFixed(1)} MWh/month`
                : 'Awaiting energy consumption estimate'}
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Industrial tariff schedules (HT-1 / HT-2) require current state ERC tariff orders, two-part demand charges, and ToD peak rates. Not fabricated.
            </p>
          </div>

          {/* Subsystem 4: Solar & Sustainability */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-white">
                <Sun className="h-4 w-4 text-teal-400" />
                Rooftop Solar Potential
              </span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                Survey Required
              </span>
            </div>
            <p className="text-xs text-slate-300">
              Requires structural roof survey & shadow-free area (m²)
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Industrial rooftops typically offset 15–25% of daytime baseload subject to GHI solar irradiance and net/gross-metering regulations.
            </p>
          </div>
        </div>
      </div>

      {/* Regional Grid Context & Regulatory Intelligence Roadmap */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
          <h4 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Activity className="h-4 w-4 text-teal-400" />
            Regional Grid Context (POSOCO / NLDC)
          </h4>
          <p className="text-xs text-slate-300 leading-relaxed">
            The national grid operates within the IEGC statutory frequency band (49.90 Hz – 50.05 Hz).
            Regional grid telemetry reflects national generation-demand equilibrium.
          </p>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
            <span className="font-semibold text-slate-300">Engineering Distinction:</span> Macro-level regional grid stability is not a substitute for local distribution feeder spare capacity or thermal line ratings.
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
          <h4 className="flex items-center gap-2 text-sm font-semibold text-white">
            <FileText className="h-4 w-4 text-teal-400" />
            Regulatory Intelligence Status (Roadmap)
          </h4>
          <p className="text-xs text-slate-300 leading-relaxed">
            Automated analysis of CEA Grid Connectivity Regulations, State ERC Open Access Rules, and Power Purchase Agreement (PPA) terms is part of the Phase 2 regulatory RAG pipeline.
          </p>
          <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs text-slate-400">
            <span className="font-semibold text-slate-300">Integrity Standard:</span> No automated legal clearance or statutory environmental clearance is claimed without verified regulatory filing artifacts.
          </div>
        </div>
      </div>

      {/* Evaluated Screening Rules Audit */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <h3 className="flex items-center gap-2 text-base font-semibold text-white">
          <HelpCircle className="h-4 w-4 text-teal-400" />
          Evaluated Screening Rules ({s.rules.length})
        </h3>
        <p className="text-xs text-slate-400">
          Rules are evaluated deterministically. Missing data or incomplete API responses do not pass a rule.
        </p>

        <div className="grid gap-3 sm:grid-cols-2">
          {s.rules.map((rule) => {
            const statusUpper = rule.status.toUpperCase()
            const isPass =
              statusUpper.includes('PASS') ||
              statusUpper.includes('ALIGNED') ||
              statusUpper.includes('COMPATIBLE')
            const isFail = statusUpper.includes('FAIL') || statusUpper.includes('EXCEEDED')
            const badgeClass = isPass
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
              : isFail
                ? 'border-red-500/30 bg-red-500/10 text-red-300'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-300'

            return (
              <div key={rule.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-xs text-slate-200">{rule.title}</span>
                    <span className={`rounded px-2 py-0.5 text-[10px] font-semibold border ${badgeClass}`}>
                      {rule.status}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">{rule.summary}</p>
                </div>
                {rule.missing && (
                  <p className="mt-2 text-[11px] text-amber-400/90 font-mono border-t border-slate-800/80 pt-1.5">
                    Missing: {rule.missing}
                  </p>
                )}
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}

function FeatureTable({ features }: { features: InfraFeature[] }) {
  if (!features.length) {
    return <p className="text-sm text-slate-400">No mapped electricity features recorded in the perimeter.</p>
  }
  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/50">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
          <tr>
            <th className="p-3">Feature Name</th>
            <th className="p-3">Infrastructure Type</th>
            <th className="p-3">Voltage</th>
            <th className="p-3">Distance (Geodesic)</th>
            <th className="p-3">Status</th>
            <th className="p-3">OSM Identifier</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/80">
          {features.map((f) => (
            <tr key={`${f.osm_type}-${f.osm_id}`} className="hover:bg-slate-800/40">
              <td className="p-3 font-medium text-white">{f.name ?? 'Unnamed mapped asset'}</td>
              <td className="p-3 text-slate-300 font-mono">
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px]">
                  {f.power_tag ?? 'unspecified'}
                </span>
              </td>
              <td className="p-3 text-slate-300">
                {f.voltage_kv && f.voltage_kv.length > 0
                  ? `${f.voltage_kv.join(', ')} kV`
                  : f.voltage_raw ?? 'Unspecified'}
              </td>
              <td className="p-3 text-teal-300 font-mono">
                {f.distance_m != null ? `${(f.distance_m / 1000).toFixed(2)} km` : '—'}
              </td>
              <td className="p-3">
                <span className="rounded bg-amber-500/10 border border-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                  Mapped • Unverified
                </span>
              </td>
              <td className="p-3 text-slate-400 font-mono">
                <a
                  href={`https://www.openstreetmap.org/${f.osm_type}/${f.osm_id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1 text-teal-400 hover:text-teal-300"
                >
                  <span>{f.osm_type}/{f.osm_id}</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function EnergyPanel({ energy }: { energy: Assessment['energy'] }) {
  const intermediate = (energy.intermediate_values ?? {}) as Record<string, unknown>
  const monthlyHours =
    typeof intermediate.monthly_operating_hours === 'number'
      ? intermediate.monthly_operating_hours
      : null
  const annualEnergy =
    typeof intermediate.annual_energy_mwh === 'number'
      ? intermediate.annual_energy_mwh
      : null

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <Zap className="h-4 w-4 text-teal-400" />
            Deterministic Energy Calculation Audit Trail
          </h3>
          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs text-teal-300">
            Method: {energy.method}
          </span>
        </div>

        <p className="text-xs text-slate-400">
          Derived strictly through deterministic equations without neural network estimation.
        </p>

        {energy.formula && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 font-mono text-xs text-teal-300">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
              Active Calculation Equation:
            </div>
            {energy.formula}
          </div>
        )}

        {energy.explanation && (
          <p className="text-xs text-slate-300 leading-relaxed bg-slate-950/40 p-3 rounded-xl border border-slate-800">
            {energy.explanation}
          </p>
        )}

        {/* Audit Metric Cards */}
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <span className="text-xs text-slate-400">Monthly Operating Hours</span>
            <p className="mt-1 font-mono text-xl font-bold text-teal-300">
              {monthlyHours ?? 'Unavailable'} {monthlyHours ? 'hrs' : ''}
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              {monthlyHours
                ? 'From hours/day × days/month'
                : 'Requires operating hours/day and days/month inputs'}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <span className="text-xs text-slate-400">Annual Energy Demand</span>
            <p className="mt-1 font-mono text-xl font-bold text-cyan-300">
              {annualEnergy != null
                ? `${annualEnergy.toFixed(1)} MWh`
                : energy.monthly_energy_mwh != null
                  ? `${(energy.monthly_energy_mwh * 12).toFixed(1)} MWh`
                  : 'Unavailable'}
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              {annualEnergy != null || energy.monthly_energy_mwh != null
                ? 'Annualized 12-month baseline'
                : 'Requires monthly energy or production quantity with SEC'}
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
            <span className="text-xs text-slate-400">Average Operating Power</span>
            <p className="mt-1 font-mono text-xl font-bold text-indigo-300">
              {energy.average_operating_power_mw != null
                ? `${energy.average_operating_power_mw.toFixed(3)} MW`
                : 'Unavailable'}
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              {energy.average_operating_power_mw != null
                ? 'MWh / monthly operating hours'
                : 'Requires monthly energy and operating hours'}
            </p>
          </div>
        </div>

        {/* Why Peak Demand is not guessed */}
        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-1.5 text-xs">
          <div className="flex items-center gap-1.5 font-semibold text-slate-200">
            <Info className="h-4 w-4 text-teal-400" />
            <span>Peak Demand Determination Standard:</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            Peak demand is the maximum power (kVA / MW) recorded during standard 15-minute integration periods.
            In InfraSense AI, peak demand is <strong className="text-slate-200">never inferred from average operating power</strong> because industrial load factors vary widely (0.25 to 0.85). Inferring peak demand without interval load curves creates critical transformer undersizing and breaker-tripping hazards.
          </p>
          <p className="text-slate-300 font-mono text-[11px]">
            Peak Status: {energy.peak_demand_mw != null ? `${energy.peak_demand_mw.toFixed(2)} MW (Supplied)` : 'Unknown — Interval meter or sanctioned demand needed.'}
          </p>
        </div>

        {energy.assumptions?.length > 0 && (
          <div className="border-t border-slate-800/80 pt-4">
            <span className="text-xs font-semibold text-slate-300">Calculation Assumptions:</span>
            <ul className="mt-2 space-y-1 text-xs text-slate-400">
              {energy.assumptions.map((a, i) => (
                <li key={i}>• {a}</li>
              ))}
            </ul>
          </div>
        )}

        {energy.limitations?.length > 0 && (
          <div className="border-t border-slate-800/80 pt-4">
            <span className="text-xs font-semibold text-amber-400">Engineering Limitations:</span>
            <ul className="mt-2 space-y-1 text-xs text-slate-400">
              {energy.limitations.map((l, i) => (
                <li key={i}>• {l}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

function ReportPanel({ id }: { id: string }) {
  const [report, setReport] = useState<any>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getReport(id)
      .then((res) => {
        setReport(res)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [id])

  if (loading) return <p className="text-xs text-slate-400">Generating report payload…</p>
  if (!report) return <p className="text-xs text-red-400">Report unavailable</p>

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-white">
          <FileText className="h-4 w-4 text-teal-400" />
          Machine-Readable JSON Audit Report
        </h3>
        <p className="mt-1 text-xs text-slate-400">
          Format: {report.report_format} • Standardized for audit compliance and deterministic reproducibility.
        </p>

        <pre className="mt-4 max-h-[500px] overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-teal-300">
          {JSON.stringify(report, null, 2)}
        </pre>
      </div>
    </div>
  )
}
