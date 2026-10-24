import { describe, expect, it } from 'vitest'
import { emptyFacility, validateFacilityForm } from './validation'

describe('facility form validation', () => {
  it('requires a name', () => {
    const errors = validateFacilityForm(emptyFacility())
    expect(errors.name).toBeTruthy()
  })

  it('rejects latitude out of range', () => {
    const values = emptyFacility()
    values.name = 'Plant'
    values.latitude = 100
    const errors = validateFacilityForm(values)
    expect(errors.latitude).toMatch(/Latitude/)
  })

  it('does not invent a production unit', () => {
    const values = emptyFacility()
    values.name = 'Plant'
    values.production_quantity = 10
    const errors = validateFacilityForm(values)
    expect(errors.production_unit).toMatch(/unit/)
  })
})
