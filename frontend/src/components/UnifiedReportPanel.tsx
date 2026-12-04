import { useEffect, useMemo, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { AlertTriangle, Download, FileText } from 'lucide-react'
import { downloadUnifiedReportPdf, getUnifiedReport, getUnifiedReportOsmEvidence } from '../services/api'
import type { FeasibilityReport, OSMEvidencePage, ReportEvidence, ReportFinding, ReportSection } from '../types'

const cardClass = 'rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6'
const INLINE_OSM_REF_LIMIT = 5

const LAND_STATUS_LABELS: Record<string, string> = {
  evaluated: 'evaluated',
  no_feature_found: 'no mapped feature',
  data_unavailable: 'unavailable',
  lookup_failed: 'failed',
  inconclusive: 'inconclusive',
}

function readableStatus(value: string) {
  return LAND_STATUS_LABELS[value] ?? value.replaceAll('_', ' ')
}

function statusToneClass(value: string) {
  if (value === 'available' || value === 'evaluated') {
    return 'border-teal-800/80 bg-teal-950/50 text-teal-200'
  }
  if (value === 'failed' || value === 'lookup_failed' || value === 'conflicting_records') {
    return 'border-rose-800/80 bg-rose-950/50 text-rose-200'
  }
  if (
    value === 'partially_available'
    || value === 'partially_evaluated'
    || value === 'inconclusive'
    || value === 'insufficient_data'
    || value === 'partial'
    || value === 'successful_empty'
    || value === 'no_feature_found'
  ) {
    return 'border-amber-800/80 bg-amber-950/40 text-amber-200'
  }
  return 'border-slate-700 bg-slate-800/80 text-slate-300'
}

function StatusTag({ value }: { value: string }) {
  return (
    <span className={`rounded-full border px-2.5 py-1 text-[11px] font-medium capitalize ${statusToneClass(value)}`}>
      {readableStatus(value)}
    </span>
  )
}

function BulletList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null
  return (
    <div className="mt-4">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-300">{title}</h4>
      <ul className="mt-2 space-y-1.5 text-sm text-slate-400">
        {items.map((item, index) => <li key={`${item}-${index}`}>• {item}</li>)}
      </ul>
    </div>
  )
}

function evidenceAnchorId(evidenceId: string) {
  return `evidence-${encodeURIComponent(evidenceId)}`
}

function EvidenceReferences({
  evidenceIds,
  onOpenOsm,
}: {
  evidenceIds: string[]
  onOpenOsm: (evidenceId?: string) => void
}) {
  if (!evidenceIds.length) return null
  const nonOsmIds = evidenceIds.filter((id) => !id.startsWith('osm:'))
  const osmIds = evidenceIds.filter((id) => id.startsWith('osm:'))
  const visibleOsmIds = osmIds.slice(0, INLINE_OSM_REF_LIMIT)
  const hiddenOsmCount = Math.max(0, osmIds.length - visibleOsmIds.length)

  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
      <span className="text-slate-500">Supporting evidence:</span>
      {nonOsmIds.map((evidenceId) => (
        <a
          key={evidenceId}
          href={`#${evidenceAnchorId(evidenceId)}`}
          className="font-mono text-cyan-300 underline decoration-cyan-900 underline-offset-2 hover:text-cyan-100"
        >
          {evidenceId}
        </a>
      ))}
      {visibleOsmIds.map((evidenceId) => (
        <button
          key={evidenceId}
          type="button"
          onClick={() => onOpenOsm(evidenceId)}
          className="font-mono text-cyan-300 underline decoration-cyan-900 underline-offset-2 hover:text-cyan-100"
        >
          {evidenceId} (OSM evidence view)
        </button>
      ))}
      {hiddenOsmCount > 0 && (
        <button
          type="button"
          onClick={() => onOpenOsm()}
          className="rounded border border-cyan-900/70 bg-cyan-950/30 px-2 py-0.5 text-cyan-200 hover:bg-cyan-950/60"
        >
          +{hiddenOsmCount} more OSM reference(s) (open OSM evidence view)
        </button>
      )}
    </div>
  )
}

function displayValue(value: unknown) {
  if (value == null || value === '') return 'Not recorded'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value)
}

function fieldLabel(key: string) {
  return key.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function SavedDetails({ details, title = 'Inspect saved source values and fields' }: { details: Record<string, unknown>; title?: string }) {
  const entries = Object.entries(details)
  if (!entries.length) return null
  return (
    <details className="mt-3 rounded-lg border border-slate-800 bg-slate-900/60 p-3">
      <summary className="cursor-pointer text-xs font-medium text-cyan-200">{title}</summary>
      <dl className="mt-3 grid gap-2 sm:grid-cols-2">
        {entries.map(([key, value]) => (
          <div key={key} className="min-w-0 rounded-md border border-slate-800/80 bg-slate-950/60 p-2">
            <dt className="text-[11px] text-slate-500">{fieldLabel(key)}</dt>
            <dd className="mt-1 break-words text-xs text-slate-300">
              {typeof value === 'object' && value != null
                ? <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px]">{displayValue(value)}</pre>
                : displayValue(value)}
            </dd>
          </div>
        ))}
      </dl>
    </details>
  )
}

function EnergyCalculationCallout({
  finding,
  evidenceById,
}: {
  finding: ReportFinding
  evidenceById: Map<string, ReportEvidence>
}) {
  if (finding.finding_id !== 'saved-energy-result' && finding.finding_id !== 'facility-energy-inputs') {
    return null
  }
  const primaryEvidence = finding.evidence_ids
    .map((id) => evidenceById.get(id))
    .find((item) => item != null)
  if (!primaryEvidence) return null
  const details = primaryEvidence.details
  const mlForecast = details.ml_forecast && typeof details.ml_forecast === 'object'
    ? details.ml_forecast as Record<string, unknown>
    : null

  if (finding.finding_id === 'facility-energy-inputs') {
    const entries = Object.entries(details).filter(([, value]) => value != null && value !== '')
    if (!entries.length) return null
    return (
      <dl className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {entries.map(([key, value]) => (
          <div key={key} className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
            <dt className="text-[11px] text-slate-500">{fieldLabel(key)}</dt>
            <dd className="mt-0.5 text-xs font-medium text-slate-200">{displayValue(value)}</dd>
          </div>
        ))}
      </dl>
    )
  }

  const metrics = [
    {
      label: 'Monthly Energy',
      value: details.monthly_energy_mwh != null ? `${details.monthly_energy_mwh} MWh` : 'Unavailable',
    },
    {
      label: 'Average Operating Power',
      value: details.average_operating_power_mw != null ? `${details.average_operating_power_mw} MW` : 'Unavailable',
    },
    {
      label: 'Peak Demand',
      value: details.peak_demand_mw != null ? `${details.peak_demand_mw} MW` : 'Unavailable',
    },
    {
      label: 'Calculation Method',
      value: displayValue(details.method),
    },
  ]

  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/60 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">Saved energy calculation summary</p>
      <dl className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {metrics.map((metric) => (
          <div key={metric.label} className="rounded-md border border-slate-800/80 bg-slate-950/60 p-2">
            <dt className="text-[11px] text-slate-500">{metric.label}</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-200">{metric.value}</dd>
          </div>
        ))}
      </dl>
      {typeof details.formula === 'string' && details.formula && (
        <p className="mt-2 text-xs text-slate-400">
          <span className="text-slate-500">Formula:</span> <code className="font-mono text-slate-200">{details.formula}</code>
        </p>
      )}
      {mlForecast && <MLForecastReportCallout forecast={mlForecast} />}
    </div>
  )
}

function MLForecastReportCallout({ forecast }: { forecast: Record<string, unknown> }) {
  const model = forecast.model && typeof forecast.model === 'object' ? forecast.model as Record<string, unknown> : {}
  const dataset = model.training_dataset && typeof model.training_dataset === 'object'
    ? model.training_dataset as Record<string, unknown>
    : {}
  const rowMetrics = model.heldout_metrics && typeof model.heldout_metrics === 'object'
    ? model.heldout_metrics as Record<string, unknown>
    : {}
  const apiMetrics = model.heldout_api_average_metrics && typeof model.heldout_api_average_metrics === 'object'
    ? model.heldout_api_average_metrics as Record<string, unknown>
    : {}
  const baselines = model.heldout_api_average_baselines && typeof model.heldout_api_average_baselines === 'object'
    ? model.heldout_api_average_baselines as Record<string, unknown>
    : {}
  const diagnostic = model.heldout_all_complete_average_diagnostic && typeof model.heldout_all_complete_average_diagnostic === 'object'
    ? model.heldout_all_complete_average_diagnostic as Record<string, unknown>
    : {}
  const diagnosticModel = diagnostic.model && typeof diagnostic.model === 'object' ? diagnostic.model as Record<string, unknown> : {}
  const diagnosticBaselines = diagnostic.baselines && typeof diagnostic.baselines === 'object'
    ? diagnostic.baselines as Record<string, unknown>
    : {}
  const metric = (values: Record<string, unknown>, key: string) => typeof values[key] === 'number'
    ? (values[key] as number).toLocaleString(undefined, { maximumFractionDigits: 2 })
    : null
  const prediction = typeof forecast.prediction_kwh_per_month === 'number' ? forecast.prediction_kwh_per_month : null
  const available = forecast.available === true && prediction != null
  const limitations = Array.isArray(forecast.limitations) ? forecast.limitations.filter((item): item is string => typeof item === 'string') : []

  return (
    <section className="mt-4 rounded-lg border border-violet-700/50 bg-violet-950/20 p-3" data-testid="report-ml-forecast">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-violet-200">ML energy forecast · academic prototype</h4>
      {available ? (
        <>
          <p className="mt-2 font-mono text-lg font-semibold text-violet-100">
            {prediction.toLocaleString(undefined, { maximumFractionDigits: 1 })} {typeof forecast.unit === 'string' ? forecast.unit : 'kWh/month'}
          </p>
          <p className="mt-1 text-xs text-slate-300">
            Facility category: {displayValue(forecast.facility_type)} · Building floor area: {displayValue(forecast.floor_area_value)} {displayValue(forecast.floor_area_unit)}
            {typeof forecast.floor_area_sqm === 'number' ? ` · model input ${forecast.floor_area_sqm.toLocaleString(undefined, { maximumFractionDigits: 2 })} m²` : ''}
          </p>
          {typeof forecast.target_definition === 'string' && <p className="mt-1 text-xs text-slate-400">{forecast.target_definition}</p>}
          <p className="mt-2 text-xs text-slate-300">
            {displayValue(model.model_name)} v{displayValue(model.model_version)} · {displayValue(dataset.dataset_name)} ({displayValue(dataset.dataset_version)})
          </p>
          <p className="mt-1 break-words text-xs text-slate-400">
            License: {displayValue(dataset.dataset_license)} · source SHA-256: {displayValue(dataset.source_sha256)}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {displayValue(model.training_building_count)} training buildings · {displayValue(model.heldout_building_count)} held-out buildings · {displayValue(model.training_month_record_count)} training and {displayValue(model.heldout_month_record_count)} held-out building-month records.
          </p>
          {metric(rowMetrics, 'mae_kwh_per_month') && (
            <p className="mt-1 text-xs text-slate-400">
              Held-out building-month rows (clustered by building): MAE {metric(rowMetrics, 'mae_kwh_per_month')} · RMSE {metric(rowMetrics, 'rmse_kwh_per_month')} · R² {metric(rowMetrics, 'r2')}.
            </p>
          )}
          {metric(apiMetrics, 'mae_kwh_per_month') && (
            <p className="mt-1 text-xs text-slate-300">
              API-aligned average-month metrics across {displayValue(apiMetrics.independent_building_count)} of {displayValue(apiMetrics.heldout_building_count)} held-out buildings with complete actuals and supported areas: MAE {metric(apiMetrics, 'mae_kwh_per_month')} · RMSE {metric(apiMetrics, 'rmse_kwh_per_month')} · R² {metric(apiMetrics, 'r2')}.
            </p>
          )}
          {['training_global_mean', 'training_category_mean'].map((key) => {
            const values = baselines[key] && typeof baselines[key] === 'object' ? baselines[key] as Record<string, unknown> : {}
            const value = metric(values, 'mae_kwh_per_month')
            if (!value) return null
            return <p className="mt-1 text-xs text-slate-400" key={key}>Training-only {key.replaceAll('_', ' ')} baseline MAE: {value} kWh/month.</p>
          })}
          {metric(diagnosticModel, 'mae_kwh_per_month') && (
            <p className="mt-2 text-xs text-amber-200">
              Diagnostic only: raw model MAE {metric(diagnosticModel, 'mae_kwh_per_month')} kWh/month on {displayValue(diagnostic.complete_actual_building_count)} held-out buildings with complete twelve-month targets; this comparison includes out-of-range predictions that the API does not serve.
            </p>
          )}
          {['training_global_mean', 'training_category_mean'].map((key) => {
            const values = diagnosticBaselines[key] && typeof diagnosticBaselines[key] === 'object'
              ? diagnosticBaselines[key] as Record<string, unknown>
              : {}
            const value = metric(values, 'mae_kwh_per_month')
            if (!value) return null
            return <p className="mt-1 text-xs text-slate-400" key={`diagnostic-${key}`}>All complete-target diagnostic {key.replaceAll('_', ' ')} baseline MAE: {value} kWh/month.</p>
          })}
        </>
      ) : (
        <p className="mt-2 text-xs text-amber-200">Unavailable: {displayValue(forecast.reason)}</p>
      )}
      <BulletList title="ML forecast limitations" items={limitations} />
    </section>
  )
}

function CEAMetricsCallout({
  finding,
  evidenceById,
}: {
  finding: ReportFinding
  evidenceById: Map<string, ReportEvidence>
}) {
  if (!finding.finding_id.startsWith('cea-')) return null
  const evidence = finding.evidence_ids
    .map((id) => evidenceById.get(id))
    .find((item) => item != null)
  if (!evidence) return null
  const obs = evidence.details
  const unit = typeof obs.unit === 'string' && obs.unit ? obs.unit : (finding.unit ?? 'unit not recorded')
  const isEnergy = finding.finding_id.startsWith('cea-energy-')

  const fields = isEnergy
    ? [
      ['Monthly Requirement', obs.monthly_energy_requirement_mu, unit],
      ['Monthly Supplied', obs.monthly_energy_supplied_mu, unit],
      ['Monthly Not Supplied', obs.monthly_energy_not_supplied_mu, unit],
      ['Monthly Not Supplied %', obs.monthly_energy_not_supplied_percent, '%'],
      ['Cumulative Requirement', obs.cumulative_energy_requirement_mu, unit],
      ['Cumulative Supplied', obs.cumulative_energy_supplied_mu, unit],
      ['Cumulative Not Supplied', obs.cumulative_energy_not_supplied_mu, unit],
      ['Cumulative Not Supplied %', obs.cumulative_energy_not_supplied_percent, '%'],
    ] as const
    : [
      ['Monthly Peak Demand', obs.monthly_peak_demand_mw, unit],
      ['Monthly Peak Met', obs.monthly_peak_met_mw, unit],
      ['Monthly Demand Not Met', obs.monthly_demand_not_met_mw, unit],
      ['Monthly Demand Not Met %', obs.monthly_demand_not_met_percent, '%'],
      ['Cumulative Peak Demand', obs.cumulative_peak_demand_mw, unit],
      ['Cumulative Peak Met', obs.cumulative_peak_met_mw, unit],
      ['Cumulative Demand Not Met', obs.cumulative_demand_not_met_mw, unit],
      ['Cumulative Demand Not Met %', obs.cumulative_demand_not_met_percent, '%'],
    ] as const

  const recorded = fields.filter(([, value]) => value != null)
  if (!recorded.length) return null

  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/60 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">Saved CEA reported values ({unit})</p>
      <dl className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {recorded.map(([label, value, valueUnit]) => (
          <div key={label} className="rounded-md border border-slate-800/80 bg-slate-950/60 p-2">
            <dt className="text-[11px] text-slate-500">{label}</dt>
            <dd className="mt-0.5 font-mono text-xs text-slate-200">{String(value)} {valueUnit}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function RegisteredAssetConflictCallout({
  finding,
  evidenceById,
}: {
  finding: ReportFinding
  evidenceById: Map<string, ReportEvidence>
}) {
  if (!finding.finding_id.startsWith('registered-asset-')) return null
  const observations = finding.evidence_ids
    .filter((id) => id.startsWith('grid-observation:'))
    .map((id) => evidenceById.get(id))
    .filter((item): item is ReportEvidence => item != null)
  if (!observations.length) return null

  const hasConflict =
    finding.verification_status === 'conflicting_records'
    || finding.details.observation_conflict_detected === true

  return (
    <div
      className={`mt-3 rounded-lg border p-3 ${
        hasConflict ? 'border-amber-800/70 bg-amber-950/20' : 'border-slate-800 bg-slate-900/60'
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className={`text-xs font-semibold uppercase tracking-wide ${hasConflict ? 'text-amber-200' : 'text-slate-300'}`}>
          {hasConflict ? 'Conflicting source observations' : 'Saved source observations'} ({observations.length})
        </p>
        {hasConflict && (
          <span className="text-[11px] text-amber-300">Preserved without selecting an authoritative source</span>
        )}
      </div>
      <ul className="mt-2 space-y-2">
        {observations.map((obs) => {
          const d = obs.details
          const coords = d.observed_latitude != null && d.observed_longitude != null
            ? `${d.observed_latitude}, ${d.observed_longitude}`
            : null
          return (
            <li key={obs.evidence_id} className="rounded-md border border-slate-800 bg-slate-950/70 p-2.5 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-200">{obs.source_name}</span>
                {obs.verification_status && <StatusTag value={obs.verification_status} />}
                <span className="font-mono text-[11px] text-cyan-300">{obs.evidence_id}</span>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-slate-300">
                {d.observed_name != null && <span>Observed name: <strong>{String(d.observed_name)}</strong></span>}
                {d.observed_voltage_level != null && <span>Voltage: <strong>{String(d.observed_voltage_level)}</strong></span>}
                {d.observed_transformer_rating_mva != null && (
                  <span>Nameplate rating: <strong>{String(d.observed_transformer_rating_mva)} MVA</strong></span>
                )}
                {d.observed_operational_status != null && <span>Status: {String(d.observed_operational_status)}</span>}
                {coords && <span>Coordinates: {coords}</span>}
              </div>
              <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-500">
                {obs.source_reference && <span>Reference: {obs.source_reference}</span>}
                {obs.retrieved_at && <span>Retrieved: {obs.retrieved_at}</span>}
              </div>
              {obs.quality_notes.length > 0 && (
                <p className="mt-1 text-[11px] text-amber-200/90">Notes: {obs.quality_notes.join(' · ')}</p>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function FindingList({
  findings,
  evidenceById,
  onOpenOsm,
}: {
  findings: ReportFinding[]
  evidenceById: Map<string, ReportEvidence>
  onOpenOsm: (evidenceId?: string) => void
}) {
  if (!findings.length) return <p className="mt-3 text-sm text-slate-500">No findings were recorded for this section.</p>
  return (
    <ul className="mt-3 space-y-3">
      {findings.map((finding) => (
        <li key={finding.finding_id} className="rounded-xl border border-slate-800 bg-slate-950/50 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-sm font-semibold text-slate-200">{finding.title}</h4>
            <StatusTag value={finding.evidence_type} />
            {typeof finding.details.status === 'string' && <StatusTag value={finding.details.status} />}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-400">{finding.statement}</p>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            {finding.source_name && <span>Source: {finding.source_name}</span>}
            {finding.source_document_name && <span>Document: {finding.source_document_name}</span>}
            {finding.source_publication_date && <span>Published: {finding.source_publication_date}</span>}
            {finding.retrieved_at && <span>Retrieved: {finding.retrieved_at}</span>}
            {finding.reporting_period_or_vintage && <span>Period/vintage: {finding.reporting_period_or_vintage}</span>}
            {finding.unit && <span>Unit: {finding.unit}</span>}
            {finding.revision_status && <span>Revision: {finding.revision_status}</span>}
            {finding.verification_status && <span>Verification: {readableStatus(finding.verification_status)}</span>}
          </div>
          <EnergyCalculationCallout finding={finding} evidenceById={evidenceById} />
          <CEAMetricsCallout finding={finding} evidenceById={evidenceById} />
          <RegisteredAssetConflictCallout finding={finding} evidenceById={evidenceById} />
          <BulletList title="Quality notes" items={finding.quality_notes} />
          <BulletList title="Assumptions" items={finding.assumptions} />
          <BulletList title="Limitations" items={finding.limitations} />
          {finding.recommended_next_action && (
            <p className="mt-3 text-xs text-cyan-200">Next action: {finding.recommended_next_action}</p>
          )}
          <EvidenceReferences evidenceIds={finding.evidence_ids} onOpenOsm={onOpenOsm} />
          {Object.keys(finding.details).length > 0 && <SavedDetails details={finding.details} title="Inspect finding metadata" />}
        </li>
      ))}
    </ul>
  )
}

function LandIndicatorOverview({ findings }: { findings: ReportFinding[] }) {
  const landIndicators = findings.filter((finding) => finding.finding_id.startsWith('land-'))
  if (!landIndicators.length) return null
  return (
    <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-300">Individual land-indicator statuses</h4>
      <ul className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {landIndicators.map((finding) => {
          const rawStatus = typeof finding.details.status === 'string' ? finding.details.status : finding.evidence_type
          const label = finding.title.replace(/^Land-context indicator:\s*/i, '')
          return (
            <li
              key={finding.finding_id}
              className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs"
            >
              <span className="font-medium text-slate-200">{label}</span>
              <StatusTag value={rawStatus} />
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function SectionCard({
  section,
  evidenceById,
  osmSummary,
  onOpenOsm,
}: {
  section: ReportSection
  evidenceById: Map<string, ReportEvidence>
  osmSummary?: FeasibilityReport['osm_evidence_summary']
  onOpenOsm: (evidenceId?: string) => void
}) {
  return (
    <section className={cardClass}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-white">{section.title}</h3>
          <p className="mt-1 text-sm leading-relaxed text-slate-400">{section.summary}</p>
          {section.section_id === 'land_context' && (
            <p className="mt-2 text-xs text-slate-400">
              Unavailable, failed, inconclusive, or no-mapped-feature results describe evidence coverage only; they do not establish land unsuitability.
            </p>
          )}
          {section.section_id === 'geographic_infrastructure' && osmSummary && osmSummary.total_records > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span>
                {osmSummary.total_records} saved OSM record(s) ({osmSummary.included_in_report} embedded in default report; limit {osmSummary.default_detail_limit}).
              </span>
              <button
                type="button"
                onClick={() => onOpenOsm()}
                className="rounded-md border border-cyan-800/80 bg-cyan-950/40 px-2.5 py-1 font-medium text-cyan-200 hover:bg-cyan-950/70"
              >
                Inspect detailed OSM evidence
              </button>
            </div>
          )}
        </div>
        <StatusTag value={section.coverage_status} />
      </div>
      {section.section_id === 'land_context' && <LandIndicatorOverview findings={section.findings} />}
      <FindingList findings={section.findings} evidenceById={evidenceById} onOpenOsm={onOpenOsm} />
      <BulletList title="Missing information" items={section.missing_information} />
      <BulletList title="Limitations" items={section.limitations} />
      <BulletList title="Recommendations" items={section.recommendations} />
    </section>
  )
}

function evidenceUrl(reference: string | null) {
  if (!reference) return null
  try {
    const url = new URL(reference)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.toString() : null
  } catch {
    return null
  }
}

function OsmEvidenceHighlights({ evidence }: { evidence: ReportEvidence }) {
  if (!evidence.evidence_id.startsWith('osm:')) return null
  const d = evidence.details
  const name = typeof d.name === 'string' && d.name.trim() ? d.name : 'Unnamed OSM feature'
  const category = typeof d.category === 'string' ? d.category : (typeof d.power_tag === 'string' ? d.power_tag : 'unspecified')
  const coords = d.latitude != null && d.longitude != null
    ? `${d.latitude}, ${d.longitude}`
    : 'Not recorded'
  const distanceText = typeof d.distance_m === 'number'
    ? `${d.distance_m} m (${(d.distance_m / 1000).toFixed(2)} km)`
    : 'Not recorded'
  const tags = d.tags && typeof d.tags === 'object' && !Array.isArray(d.tags)
    ? Object.entries(d.tags as Record<string, unknown>)
    : []

  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold text-slate-100">{name}</span>
        <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">{readableStatus(category)}</span>
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <span className="text-slate-500">Coordinates:</span>{' '}
          <span className="font-mono text-slate-200">{coords}</span>
        </div>
        <div>
          <span className="text-slate-500">Distance:</span>{' '}
          <span className="font-mono text-slate-200">{distanceText}</span>
        </div>
        {typeof d.distance_basis === 'string' && (
          <div>
            <span className="text-slate-500">Distance basis:</span>{' '}
            <span className="text-slate-300">{readableStatus(d.distance_basis)}</span>
          </div>
        )}
      </div>
      {typeof d.distance_methodology === 'string' && d.distance_methodology && (
        <p className="mt-2 text-[11px] text-slate-400">
          <span className="text-slate-500">Distance methodology:</span> {d.distance_methodology}
        </p>
      )}
      {tags.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          <span className="text-slate-500">Tags:</span>
          {tags.map(([tagKey, tagVal]) => (
            <span key={tagKey} className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono text-[11px] text-slate-300">
              {tagKey}={String(tagVal)}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

function EvidenceCard({
  evidence,
  highlighted = false,
}: {
  evidence: ReportEvidence
  highlighted?: boolean
}) {
  const href = evidenceUrl(evidence.source_reference)
  return (
    <li
      id={evidenceAnchorId(evidence.evidence_id)}
      data-highlighted={highlighted ? 'true' : undefined}
      className={`scroll-mt-6 rounded-xl border p-4 ${
        highlighted
          ? 'border-cyan-500/80 bg-cyan-950/25 ring-1 ring-cyan-500/40'
          : 'border-slate-800 bg-slate-950/50'
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-sm font-semibold text-slate-200">{evidence.source_name}</h4>
        <StatusTag value={evidence.evidence_type} />
        {evidence.verification_status && <StatusTag value={evidence.verification_status} />}
        {highlighted && (
          <span className="rounded-full border border-cyan-600/80 bg-cyan-950/60 px-2.5 py-1 text-[11px] font-medium text-cyan-200">
            Referenced record
          </span>
        )}
      </div>
      <p className="mt-1 break-all font-mono text-[11px] text-cyan-200">Evidence ID: {evidence.evidence_id}</p>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        {evidence.source_document_name && <span>Document: {evidence.source_document_name}</span>}
        {evidence.source_record_id && <span>Record: {evidence.source_record_id}</span>}
        {evidence.source_publication_date && <span>Published: {evidence.source_publication_date}</span>}
        {evidence.retrieved_at && <span>Retrieved: {evidence.retrieved_at}</span>}
        {evidence.reporting_period_or_vintage && <span>Period/vintage: {evidence.reporting_period_or_vintage}</span>}
        {evidence.unit && <span>Unit: {evidence.unit}</span>}
        {evidence.revision_status && <span>Revision: {evidence.revision_status}</span>}
        {evidence.verification_status && <span>Verification: {readableStatus(evidence.verification_status)}</span>}
      </div>
      {evidence.source_reference && (
        <p className="mt-2 break-all text-xs text-cyan-300">
          {href ? <a href={href} target="_blank" rel="noreferrer">{evidence.source_reference}</a> : evidence.source_reference}
        </p>
      )}
      <OsmEvidenceHighlights evidence={evidence} />
      <BulletList title="Quality notes" items={evidence.quality_notes} />
      <SavedDetails details={evidence.details} />
    </li>
  )
}

type OSMNavigationTarget = {
  evidenceId: string
  nonce: number
}

function OSMEvidenceExplorer({
  assessmentId,
  summary,
  initialRecords,
  isOpen,
  onToggle,
  targetRequest,
  explorerRef,
}: {
  assessmentId: string
  summary: FeasibilityReport['osm_evidence_summary']
  initialRecords: ReportEvidence[]
  isOpen: boolean
  onToggle: (open: boolean) => void
  targetRequest: OSMNavigationTarget | null
  explorerRef: RefObject<HTMLElement | null>
}) {
  const pageLimit = Math.max(1, summary.default_detail_limit || 50)
  const [page, setPage] = useState<OSMEvidencePage>({
    assessment_id: assessmentId,
    total: summary.total_records,
    offset: 0,
    limit: pageLimit,
    records: initialRecords,
  })
  const pageRef = useRef(page)
  useEffect(() => { pageRef.current = page }, [page])

  const [loading, setLoading] = useState(false)
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [highlightedEvidenceId, setHighlightedEvidenceId] = useState<string | null>(null)
  const [missingEvidenceId, setMissingEvidenceId] = useState<string | null>(null)

  const changePage = async (offset: number) => {
    setLoading(true)
    setLoadingMessage('Loading saved records…')
    setError(null)
    setHighlightedEvidenceId(null)
    setMissingEvidenceId(null)
    try {
      const result = await getUnifiedReportOsmEvidence(assessmentId, offset, pageLimit)
      setPage(result)
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : 'Saved OSM evidence could not be loaded.')
    } finally {
      setLoading(false)
      setLoadingMessage(null)
    }
  }

  useEffect(() => {
    if (!targetRequest) return
    const targetId = targetRequest.evidenceId
    if (pageRef.current.records.some((record) => record.evidence_id === targetId)) {
      setHighlightedEvidenceId(targetId)
      return
    }

    let cancelled = false
    setLoading(true)
    setLoadingMessage(`Locating ${targetId}…`)
    setHighlightedEvidenceId(null)

    getUnifiedReportOsmEvidence(assessmentId, 0, pageLimit, targetId)
      .then((result) => {
        if (cancelled) return
        const found = result.records.some((record) => record.evidence_id === targetId)
        if (found) {
          setPage(result)
          setHighlightedEvidenceId(targetId)
        } else {
          setMissingEvidenceId(targetId)
        }
      })
      .catch((reason: unknown) => {
        if (cancelled) return
        setError(reason instanceof Error ? reason.message : 'Saved OSM evidence could not be loaded.')
      })
      .finally(() => {
        if (cancelled) return
        setLoading(false)
        setLoadingMessage(null)
      })

    return () => { cancelled = true }
  }, [assessmentId, pageLimit, targetRequest])

  useEffect(() => {
    if (!isOpen || !highlightedEvidenceId) return
    const element = document.getElementById(evidenceAnchorId(highlightedEvidenceId))
    if (element && typeof element.scrollIntoView === 'function') {
      element.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [isOpen, highlightedEvidenceId, page.offset])

  const previousOffset = Math.max(0, page.offset - page.limit)
  const nextOffset = page.offset + page.limit
  const firstVisible = page.total === 0 ? 0 : page.offset + 1
  const lastVisible = Math.min(page.total, page.offset + page.records.length)

  return (
    <section
      id="osm-evidence-explorer"
      ref={explorerRef}
      className={`${cardClass} scroll-mt-5`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="inline text-base font-semibold text-white">Detailed OSM evidence</h3>
          <span className="ml-3 text-sm text-slate-400">
            {summary.total_records} saved record(s); {summary.included_in_report} included in the default report
          </span>
        </div>
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={() => onToggle(!isOpen)}
          className="rounded-md border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-slate-800"
        >
          {isOpen ? 'Hide OSM records' : 'Show OSM records'}
        </button>
      </div>
      {isOpen && (
        <>
          <p className="mt-3 text-xs leading-relaxed text-slate-400">
            Records are community-mapped and unverified. Detailed saved tags, coordinates, distances, distance methodology, source identity, and quality flags are shown one page at a time. Default report limit: {summary.default_detail_limit}.
          </p>
          {summary.conflicting_identity_count > 0 && (
            <p className="mt-2 text-xs text-amber-200">
              {summary.conflicting_identity_count} OSM element identity group(s) contain conflicting saved records; all variants are retained.
            </p>
          )}
          {missingEvidenceId && (
            <p role="status" className="mt-2 rounded-lg border border-amber-800/70 bg-amber-950/30 px-3 py-2 text-xs text-amber-200">
              Referenced OSM evidence record {missingEvidenceId} was not found in the saved OSM snapshot.
            </p>
          )}
          {summary.total_records === 0 ? (
            <p className="mt-3 text-sm text-slate-400">No OSM feature records were saved with this assessment.</p>
          ) : (
            <>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400">
                <span role={loading ? 'status' : undefined}>
                  {loading ? (loadingMessage ?? 'Loading saved records…') : `Showing ${firstVisible}–${lastVisible} of ${page.total}`}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={loading || page.offset === 0}
                    onClick={() => void changePage(previousOffset)}
                    className="rounded-md border border-slate-700 px-3 py-1.5 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={loading || nextOffset >= page.total}
                    onClick={() => void changePage(nextOffset)}
                    className="rounded-md border border-slate-700 px-3 py-1.5 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
              {error && <p role="alert" className="mt-2 text-sm text-rose-300">{error}</p>}
              {page.records.length === 0 && page.total > 0 ? (
                <div className="mt-3">
                  <button
                    type="button"
                    onClick={() => void changePage(0)}
                    className="rounded-md border border-cyan-800 bg-cyan-950/40 px-3 py-1.5 text-xs text-cyan-200"
                  >
                    Load first page of saved OSM records
                  </button>
                </div>
              ) : (
                <ul className="mt-3 space-y-3">
                  {page.records.map((evidence) => (
                    <EvidenceCard
                      key={evidence.evidence_id}
                      evidence={evidence}
                      highlighted={evidence.evidence_id === highlightedEvidenceId}
                    />
                  ))}
                </ul>
              )}
            </>
          )}
        </>
      )}
    </section>
  )
}

function FacilityProfileCard({
  report,
  section,
  evidenceById,
  onOpenOsm,
}: {
  report: FeasibilityReport
  section?: ReportSection
  evidenceById: Map<string, ReportEvidence>
  onOpenOsm: (evidenceId?: string) => void
}) {
  const profile = report.facility_profile.profile
  const rows = profile ? Object.entries(profile) : []

  return (
    <section className={cardClass}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-base font-semibold text-white">Facility profile</h3>
        <StatusTag value={report.facility_profile.coverage_status} />
      </div>
      {report.facility_profile.message && <p className="mt-3 text-sm text-amber-200">{report.facility_profile.message}</p>}
      {report.facility_profile.captured_at && <p className="mt-2 text-xs text-slate-500">Saved at {report.facility_profile.captured_at}</p>}
      {rows.length > 0 ? (
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map(([key, value]) => (
            <div key={key} className="min-w-0 rounded-lg border border-slate-800 bg-slate-950/50 p-3">
              <dt className="text-xs text-slate-500">{fieldLabel(key)}</dt>
              <dd className={`mt-1 break-words whitespace-pre-wrap text-sm ${value == null || value === '' ? 'text-slate-500 italic' : 'text-slate-200'}`}>
                {displayValue(value)}
              </dd>
            </div>
          ))}
        </dl>
      ) : !report.facility_profile.message ? (
        <p className="mt-3 text-sm text-slate-500">No facility profile fields were saved in this assessment snapshot.</p>
      ) : null}
      {section && <FindingList findings={section.findings} evidenceById={evidenceById} onOpenOsm={onOpenOsm} />}
      {section && <BulletList title="Missing information" items={section.missing_information} />}
      {section && <BulletList title="Limitations" items={section.limitations} />}
    </section>
  )
}

type UnifiedReportPanelProps = {
  id: string
  initialReport?: FeasibilityReport | null
  reportLoading?: boolean
  reportError?: string | null
}

export function UnifiedReportPanel(props: UnifiedReportPanelProps) {
  return <UnifiedReportPanelContent key={props.id} {...props} />
}

function UnifiedReportPanelContent({
  id,
  initialReport,
  reportLoading,
  reportError,
}: UnifiedReportPanelProps) {
  const [fetchedReport, setFetchedReport] = useState<FeasibilityReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [downloadingPdf, setDownloadingPdf] = useState(false)
  const [pdfError, setPdfError] = useState<string | null>(null)
  const [osmExplorerOpen, setOsmExplorerOpen] = useState(false)
  const [osmTarget, setOsmTarget] = useState<OSMNavigationTarget | null>(null)
  const osmExplorerRef = useRef<HTMLElement>(null)
  const report = initialReport !== undefined ? initialReport : fetchedReport

  const handleDownloadPdf = async () => {
    if (downloadingPdf || !report) return
    setDownloadingPdf(true)
    setPdfError(null)
    try {
      await downloadUnifiedReportPdf(report.assessment_id)
    } catch (err: unknown) {
      setPdfError(err instanceof Error ? err.message : 'The PDF report could not be downloaded.')
    } finally {
      setDownloadingPdf(false)
    }
  }

  const evidenceById = useMemo(
    () => new Map((report?.evidence_register ?? []).map((evidence) => [evidence.evidence_id, evidence])),
    [report?.evidence_register],
  )
  const osmEvidence = useMemo(
    () => (report?.evidence_register ?? []).filter((evidence) => evidence.evidence_id.startsWith('osm:')),
    [report?.evidence_register],
  )

  const openOsmExplorer = (evidenceId?: string) => {
    setOsmExplorerOpen(true)
    if (evidenceId) {
      setOsmTarget((previous) => ({
        evidenceId,
        nonce: (previous?.nonce ?? 0) + 1,
      }))
    } else {
      setOsmTarget(null)
    }
    if (osmExplorerRef.current && typeof osmExplorerRef.current.scrollIntoView === 'function') {
      osmExplorerRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  useEffect(() => {
    if (initialReport !== undefined) return
    let active = true
    getUnifiedReport(id)
      .then((result) => {
        if (active) setFetchedReport(result)
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'The unified report could not be loaded.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [id, initialReport])

  const isLoading = initialReport !== undefined ? (reportLoading ?? false) : loading
  const errorMessage = initialReport !== undefined ? reportError : error

  if (isLoading) {
    return <p role="status" className="text-sm text-slate-400">Loading unified feasibility report…</p>
  }
  if (errorMessage) {
    return (
      <div role="alert" className="rounded-xl border border-rose-900/70 bg-rose-950/30 p-4 text-sm text-rose-200">
        <p className="font-semibold">Report unavailable</p>
        <p className="mt-1">{errorMessage}</p>
      </div>
    )
  }
  if (!report) {
    return <p className="text-sm text-slate-400">No report data was returned for this assessment.</p>
  }

  const sections = Array.isArray(report.sections) ? report.sections : []
  const executiveSection = sections.find((section) => section.section_id === 'executive_summary')
  const facilitySection = sections.find((section) => section.section_id === 'facility_profile')
  const summarySections = [
    'executive_summary',
    'facility_profile',
    'evidence_source_register',
    'technical_gaps_and_risks',
    'recommended_next_actions',
    'methodology_and_limitations',
  ]
  const remainingSections = sections.filter((section) => !summarySections.includes(section.section_id))
  const evidenceSection = sections.find((section) => section.section_id === 'evidence_source_register')
  const technicalSection = sections.find((section) => section.section_id === 'technical_gaps_and_risks')
  const actionsSection = sections.find((section) => section.section_id === 'recommended_next_actions')
  const methodologySection = sections.find((section) => section.section_id === 'methodology_and_limitations')
  const standardEvidence = report.evidence_register.filter((evidence) => !evidence.evidence_id.startsWith('osm:'))
  const osmSummary = report.osm_evidence_summary ?? {
    source_feature_count: osmEvidence.length,
    total_records: osmEvidence.length,
    included_in_report: osmEvidence.length,
    omitted_from_report: 0,
    exact_duplicates_deduplicated: 0,
    conflicting_identity_count: 0,
    default_detail_limit: 50,
    detail_endpoint: `/api/v2/assessments/${report.assessment_id}/report/osm-evidence`,
  }
  const recordedActionTexts = new Set(report.recommended_next_actions.map((item) => item.action))
  const extraRecommendations = (actionsSection?.recommendations ?? []).filter(
    (item) => !recordedActionTexts.has(item),
  )
  const createdTzLabel = report.assessment_created_at_timezone === 'unknown'
    ? 'timezone unknown'
    : `timezone ${report.assessment_created_at_timezone}`
  const generatedTzLabel = report.report_generated_at_timezone ?? 'UTC'

  return (
    <div className="space-y-4">
      <header className={cardClass}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold text-white">
              <FileText className="h-5 w-5 text-cyan-300" /> Unified Feasibility Report
            </h2>
            <p className="mt-2 text-xs text-slate-400">
              Schema v{report.report_schema_version} · Assessment {report.assessment_id}
            </p>
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
              <span>Assessment created: {report.assessment_created_at} ({createdTzLabel})</span>
              <span>Report generated: {report.report_generated_at} ({generatedTzLabel})</span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleDownloadPdf}
              disabled={downloadingPdf}
              aria-busy={downloadingPdf}
              className="inline-flex items-center gap-2 rounded-xl border border-teal-500/40 bg-teal-500/20 px-3.5 py-2 text-xs font-semibold text-teal-200 transition-colors hover:bg-teal-500/30 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {downloadingPdf ? (
                <>
                  <span className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-teal-300 border-t-transparent" />
                  <span>Downloading PDF…</span>
                </>
              ) : (
                <>
                  <Download className="h-4 w-4 text-teal-300" />
                  <span>Download PDF Report</span>
                </>
              )}
            </button>
            <StatusTag value={report.executive_summary.coverage_status} />
          </div>
        </div>
        {pdfError && (
          <div role="alert" className="mt-3 flex items-start justify-between gap-2 rounded-xl border border-rose-900/70 bg-rose-950/40 p-3 text-xs text-rose-200">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <div>
                <p className="font-semibold">PDF download failed</p>
                <p className="mt-0.5 text-rose-300">{pdfError}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setPdfError(null)}
              className="rounded px-1.5 py-0.5 text-xs text-rose-400 hover:bg-rose-900/40 hover:text-rose-200"
              aria-label="Dismiss PDF download error"
            >
              Dismiss
            </button>
          </div>
        )}
        <p className="mt-4 rounded-xl border border-amber-900/50 bg-amber-950/20 p-4 text-sm leading-relaxed text-amber-100">
          {report.determination}
        </p>
        {report.report_quality && report.report_quality.conflicting_evidence_id_count > 0 && (
          <div className="mt-3 rounded-xl border border-rose-900/60 bg-rose-950/25 p-3.5 text-xs text-rose-100">
            <p className="font-semibold">
              Report quality notice: {report.report_quality.conflicting_evidence_id_count} conflicting evidence ID group(s) detected
            </p>
            <p className="mt-1 text-rose-200/90">
              Conflicting records were retained separately rather than silently keeping the first record. Review the Evidence and source register below.
            </p>
          </div>
        )}
      </header>

      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">Executive summary</h3>
          <StatusTag value={report.executive_summary.coverage_status} />
        </div>
        {report.executive_summary.general_screening_label && (
          <p className="mt-3 text-xs text-slate-400">General screening label: {report.executive_summary.general_screening_label}</p>
        )}
        <p className="mt-3 text-sm leading-relaxed text-slate-300">{report.executive_summary.summary}</p>
        {executiveSection && <FindingList findings={executiveSection.findings} evidenceById={evidenceById} onOpenOsm={openOsmExplorer} />}
        {executiveSection && <BulletList title="Missing information" items={executiveSection.missing_information} />}
        {executiveSection && <BulletList title="Limitations" items={executiveSection.limitations} />}
        {executiveSection && <BulletList title="Recommendations" items={executiveSection.recommendations} />}
      </section>

      <FacilityProfileCard report={report} section={facilitySection} evidenceById={evidenceById} onOpenOsm={openOsmExplorer} />

      <div className="space-y-4">
        <h3 className="px-1 text-xs font-semibold uppercase tracking-widest text-slate-400">Report sections</h3>
        {remainingSections.length ? remainingSections.map((section) => (
          <SectionCard
            key={section.section_id}
            section={section}
            evidenceById={evidenceById}
            osmSummary={osmSummary}
            onOpenOsm={openOsmExplorer}
          />
        )) : (
          <p className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm text-slate-400">No additional report sections were returned.</p>
        )}
      </div>

      <OSMEvidenceExplorer
        key={report.assessment_id}
        assessmentId={report.assessment_id}
        summary={osmSummary}
        initialRecords={osmEvidence}
        isOpen={osmExplorerOpen}
        onToggle={setOsmExplorerOpen}
        targetRequest={osmTarget}
        explorerRef={osmExplorerRef}
      />

      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">Evidence and source register</h3>
          {evidenceSection && <StatusTag value={evidenceSection.coverage_status} />}
        </div>
        {evidenceSection && <p className="mt-2 text-sm text-slate-400">{evidenceSection.summary}</p>}
        {evidenceSection && evidenceSection.findings.length > 0 && (
          <FindingList findings={evidenceSection.findings} evidenceById={evidenceById} onOpenOsm={openOsmExplorer} />
        )}
        {standardEvidence.length ? (
          <ul className="mt-3 space-y-3">{standardEvidence.map((evidence) => <EvidenceCard key={evidence.evidence_id} evidence={evidence} />)}</ul>
        ) : (
          <p className="mt-3 text-sm text-slate-400">No non-OSM evidence references were saved with this assessment.</p>
        )}
        {evidenceSection && <BulletList title="Missing information" items={evidenceSection.missing_information} />}
        {evidenceSection && <BulletList title="Limitations" items={evidenceSection.limitations} />}
      </section>

      <section className={cardClass}>
        <div className="flex flex-wrap items-center gap-3">
          <h3 className="flex items-center gap-2 text-base font-semibold text-white">
            <AlertTriangle className="h-4 w-4 text-amber-300" /> Technical gaps and risks
          </h3>
          {technicalSection && <StatusTag value={technicalSection.coverage_status} />}
        </div>
        {technicalSection && <p className="mt-2 text-sm text-slate-400">{technicalSection.summary}</p>}
        {technicalSection?.findings.length ? (
          <FindingList findings={technicalSection.findings} evidenceById={evidenceById} onOpenOsm={openOsmExplorer} />
        ) : report.technical_gaps_and_risks.length ? (
          <ul className="mt-3 space-y-3">
            {report.technical_gaps_and_risks.map((issue, index) => (
              <li key={`${issue.issue_type}-${index}`} className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
                <div className="flex items-center gap-2"><StatusTag value={issue.issue_type} /><span className="text-sm text-slate-300">{issue.description}</span></div>
                <EvidenceReferences evidenceIds={issue.evidence_ids} onOpenOsm={openOsmExplorer} />
              </li>
            ))}
          </ul>
        ) : <p className="mt-3 text-sm text-slate-400">No technical gaps or risks were saved in this assessment.</p>}
        {technicalSection && <BulletList title="Missing information" items={technicalSection.missing_information} />}
        {technicalSection && <BulletList title="Limitations" items={technicalSection.limitations} />}
      </section>

      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">Recommended next actions</h3>
          {actionsSection && <StatusTag value={actionsSection.coverage_status} />}
        </div>
        {actionsSection && <p className="mt-2 text-sm text-slate-400">{actionsSection.summary}</p>}
        {report.recommended_next_actions.length ? (
          <ol className="mt-3 list-decimal space-y-3 pl-5 text-sm text-slate-300">
            {report.recommended_next_actions.map((action, index) => (
              <li key={`${action.action}-${index}`}>
                <p>{action.action}</p>
                {action.origin && <p className="mt-1 text-xs text-teal-300">Origin: {action.origin}</p>}
                {action.rationale && <p className="mt-1 text-xs text-slate-500">{action.rationale}</p>}
                {action.provenance && <pre className="mt-1 overflow-auto text-xs text-slate-500">{JSON.stringify(action.provenance, null, 2)}</pre>}
                <EvidenceReferences evidenceIds={action.evidence_ids} onOpenOsm={openOsmExplorer} />
              </li>
            ))}
          </ol>
        ) : <p className="mt-3 text-sm text-slate-400">No next actions were recorded.</p>}
        {extraRecommendations.length > 0 && <BulletList title="Additional recommendations" items={extraRecommendations} />}
      </section>

      <section className={cardClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">Methodology and limitations</h3>
          {methodologySection && <StatusTag value={methodologySection.coverage_status} />}
        </div>
        {methodologySection && <p className="mt-2 text-sm text-slate-400">{methodologySection.summary}</p>}
        {report.methodology_and_limitations.length ? (
          <ul className="mt-3 space-y-1.5 text-sm text-slate-400">
            {report.methodology_and_limitations.map((item, index) => <li key={`${item}-${index}`}>• {item}</li>)}
          </ul>
        ) : <p className="mt-3 text-sm text-slate-400">No methodology notes were returned.</p>}
        {methodologySection && <BulletList title="Missing information" items={methodologySection.missing_information} />}
      </section>
    </div>
  )
}
