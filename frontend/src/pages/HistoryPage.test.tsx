import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { HistoryPage } from './HistoryPage'
import { listAssessments } from '../services/api'
import type { Assessment } from '../types'
import { PRELIMINARY_SCREENING_DISCLAIMER } from '../services/assessmentDisplay'

vi.mock('../services/api', () => ({ listAssessments: vi.fn() }))

afterEach(() => { cleanup(); vi.resetAllMocks() })

it('shows the current neutral wording and disclaimer for a historical screening row', async () => {
  vi.mocked(listAssessments).mockResolvedValue([{
    id: 'assessment-1', created_at: '2026-11-01T10:00:00Z',
    facility: { id: 'facility-1', name: 'Test site', facility_type: 'manufacturing', state: 'Karnataka', latitude: 12.97, longitude: 77.59 },
    screening: { category: 'positive_preliminary_indicators', category_label: 'Positive preliminary indicators' },
    energy: { monthly_energy_mwh: 80 },
  } as unknown as Assessment])

  const { container } = render(<MemoryRouter><HistoryPage /></MemoryRouter>)
  expect(await screen.findByText('Preliminary screening signals present')).toBeTruthy()
  expect(screen.getByText(PRELIMINARY_SCREENING_DISCLAIMER)).toBeTruthy()
  const badge = screen.getByText('Preliminary screening signals present')
  expect(badge.className).toContain('border-sky')
  expect(container.querySelector('.text-emerald-300')).toBeNull()
})

it('labels assessments without a facility snapshot instead of showing a current profile', async () => {
  vi.mocked(listAssessments).mockResolvedValue([{
    id: 'assessment-legacy', created_at: '2026-10-01T10:00:00Z', facility: null,
    facility_snapshot: {
      status: 'not_recorded', schema_version: null, captured_at: null, profile: null,
      message: 'No facility profile snapshot was recorded for this assessment. The current facility record is not used to reconstruct historical values.',
    },
    screening: { category: 'insufficient_data', category_label: 'Insufficient data' },
    energy: { monthly_energy_mwh: null },
  } as unknown as Assessment])

  render(<MemoryRouter><HistoryPage /></MemoryRouter>)
  expect(await screen.findByText('Facility profile not recorded')).toBeTruthy()
  expect(screen.getByText(/current facility record is not used to reconstruct historical values/i)).toBeTruthy()
})
