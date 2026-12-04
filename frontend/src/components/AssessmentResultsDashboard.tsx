import type { ReactNode } from 'react'
import { AlertCircle, ArrowDown, Check, ClipboardList, MapPin, ShieldAlert } from 'lucide-react'
import type { Assessment, FeasibilityReport } from '../types'
import { GridEvidenceOverview } from './GridEvidenceOverview'
import {
  deriveAssessmentActions,
  deriveAssessmentIndicators,
  deriveAssessmentSummary,
  type AssessmentAction,
  type AssessmentSummary,
  type DisplayStatus,
  type Indicator,
} from '../services/assessmentResults'

const statusStyles: Record<DisplayStatus, string> = {
  Estimated: 'bg-blue-50 text-blue-800 ring-blue-200',
  Available: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  Verified: 'bg-teal-50 text-teal-800 ring-teal-200',
  'Insufficient data': 'bg-amber-50 text-amber-900 ring-amber-200',
  'Not recorded': 'bg-slate-100 text-slate-700 ring-slate-200',
  Unavailable: 'bg-slate-100 text-slate-700 ring-slate-200',
  'Further verification required': 'bg-orange-50 text-orange-900 ring-orange-200',
  'Not implemented': 'bg-rose-50 text-rose-800 ring-rose-200',
}

export function StatusPill({ status }: { status: DisplayStatus }) {
  return <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${statusStyles[status]}`}>{status}</span>
}

export function OverallAssessmentSummary({ summary }: { summary: AssessmentSummary }) {
  return (
    <section aria-labelledby="overall-summary-title" className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-7">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-teal-800">Assessment summary</p>
          <h1 id="overall-summary-title" className="mt-1 text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">{summary.facilityName}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
            <span className="inline-flex items-center gap-1.5"><MapPin aria-hidden="true" className="h-4 w-4" />Assessment date: {new Date(summary.assessmentDate).toLocaleDateString()}</span>
            <span>Preliminary screening: <strong className="font-semibold text-slate-800">{summary.category}</strong></span>
          </div>
        </div>
        <a href="#assessment-details" className="inline-flex items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700">
          Review details <ArrowDown aria-hidden="true" className="h-4 w-4" />
        </a>
      </div>

      <div className="mt-5 rounded-xl border-l-4 border-amber-500 bg-amber-50 p-4" role="note" aria-label="Grid feasibility determination">
        <div className="flex gap-3">
          <ShieldAlert aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" />
          <div>
            <p className="font-semibold text-slate-950">Site-specific grid feasibility has not been determined.</p>
            <p className="mt-1 text-sm leading-relaxed text-slate-700">This is a preliminary review of the information saved with this assessment. Nearby infrastructure and regional data do not confirm a connection or available capacity.</p>
          </div>
        </div>
      </div>

      {summary.categoryExplanation && <p className="mt-4 text-sm leading-relaxed text-slate-700"><strong>Screening explanation: </strong>{summary.categoryExplanation}</p>}
      <p className="mt-2 text-sm leading-relaxed text-slate-700">{summary.explanation}</p>

      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <SummaryList title="Positive indicators" items={summary.positiveFindings} empty="No positive indicators were recorded." tone="positive" />
        <SummaryList title="Unresolved issues" items={summary.unresolvedIssues} empty="No specific unresolved issues were recorded in the summary fields." tone="attention" />
        <SummaryList title="Important limitations" items={summary.limitations} empty="See the detailed sections for module-specific limitations." tone="neutral" />
      </div>
    </section>
  )
}

function SummaryList({ title, items, empty, tone }: { title: string; items: string[]; empty: string; tone: 'positive' | 'attention' | 'neutral' }) {
  const iconClass = tone === 'positive' ? 'text-emerald-700' : tone === 'attention' ? 'text-amber-800' : 'text-slate-500'
  const Icon = tone === 'positive' ? Check : AlertCircle
  return (
    <div className="rounded-xl bg-slate-50 p-4">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Icon aria-hidden="true" className={`h-4 w-4 ${iconClass}`} />{title}</h2>
      {items.length ? <ul className="mt-2 space-y-1.5 text-sm leading-relaxed text-slate-700">{items.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="mt-2 text-sm text-slate-600">{empty}</p>}
    </div>
  )
}

export function AssessmentIndicatorGrid({ indicators }: { indicators: Indicator[] }) {
  return (
    <section aria-labelledby="assessment-indicators-title">
      <div className="mb-3 flex items-end justify-between gap-3">
        <div><p className="text-xs font-semibold uppercase tracking-[0.14em] text-teal-800">At a glance</p><h2 id="assessment-indicators-title" className="mt-1 text-xl font-bold text-slate-950">Key assessment indicators</h2></div>
        <p className="hidden text-xs text-slate-600 sm:block">Statuses describe evidence coverage or estimate type, not feasibility.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {indicators.map((indicator) => <AssessmentIndicatorCard key={indicator.id} indicator={indicator} />)}
      </div>
    </section>
  )
}

export function AssessmentIndicatorCard({ indicator }: { indicator: Indicator }) {
  const target = indicator.id === 'energy' ? 'detail-energy'
    : indicator.id === 'grid' ? 'detail-grid'
      : indicator.id === 'regulatory' ? 'detail-regulatory'
        : indicator.id === 'cost' ? 'detail-cost' : 'detail-renewables'
  return (
    <article className="flex min-h-44 flex-col rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <div className="flex items-start justify-between gap-2"><h3 className="text-sm font-semibold text-slate-900">{indicator.title}</h3><StatusPill status={indicator.status} /></div>
      <p className="mt-3 text-base font-bold leading-snug text-slate-950">{indicator.value}</p>
      <p className="mt-1 text-xs leading-relaxed text-slate-600">{indicator.explanation}</p>
      {indicator.details.length > 0 && <ul className="mt-3 space-y-1 text-xs leading-relaxed text-slate-600">{indicator.details.slice(0, 2).map((detail) => <li key={detail}>{detail}</li>)}</ul>}
      <a className="mt-auto pt-3 text-xs font-semibold text-teal-800 underline decoration-teal-300 underline-offset-2 hover:text-teal-950 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700" href={`#${target}`} onClick={() => { document.getElementById(target)?.setAttribute('open', '') }}>View details</a>
    </article>
  )
}

export function ImportantActions({ actions }: { actions: AssessmentAction[] }) {
  return (
    <section aria-labelledby="important-actions-title" className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-6">
      <div className="flex items-center gap-2"><ClipboardList aria-hidden="true" className="h-5 w-5 text-teal-800" /><h2 id="important-actions-title" className="text-lg font-bold text-slate-950">Important actions</h2></div>
      {actions.length ? <ol className="mt-4 grid gap-3 md:grid-cols-2">{actions.map((item) => <li key={item.action} className="rounded-xl bg-slate-50 p-4">
        <p className="text-sm font-semibold text-slate-900">{item.action}</p>
        {item.reasons.map((reason) => <p key={reason} className="mt-1 text-xs leading-relaxed text-slate-600">{reason}</p>)}
        <p className="mt-2 text-[11px] font-medium text-slate-500">Source: {item.sources.join(' · ')}</p>
      </li>)}</ol> : <p className="mt-3 text-sm text-slate-600">No follow-up actions were recorded.</p>}
    </section>
  )
}

export function AssessmentResultsDashboard({ children }: { children: ReactNode }) {
  return <div className="mx-auto max-w-7xl space-y-5 rounded-2xl bg-slate-100 p-3 text-slate-900 sm:p-5">{children}</div>
}

export function ExpandableAssessmentSection({ id, title, summary, children, initiallyOpen = false }: { id: string; title: string; summary?: string; children: ReactNode; initiallyOpen?: boolean }) {
  return (
    <details id={id} open={initiallyOpen} className="group rounded-xl bg-white shadow-sm ring-1 ring-slate-200 open:pb-4">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-4 py-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal-700 sm:px-5 [&::-webkit-details-marker]:hidden">
        <span><span className="block text-base font-semibold text-slate-950">{title}</span>{summary && <span className="mt-1 block text-xs leading-relaxed text-slate-600">{summary}</span>}</span>
        <span aria-hidden="true" className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-100 text-slate-700 transition-transform group-open:rotate-180">⌄</span>
      </summary>
      <div className="px-3 pt-2 sm:px-5">{children}</div>
    </details>
  )
}

export function DashboardSummaryAndIndicators({ assessment, report, regulatoryCorpusStatus, regulatoryCorpusUnavailable = false }: { assessment: Assessment; report?: FeasibilityReport | null; regulatoryCorpusStatus?: string | null; regulatoryCorpusUnavailable?: boolean }) {
  const summary = deriveAssessmentSummary(assessment, report)
  const indicators = deriveAssessmentIndicators(assessment, report, regulatoryCorpusStatus, regulatoryCorpusUnavailable)
  const actions = deriveAssessmentActions(assessment, report)
  return <>
    <OverallAssessmentSummary summary={summary} />
    <GridEvidenceOverview assessment={assessment} />
    <AssessmentIndicatorGrid indicators={indicators} />
    <ImportantActions actions={actions} />
  </>
}
