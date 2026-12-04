import { useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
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
  AlertTriangle,
  Check,
  X,
} from 'lucide-react'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { createAssessment, createFacility } from '../services/api'
import { checkLocationAdvisory } from '../services/geoAdvisory'
import { FACILITY_TYPES, PRODUCTION_UNITS, type AssessmentOptionalInputs, type FacilityPayload } from '../types'
import { buildAssessmentOptionalInputs, emptyFacility, validateFacilityForm, validateOptionalAssessmentForm } from '../validation'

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
  const [savedFacilityId, setSavedFacilityId] = useState<string | null>(null)
  const [pendingAssessmentInputs, setPendingAssessmentInputs] = useState<AssessmentOptionalInputs | undefined>(undefined)
  const [assessmentRetryAvailable, setAssessmentRetryAvailable] = useState(false)
  const submissionInProgress = useRef(false)
  const [proposedCoords, setProposedCoords] = useState<{ latitude: number; longitude: number } | null>(null)
  const [lineQuantity, setLineQuantity] = useState('')
  const [lineUnit, setLineUnit] = useState<'m' | 'km'>('km')
  const [lineRate, setLineRate] = useState('')
  const [lineRateUnit, setLineRateUnit] = useState<'m' | 'km'>('km')
  const [lineSource, setLineSource] = useState('')
  const [lineUrl, setLineUrl] = useState('')
  const [lineDate, setLineDate] = useState('')
  const [lineGeography, setLineGeography] = useState('')
  const [roofArea, setRoofArea] = useState('')
  const [capacityDensity, setCapacityDensity] = useState('')
  const [annualYield, setAnnualYield] = useState('')
  const [solarSource, setSolarSource] = useState('')
  const [solarUrl, setSolarUrl] = useState('')
  const [solarDate, setSolarDate] = useState('')
  const [solarGeography, setSolarGeography] = useState('')

  const advisory = useMemo(
    () => checkLocationAdvisory(form.latitude, form.longitude, form.state, form.city),
    [form.latitude, form.longitude, form.state, form.city],
  )

  const field = useMemo(
    () =>
      function update<K extends keyof FacilityPayload>(key: K, value: FacilityPayload[K]) {
        setForm((current) => ({ ...current, [key]: value }))
      },
    [],
  )

  const applyPreset = (preset: (typeof INDUSTRIAL_CORRIDOR_PRESETS)[0]) => {
    setProposedCoords(null)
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
    if (submissionInProgress.current || savedFacilityId) return
    const optionalValues = {
      lineQuantity, lineUnit, lineRate, lineRateUnit, lineSource, lineUrl, lineDate, lineGeography,
      roofArea, capacityDensity, annualYield, solarSource, solarUrl, solarDate, solarGeography,
    }
    const nextErrors = {
      ...validateFacilityForm(form),
      ...validateOptionalAssessmentForm(optionalValues),
    }
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length) return
    const optionalInputs = buildAssessmentOptionalInputs(optionalValues)
    setPendingAssessmentInputs(optionalInputs)
    submissionInProgress.current = true
    setBusy(true)
    setServerError(null)
    try {
      const cleaned = Object.fromEntries(
        Object.entries(form).filter(([, value]) => value !== '' && value !== undefined),
      ) as FacilityPayload
      const facility = await createFacility(cleaned)
      setSavedFacilityId(facility.id)
      try {
        const assessment = await createInitialAssessment(facility.id, optionalInputs)
        navigate(`/assessments/${assessment.id}`)
      } catch (err) {
        setAssessmentRetryAvailable(true)
        setServerError(`The facility was saved, but its initial assessment failed: ${errorMessage(err)}`)
      }
    } catch (err) {
      setServerError(errorMessage(err))
    } finally {
      setBusy(false)
      submissionInProgress.current = false
    }
  }

  async function retryInitialAssessment() {
    if (!savedFacilityId || submissionInProgress.current) return
    submissionInProgress.current = true
    setBusy(true)
    setServerError(null)
    try {
      const assessment = await createInitialAssessment(savedFacilityId, pendingAssessmentInputs)
      navigate(`/assessments/${assessment.id}`)
    } catch (err) {
      setServerError(`The facility was saved, but its initial assessment retry failed: ${errorMessage(err)}`)
    } finally {
      setBusy(false)
      submissionInProgress.current = false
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
        <StatusBanner tone="error" title={savedFacilityId ? 'Facility saved; initial assessment failed' : 'Could not complete assessment'}>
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
          <span className="text-[11px] text-slate-500">Starting location presets — confirm coordinates before assessment</span>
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
        <div className="space-y-4">
        <fieldset disabled={savedFacilityId !== null} className="min-w-0 space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5 shadow-sm">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Building2 className="h-4 w-4 text-teal-400" />
            A. Facility details & location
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

          <div className="grid gap-3 sm:grid-cols-[1fr_9rem]">
            <Field label="Building floor area (optional)" error={errors.area_value}>
              <input
                className="input"
                type="number"
                min="0"
                step="any"
                inputMode="decimal"
                aria-describedby="floor-area-help"
                value={form.area_value ?? ''}
                onChange={(e) => field('area_value', numberOrEmpty(e.target.value))}
                placeholder="e.g. 5,000"
              />
            </Field>
            <Field label="Floor-area unit" error={errors.area_unit}>
              <select
                className="input"
                aria-label="Floor-area unit"
                value={form.area_unit ?? ''}
                onChange={(e) => field('area_unit', (e.target.value || undefined) as FacilityPayload['area_unit'])}
              >
                <option value="">Select unit</option>
                <option value="sqm">m²</option>
                <option value="sqft">ft²</option>
              </select>
            </Field>
          </div>
          <p id="floor-area-help" className="-mt-3 text-[11px] text-slate-400">
            Building floor area supports the ML forecast; it is not usable rooftop area. Forecasts are available only for supported facility categories and training-area ranges.
          </p>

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
                onChange={(e) => {
                  setProposedCoords(null)
                  field('latitude', Number(e.target.value))
                }}
              />
            </Field>
            <Field label="Longitude *" error={errors.longitude}>
              <input
                className="input font-mono"
                type="number"
                step="any"
                value={form.longitude}
                onChange={(e) => {
                  setProposedCoords(null)
                  field('longitude', Number(e.target.value))
                }}
              />
            </Field>
          </div>

          {/* Location Consistency Advisory (Non-blocking) */}
          {advisory.warning && (
            <div
              data-testid="location-advisory-banner"
              className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-xs text-amber-200"
            >
              <div className="flex items-center gap-1.5 font-semibold text-amber-300">
                <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                <span>Location Consistency Advisory</span>
              </div>
              <p className="mt-1 text-slate-200">{advisory.advisoryMessage}</p>
              <p className="mt-1.5 text-[11px] text-amber-300/80 italic">{advisory.disclaimer}</p>
            </div>
          )}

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
              <div className="grid grid-cols-[1fr_7rem] gap-3">
                <Field label="Peak power" error={errors.known_peak_power}>
                  <input
                    className="input"
                    type="number"
                    step="any"
                    placeholder="e.g. 1.2"
                    value={form.known_peak_power ?? ''}
                    onChange={(e) => {
                      const value = numberOrEmpty(e.target.value)
                      field('known_peak_power', value)
                      if (value != null && !form.known_peak_power_unit) {
                        field('known_peak_power_unit', 'MW')
                      }
                    }}
                  />
                </Field>
                <Field label="Unit">
                  <select
                    className="input"
                    aria-label="Peak power unit"
                    value={form.known_peak_power_unit ?? 'MW'}
                    onChange={(e) => field('known_peak_power_unit', e.target.value as FacilityPayload['known_peak_power_unit'])}
                  >
                    <option value="MW">MW</option>
                    <option value="kW">kW</option>
                  </select>
                </Field>
              </div>
            </div>
          </div>

          <section className="space-y-3 border-t border-slate-800/80 pt-4" aria-labelledby="cost-assumptions-heading">
            <div>
              <h2 id="cost-assumptions-heading" className="text-sm font-semibold text-white">B. Optional infrastructure cost assumptions</h2>
              <p className="mt-1 text-[11px] text-slate-400">Enter both a user-verified route length and a user-assumed line rate. Blank values stay unavailable; missing rates are never treated as zero.</p>
              <p className="mt-1 text-[11px] text-amber-300">The application does not verify the route or rate. OSM proximity is not a construction route length.</p>
            </div>
            <div className="grid gap-3 sm:grid-cols-[1fr_7rem]">
              <Field label="User-verified route length (optional)" error={errors.lineQuantity}>
                <input className="input" type="number" min="0" step="any" inputMode="decimal" value={lineQuantity} onChange={(e) => setLineQuantity(e.target.value)} placeholder="e.g. 2.5" />
              </Field>
              <Field label="Route unit">
                <select className="input" aria-label="Route-length unit" value={lineUnit} onChange={(e) => setLineUnit(e.target.value as 'm' | 'km')}>
                  <option value="km">km</option><option value="m">m</option>
                </select>
              </Field>
            </div>
            <div className="grid gap-3 sm:grid-cols-[1fr_7rem]">
              <Field label="User-assumed line-extension rate (optional)" error={errors.lineRate}>
                <input className="input" type="number" min="0" step="any" inputMode="decimal" value={lineRate} onChange={(e) => setLineRate(e.target.value)} placeholder="Rate in INR per selected rate unit" />
              </Field>
              <Field label="Rate unit">
                <select className="input" aria-label="Rate denominator unit" value={lineRateUnit} onChange={(e) => setLineRateUnit(e.target.value as 'm' | 'km')}>
                  <option value="km">INR/km</option><option value="m">INR/m</option>
                </select>
              </Field>
            </div>
            <p className="text-[11px] text-slate-400">Metres and kilometres are converted explicitly by the assessment service. The rate is always classified as a user assumption.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Assumption/source note"><input className="input" value={lineSource} onChange={(e) => setLineSource(e.target.value)} placeholder="Optional description; otherwise labeled as user-provided" /></Field>
              <Field label="Source URL (optional)"><input className="input" value={lineUrl} onChange={(e) => setLineUrl(e.target.value)} placeholder="Reference for your assumption, if available" /></Field>
              <Field label="Rate date / price vintage (optional)"><input className="input" value={lineDate} onChange={(e) => setLineDate(e.target.value)} /></Field>
              <Field label="Geographic applicability (optional)"><input className="input" value={lineGeography} onChange={(e) => setLineGeography(e.target.value)} placeholder="State / voltage / project conditions" /></Field>
            </div>
          </section>

          <section className="space-y-3 border-t border-slate-800/80 pt-4" aria-labelledby="solar-assumptions-heading">
            <div>
              <h2 id="solar-assumptions-heading" className="text-sm font-semibold text-white">C. Optional rooftop solar assumptions</h2>
              <p className="mt-1 text-[11px] text-slate-400">Usable rooftop area is separate from building floor area. Enter only known site values; no roof availability, density, or solar yield is assumed.</p>
            </div>
            <Field label="Usable rooftop area (m², optional)" error={errors.roofArea}>
              <input className="input" type="number" min="0" step="any" inputMode="decimal" value={roofArea} onChange={(e) => setRoofArea(e.target.value)} placeholder="e.g. 500" />
            </Field>
            <Field label="Capacity density (kWp/m², optional)" error={errors.capacityDensity}>
              <input className="input" type="number" min="0" max="1" step="any" inputMode="decimal" value={capacityDensity} onChange={(e) => setCapacityDensity(e.target.value)} placeholder="Enter an explicit design assumption" />
            </Field>
            <Field label="Annual solar yield (kWh/kWp/year, optional)" error={errors.annualYield}>
              <input className="input" type="number" min="0" max="8760" step="any" inputMode="decimal" value={annualYield} onChange={(e) => setAnnualYield(e.target.value)} placeholder="Enter a sourced value or explicit assumption" />
            </Field>
            <p className="text-[11px] text-slate-400">Yield requires usable rooftop area and capacity density. If no source is entered, the saved result labels the yield as a user-provided illustrative assumption.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Solar resource source / assumption"><input className="input" value={solarSource} onChange={(e) => setSolarSource(e.target.value)} placeholder="Optional; blank yield source is labeled as user assumption" /></Field>
              <Field label="Source URL (optional)"><input className="input" value={solarUrl} onChange={(e) => setSolarUrl(e.target.value)} /></Field>
              <Field label="Source date / vintage (optional)"><input className="input" value={solarDate} onChange={(e) => setSolarDate(e.target.value)} /></Field>
              <Field label="Geographic applicability (optional)"><input className="input" value={solarGeography} onChange={(e) => setSolarGeography(e.target.value)} placeholder="Point / district / state coverage" /></Field>
            </div>
          </section>

          <div className="pt-2">
            <button
              type="submit"
              disabled={busy || savedFacilityId !== null}
              className="btn flex w-full items-center justify-center gap-2 py-3 text-sm font-semibold"
            >
              <span>{busy ? 'Running Deterministic Assessment…' : savedFacilityId ? 'Facility saved' : 'Save Facility & Run Assessment'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </fieldset>

        {savedFacilityId && assessmentRetryAvailable ? (
          <div className="rounded-2xl border border-amber-500/40 bg-slate-900/70 p-4 shadow-sm">
            <p className="text-sm font-semibold text-white">Facility saved</p>
            <p className="mt-1 text-xs text-slate-300">The facility record is retained as {savedFacilityId}. Your submitted assumptions remain visible and are locked so a retry uses the same inputs.</p>
            <button
              type="button"
              className="btn mt-3 inline-flex items-center gap-2"
              onClick={retryInitialAssessment}
              disabled={busy}
            >
              <ArrowRight className="h-4 w-4" />
              <span>{busy ? 'Retrying Initial Assessment…' : 'Retry Initial Assessment'}</span>
            </button>
          </div>
        ) : null}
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

            {/* Map-Click Overwrite Protection Confirmation Panel */}
            {proposedCoords && (
              <div
                data-testid="map-confirmation-panel"
                className="mb-3 rounded-xl border border-amber-500/60 bg-slate-900/95 p-3.5 shadow-xl text-xs space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 font-semibold text-amber-300">
                    <MapPin className="h-4 w-4 text-amber-400" />
                    Proposed Map Coordinates Selected
                  </span>
                  <span className="rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[11px] text-amber-300">
                    Confirmation Required
                  </span>
                </div>
                <p className="text-slate-300">
                  You clicked the map. Confirm below to apply these coordinates or cancel to preserve manual inputs.
                </p>
                <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-950/80 p-2.5 border border-slate-800">
                  <div>
                    <span className="text-[10px] text-slate-400 uppercase tracking-wider block font-medium">
                      Current Coordinates
                    </span>
                    <span className="font-mono text-slate-300 text-[11px]">
                      {form.latitude.toFixed(6)}°N, {form.longitude.toFixed(6)}°E
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] text-amber-400 uppercase tracking-wider block font-medium">
                      Proposed Map Selection
                    </span>
                    <span className="font-mono text-teal-300 text-[11px] font-bold">
                      {proposedCoords.latitude.toFixed(6)}°N, {proposedCoords.longitude.toFixed(6)}°E
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-2 pt-0.5">
                  <button
                    type="button"
                    onClick={() => {
                      field('latitude', proposedCoords.latitude)
                      field('longitude', proposedCoords.longitude)
                      setProposedCoords(null)
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-400"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>Apply Coordinates</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setProposedCoords(null)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:bg-slate-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-slate-500"
                  >
                    <X className="h-3.5 w-3.5" />
                    <span>Cancel</span>
                  </button>
                </div>
                <p className="text-[11px] text-slate-400">
                  Manually entered coordinates are preserved until explicitly confirmed.
                </p>
              </div>
            )}

            <FacilityMap
              latitude={form.latitude}
              longitude={form.longitude}
              proposedLatitude={proposedCoords?.latitude}
              proposedLongitude={proposedCoords?.longitude}
              heightClass="h-[460px]"
              onSelectProposed={(lat, lon) => {
                setProposedCoords({
                  latitude: Number(lat.toFixed(6)),
                  longitude: Number(lon.toFixed(6)),
                })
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

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Request failed.'
}

function createInitialAssessment(facilityId: string, inputs: AssessmentOptionalInputs | undefined) {
  return inputs
    ? createAssessment(facilityId, undefined, inputs)
    : createAssessment(facilityId)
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
