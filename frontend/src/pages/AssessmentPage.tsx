import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ShieldCheck,
  Zap,
  FileText,
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Compass,
  ExternalLink,
  Cpu,
  Sun,
  Scale,
  Activity,
  Layers,
  Info,
} from 'lucide-react'
import { FacilityMap } from '../components/FacilityMap'
import { GridEvidenceScreeningPanel } from '../components/GridEvidenceScreeningPanel'
import { InfrastructureSummary } from '../components/InfrastructureSummary'
import { LandSuitabilityPanel } from '../components/LandSuitabilityPanel'
import { StatusBanner } from '../components/StatusBanner'
import { UnifiedReportPanel } from '../components/UnifiedReportPanel'
import { AssessmentResultsDashboard, DashboardSummaryAndIndicators, ExpandableAssessmentSection } from '../components/AssessmentResultsDashboard'
import { getAssessment, getRegulatoryDiscoveryStatus, getUnifiedReport } from '../services/api'
import { distanceBasisDescription, findNearestSubstation } from '../services/assessmentDisplay'
import { deriveRegulatoryStatus, isEnergyResult } from '../services/assessmentResults'
import type { Assessment, FeasibilityReport, InfraFeature, RegulatoryDiscoveryStatus } from '../types'
import { getInfrastructureCategory, infrastructureCategoryLabel } from '../services/infrastructure'
import { StatusPill } from '../components/AssessmentResultsDashboard'

// These project-defined brackets are indicative placeholders, not verified CEA or utility rules.
function getIndicativeVoltageBracket(powerMw: number | null): {
  voltage: string
  label: string
  note: string
} {
  if (powerMw == null || powerMw <= 0) {
    return {
      voltage: 'Pending Load Determination',
      label: 'Unknown',
      note: 'Requires user-provided peak demand or sanctioned contract demand. No bracket is shown from average power.',
    }
  }
  const kw = powerMw * 1000
  if (kw < 50) {
    return {
      voltage: '415 V (Low Tension, 3-Phase)',
      label: 'LT (< 50 kW)',
      note: 'Project-defined indicative threshold only; verify supply voltage with the relevant utility.',
    }
  }
  if (kw <= 1500) {
    return {
      voltage: '11 kV (High Tension, 3-Phase)',
      label: 'HT (50 kW – 1.5 MW)',
      note: 'Project-defined indicative threshold only; verify supply voltage with the relevant utility.',
    }
  }
  if (kw <= 5000) {
    return {
      voltage: '33 kV (High Tension, 3-Phase)',
      label: 'HT (1.5 MW – 5.0 MW)',
      note: 'Project-defined indicative threshold only; verify supply voltage with the relevant utility.',
    }
  }
  return {
    voltage: '66 kV / 132 kV / 220 kV (Extra High Tension)',
    label: 'EHT (> 5.0 MW)',
    note: 'Project-defined indicative threshold only; verify supply voltage with the relevant utility.',
  }
}

export function AssessmentPage() {
  const { assessmentId } = useParams()
  return <AssessmentPageContent key={assessmentId} assessmentId={assessmentId} />
}

function AssessmentPageContent({ assessmentId }: { assessmentId: string | undefined }) {
  const [data, setData] = useState<Assessment | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [report, setReport] = useState<FeasibilityReport | null>(null)
  const [reportLoading, setReportLoading] = useState(true)
  const [reportError, setReportError] = useState<string | null>(null)
  const [regulatoryStatus, setRegulatoryStatus] = useState<RegulatoryDiscoveryStatus | null>(null)
  const [regulatoryStatusError, setRegulatoryStatusError] = useState(false)

  useEffect(() => {
    if (!assessmentId) return
    let active = true
    getAssessment(assessmentId)
      .then((result) => { if (active) setData(result) })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : 'Failed to load') })
    getUnifiedReport(assessmentId)
      .then((result) => { if (active) setReport(result) })
      .catch((reason: unknown) => { if (active) setReportError(reason instanceof Error ? reason.message : 'The saved assessment report could not be loaded.') })
      .finally(() => { if (active) setReportLoading(false) })
    // This reads the local document corpus status and does not retrieve external documents.
    getRegulatoryDiscoveryStatus()
      .then((result) => { if (active) setRegulatoryStatus(result) })
      .catch(() => { if (active) { setRegulatoryStatus(null); setRegulatoryStatusError(true) } })
    return () => { active = false }
  }, [assessmentId])

  if (error) {
    return <StatusBanner tone="error" title="Assessment unavailable">{error}</StatusBanner>
  }
  if (!data) {
    return <div role="status" className="flex items-center justify-center py-20 text-sm text-slate-400"><span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-teal-400 border-t-transparent" />Loading facility assessment…</div>
  }

  const savedFacility = data.facility_snapshot?.status === 'not_recorded' || data.facility_snapshot?.status === 'unavailable'
    ? null
    : data.facility_snapshot?.profile ?? data.facility ?? null
  const features = data.infrastructure?.features ?? []
  const registeredGridAssets = Object.values(data.grid_proximity?.assets_by_category ?? {}).flat()
  const regulatorySection = report?.sections.find((section) => section.section_id === 'regulatory_intelligence')

  return (
    <AssessmentResultsDashboard>
      <DashboardSummaryAndIndicators assessment={data} report={report} regulatoryCorpusStatus={regulatoryStatus?.status} regulatoryCorpusUnavailable={regulatoryStatusError} />

      <div id="assessment-details" className="space-y-3 pt-2">
        <div className="px-1"><p className="text-xs font-semibold uppercase tracking-[0.14em] text-teal-800">Explore the saved evidence</p><h2 className="mt-1 text-xl font-bold text-slate-950">Detailed assessments</h2></div>

        <ExpandableAssessmentSection id="detail-energy" title="Energy assessment" summary="Demand inputs, deterministic calculations, assumptions, and the separate academic ML forecast.">
          {isEnergyResult(data.energy)
            ? <EnergyPanel energy={data.energy} facility={savedFacility} />
            : <StatusBanner tone="info" title={data.energy == null ? 'Energy information not recorded' : 'Energy information unavailable'}>
              {data.energy == null ? 'This saved assessment does not contain an energy result.' : 'The saved energy result is incomplete or malformed. No energy values have been inferred.'}
            </StatusBanner>}
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-grid" title="Grid and infrastructure" summary="Grid evidence coverage, registered assets, regional context, OSM observations, and screening rules.">
          {data.grid_screening ? <GridEvidenceScreeningPanel data={data.grid_screening} /> : <StatusBanner tone="info" title="Grid assessment not recorded" />}
          {data.infrastructure && <InfrastructureSummary data={data.infrastructure} />}
          {data.infrastructure && <FeatureTable features={features} available={data.infrastructure.available} />}
          {data.grid_screening && isEnergyResult(data.energy) && <details className="mt-4 rounded-xl border border-slate-300 bg-slate-50 p-3">
            <summary className="cursor-pointer text-sm font-semibold text-slate-800">Screening rules and complete preliminary summary</summary>
            <div className="mt-3"><Summary data={data} /></div>
          </details>}
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-regulatory" title="Regulatory requirements" summary="Document availability is exploratory and does not determine legal applicability or compliance.">
          <RegulatoryAssessmentDetails section={regulatorySection} status={regulatoryStatus} statusUnavailable={regulatoryStatusError} loading={reportLoading} />
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-cost" title="Infrastructure cost" summary="Saved component rates, estimate scope, assumptions, and missing cost inputs.">
          <InfrastructureCostPanel data={data.infrastructure_cost ?? { schema_version: '1.0', status: 'not_recorded', available: false, missing_information: ['Cost assessment was not recorded.'], limitations: [] }} />
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-renewables" title="Renewable energy" summary="Rooftop solar screening inputs, illustrative calculations, and limitations.">
          <RenewablePanel data={data.renewable_assessment ?? { schema_version: '1.0', status: 'not_recorded', available: false, rooftop_solar: {}, recommendations: [], missing_information: ['Renewable assessment was not recorded.'], limitations: [] }} />
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-location" title="Location and site information" summary="Assessment-time facility profile, map, and descriptive land indicators.">
          <FacilitySnapshotDetails assessment={data} facility={savedFacility} />
          {savedFacility ? <FacilityMap latitude={savedFacility.latitude} longitude={savedFacility.longitude} features={features} registeredAssets={registeredGridAssets} heightClass="h-[420px]" /> : <StatusBanner tone="info" title="Historical facility location unavailable">The original site coordinates were not saved. Current facility details are not substituted.</StatusBanner>}
          <LandSuitabilityPanel data={data.land_suitability} />
        </ExpandableAssessmentSection>

        <ExpandableAssessmentSection id="detail-reports" title="Reports" summary="JSON audit report, evidence register, methodology, and PDF download.">
          <UnifiedReportPanel id={data.id} initialReport={report} reportLoading={reportLoading} reportError={reportError} />
        </ExpandableAssessmentSection>
      </div>
    </AssessmentResultsDashboard>
  )
}

function RegulatoryAssessmentDetails({
  section,
  status,
  statusUnavailable,
  loading,
}: {
  section: FeasibilityReport['sections'][number] | undefined
  status: RegulatoryDiscoveryStatus | null
  statusUnavailable: boolean
  loading: boolean
}) {
  const displayStatus = deriveRegulatoryStatus(section?.coverage_status, status?.status ?? (statusUnavailable ? 'corpus_unavailable' : null))
  return (
    <section className="space-y-4 rounded-xl bg-slate-50 p-4 text-slate-800 ring-1 ring-slate-200">
      <div className="flex flex-wrap items-center justify-between gap-3"><h3 className="font-semibold text-slate-950">Assessment-time regulatory coverage</h3><StatusPill status={displayStatus} /></div>
      <p className="text-sm leading-relaxed">{section?.summary ?? (loading ? 'Loading the saved report coverage…' : 'Regulatory coverage was not recorded in the saved report.')}</p>
      {section?.missing_information?.length ? <DetailBullets title="Missing information" items={section.missing_information} /> : null}
      {section?.limitations?.length ? <DetailBullets title="Limitations" items={section.limitations} /> : null}
      <div className="rounded-lg bg-white p-3 ring-1 ring-slate-200">
        <h4 className="text-sm font-semibold text-slate-900">Current searchable document corpus</h4>
        {loading ? <p className="mt-1 text-sm text-slate-600">Loading document availability…</p> : statusUnavailable ? <p className="mt-1 text-sm text-slate-600">Searchable regulatory document availability is unavailable.</p> : status ? (
          <>
            <p className="mt-1 text-sm text-slate-700">{status.status === 'available'
              ? `${status.searchable_document_count} eligible searchable document(s) and ${status.searchable_clause_count} searchable clause(s) are available.`
              : status.status === 'no_eligible_documents'
                ? 'No eligible searchable documents are currently available.'
                : 'The searchable regulatory document corpus is unavailable.'}</p>
            {status.source_status_warnings.length > 0 && <DetailBullets title="Source warnings" items={status.source_status_warnings} />}
            <p className="mt-2 text-xs leading-relaxed text-slate-600">{status.disclaimer}</p>
          </>
        ) : <p className="mt-1 text-sm text-slate-600">Searchable document status is unavailable.</p>}
      </div>
      <p className="text-xs leading-relaxed text-slate-600">Document discovery is not a legal applicability, compliance, tariff, or approval decision. Verify applicable requirements with a qualified professional.</p>
      <Link to="/regulatory" className="inline-flex rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-teal-900 underline underline-offset-2 hover:bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700">Open regulatory document discovery</Link>
    </section>
  )
}

function FacilitySnapshotDetails({ assessment, facility }: { assessment: Assessment; facility: Assessment['facility'] }) {
  const snapshot = assessment.facility_snapshot
  if (!facility) {
    return <StatusBanner tone="info" title={snapshot?.status === 'unavailable' ? 'Facility snapshot unavailable' : 'Facility snapshot not recorded'}>
      {snapshot?.message ?? 'No assessment-time facility profile is available. Current facility data is not used to fill historical fields.'}
    </StatusBanner>
  }
  const entries: Array<[string, string]> = [
    ['Facility', facility.name ?? 'Not recorded'],
    ['Type / sector', facility.industrial_sector ?? facility.facility_type ?? 'Not recorded'],
    ['Address', [facility.address, facility.city, facility.state, facility.country].filter(Boolean).join(', ') || 'Not recorded'],
    ['Coordinates', Number.isFinite(facility.latitude) && Number.isFinite(facility.longitude) ? `${facility.latitude}, ${facility.longitude}` : 'Not recorded'],
    ['Site area', facility.area_value != null ? `${facility.area_value} ${facility.area_unit ?? ''}`.trim() : 'Not recorded'],
    ['Operating schedule', facility.operating_hours_per_day != null || facility.operating_days_per_month != null ? `${facility.operating_hours_per_day ?? 'Not recorded'} hours/day · ${facility.operating_days_per_month ?? 'Not recorded'} days/month` : 'Not recorded'],
    ['Monthly production', facility.production_quantity != null ? `${facility.production_quantity} ${facility.production_unit ?? ''}`.trim() : 'Not recorded'],
    ['Declared monthly energy', facility.known_monthly_energy != null ? `${facility.known_monthly_energy} ${facility.known_monthly_energy_unit ?? ''}`.trim() : 'Not recorded'],
    ['Declared annual energy', facility.known_annual_energy != null ? `${facility.known_annual_energy} ${facility.known_annual_energy_unit ?? ''}`.trim() : 'Not recorded'],
    ['Declared peak demand', facility.known_peak_power != null ? `${facility.known_peak_power} ${facility.known_peak_power_unit ?? ''}`.trim() : 'Not recorded'],
  ]
  return (
    <section className="mb-4 rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-slate-950">Saved facility profile</h3><span className="text-xs text-slate-600">{snapshot?.status === 'recorded' ? `Captured ${snapshot.captured_at ?? 'date not recorded'}` : 'Assessment-time values'}</span></div>
      <dl className="mt-3 grid gap-2 sm:grid-cols-2">{entries.map(([label, value]) => <div key={label} className="rounded-lg bg-white p-3 ring-1 ring-slate-200"><dt className="text-xs font-medium text-slate-500">{label}</dt><dd className="mt-1 break-words text-sm text-slate-900">{value}</dd></div>)}</dl>
      {snapshot?.message && <p className="mt-3 text-xs text-amber-900">{snapshot.message}</p>}
    </section>
  )
}

function DetailBullets({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null
  return <div className="mt-3"><h5 className="text-xs font-semibold uppercase tracking-wide text-slate-600">{title}</h5><ul className="mt-1 space-y-1 text-sm text-slate-700">{items.map((item, index) => <li key={`${item}-${index}`}>• {item}</li>)}</ul></div>
}

function InfrastructureCostPanel({ data }: { data: Assessment['infrastructure_cost'] }) {
  return <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4" data-testid="infrastructure-cost-panel">
    <h2 className="text-lg font-bold text-white">Preliminary Infrastructure Cost</h2>
    <p className="text-sm text-amber-200">{data.uncertainty_explanation ?? 'No cost rates or quantities were supplied. Estimate unavailable.'}</p>
    {data.total_estimated_cost_inr != null && <p className="text-2xl font-semibold text-white">₹{data.total_estimated_cost_inr.toLocaleString('en-IN')} <span className="text-sm">INR</span></p>}
    {(data.component_costs ?? []).map((item, index) => <div key={`${item.component}-${index}`} className="rounded-lg bg-slate-950/60 p-3 text-sm text-slate-200">
      <b>{String(item.component ?? 'Component')}</b>: {item.amount_inr == null ? '—' : `₹${item.amount_inr.toLocaleString('en-IN')}`} ({String(item.rate_basis ?? 'unspecified')})<br />
      {String(item.source_name ?? '')}{item.source_url ? <> · <a className="underline" href={item.source_url} target="_blank" rel="noreferrer">Source</a></> : null}<br />
      {String(item.source_document ?? '')}{item.publication_or_effective_date ? ` · ${item.publication_or_effective_date}` : ''}{item.geographic_applicability ? ` · ${item.geographic_applicability}` : ''}<br />
      {String(item.formula ?? '')}
    </div>)}
    <BulletList title="Missing information" values={data.missing_information ?? []} />
    <BulletList title="Assumptions" values={data.assumptions ?? []} />
    <BulletList title="Limitations" values={data.limitations ?? []} />
    <p className="text-xs text-slate-400">Not a utility quotation or confirmed project cost. OSM distance is not a construction route.</p>
  </section>
}

function RenewablePanel({ data }: { data: Assessment['renewable_assessment'] }) {
  const solar = data.rooftop_solar
  return <section className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4" data-testid="renewable-screening-panel">
    <h2 className="text-lg font-bold text-white">Renewable Energy Screening</h2>
    <p className="text-sm text-slate-300">Status: {data.status}. Capacity needs explicit usable roof area and capacity density; generation additionally needs a cited or labeled annual-yield assumption.</p>
    {solar?.capacity_kwp != null && <div className="grid grid-cols-2 gap-3 text-sm text-white sm:grid-cols-4">
      <Metric label="Indicative capacity" value={`${solar.capacity_kwp.toFixed(2)} kWp`} />
      <Metric label="Monthly generation" value={`${solar.generation_monthly_kwh?.toLocaleString('en-IN') ?? '—'} kWh`} />
      <Metric label="Annual generation" value={`${solar.generation_annual_kwh?.toLocaleString('en-IN') ?? '—'} kWh`} />
      <Metric label="Demand offset" value={solar.demand_offset_percent == null ? 'Unavailable' : `${solar.demand_offset_percent.toFixed(1)}%`} />
    </div>}
    {(data.recommendations ?? []).map((item) => <div key={item.option} className="rounded-lg bg-slate-950/60 p-3 text-sm text-slate-200"><b>{item.option.replaceAll('_', ' ')} · {item.status}</b><p>{item.message}</p></div>)}
    {solar?.resource_provenance && <pre className="overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300">{JSON.stringify(solar.resource_provenance, null, 2)}</pre>}
    <BulletList title="Assumptions" values={data.assumptions ?? []} />
    <BulletList title="Missing information" values={data.missing_information ?? []} />
    <BulletList title="Limitations" values={data.limitations ?? []} />
  </section>
}

function BulletList({ title, values }: { title: string; values: string[] }) {
  return values.length ? <div><h3 className="text-sm font-semibold text-slate-200">{title}</h3><ul className="mt-1 list-disc space-y-1 pl-5 text-xs text-slate-400">{values.map((value) => <li key={value}>{value}</li>)}</ul></div> : null
}

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-slate-950/60 p-3"><p className="text-xs text-slate-400">{label}</p><p className="mt-1 font-semibold">{value}</p></div>
}
function Summary({ data }: { data: Assessment }) {
  const s = data.screening
  const f = data.facility
  const e = data.energy
  const nearestFeature = findNearestSubstation(data.infrastructure.features)
  const nearestKm =
    nearestFeature?.distance_m != null
      ? `${(nearestFeature.distance_m / 1000).toFixed(2)} km`
      : data.infrastructure.available ? 'No mapped substation returned' : 'Unavailable'

  const indicativeBracket = getIndicativeVoltageBracket(e.peak_demand_mw)

  return (
    <div className="space-y-6">
      <GridEvidenceScreeningPanel data={data.grid_screening} />

      {/* Primary Engineering Guardrail Alert */}
      <div className="rounded-2xl border border-amber-900/60 bg-amber-950/30 p-5 text-xs leading-relaxed text-amber-200">
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-sm text-amber-300">
              Engineering Boundary Guardrail & Assessment Basis:
            </p>
            <p className="mt-1 text-slate-300 leading-relaxed">{s.category_reason}</p>
            {s.site_specific_capacity?.message && (
              <p className="mt-1.5 font-mono text-amber-300/90">{s.site_specific_capacity.message}</p>
            )}
            <p className="mt-1 text-slate-400 font-mono text-[11px]">{s.distance_type_note}</p>
          </div>
        </div>
      </div>

      {/* 4 Core Feasibility Pillars */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Pillar 1: Submitted Inputs & Retrieved Data */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-4">
            <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            1. Submitted Inputs & Retrieved Data
          </h3>
          <p className="text-xs text-slate-400 leading-relaxed">
            Facility values are user-submitted. External map features are retrieved from OpenStreetMap and are not independently verified.
          </p>

          {f ? <div className="space-y-2 text-xs">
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
                {f.known_monthly_energy != null
                  ? `Direct user-provided consumption: ${f.known_monthly_energy} ${f.known_monthly_energy_unit ?? 'MWh'}`
                  : f.user_sec_value != null
                    ? `Specific energy consumption: ${f.user_sec_value} (${f.user_sec_basis ?? 'User SEC'})`
                    : 'No direct monthly energy consumption or SEC value provided'}
              </p>
              <p className="mt-0.5 text-slate-400 text-[11px]">
                Mapped Assets in Radius: <span className="font-mono text-teal-300">{data.infrastructure.features.length}</span> recorded power assets via OpenStreetMap.
              </p>
            </div>
          </div> : (
            <StatusBanner tone="info" title="Facility profile not recorded">
              This historical assessment has no saved facility profile. Current facility values are not used to reconstruct it.
            </StatusBanner>
          )}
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
                {nearestFeature
                  ? <>Asset: {nearestFeature.name ?? 'Unnamed mapped substation'} ({nearestFeature.voltage_raw ?? 'Voltage unspecified'}). Straight-line geodesic distance; not electrical connectivity.</>
                  : 'No mapped substation with a computable distance is available.'}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center justify-between">
                <span className="text-slate-400 font-medium">Preliminary Supply Voltage Bracket:</span>
                <span className="rounded bg-teal-500/20 px-2 py-0.5 font-semibold text-teal-300 text-[11px]">
                  {indicativeBracket.label}
                </span>
              </div>
              <p className="mt-1 font-semibold text-slate-200">{indicativeBracket.voltage}</p>
              <p className="mt-0.5 text-slate-400 text-[11px]">{indicativeBracket.note} Thresholds are project-defined screening assumptions, not official standards.</p>
            </div>

            {s.positive_indicators.length > 0 && (
              <div className="rounded-xl border border-sky-900/50 bg-sky-950/20 p-3">
                <span className="font-semibold text-sky-200 text-[11px] uppercase tracking-wider">
                  Inputs that passed preliminary checks ({s.positive_indicators.length}):
                </span>
                <ul className="mt-1.5 space-y-1 text-slate-300">
                  {s.positive_indicators.map((ind, idx) => (
                    <li key={idx} className="flex items-start gap-1.5">
                      <span className="text-sky-300">•</span>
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
            {(s.missing_information ?? []).map((item, idx) => (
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
            {(s.recommended_next_steps ?? []).map((step, idx) => (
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
              Nearest mapped substation: <strong className="text-amber-300">{nearestKm}</strong>{nearestFeature ? ' straight-line.' : '.'}
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Project-defined indicative voltage bracket: <strong className="text-slate-200">{indicativeBracket.label}</strong>. This does not determine the applicable supply voltage or establish connection availability; consult the relevant utility.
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
                ? `Illustrative arithmetic only: ${(e.peak_demand_mw * 1000 / 0.85).toFixed(0)} kVA using a project-assumed 0.85 power factor`
                : 'Transformer rating requires measured peak demand'}
            </p>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              This is not a transformer selection or rating. Actual equipment sizing requires engineering design and utility requirements; the 0.85 power factor is an unverified project assumption.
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
              Rooftop solar screening results, when available, appear in the Renewable Energy section. A roof survey and independently verified site inputs are still required for engineering design.
            </p>
          </div>
        </div>
      </div>

      {/* Regional Grid Context & Regulatory Intelligence Roadmap */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 space-y-3">
          <h4 className="flex items-center gap-2 text-sm font-semibold text-white">
            <Activity className="h-4 w-4 text-teal-400" />
            Regional Grid Context (Energy Atlas)
          </h4>
          <p className="text-xs text-slate-300 leading-relaxed">
            Optional Energy Atlas demand and frequency data provide regional context only. Regulatory frequency limits are not independently verified or applied by this assessment.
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
            Exploratory document discovery is available separately. This assessment does not determine which rules apply to the facility or whether requirements are met.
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
              ? 'border-sky-500/30 bg-sky-500/10 text-sky-200'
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

function FeatureTable({ features, available }: { features: InfraFeature[]; available: boolean }) {
  if (!features.length) {
    return (
      <p className="text-sm text-slate-400">
        {available
          ? 'Lookup succeeded; no matching mapped electricity features were returned in the perimeter.'
          : 'Feature details are unavailable because the infrastructure lookup did not succeed.'}
      </p>
    )
  }
  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/50">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-slate-800 bg-slate-950/80 text-slate-400">
          <tr>
            <th className="p-3">Feature Name</th>
            <th className="p-3">Category / OSM power tag</th>
            <th className="p-3">Voltage</th>
            <th className="p-3">Straight-line geodesic distance</th>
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
                  {infrastructureCategoryLabel(getInfrastructureCategory(f))}
                </span>
                <span className="ml-2 text-[10px] text-slate-500">{f.power_tag ?? 'untagged'}</span>
              </td>
              <td className="p-3 text-slate-300">
                {f.voltage_kv && f.voltage_kv.length > 0
                  ? `${f.voltage_kv.join(', ')} kV`
                  : f.voltage_raw ?? 'Unspecified'}
              </td>
              <td className="p-3 text-teal-300 font-mono">
                <>
                  {f.distance_m != null ? `${(f.distance_m / 1000).toFixed(2)} km` : 'Unavailable'}
                  <span className="mt-1 block max-w-[220px] whitespace-normal text-[10px] text-slate-500">{distanceBasisDescription(f)}</span>
                </>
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

function EnergyPanel({ energy, facility }: { energy: Assessment['energy']; facility: Assessment['facility'] }) {
  const intermediate = (energy.intermediate_values ?? {}) as Record<string, unknown>
  const averagePower = (energy.average_power ?? {}) as Record<string, unknown>
  const monthlyHours =
    typeof averagePower.monthly_operating_hours === 'number'
      ? averagePower.monthly_operating_hours
      : null
  const annualEnergy =
    typeof intermediate.annual_energy_mwh === 'number'
      ? intermediate.annual_energy_mwh
      : null

  return (
    <div className="space-y-6">
      {energy.ml_forecast && <MLForecastPanel forecast={energy.ml_forecast} facility={facility} />}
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
            <span className="text-xs text-slate-400">
              {annualEnergy != null ? 'Annual Energy Demand (User-Provided)' : 'Estimated Annualized Energy'}
            </span>
            <p className="mt-1 font-mono text-xl font-bold text-cyan-300">
              {annualEnergy != null
                ? `${annualEnergy.toFixed(1)} MWh`
                : energy.monthly_energy_mwh != null
                  ? `${(energy.monthly_energy_mwh * 12).toFixed(1)} MWh`
                  : 'Unavailable'}
            </p>
            <p className="mt-1 text-[10px] text-slate-500">
              {annualEnergy != null
                ? 'User-provided annual consumption'
                : energy.monthly_energy_mwh != null
                  ? 'Estimated annualized energy (simple extrapolation: monthly energy × 12, not user-provided)'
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
            <span>Peak Demand Input:</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            Peak demand must be supplied from an appropriate meter record or other site-specific source. Measurement intervals and contract-demand conventions can vary. InfraSense AI <strong className="text-slate-200">does not infer peak demand from average operating power</strong>.
          </p>
          <p className="text-slate-300 font-mono text-[11px]">
            Peak Status: {energy.peak_demand_mw != null ? `${energy.peak_demand_mw.toFixed(2)} MW (Supplied)` : 'Unknown — provide site-specific peak demand information.'}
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

function MLForecastPanel({
  forecast,
  facility,
}: {
  forecast: NonNullable<Assessment['energy']['ml_forecast']>
  facility: Assessment['facility']
}) {
  const model = forecast.model
  const metrics = model?.heldout_metrics
  const apiMetrics = model?.heldout_api_average_metrics
  const apiBaselines = model?.heldout_api_average_baselines
  const completeDiagnostic = model?.heldout_all_complete_average_diagnostic
  const diagnosticModelMae = completeDiagnostic?.model?.mae_kwh_per_month
  const diagnosticGlobalMae = completeDiagnostic?.baselines?.training_global_mean?.mae_kwh_per_month
  const diagnosticCategoryMae = completeDiagnostic?.baselines?.training_category_mean?.mae_kwh_per_month
  const dataset = model?.training_dataset
  const facilityType = forecast.facility_type ?? facility?.facility_type
  const areaValue = forecast.floor_area_value ?? facility?.area_value
  const areaUnit = forecast.floor_area_unit ?? facility?.area_unit
  const areaSqm = forecast.floor_area_sqm

  return (
    <section
      data-testid="ml-energy-forecast"
      className="rounded-2xl border border-violet-500/40 bg-violet-950/20 p-6 space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-violet-100">ML Energy Forecast · Academic Prototype</h3>
        <span className="rounded bg-violet-950 px-2 py-1 font-mono text-xs text-violet-200">
          {forecast.available ? 'Trained model' : 'Unavailable'}
        </span>
      </div>
      <div className="grid gap-2 text-xs text-slate-300 sm:grid-cols-3">
        <p>Facility category: <strong>{facilityType ?? 'Not recorded'}</strong></p>
        <p>Building floor area: <strong>{areaValue != null && areaUnit ? `${areaValue.toLocaleString()} ${areaUnit === 'sqm' ? 'm²' : areaUnit === 'sqft' ? 'ft²' : areaUnit}` : 'Not recorded'}</strong></p>
        {areaSqm != null && <p>Model input after conversion: <strong>{areaSqm.toLocaleString(undefined, { maximumFractionDigits: 2 })} m²</strong></p>}
      </div>
      {forecast.available && forecast.prediction_kwh_per_month != null ? (
        <>
          <p className="font-mono text-2xl font-bold text-violet-200">
            {forecast.prediction_kwh_per_month.toLocaleString(undefined, { maximumFractionDigits: 1 })} {forecast.unit}
          </p>
          <p className="text-xs text-slate-300">{forecast.target_definition}</p>
          <p className="text-xs text-slate-300">
            {model?.model_name} v{model?.model_version} · trained {model?.trained_at} · {dataset?.dataset_name} ({dataset?.dataset_version})
          </p>
          {dataset?.dataset_license && (
            <p className="break-words text-xs text-slate-400">
              Dataset license: {dataset.dataset_license}{dataset.source_sha256 ? ` · source SHA-256 ${dataset.source_sha256}` : ''}
            </p>
          )}
          {metrics && (
            <p className="text-xs text-slate-300">
              Held-out building-month rows (months clustered within buildings): MAE {metrics.mae_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              RMSE {metrics.rmse_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              R² {metrics.r2?.toFixed(3)}
            </p>
          )}
          {apiMetrics && apiMetrics.independent_building_count != null && apiMetrics.heldout_building_count != null && apiMetrics.unavailable_outside_training_support_count != null && apiMetrics.unavailable_actual_incomplete_count != null && (
            <p className="text-xs text-slate-300">
              API-aligned average-month evaluation ({apiMetrics.independent_building_count} of {apiMetrics.heldout_building_count} held-out buildings with complete actuals and supported areas; {apiMetrics.unavailable_outside_training_support_count} out of area, {apiMetrics.unavailable_actual_incomplete_count} missing a complete actual year): MAE {apiMetrics.mae_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              RMSE {apiMetrics.rmse_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              R² {apiMetrics.r2?.toFixed(3)}
            </p>
          )}
          {apiBaselines?.training_global_mean && apiBaselines.training_category_mean && (
            <p className="text-xs text-slate-300">
              Same held-out API-supported buildings: training global-mean baseline MAE {apiBaselines.training_global_mean.mae_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              category-mean baseline MAE {apiBaselines.training_category_mean.mae_kwh_per_month?.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month.
            </p>
          )}
          {completeDiagnostic?.model && diagnosticModelMae != null && diagnosticGlobalMae != null && diagnosticCategoryMae != null && (
            <p className="text-xs text-amber-200">
              Diagnostic only: raw average-model comparison on {completeDiagnostic.complete_actual_building_count} held-out buildings with complete twelve-month actuals (includes out-of-range values that the API does not serve): model MAE {diagnosticModelMae.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh/month ·
              training global-mean MAE {diagnosticGlobalMae.toLocaleString(undefined, { maximumFractionDigits: 1 })} ·
              training category-mean MAE {diagnosticCategoryMae.toLocaleString(undefined, { maximumFractionDigits: 1 })}.
            </p>
          )}
          {model?.feature_importance && (
            <p className="text-xs text-slate-300">
              Influential model inputs (global sensitivity, not causation): {Object.entries(model.feature_importance)
                .sort((a, b) => b[1] - a[1])
                .map(([name]) => name)
                .join(', ')}.
            </p>
          )}
        </>
      ) : (
        <p className="text-sm text-slate-300">{forecast.reason ?? 'A trained model could not produce a forecast for these inputs.'} The deterministic estimate below is a separate calculation and is not an ML prediction.</p>
      )}
      <p className="text-xs text-amber-300">
        This machine-learning estimate is limited to the model’s supported training data and is not an India-validated or utility-approved demand estimate.
      </p>
      <p className="text-xs font-semibold text-amber-300">
        Preliminary academic prototype; not validated for Indian industrial sites, site-specific utility demand, peak load, grid capacity, or feasibility.
      </p>
      {forecast.limitations?.length > 0 && (
        <ul className="space-y-1 text-xs text-slate-400">
          {forecast.limitations.map((limitation) => <li key={limitation}>• {limitation}</li>)}
        </ul>
      )}
    </section>
  )
}
