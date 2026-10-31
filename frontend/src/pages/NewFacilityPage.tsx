import { useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Building2,
  MapPin,
  Sparkles,
  Compass,
  ArrowRight,
  Info,
  Clock,
  Zap,
} from 'lucide-react'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { createAssessment, createFacility } from '../services/api'
import { FACILITY_TYPES, PRODUCTION_UNITS, type FacilityPayload } from '../types'
import { emptyFacility, validateFacilityForm } from '../validation'

function numberOrEmpty(raw: string): number | undefined {
  if (raw.trim() === '') return undefined
  const n = Number(raw)
  return Number.isFinite(n) ? n : Number.NaN
}

const INDUSTRIAL_CORRIDOR_PRESETS = [
  {
    name: 'NCR / Okhla Industrial Area',
    state: 'Delhi',
    city: 'South Delhi',
    lat: 28.528,
    lon: 77.279,
    type: 'manufacturing' as const,
    sector: 'Light Engineering & Fabrication',
  },
  {
    name: 'Pune / Chakan MIDC Corridor',
    state: 'Maharashtra',
    city: 'Pune',
    lat: 18.756,
    lon: 73.854,
    type: 'manufacturing' as const,
    sector: 'Automotive Components',
  },
  {
    name: 'Gujarat / Sanand Industrial Zone',
    state: 'Gujarat',
    city: 'Ahmedabad',
    lat: 22.986,
    lon: 72.378,
    type: 'manufacturing' as const,
    sector: 'Engineering & Heavy Machinery',
  },
  {
    name: 'Bangalore / Peenya Industrial Estate',
    state: 'Karnataka',
    city: 'Bangalore',
    lat: 13.028,
    lon: 77.518,
    type: 'pharmaceutical' as const,
    sector: 'Formulation & Precision Fabrication',
  },
  {
    name: 'Chennai / Sriperumbudur Corridor',
    state: 'Tamil Nadu',
    city: 'Kanchipuram',
    lat: 12.968,
    lon: 79.942,
    type: 'textile' as const,
    sector: 'Cotton Yarn & Textiles',
  },
]

export function NewFacilityPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState<FacilityPayload>(emptyFacility)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const field = useMemo(
    () =>
      function update<K extends keyof FacilityPayload>(key: K, value: FacilityPayload[K]) {
        setForm((current) => ({ ...current, [key]: value }))
      },
    [],
  )

  const applyPreset = (preset: (typeof INDUSTRIAL_CORRIDOR_PRESETS)[0]) => {
    setForm((current) => ({
      ...current,
      name: `${preset.name} Facility`,
      state: preset.state,
      city: preset.city,
      country: 'India',
      facility_type: preset.type,
      industrial_sector: preset.sector,
      latitude: preset.lat,
      longitude: preset.lon,
    }))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const nextErrors = validateFacilityForm(form)
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length) return
    setBusy(true)
    setServerError(null)
    try {
      const cleaned = Object.fromEntries(
        Object.entries(form).filter(([, value]) => value !== '' && value !== undefined),
      ) as FacilityPayload
      const facility = await createFacility(cleaned)
      const assessment = await createAssessment(facility.id)
      navigate(`/assessments/${assessment.id}`)
    } catch (err) {
      setServerError(err instanceof Error ? err.message : 'Request failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <Building2 className="h-6 w-6 text-teal-400" />
            <h1 className="text-2xl font-bold text-white sm:text-3xl">
              New Facility Feasibility Assessment
            </h1>
          </div>
          <p className="mt-1 text-xs text-slate-400 sm:text-sm">
            Specify enterprise operational scale and proposed coordinates to initiate deterministic screening.
          </p>
        </div>

        <div className="inline-flex items-center gap-1.5 self-start rounded-lg border border-teal-500/30 bg-teal-500/10 px-3 py-1.5 text-xs text-teal-300">
          <Info className="h-4 w-4 shrink-0" />
          <span>Click anywhere on the map to set coordinates</span>
        </div>
      </div>

      {serverError ? (
        <StatusBanner tone="error" title="Could not complete assessment">
          {serverError}
        </StatusBanner>
      ) : null}

      {/* Preset Quick Select from Starting Development */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="mb-2.5 flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
            <Sparkles className="h-4 w-4 text-amber-400" />
            Quick Industrial Corridor Presets
          </span>
          <span className="text-[11px] text-slate-500">Auto-fills verified coordinates & industrial sector</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {INDUSTRIAL_CORRIDOR_PRESETS.map((p) => (
            <button
              key={p.name}
              type="button"
              onClick={() => applyPreset(p)}
              className="rounded-lg border border-slate-700/80 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-300 transition-all hover:border-teal-500/50 hover:bg-slate-700 hover:text-white"
            >
              📍 {p.name}
            </button>
          ))}
        </div>
      </div>

      {/* Split-pane Form & Map */}
      <form onSubmit={onSubmit} className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]" noValidate>
        {/* Left Column: Form */}
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Building2 className="h-4 w-4 text-teal-400" />
            Facility Details & Location
          </h2>

          <Field label="Facility name *" error={errors.name}>
            <input
              className="input"
              placeholder="e.g. Okhla Precision Engineering Unit"
              value={form.name}
              onChange={(e) => field('name', e.target.value)}
              required
            />
          </Field>

          <Field label="Facility type *">
            <select
              className="input"
              value={form.facility_type}
              onChange={(e) => field('facility_type', e.target.value as FacilityPayload['facility_type'])}
            >
              {FACILITY_TYPES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="State / UT">
              <input
                className="input"
                placeholder="e.g. Delhi, Gujarat, Karnataka"
                value={form.state ?? ''}
                onChange={(e) => field('state', e.target.value)}
              />
            </Field>
            <Field label="City">
              <input
                className="input"
                placeholder="e.g. Ahmedabad, Pune"
                value={form.city ?? ''}
                onChange={(e) => field('city', e.target.value)}
              />
            </Field>
          </div>

          <Field label="Industrial sector (optional)">
            <input
              className="input"
              placeholder="e.g. Light Engineering, Automotive, Textile"
              value={form.industrial_sector ?? ''}
              onChange={(e) => field('industrial_sector', e.target.value)}
            />
          </Field>

          <Field label="Address (optional)">
            <input
              className="input"
              placeholder="Plot No., Industrial Estate, Street"
              value={form.address ?? ''}
              onChange={(e) => field('address', e.target.value)}
            />
          </Field>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Latitude *" error={errors.latitude}>
              <input
                className="input font-mono"
                type="number"
                step="any"
                value={form.latitude}
                onChange={(e) => field('latitude', Number(e.target.value))}
              />
            </Field>
            <Field label="Longitude *" error={errors.longitude}>
              <input
                className="input font-mono"
                type="number"
                step="any"
                value={form.longitude}
                onChange={(e) => field('longitude', Number(e.target.value))}
              />
            </Field>
          </div>

          {/* Operational Hours */}
          <div className="border-t border-slate-800/80 pt-4">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Clock className="h-4 w-4 text-cyan-400" />
              Operational Schedule (Optional)
            </h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <Field label="Operating hours / day" error={errors.operating_hours_per_day}>
                <input
                  className="input"
                  type="number"
                  step="any"
                  placeholder="e.g. 16"
                  value={form.operating_hours_per_day ?? ''}
                  onChange={(e) => field('operating_hours_per_day', numberOrEmpty(e.target.value))}
                />
              </Field>
              <Field label="Operating days / month" error={errors.operating_days_per_month}>
                <input
                  className="input"
                  type="number"
                  step="any"
                  placeholder="e.g. 26"
                  value={form.operating_days_per_month ?? ''}
                  onChange={(e) => field('operating_days_per_month', numberOrEmpty(e.target.value))}
                />
              </Field>
              <Field label="Monthly production" error={errors.production_quantity}>
                <input
                  className="input"
                  type="number"
                  step="any"
                  placeholder="e.g. 1000"
                  value={form.production_quantity ?? ''}
                  onChange={(e) => field('production_quantity', numberOrEmpty(e.target.value))}
                />
              </Field>
              <Field label="Production unit" error={errors.production_unit}>
                <select
                  className="input"
                  value={form.production_unit ?? ''}
                  onChange={(e) => field('production_unit', e.target.value || undefined)}
                >
                  <option value="">Not provided</option>
                  {PRODUCTION_UNITS.map((unit) => (
                    <option key={unit} value={unit}>
                      {unit}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          </div>

          {/* Energy Profiling */}
          <div className="border-t border-slate-800/80 pt-4">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Zap className="h-4 w-4 text-teal-400" />
              Known Energy Consumption (Optional)
            </h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <Field label="Monthly energy" error={errors.known_monthly_energy}>
                <input
                  className="input"
                  type="number"
                  step="any"
                  placeholder="e.g. 120"
                  value={form.known_monthly_energy ?? ''}
                  onChange={(e) => field('known_monthly_energy', numberOrEmpty(e.target.value))}
                />
              </Field>
              <Field label="Energy unit">
                <select
                  className="input"
                  value={form.known_monthly_energy_unit ?? ''}
                  onChange={(e) => field('known_monthly_energy_unit', e.target.value || undefined)}
                >
                  <option value="">Select unit</option>
                  <option value="MWh">MWh</option>
                  <option value="kWh">kWh</option>
                </select>
              </Field>
              <Field label="Peak power (MW)" error={errors.known_peak_power}>
                <input
                  className="input"
                  type="number"
                  step="any"
                  placeholder="e.g. 1.2"
                  value={form.known_peak_power ?? ''}
                  onChange={(e) => field('known_peak_power', numberOrEmpty(e.target.value))}
                />
              </Field>
            </div>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={busy}
              className="btn flex w-full items-center justify-center gap-2 py-3 text-sm font-semibold"
            >
              <span>{busy ? 'Running Deterministic Assessment…' : 'Save Facility & Run Assessment'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Right Column: Live Map Preview */}
        <div className="space-y-3">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                <Compass className="h-4 w-4 text-teal-400" />
                Live Geospatial Grid Preview
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-teal-300">
                {form.latitude.toFixed(4)}, {form.longitude.toFixed(4)}
              </span>
            </div>

            <FacilityMap
              latitude={form.latitude}
              longitude={form.longitude}
              heightClass="h-[460px]"
              onMove={(lat, lon) => {
                field('latitude', Number(lat.toFixed(6)))
                field('longitude', Number(lon.toFixed(6)))
              }}
            />

            <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
              <span className="flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5 text-teal-400" />
                Click map to reposition site pin
              </span>
              <span className="text-[11px] text-slate-500">
                OpenStreetMap tiles
              </span>
            </div>
          </div>
        </div>
      </form>
    </div>
  )
}

function Field({
  label,
  error,
  children,
}: {
  label: string
  error?: string
  children: ReactNode
}) {
  return (
    <label className="block text-xs font-medium text-slate-300">
      <div className="mb-1 flex items-center justify-between">
        <span>{label}</span>
        {error ? <span className="text-red-400">{error}</span> : null}
      </div>
      {children}
    </label>
  )
}
