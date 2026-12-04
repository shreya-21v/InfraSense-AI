import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { GridPage } from './GridPage'
import { getGridSummary } from '../services/api'

vi.mock('../services/api', () => ({ getGridSummary: vi.fn() }))
vi.mock('../components/CEARegionalContext', () => ({ CEARegionalContext: () => <div>CEA regional statistics</div> }))
vi.mock('../components/RegisteredGridInfrastructure', () => ({ RegisteredGridInfrastructure: () => <div>Registered Grid Infrastructure</div> }))

const availableSummary = {
  available: true,
  configured: true,
  source_name: 'India Energy Atlas',
  data_classification: 'official',
  retrieved_at: '2026-11-04T10:30:00Z',
  demand_latest: { as_of: '2026-11-04T10:00:00Z', national: { demand_mw: 120000 } },
  frequency_latest: { as_of: '2026-11-04T10:00:00Z', frequency_hz: 50.01, band: 'reported band' },
  demand_history: { series: [{ ts: '2026-11-04T10:00:00Z', demand_mw: 120000 }] },
}

describe('GridPage', () => {
  beforeEach(() => vi.clearAllMocks())
  afterEach(cleanup)

  it('shows a loading state and retains the regional presets and query controls', () => {
    vi.mocked(getGridSummary).mockReturnValue(new Promise(() => undefined))
    render(<GridPage />)
    expect(screen.getAllByRole('status').some((item) => item.textContent?.includes('Loading regional grid summary'))).toBe(true)
    for (const label of ['All India', 'Gujarat', 'Maharashtra', 'Karnataka', 'Tamil Nadu']) {
      expect(screen.getByRole('button', { name: label })).toBeTruthy()
    }
    expect(screen.getByRole('textbox', { name: 'State slug for regional query' })).toBeTruthy()
  })

  it('explains missing Energy Atlas configuration and does not display live charts', async () => {
    vi.mocked(getGridSummary).mockResolvedValueOnce({
      available: false,
      configured: false,
      error: 'ENERGY_ATLAS_API_KEY is not set.',
    })
    render(<GridPage />)
    expect(await screen.findByText(/Live regional grid data is unavailable because ENERGY_ATLAS_API_KEY is not configured/)).toBeTruthy()
    expect(screen.getByText(/Core facility assessment remains operational/)).toBeTruthy()
    expect(screen.getByText('Live frequency data unavailable because the Energy Atlas API key is not configured.')).toBeTruthy()
    expect(screen.queryByText('Demand profile over time')).toBeNull()
  })

  it('shows actual returned frequency and source timing with regional context', async () => {
    vi.mocked(getGridSummary).mockResolvedValueOnce(availableSummary)
    render(<GridPage />)
    expect(await screen.findByText('50.01 Hz')).toBeTruthy()
    expect(screen.getByText(/Reported band: reported band · As of: 4 Nov 2026, 10:00 am UTC/)).toBeTruthy()
    expect(screen.getByText(/Source: India Energy Atlas · Retrieved: 4 Nov 2026, 10:30 am UTC/)).toBeTruthy()
    expect(screen.getByText(/not independently verified/)).toBeTruthy()
    expect(screen.getByText('Demand profile over time')).toBeTruthy()
  })

  it('shows request errors and retries with the selected state', async () => {
    vi.mocked(getGridSummary)
      .mockRejectedValueOnce(new Error('Energy Atlas timeout'))
      .mockResolvedValueOnce(availableSummary)
    render(<GridPage />)
    expect(await screen.findByText('Energy Atlas timeout')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry regional request' }))
    expect(await screen.findByText('50.01 Hz')).toBeTruthy()
    expect(vi.mocked(getGridSummary).mock.calls).toEqual([[undefined], [undefined]])
  })

  it('queries a selected regional preset and reports unavailable frequency when absent', async () => {
    vi.mocked(getGridSummary).mockImplementation((state) => Promise.resolve({
      ...availableSummary,
      ...(state === 'gujarat' ? { frequency_latest: null } : {}),
    }))
    render(<GridPage />)
    fireEvent.click(screen.getByRole('button', { name: 'Gujarat' }))
    expect(await screen.findByText('Live frequency data unavailable.')).toBeTruthy()
    expect(vi.mocked(getGridSummary).mock.calls).toContainEqual(['gujarat'])
  })
})
