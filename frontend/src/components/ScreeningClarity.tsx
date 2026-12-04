import type { ScreeningResult } from '../types'
import { isPreliminaryScreeningSignal, PRELIMINARY_SCREENING_DISCLAIMER, screeningCategoryLabel } from '../services/assessmentDisplay'
import { StatusBanner } from './StatusBanner'

export function GeneralScreeningStatus({ screening }: { screening: ScreeningResult }) {
  const preliminary = isPreliminaryScreeningSignal(screening.category, screening.category_label)
  return (
    <StatusBanner
      tone={preliminary ? 'info' : screening.category === 'insufficient_data' ? 'warn' : 'info'}
      title={screeningCategoryLabel(screening.category, screening.category_label)}
    >
      {PRELIMINARY_SCREENING_DISCLAIMER}
    </StatusBanner>
  )
}

export function ScreeningCategoryBadge({ category, categoryLabel }: { category: string; categoryLabel: string }) {
  const preliminary = isPreliminaryScreeningSignal(category, categoryLabel)
  return (
    <span
      className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${
        preliminary
          ? 'border-sky-500/30 bg-sky-500/10 text-sky-200'
          : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
      }`}
    >
      {screeningCategoryLabel(category, categoryLabel)}
    </span>
  )
}

export function PreliminaryScreeningDisclaimer() {
  return (
    <p role="note" className="rounded-lg border border-sky-900/60 bg-sky-950/30 px-3 py-2 text-xs leading-relaxed text-sky-100">
      {PRELIMINARY_SCREENING_DISCLAIMER}
    </p>
  )
}
