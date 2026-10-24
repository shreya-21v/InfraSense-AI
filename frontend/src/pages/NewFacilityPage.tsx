import { useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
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
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <p className="text-xs tracking-[0.2em] text-teal-400 uppercase">Facility registration</p>
        <h2 className="mt-1 text-2xl font-semibold text-white">Proposed location</h2>
        <p className="mt-2 max-w-3xl text-sm text-slate-400">
          Only name, type, and coordinates are required. Energy fields are optional; if they are
          missing, the assessment will explain why an estimate cannot be made. Click the map to set
          latitude and longitude.
        </p>
      </header>

      {serverError ? <StatusBanner tone="error" title="Could not complete assessment" children={serverError} /> : null}

      <form onSubmit={onSubmit} className="grid gap-6 lg:grid-cols-[1.1fr_0.9fr]" noValidate>
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <Field label="Facility name" error={errors.name}>
            <input
              className="input"
              value={form.name}
              onChange={(e) => field('name', e.target.value)}
              required
            />
          </Field>
          <Field label="Facility type">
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
            <Field label="Country">
              <input className="input" value={form.country ?? ''} onChange={(e) => field('country', e.target.value)} />
            </Field>
            <Field label="State / UT">
              <input className="input" value={form.state ?? ''} onChange={(e) => field('state', e.target.value)} />
            </Field>
            <Field label="City">
              <input className="input" value={form.city ?? ''} onChange={(e) => field('city', e.target.value)} />
            </Field>
            <Field label="Industrial sector (optional)">
              <input
                className="input"
                value={form.industrial_sector ?? ''}
                onChange={(e) => field('industrial_sector', e.target.value)}
              />
            </Field>
          </div>
          <Field label="Address (optional)">
            <input className="input" value={form.address ?? ''} onChange={(e) => field('address', e.target.value)} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Latitude" error={errors.latitude}>
              <input
                className="input"
                type="number"
                step="any"
                value={form.latitude}
                onChange={(e) => field('latitude', Number(e.target.value))}
              />
            </Field>
            <Field label="Longitude" error={errors.longitude}>
              <input
                className="input"
                type="number"
                step="any"
                value={form.longitude}
                onChange={(e) => field('longitude', Number(e.target.value))}
              />
            </Field>
          </div>

          <h3 className="pt-2 text-sm font-semibold text-slate-200">Operations (optional)</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Operating hours / day" error={errors.operating_hours_per_day}>
              <input
                className="input"
                type="number"
                step="any"
                value={form.operating_hours_per_day ?? ''}
                onChange={(e) => field('operating_hours_per_day', numberOrEmpty(e.target.value))}
              />
            </Field>
            <Field label="Operating days / month" error={errors.operating_days_per_month}>
              <input
                className="input"
                type="number"
                step="any"
                value={form.operating_days_per_month ?? ''}
                onChange={(e) => field('operating_days_per_month', numberOrEmpty(e.target.value))}
              />
            </Field>
            <Field label="Monthly production" error={errors.production_quantity}>
              <input
                className="input"
                type="number"
                step="any"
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

          <h3 className="pt-2 text-sm font-semibold text-slate-200">Known energy (optional)</h3>
          <p className="text-xs text-slate-500">
            Mark measured vs estimated. The backend will not treat these as official utility figures.
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Monthly energy" error={errors.known_monthly_energy}>
              <input
                className="input"
                type="number"
                step="any"
                value={form.known_monthly_energy ?? ''}
                onChange={(e) => field('known_monthly_energy', numberOrEmpty(e.target.value))}
              />
            </Field>
            <Field label="Monthly energy unit">
              <select
                className="input"
                value={form.known_monthly_energy_unit ?? ''}
                onChange={(e) => field('known_monthly_energy_unit', e.target.value || undefined)}
              >
                <option value="">Select</option>
                <option value="kWh">kWh</option>
                <option value="MWh">MWh</option>
                <option value="GWh">GWh</option>
              </select>
            </Field>
            <Field label="Classification">
              <select
                className="input"
                value={form.monthly_energy_classification ?? ''}
                onChange={(e) => field('monthly_energy_classification', e.target.value || undefined)}
              >
                <option value="">Select</option>
                <option value="measured">Measured</option>
                <option value="estimated">Estimated</option>
                <option value="user_provided">User-provided</option>
              </select>
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Annual energy">
              <input
                className="input"
                type="number"
                step="any"
                value={form.known_annual_energy ?? ''}
                onChange={(e) => field('known_annual_energy', numberOrEmpty(e.target.value))}
              />
            </Field>
            <Field label="Annual energy unit">
              <select
                className="input"
                value={form.known_annual_energy_unit ?? ''}
                onChange={(e) => field('known_annual_energy_unit', e.target.value || undefined)}
              >
                <option value="">Select</option>
                <option value="kWh">kWh</option>
                <option value="MWh">MWh</option>
                <option value="GWh">GWh</option>
              </select>
            </Field>
            <Field label="Peak demand">
              <input
                className="input"
                type="number"
                step="any"
                value={form.known_peak_power ?? ''}
                onChange={(e) => field('known_peak_power', numberOrEmpty(e.target.value))}
              />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Peak unit">
              <select
                className="input"
                value={form.known_peak_power_unit ?? ''}
                onChange={(e) => field('known_peak_power_unit', e.target.value || undefined)}
              >
                <option value="">Select</option>
                <option value="kW">kW</option>
                <option value="MW">MW</option>
              </select>
            </Field>
            <Field label="User SEC value">
              <input
                className="input"
                type="number"
                step="any"
                value={form.user_sec_value ?? ''}
                onChange={(e) => field('user_sec_value', numberOrEmpty(e.target.value))}
              />
            </Field>
            <Field label="SEC basis">
              <select
                className="input"
                value={form.user_sec_basis ?? ''}
                onChange={(e) => field('user_sec_basis', e.target.value || undefined)}
              >
                <option value="">Select</option>
                <option value="per_unit">MWh (or kWh) per production unit</option>
                <option value="per_1000_units">per 1,000 production units</option>
              </select>
            </Field>
          </div>
          <Field label="SEC energy unit">
            <select
              className="input"
              value={form.user_sec_energy_unit ?? ''}
              onChange={(e) => field('user_sec_energy_unit', e.target.value || undefined)}
            >
              <option value="">Select</option>
              <option value="kWh">kWh</option>
              <option value="MWh">MWh</option>
            </select>
          </Field>
          <p className="text-xs text-amber-200/80">
            User SEC is labelled user-provided. Phase 1 has no official BEE/Zerowatt benchmark table loaded.
          </p>
          <button className="btn" type="submit" disabled={busy}>
            {busy ? 'Running assessment…' : 'Save facility and assess'}
          </button>
        </div>
        <div className="space-y-3">
          <FacilityMap
            latitude={form.latitude}
            longitude={form.longitude}
            onMove={(lat, lon) => {
              field('latitude', Number(lat.toFixed(6)))
              field('longitude', Number(lon.toFixed(6)))
            }}
          />
          <p className="text-xs text-slate-500">
            Click the map to move the proposed site. Coordinates are stored as latitude, then longitude.
          </p>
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
      {label}
      <div className="mt-1">{children}</div>
      {error ? <p className="mt-1 text-xs text-red-400">{error}</p> : null}
    </label>
  )
}
