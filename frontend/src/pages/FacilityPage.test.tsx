import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { FacilityPage } from './FacilityPage'
import { getFacility, listFacilityAssessments } from '../services/api'
import type { Assessment, Facility } from '../types'
import { PRELIMINARY_SCREENING_DISCLAIMER } from '../services/assessmentDisplay'

vi.mock('../services/api', () => ({
  createAssessment: vi.fn(), getFacility: vi.fn(), listFacilityAssessments: vi.fn(),
}))

afterEach(() => { cleanup(); vi.resetAllMocks() })

it('shows the current neutral wording and disclaimer in facility history', async () => {
  vi.mocked(getFacility).mockResolvedValue({
    id: 'facility-1', name: 'Test site', facility_type: 'manufacturing', state: 'Karnataka',
    latitude: 12.97, longitude: 77.59,
  } as Facility)
  vi.mocked(listFacilityAssessments).mockResolvedValue([{
    id: 'assessment-1', facility_id: 'facility-1', created_at: '2026-11-01T10:00:00Z',
    screening: { category: 'positive_preliminary_indicators', category_label: 'Positive preliminary indicators' },
  } as unknown as Assessment])

  render(<MemoryRouter initialEntries={['/facilities/facility-1']}><Routes><Route path="/facilities/:facilityId" element={<FacilityPage />} /></Routes></MemoryRouter>)
  expect(await screen.findByText('Preliminary screening signals present')).toBeTruthy()
  expect(screen.getByText(PRELIMINARY_SCREENING_DISCLAIMER)).toBeTruthy()
  expect(screen.getByText('Preliminary screening signals present').className).toContain('border-sky')
})

it('displays "Not provided" when facility operating schedule values are missing', async () => {
  vi.mocked(getFacility).mockResolvedValue({
    id: 'facility-missing-sched',
    name: 'Schedule Missing Unit',
    facility_type: 'manufacturing',
    state: 'Karnataka',
    latitude: 12.97,
    longitude: 77.59,
    operating_hours_per_day: null,
    operating_days_per_month: null,
  } as unknown as Facility)
  vi.mocked(listFacilityAssessments).mockResolvedValue([])

  render(
    <MemoryRouter initialEntries={['/facilities/facility-missing-sched']}>
      <Routes>
        <Route path="/facilities/:facilityId" element={<FacilityPage />} />
      </Routes>
    </MemoryRouter>,
  )

  expect(await screen.findByText('Schedule Missing Unit')).toBeTruthy()
  expect(screen.getByText('Not provided')).toBeTruthy()
  expect(screen.queryByText(/16h\s*\/\s*26d/)).toBeNull()
})

it('displays actual schedule when operating hours and days are provided', async () => {
  vi.mocked(getFacility).mockResolvedValue({
    id: 'facility-with-sched',
    name: 'Schedule Provided Unit',
    facility_type: 'manufacturing',
    state: 'Karnataka',
    latitude: 12.97,
    longitude: 77.59,
    operating_hours_per_day: 12,
    operating_days_per_month: 24,
  } as unknown as Facility)
  vi.mocked(listFacilityAssessments).mockResolvedValue([])

  render(
    <MemoryRouter initialEntries={['/facilities/facility-with-sched']}>
      <Routes>
        <Route path="/facilities/:facilityId" element={<FacilityPage />} />
      </Routes>
    </MemoryRouter>,
  )

  expect(await screen.findByText('Schedule Provided Unit')).toBeTruthy()
  expect(screen.getByText('12h / 24d')).toBeTruthy()
})
