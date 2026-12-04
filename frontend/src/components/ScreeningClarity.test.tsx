import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { GeneralScreeningStatus, PreliminaryScreeningDisclaimer, ScreeningCategoryBadge } from './ScreeningClarity'
import type { ScreeningResult } from '../types'
import { PRELIMINARY_SCREENING_DISCLAIMER, screeningCategoryLabel } from '../services/assessmentDisplay'

afterEach(() => cleanup())

const screening = {
  category: 'positive_preliminary_indicators',
  category_label: 'Positive preliminary indicators',
  category_reason: 'Preliminary signals only.',
  disclaimer: 'Legacy wording.',
  rules: [], positive_indicators: [], risks_and_uncertainties: [], missing_information: [], recommended_next_steps: [],
  site_specific_capacity: { evaluated: false, confirmed_spare_capacity: false, official_approval: false, available_connection: false, message: '' },
  distance_type: 'straight_line_geodesic', distance_type_note: '',
} as ScreeningResult

describe('screening clarity wording and styling', () => {
  it('uses the approved neutral wording and persistent disclaimer in the assessment banner', () => {
    const { container } = render(<GeneralScreeningStatus screening={screening} />)
    expect(screen.getByText('Preliminary screening signals present')).toBeTruthy()
    expect(screen.getByText(PRELIMINARY_SCREENING_DISCLAIMER)).toBeTruthy()
    expect(container.firstElementChild?.className).toContain('border-sky')
    expect(container.firstElementChild?.className).not.toContain('emerald')
  })

  it('normalizes legacy positive labels and keeps history badges neutral', () => {
    expect(screeningCategoryLabel('positive_preliminary_indicators', 'Positive preliminary indicators')).toBe('Preliminary screening signals present')
    const { container } = render(<ScreeningCategoryBadge category="positive_preliminary_indicators" categoryLabel="Positive preliminary indicators" />)
    expect(screen.getByText('Preliminary screening signals present')).toBeTruthy()
    expect(container.firstElementChild?.className).toContain('border-sky')
    expect(container.firstElementChild?.className).not.toContain('emerald')
  })

  it('shows the same disclaimer in history views', () => {
    render(<PreliminaryScreeningDisclaimer />)
    expect(screen.getByRole('note').textContent).toBe(PRELIMINARY_SCREENING_DISCLAIMER)
  })
})
