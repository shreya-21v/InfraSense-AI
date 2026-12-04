import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { CEARegionalContext } from './CEARegionalContext'
import { getCEARegionalObservations } from '../services/api'

vi.mock('../services/api', () => ({
  getCEARegionalObservations: vi.fn((metric: 'energy' | 'peak') => Promise.resolve(metric === 'energy' ? [{
    id: 'e1', geography_type: 'state', geography_name: 'Karnataka', parent_region: 'Southern Region', metric_type: 'energy', reporting_month: 8, reporting_year: 2026,
    actual_data_vintage_month: 8, actual_data_vintage_year: 2026, actual_data_vintage_status: 'as_reported',
    monthly_energy_requirement_mu: 8941, monthly_energy_supplied_mu: 8939, monthly_energy_not_supplied_mu: 2,
    monthly_energy_not_supplied_percent: 0.02,
    cumulative_energy_requirement_mu: 45673, cumulative_energy_supplied_mu: 45653, cumulative_energy_not_supplied_mu: 21,
    cumulative_energy_not_supplied_percent: 0.05,
    unit: 'MU net', revision_status: 'revised', source_provider: 'CEA', source_document_name: 'Energy.pdf', source_reporting_month: 'August 2026',
  }] : [{
    id: 'p1', geography_type: 'state', geography_name: 'Karnataka', parent_region: 'Southern Region', metric_type: 'peak', reporting_month: 8, reporting_year: 2026,
    actual_data_vintage_month: 8, actual_data_vintage_year: 2026, actual_data_vintage_status: 'as_reported',
    monthly_peak_demand_mw: 16894, monthly_peak_met_mw: 16894, monthly_demand_not_met_mw: 0,
    monthly_demand_not_met_percent: 0,
    cumulative_peak_demand_mw: 18514, cumulative_peak_met_mw: 18478, cumulative_demand_not_met_mw: 36,
    cumulative_demand_not_met_percent: 0.19,
    unit: 'MW net', revision_status: 'revised', source_provider: 'CEA', source_document_name: 'Peak.pdf', source_reporting_month: 'August 2026',
  }])),
}))

const defaultCEARequest = vi.mocked(getCEARegionalObservations).getMockImplementation()!

describe('CEARegionalContext', () => {
  beforeEach(() => {
    vi.mocked(getCEARegionalObservations).mockReset()
    vi.mocked(getCEARegionalObservations).mockImplementation(defaultCEARequest)
  })
  afterEach(cleanup)

  it('shows source reporting values and regional context disclaimer', async () => {
    render(<CEARegionalContext />)
    expect(await screen.findByText(/regional context, not site-specific grid capacity/i)).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'CEA regional electricity statistics' })).toBeTruthy()
    await waitFor(() => expect(screen.getByText('Energy source metadata')).toBeTruthy())
    expect(screen.getAllByText('CEA')).toHaveLength(2)
    expect(screen.getByText('Energy.pdf')).toBeTruthy()
    expect(screen.getAllByText('revised').length).toBeGreaterThan(1)
    expect((screen.getByRole('combobox', { name: /state or region/i }) as HTMLSelectElement).value).toBe('state:Karnataka:Southern Region')
    expect(screen.getByText('Energy not supplied').parentElement?.textContent).toContain('2 MU net')
    expect(screen.getAllByText('Publication date not recorded')).toHaveLength(2)
  })

  it('renders an empty state when no observations are available', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getCEARegionalObservations).mockResolvedValueOnce([]).mockResolvedValueOnce([])
    render(<CEARegionalContext />)
    expect(await screen.findByText(/No regional CEA energy or peak observations are currently available/i)).toBeTruthy()
  })

  it('keeps peak statistics visible when the independent energy request fails', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getCEARegionalObservations).mockRejectedValueOnce(new Error('CEA service unavailable'))
    render(<CEARegionalContext />)
    expect(await screen.findByText('Energy statistics request failed')).toBeTruthy()
    expect(screen.getByText('CEA service unavailable')).toBeTruthy()
    expect((await screen.findAllByText(/Peak.pdf/)).length).toBeGreaterThan(0)
    expect(screen.getByText('Peak demand not met').parentElement?.textContent).toContain('0 MW net')
  })

  it('keeps energy statistics visible when the independent peak request fails', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()
    vi.mocked(api.getCEARegionalObservations)
      .mockImplementationOnce((metric) => original!(metric))
      .mockRejectedValueOnce(new Error('Peak endpoint unavailable'))
    render(<CEARegionalContext />)
    expect(await screen.findByText('Peak statistics request failed')).toBeTruthy()
    expect(screen.getByText(/Peak endpoint unavailable/)).toBeTruthy()
    expect((await screen.findAllByText(/Energy\.pdf/)).length).toBeGreaterThan(0)
    expect(screen.getByText('Energy not supplied').parentElement?.textContent).toContain('2 MU net')
  })

  it('reports both failures and retries both independent requests', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getCEARegionalObservations)
      .mockRejectedValueOnce(new Error('Energy endpoint unavailable'))
      .mockRejectedValueOnce(new Error('Peak endpoint unavailable'))
    render(<CEARegionalContext />)
    expect(await screen.findByText('Energy statistics request failed')).toBeTruthy()
    expect(screen.getAllByText('Peak statistics request failed').length).toBeGreaterThan(0)

    fireEvent.click(screen.getByRole('button', { name: 'Retry failed CEA requests' }))
    expect((await screen.findAllByText(/Energy\.pdf/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText(/Peak\.pdf/)).length).toBeGreaterThan(0)
    await waitFor(() => expect(screen.queryAllByRole('button', { name: 'Retry failed CEA requests' })).toHaveLength(0))
    expect(vi.mocked(api.getCEARegionalObservations).mock.calls).toEqual([['energy'], ['peak'], ['energy'], ['peak']])
  })

  it('retries only failed peak data and retains successful energy data', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations)
      .mockImplementationOnce((metric) => original(metric))
      .mockRejectedValueOnce(new Error('Peak temporarily unavailable'))
      .mockImplementationOnce((metric) => original(metric))
    render(<CEARegionalContext />)

    expect(await screen.findByText(/Peak temporarily unavailable/)).toBeTruthy()
    expect((await screen.findAllByText(/Energy\.pdf/)).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Retry failed CEA requests' }))
    expect((await screen.findAllByText(/Peak\.pdf/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText(/Energy\.pdf/)).length).toBeGreaterThan(0)
    expect(vi.mocked(api.getCEARegionalObservations).mock.calls).toEqual([['energy'], ['peak'], ['peak']])
  })

  it('retries only failed energy data and retains successful peak data', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations)
      .mockRejectedValueOnce(new Error('Energy temporarily unavailable'))
      .mockImplementationOnce((metric) => original(metric))
      .mockImplementationOnce((metric) => original(metric))
    render(<CEARegionalContext />)

    expect(await screen.findByText(/Energy temporarily unavailable/)).toBeTruthy()
    expect((await screen.findAllByText(/Peak\.pdf/)).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: 'Retry failed CEA requests' }))
    expect((await screen.findAllByText(/Energy\.pdf/)).length).toBeGreaterThan(0)
    expect((await screen.findAllByText(/Peak\.pdf/)).length).toBeGreaterThan(0)
    expect(vi.mocked(api.getCEARegionalObservations).mock.calls).toEqual([['energy'], ['peak'], ['energy']])
  })

  it('shows Not recorded for null monthly and cumulative energy values', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations).mockImplementationOnce((metric) => original(metric).then((rows) => metric === 'energy'
      ? [{
          ...rows[0],
          monthly_energy_not_supplied_mu: null,
          monthly_energy_not_supplied_percent: null,
          cumulative_energy_not_supplied_mu: null,
          cumulative_energy_not_supplied_percent: null,
        }]
      : rows))
    render(<CEARegionalContext />)

    expect((await screen.findByText('Energy not supplied')).nextElementSibling?.textContent).toContain('Not recorded')
    fireEvent.change(screen.getByRole('combobox', { name: /value period/i }), { target: { value: 'cumulative' } })
    expect(screen.getByText('Energy not supplied').nextElementSibling?.textContent).toContain('Not recorded')
  })

  it('formats retrieved and publication dates unambiguously and preserves source vintage metadata', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations).mockImplementation((metric) => original(metric).then((rows) => rows.map((row) => ({
      ...row,
      source_vintage: 'sha256:abc123',
      retrieved_at: '2026-11-04T10:00:00Z',
      source_publication_date: metric === 'energy' ? '2026-11-01' : null,
    }))))
    render(<CEARegionalContext />)

    expect(await screen.findAllByText('Source vintage / hash')).toHaveLength(2)
    expect(screen.getAllByText('sha256:abc123')).toHaveLength(2)
    expect(screen.getAllByText('4 Nov 2026, 10:00 am UTC')).toHaveLength(2)
    expect(screen.getByText('1 Nov 2026')).toBeTruthy()
    expect(screen.getAllByText('Publication date not recorded')).toHaveLength(1)
  })

  it('does not plot null metrics as zero and keeps zero separate from missing', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations).mockImplementation((metric) => original(metric).then((rows) => metric === 'energy'
      ? rows.map((row) => ({
          ...row,
          monthly_energy_requirement_mu: null,
          monthly_energy_supplied_mu: null,
          monthly_energy_not_supplied_mu: null,
          monthly_energy_not_supplied_percent: null,
        }))
      : rows))
    render(<CEARegionalContext />)

    expect(await screen.findByText('No numeric values recorded for this metric and selection.')).toBeTruthy()
    expect(screen.getByText('Energy not supplied').nextElementSibling?.textContent).toContain('Not recorded')
    expect(screen.getByText('Peak demand not met').nextElementSibling?.textContent).toContain('0 MW net')
  })

  it('preserves valid zero energy-not-supplied values and percentages', async () => {
    const api = await import('../services/api')
    const original = vi.mocked(api.getCEARegionalObservations).getMockImplementation()!
    vi.mocked(api.getCEARegionalObservations).mockImplementationOnce((metric) => original(metric).then((rows) => metric === 'energy'
      ? [{
          ...rows[0],
          monthly_energy_not_supplied_mu: 0,
          monthly_energy_not_supplied_percent: 0,
          cumulative_energy_not_supplied_mu: 0,
          cumulative_energy_not_supplied_percent: 0,
        }]
      : rows))
    render(<CEARegionalContext />)

    expect((await screen.findByText('Energy not supplied')).nextElementSibling?.textContent).toContain('0 MU net')
    fireEvent.change(screen.getByRole('combobox', { name: /value period/i }), { target: { value: 'cumulative' } })
    expect(screen.getByText('Energy not supplied').nextElementSibling?.textContent).toContain('0 MU net')
  })

  it('keeps loading visible while a request is pending', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getCEARegionalObservations).mockImplementation(() => new Promise(() => undefined))
    render(<CEARegionalContext />)
    expect(screen.getByText(/Loading available CEA statistics/i)).toBeTruthy()
    expect(screen.getAllByRole('status').some((item) => /Loading energy statistics/i.test(item.textContent ?? ''))).toBe(true)
  })

  it('keeps the pending energy loading state while retrying a failed peak request', async () => {
    const api = await import('../services/api')
    vi.mocked(api.getCEARegionalObservations)
      .mockImplementationOnce(() => new Promise(() => undefined))
      .mockRejectedValueOnce(new Error('Peak endpoint unavailable'))
    render(<CEARegionalContext />)

    expect(await screen.findByText('Peak endpoint unavailable')).toBeTruthy()
    expect(screen.getByText(/Loading energy statistics/i)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry failed CEA requests' }))
    expect((await screen.findAllByText(/Peak\.pdf/)).length).toBeGreaterThan(0)
    expect(screen.getByText(/Loading energy statistics/i)).toBeTruthy()
    expect(vi.mocked(api.getCEARegionalObservations).mock.calls).toEqual([['energy'], ['peak'], ['peak']])
  })
})
