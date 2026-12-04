import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { NewFacilityPage } from './NewFacilityPage'
import { createAssessment, createFacility } from '../services/api'

vi.mock('../services/api', () => ({
  createFacility: vi.fn(async (payload: Record<string, unknown>) => ({
    ...payload,
    id: 'facility-id',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  })),
  createAssessment: vi.fn(async () => ({ id: 'assessment-id' })),
}))

vi.mock('../components/FacilityMap', () => ({
  FacilityMap: ({
    onSelectProposed,
  }: {
    onSelectProposed?: (lat: number, lon: number) => void
  }) => (
    <div aria-label="Facility map">
      <button
        type="button"
        data-testid="mock-map-click"
        onClick={() => onSelectProposed?.(13.123456, 77.654321)}
      >
        Simulate Map Click
      </button>
    </div>
  ),
}))

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

function renderPage() {
  render(
    <MemoryRouter>
      <NewFacilityPage />
      <LocationProbe />
    </MemoryRouter>,
  )
  fireEvent.change(screen.getByLabelText('Facility name *'), {
    target: { value: 'Peak test facility' },
  })
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="current-path">{location.pathname}</output>
}

async function submitAssessment() {
  fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))
  await waitFor(() => expect(createFacility).toHaveBeenCalled())
}

describe('NewFacilityPage peak power unit submission', () => {
  it('submits entered peak power with the default MW unit', async () => {
    renderPage()
    fireEvent.change(screen.getByPlaceholderText('e.g. 1.2'), {
      target: { value: '1.2' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    await waitFor(() =>
      expect(createFacility).toHaveBeenCalledWith(
        expect.objectContaining({ known_peak_power: 1.2, known_peak_power_unit: 'MW' }),
      ),
    )
    expect(createAssessment).toHaveBeenCalledWith('facility-id')
  })

  it('submits entered peak power with kW when selected', async () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Peak power unit'), {
      target: { value: 'kW' },
    })
    fireEvent.change(screen.getByPlaceholderText('e.g. 1.2'), {
      target: { value: '1200' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    await waitFor(() =>
      expect(createFacility).toHaveBeenCalledWith(
        expect.objectContaining({ known_peak_power: 1200, known_peak_power_unit: 'kW' }),
      ),
    )
  })

  it('omits empty optional peak power without causing a unit error', async () => {
    renderPage()
    await submitAssessment()
    expect(createFacility).toHaveBeenCalledWith(
      expect.not.objectContaining({ known_peak_power: expect.anything() }),
    )
    expect(createAssessment).toHaveBeenCalledWith('facility-id')
    await waitFor(() => expect(screen.getByTestId('current-path').textContent).toBe('/assessments/assessment-id'))
  })
})

describe('NewFacilityPage optional cost and renewable assessment inputs', () => {
  it('includes the line-extension assumption in the first assessment request', async () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('User-verified route length (optional)'), { target: { value: '2500' } })
    fireEvent.change(screen.getByLabelText('Route-length unit'), { target: { value: 'm' } })
    fireEvent.change(screen.getByLabelText('User-assumed line-extension rate (optional)'), { target: { value: '9020000' } })
    fireEvent.change(screen.getByLabelText('Rate denominator unit'), { target: { value: 'km' } })
    fireEvent.change(screen.getByLabelText('Assumption/source note'), { target: { value: 'User route estimate' } })
    await submitAssessment()

    expect(createAssessment).toHaveBeenCalledWith('facility-id', undefined, {
      infrastructure_cost: { rates: [{
        component: 'line_extension', quantity: 2500, unit: 'm', rate_unit: 'km', rate_inr: 9020000,
        rate_basis: 'user_assumption', source_name: 'User route estimate', source_url: null,
        publication_or_effective_date: null, geographic_applicability: 'User-specified; not independently verified',
        scope_note: expect.stringContaining('not inferred from OSM proximity'),
      }] },
    })
    await waitFor(() => expect(screen.getByTestId('current-path').textContent).toBe('/assessments/assessment-id'))
  })

  it('includes renewable assumptions in the first assessment request and labels an unsourced yield as an assumption', async () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Usable rooftop area (m², optional)'), { target: { value: '500' } })
    fireEvent.change(screen.getByLabelText('Capacity density (kWp/m², optional)'), { target: { value: '0.18' } })
    fireEvent.change(screen.getByLabelText('Annual solar yield (kWh/kWp/year, optional)'), { target: { value: '1400' } })
    await submitAssessment()

    expect(createAssessment).toHaveBeenCalledWith('facility-id', undefined, {
      renewable_screen: expect.objectContaining({
        usable_rooftop_area_sqm: 500,
        capacity_density_kwp_per_sqm: 0.18,
        annual_yield_kwh_per_kwp: 1400,
        solar_resource_source_name: 'User-provided illustrative yield assumption',
        capacity_density_basis: expect.any(String),
      }),
    })
  })

  it('submits both sets of optional assumptions in a single initial assessment', async () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('User-verified route length (optional)'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('User-assumed line-extension rate (optional)'), { target: { value: '1000' } })
    fireEvent.change(screen.getByLabelText('Usable rooftop area (m², optional)'), { target: { value: '100' } })
    fireEvent.change(screen.getByLabelText('Capacity density (kWp/m², optional)'), { target: { value: '0.15' } })
    await submitAssessment()

    expect(createAssessment).toHaveBeenCalledTimes(1)
    expect(createAssessment).toHaveBeenCalledWith('facility-id', undefined, expect.objectContaining({
      infrastructure_cost: expect.objectContaining({ rates: [expect.objectContaining({ quantity: 2, rate_inr: 1000 })] }),
      renewable_screen: expect.objectContaining({ usable_rooftop_area_sqm: 100, capacity_density_kwp_per_sqm: 0.15 }),
    }))
  })

  it('validates either half of the route-length/rate pair without creating a facility', () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('User-verified route length (optional)'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))
    expect(screen.getByText('Enter the rate when a route length is provided.')).toBeTruthy()
    expect(createFacility).not.toHaveBeenCalled()
  })

  it('requires rooftop area and capacity density before annual yield', () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Annual solar yield (kWh/kWp/year, optional)'), { target: { value: '1400' } })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))
    expect(screen.getByText('Enter usable rooftop area and capacity density before annual yield.')).toBeTruthy()
    expect(createFacility).not.toHaveBeenCalled()
  })

  it('retains the saved facility and assumptions, then retries only the initial assessment', async () => {
    vi.mocked(createAssessment).mockRejectedValueOnce(new Error('Assessment request failed.'))
    renderPage()
    fireEvent.change(screen.getByLabelText('User-verified route length (optional)'), { target: { value: '2.5' } })
    fireEvent.change(screen.getByLabelText('User-assumed line-extension rate (optional)'), { target: { value: '9000' } })
    fireEvent.change(screen.getByLabelText('Usable rooftop area (m², optional)'), { target: { value: '120' } })
    fireEvent.change(screen.getByLabelText('Capacity density (kWp/m², optional)'), { target: { value: '0.16' } })
    fireEvent.change(screen.getByLabelText('Annual solar yield (kWh/kWp/year, optional)'), { target: { value: '1350' } })
    await submitAssessment()
    expect(await screen.findByText(/initial assessment failed: Assessment request failed\./i)).toBeTruthy()
    expect(screen.getByTestId('current-path').textContent).toBe('/')
    expect(screen.getByText(/facility record is retained as facility-id/i)).toBeTruthy()

    const retryButton = screen.getByRole('button', { name: 'Retry Initial Assessment' })
    expect((screen.getByLabelText('User-verified route length (optional)') as HTMLInputElement).value).toBe('2.5')
    expect((screen.getByLabelText('Usable rooftop area (m², optional)') as HTMLInputElement).value).toBe('120')
    fireEvent.click(retryButton)

    const expectedInputs = expect.objectContaining({
      infrastructure_cost: expect.objectContaining({
        rates: [expect.objectContaining({ quantity: 2.5, rate_inr: 9000, rate_basis: 'user_assumption' })],
      }),
      renewable_screen: expect.objectContaining({
        usable_rooftop_area_sqm: 120,
        capacity_density_kwp_per_sqm: 0.16,
        annual_yield_kwh_per_kwp: 1350,
      }),
    })
    expect(createAssessment).toHaveBeenNthCalledWith(1, 'facility-id', undefined, expectedInputs)
    expect(createAssessment).toHaveBeenNthCalledWith(2, 'facility-id', undefined, expectedInputs)
    expect(createFacility).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.getByTestId('current-path').textContent).toBe('/assessments/assessment-id'))
  })

  it('prevents duplicate assessment requests from repeated clicks while retry is in progress', async () => {
    vi.mocked(createAssessment).mockRejectedValueOnce(new Error('First attempt failed.'))
    let finishRetry!: (value: Awaited<ReturnType<typeof createAssessment>>) => void
    vi.mocked(createAssessment).mockImplementationOnce(() => new Promise((resolve) => { finishRetry = resolve }))
    renderPage()
    await submitAssessment()
    expect(await screen.findByText(/initial assessment failed: First attempt failed/i)).toBeTruthy()
    const retryButton = screen.getByRole('button', { name: 'Retry Initial Assessment' })
    fireEvent.click(retryButton)
    fireEvent.click(retryButton)
    await waitFor(() => expect(createAssessment).toHaveBeenCalledTimes(2))
    expect(createFacility).toHaveBeenCalledTimes(1)

    finishRetry({ id: 'assessment-id' } as Awaited<ReturnType<typeof createAssessment>>)
    await waitFor(() => expect(screen.getByTestId('current-path').textContent).toBe('/assessments/assessment-id'))
    expect(createAssessment).toHaveBeenCalledTimes(2)
    expect(createFacility).toHaveBeenCalledTimes(1)
  })

  it('reports facility API errors and does not request an assessment', async () => {
    vi.mocked(createFacility).mockRejectedValueOnce(new Error('Facility request failed.'))
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))
    expect(await screen.findByText('Facility request failed.')).toBeTruthy()
    expect(createAssessment).not.toHaveBeenCalled()
  })
})

describe('NewFacilityPage building floor area', () => {
  it('submits the entered building floor area and selected unit', async () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Building floor area (optional)'), {
      target: { value: '2000' },
    })
    fireEvent.change(screen.getByLabelText('Floor-area unit'), {
      target: { value: 'sqft' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    await waitFor(() =>
      expect(createFacility).toHaveBeenCalledWith(
        expect.objectContaining({ area_value: 2000, area_unit: 'sqft' }),
      ),
    )
  })

  it('shows validation for a nonpositive floor area and missing unit', () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Building floor area (optional)'), {
      target: { value: '0' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    expect(screen.getByText('Building floor area must be a finite number greater than zero.')).toBeTruthy()
    expect(createFacility).not.toHaveBeenCalled()
  })

  it('shows the application limit for exceptionally large floor areas', () => {
    renderPage()
    fireEvent.change(screen.getByLabelText('Building floor area (optional)'), {
      target: { value: '11000000' },
    })
    fireEvent.change(screen.getByLabelText('Floor-area unit'), {
      target: { value: 'sqft' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    expect(screen.getByText('Building floor area exceeds the application input limit of 1,000,000 m².')).toBeTruthy()
    expect(createFacility).not.toHaveBeenCalled()
  })
})

describe('NewFacilityPage map-click overwrite protection', () => {
  it('does not overwrite manually entered coordinates on map click without confirmation', () => {
    renderPage()
    const latInput = screen.getByLabelText('Latitude *') as HTMLInputElement
    const lonInput = screen.getByLabelText('Longitude *') as HTMLInputElement

    fireEvent.change(latInput, { target: { value: '13.098' } })
    fireEvent.change(lonInput, { target: { value: '77.5199' } })

    // Simulate clicking on the map
    fireEvent.click(screen.getByTestId('mock-map-click'))

    // Confirmation panel appears
    expect(screen.getByTestId('map-confirmation-panel')).toBeTruthy()
    expect(screen.getByText(/13.123456°N, 77.654321°E/)).toBeTruthy()

    // Form inputs remain untouched before confirmation
    expect(latInput.value).toBe('13.098')
    expect(lonInput.value).toBe('77.5199')
  })

  it('applies proposed coordinates to form inputs only after user confirms', () => {
    renderPage()
    const latInput = screen.getByLabelText('Latitude *') as HTMLInputElement
    const lonInput = screen.getByLabelText('Longitude *') as HTMLInputElement

    fireEvent.change(latInput, { target: { value: '13.098' } })
    fireEvent.change(lonInput, { target: { value: '77.5199' } })

    fireEvent.click(screen.getByTestId('mock-map-click'))
    expect(screen.getByTestId('map-confirmation-panel')).toBeTruthy()

    // Click Apply Coordinates
    fireEvent.click(screen.getByRole('button', { name: /Apply Coordinates/i }))

    // Form inputs updated to proposed values
    expect(latInput.value).toBe('13.123456')
    expect(lonInput.value).toBe('77.654321')

    // Confirmation panel dismissed
    expect(screen.queryByTestId('map-confirmation-panel')).toBeNull()
  })

  it('cancels proposed coordinates and preserves form inputs when user cancels', () => {
    renderPage()
    const latInput = screen.getByLabelText('Latitude *') as HTMLInputElement
    const lonInput = screen.getByLabelText('Longitude *') as HTMLInputElement

    fireEvent.change(latInput, { target: { value: '13.098' } })
    fireEvent.change(lonInput, { target: { value: '77.5199' } })

    fireEvent.click(screen.getByTestId('mock-map-click'))
    expect(screen.getByTestId('map-confirmation-panel')).toBeTruthy()

    // Click Cancel
    fireEvent.click(screen.getByRole('button', { name: /Cancel/i }))

    // Form inputs remain untouched
    expect(latInput.value).toBe('13.098')
    expect(lonInput.value).toBe('77.5199')

    // Confirmation panel dismissed
    expect(screen.queryByTestId('map-confirmation-panel')).toBeNull()
  })

  it('submits manually entered coordinates when map click is not confirmed', async () => {
    renderPage()
    const latInput = screen.getByLabelText('Latitude *')
    const lonInput = screen.getByLabelText('Longitude *')

    fireEvent.change(latInput, { target: { value: '13.098' } })
    fireEvent.change(lonInput, { target: { value: '77.5199' } })

    // Simulate map click without confirming
    fireEvent.click(screen.getByTestId('mock-map-click'))

    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    await waitFor(() =>
      expect(createFacility).toHaveBeenCalledWith(
        expect.objectContaining({ latitude: 13.098, longitude: 77.5199 }),
      ),
    )
  })
})

describe('NewFacilityPage location consistency advisory', () => {
  it('displays advisory warning when coordinates are significantly distant from selected city/preset', () => {
    renderPage()

    // Enter Karnataka / Bengaluru and Gulf of Aden coordinates (assessment a07c0e94)
    fireEvent.change(screen.getByLabelText('State / UT'), { target: { value: 'Karnataka' } })
    fireEvent.change(screen.getByLabelText('City'), { target: { value: 'Bengaluru' } })
    fireEvent.change(screen.getByLabelText('Latitude *'), { target: { value: '13.098' } })
    fireEvent.change(screen.getByLabelText('Longitude *'), { target: { value: '49.52' } })

    const banner = screen.getByTestId('location-advisory-banner')
    expect(banner).toBeTruthy()
    expect(banner.textContent).toContain('Location Consistency Advisory')
    expect(banner.textContent).toContain('straight-line distance')
    expect(banner.textContent).toContain('Bangalore / Peenya Industrial Estate')
  })

  it('does not display advisory warning when coordinates are consistent with reference anchor', () => {
    renderPage()

    // Enter Karnataka / Bengaluru and valid Peenya coordinates
    fireEvent.change(screen.getByLabelText('State / UT'), { target: { value: 'Karnataka' } })
    fireEvent.change(screen.getByLabelText('City'), { target: { value: 'Bengaluru' } })
    fireEvent.change(screen.getByLabelText('Latitude *'), { target: { value: '13.028' } })
    fireEvent.change(screen.getByLabelText('Longitude *'), { target: { value: '77.518' } })

    expect(screen.queryByTestId('location-advisory-banner')).toBeNull()
  })

  it('allows submission when advisory warning is visible (non-blocking)', async () => {
    renderPage()

    fireEvent.change(screen.getByLabelText('State / UT'), { target: { value: 'Karnataka' } })
    fireEvent.change(screen.getByLabelText('City'), { target: { value: 'Bengaluru' } })
    fireEvent.change(screen.getByLabelText('Latitude *'), { target: { value: '13.098' } })
    fireEvent.change(screen.getByLabelText('Longitude *'), { target: { value: '49.52' } })

    expect(screen.getByTestId('location-advisory-banner')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Save Facility & Run Assessment/i }))

    await waitFor(() =>
      expect(createFacility).toHaveBeenCalledWith(
        expect.objectContaining({ latitude: 13.098, longitude: 49.52, state: 'Karnataka' }),
      ),
    )
  })
})
