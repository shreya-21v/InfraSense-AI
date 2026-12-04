import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Building2, ArrowRight, Play, History } from 'lucide-react'
import { StatusBanner } from '../components/StatusBanner'
import { PreliminaryScreeningDisclaimer, ScreeningCategoryBadge } from '../components/ScreeningClarity'
import { createAssessment, getFacility, listFacilityAssessments } from '../services/api'
import type { Assessment, Facility } from '../types'

export function FacilityPage() {
  const { facilityId } = useParams()
  const navigate = useNavigate()
  const [facility, setFacility] = useState<Facility | null>(null)
  const [assessments, setAssessments] = useState<Assessment[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [roofArea, setRoofArea] = useState('')
  const [capacityDensity, setCapacityDensity] = useState('')
  const [annualYield, setAnnualYield] = useState('')
  const [solarSource, setSolarSource] = useState('')
  const [solarUrl, setSolarUrl] = useState('')
  const [solarDate, setSolarDate] = useState('')
  const [solarGeography, setSolarGeography] = useState('')
  const [lineKm, setLineKm] = useState('')
  const [lineRate, setLineRate] = useState('')
  const [lineSource, setLineSource] = useState('')
  const [lineUrl, setLineUrl] = useState('')
  const [lineDate, setLineDate] = useState('')
  const [lineGeography, setLineGeography] = useState('')

  useEffect(() => {
    if (!facilityId) return
    Promise.all([getFacility(facilityId), listFacilityAssessments(facilityId)])
      .then(([f, a]) => {
        setFacility(f)
        setAssessments(a)
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Failed'))
  }, [facilityId])

  async function rerun() {
    if (!facilityId) return
    setBusy(true)
    try {
      const created = await createAssessment(facilityId, undefined, {
        infrastructure_cost: { rates: lineKm && lineRate ? [{
          component: 'line_extension', quantity: Number(lineKm), unit: 'km', rate_unit: 'km', rate_inr: Number(lineRate),
          rate_basis: 'user_assumption', source_name: lineSource || 'User-configured illustrative assumption',
          source_url: lineUrl || null, publication_or_effective_date: lineDate || null,
          geographic_applicability: lineGeography || 'User-configured; applicability not independently checked',
          scope_note: 'User-entered rate and route length; route length is not inferred from OSM proximity.',
        }] : [] },
        renewable_screen: {
          usable_rooftop_area_sqm: roofArea ? Number(roofArea) : null,
          capacity_density_kwp_per_sqm: capacityDensity ? Number(capacityDensity) : null,
          annual_yield_kwh_per_kwp: annualYield ? Number(annualYield) : null,
          solar_resource_source_name: solarSource || (annualYield ? 'User-provided illustrative yield assumption' : null), solar_resource_source_url: solarUrl || null,
          solar_resource_publication_date: solarDate || null,
          solar_resource_geographic_applicability: solarGeography || 'User-provided site assumption; verify source coverage',
          capacity_density_basis: 'User-provided design assumption; no default density applied.',
        },
      })
      navigate(`/assessments/${created.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed')
    } finally {
      setBusy(false)
    }
  }

  if (error) {
    return (
      <StatusBanner tone="error" title="Facility unavailable">
        {error}
      </StatusBanner>
    )
  }
  if (!facility) {
    return (
      <div className="flex items-center justify-center py-20 text-sm text-slate-400">
        <span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-teal-400 border-t-transparent" />
        Loading facility record…
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <div className="flex items-center gap-2">
              <Building2 className="h-5 w-5 text-teal-400" />
              <h1 className="text-2xl font-bold text-white">{facility.name}</h1>
            </div>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
              <span className="rounded bg-teal-500/10 px-2 py-0.5 text-teal-300 border border-teal-500/20 font-medium">
                {facility.facility_type}
              </span>
              <span>•</span>
              <span>{facility.industrial_sector ?? facility.facility_type}</span>
              <span>•</span>
              <span className="font-mono">
                {facility.latitude.toFixed(4)}°N, {facility.longitude.toFixed(4)}°E
              </span>
            </p>
          </div>

          <button
            className="btn inline-flex items-center gap-2 self-start"
            type="button"
            onClick={rerun}
            disabled={busy}
          >
            <Play className="h-4 w-4" />
            <span>{busy ? 'Running assessment…' : 'Run New Assessment'}</span>
          </button>
        </div>

        <details className="mt-5 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
          <summary className="cursor-pointer text-sm font-semibold text-teal-300">Optional cost and rooftop solar assumptions</summary>
          <p className="mt-2 text-xs text-slate-400">Blank fields remain unavailable. Enter site inputs and retain the source for each benchmark; the line length must be a user-verified route length.</p>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <div className="space-y-2"><h3 className="text-sm font-semibold text-white">Rooftop solar scenario</h3>
              <label className="block text-xs text-slate-300">Usable rooftop area (m²)<input className="form-input mt-1" type="number" min="0" value={roofArea} onChange={(e) => setRoofArea(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Capacity density (kWp/m²)<input className="form-input mt-1" type="number" min="0" step="any" value={capacityDensity} onChange={(e) => setCapacityDensity(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Annual yield (kWh/kWp/year)<input className="form-input mt-1" type="number" min="0" value={annualYield} onChange={(e) => setAnnualYield(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Solar resource source<input className="form-input mt-1" value={solarSource} onChange={(e) => setSolarSource(e.target.value)} placeholder="e.g. NIWE point resource lookup" /></label>
              <label className="block text-xs text-slate-300">Source URL<input className="form-input mt-1" value={solarUrl} onChange={(e) => setSolarUrl(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Source date / vintage<input className="form-input mt-1" value={solarDate} onChange={(e) => setSolarDate(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Source geographic scope<input className="form-input mt-1" value={solarGeography} onChange={(e) => setSolarGeography(e.target.value)} placeholder="Nearest point grid / district / state" /></label>
            </div>
            <div className="space-y-2"><h3 className="text-sm font-semibold text-white">Illustrative line extension cost</h3>
              <label className="block text-xs text-slate-300">Verified route length (km)<input className="form-input mt-1" type="number" min="0" step="any" value={lineKm} onChange={(e) => setLineKm(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">User-configured rate (INR/km)<input className="form-input mt-1" type="number" min="0" step="any" value={lineRate} onChange={(e) => setLineRate(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Rate source / assumption<input className="form-input mt-1" value={lineSource} onChange={(e) => setLineSource(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Source URL<input className="form-input mt-1" value={lineUrl} onChange={(e) => setLineUrl(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Rate date / price vintage<input className="form-input mt-1" value={lineDate} onChange={(e) => setLineDate(e.target.value)} /></label>
              <label className="block text-xs text-slate-300">Rate geographic scope<input className="form-input mt-1" value={lineGeography} onChange={(e) => setLineGeography(e.target.value)} placeholder="State / voltage / project conditions" /></label>
              <p className="text-xs text-amber-300">The rate is saved as a user assumption and is not represented as an official cost.</p>
            </div>
          </div>
        </details>

        {/* Operating parameters */}
        <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-800/80 pt-4 sm:grid-cols-4">
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Operating Schedule</span>
            <p className="mt-1 font-mono text-sm font-semibold text-white">
              {facility.operating_hours_per_day != null && facility.operating_days_per_month != null
                ? `${facility.operating_hours_per_day}h / ${facility.operating_days_per_month}d`
                : facility.operating_hours_per_day != null
                  ? `${facility.operating_hours_per_day}h / Not provided`
                  : facility.operating_days_per_month != null
                    ? `Not provided / ${facility.operating_days_per_month}d`
                    : 'Not provided'}
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Production</span>
            <p className="mt-1 font-mono text-sm font-semibold text-teal-300">
              {facility.production_quantity ?? '—'} {facility.production_unit ?? ''}
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Known Monthly Energy</span>
            <p className="mt-1 font-mono text-sm font-semibold text-cyan-300">
              {facility.known_monthly_energy ?? '—'} {facility.known_monthly_energy_unit ?? ''}
            </p>
          </div>
          <div className="rounded-xl bg-slate-950/60 p-3">
            <span className="text-[11px] text-slate-400">Known Peak Power</span>
            <p className="mt-1 font-mono text-sm font-semibold text-indigo-300">
              {facility.known_peak_power ?? '—'} {facility.known_peak_power_unit ?? 'MW'}
            </p>
          </div>
        </div>
      </header>

      {/* Assessment History for this Facility */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-teal-400" />
          <h2 className="text-base font-bold text-white">
            Historical Assessments for this Facility ({assessments.length})
          </h2>
        </div>
        <PreliminaryScreeningDisclaimer />

        <div className="divide-y divide-slate-800">
          {assessments.map((row) => (
            <div key={row.id} className="flex items-center justify-between py-3 gap-2">
              <div>
                <Link className="hover:underline" to={`/assessments/${row.id}`}>
                  <ScreeningCategoryBadge category={row.screening.category} categoryLabel={row.screening.category_label} />
                </Link>
                <p className="text-xs text-slate-500">
                  Assessed {new Date(row.created_at).toLocaleString()}
                </p>
              </div>

              <Link
                to={`/assessments/${row.id}`}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
              >
                <span>View</span>
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
