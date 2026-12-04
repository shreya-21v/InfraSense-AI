import { describe, expect, it } from 'vitest'
import {
  buildAssessmentOptionalInputs,
  emptyFacility,
  validateFacilityForm,
  validateOptionalAssessmentForm,
  type OptionalAssessmentFormValues,
} from './validation'

const emptyOptionalAssessment: OptionalAssessmentFormValues = {
  lineQuantity: '', lineUnit: 'km', lineRate: '', lineRateUnit: 'km', lineSource: '', lineUrl: '', lineDate: '', lineGeography: '',
  roofArea: '', capacityDensity: '', annualYield: '', solarSource: '', solarUrl: '', solarDate: '', solarGeography: '',
}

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

describe('optional assessment input validation and payload', () => {
  it('leaves fully blank optional sections valid and does not create an empty payload', () => {
    expect(validateOptionalAssessmentForm(emptyOptionalAssessment)).toEqual({})
    expect(buildAssessmentOptionalInputs(emptyOptionalAssessment)).toBeUndefined()
  })

  it('requires quantity and rate together', () => {
    expect(validateOptionalAssessmentForm({ ...emptyOptionalAssessment, lineQuantity: '2' }).lineRate).toMatch(/rate/)
    expect(validateOptionalAssessmentForm({ ...emptyOptionalAssessment, lineRate: '10' }).lineQuantity).toMatch(/route length/)
  })

  it('requires rooftop area and capacity density before annual yield', () => {
    expect(validateOptionalAssessmentForm({ ...emptyOptionalAssessment, annualYield: '1400' }).annualYield).toMatch(/area and capacity density/)
    expect(validateOptionalAssessmentForm({ ...emptyOptionalAssessment, capacityDensity: '0.18' }).capacityDensity).toMatch(/rooftop area/)
  })

  it('builds explicit user-assumption provenance and preserves quantity/rate units', () => {
    const values = {
      ...emptyOptionalAssessment,
      lineQuantity: '2500', lineUnit: 'm' as const, lineRate: '9020000', lineRateUnit: 'km' as const,
      roofArea: '100', capacityDensity: '0.15', annualYield: '1400',
    }
    expect(validateOptionalAssessmentForm(values)).toEqual({})
    expect(buildAssessmentOptionalInputs(values)).toEqual({
      infrastructure_cost: { rates: [{
        component: 'line_extension', quantity: 2500, unit: 'm', rate_unit: 'km', rate_inr: 9020000,
        rate_basis: 'user_assumption', source_name: 'User-provided rate assumption', source_url: null,
        publication_or_effective_date: null, geographic_applicability: 'User-specified; not independently verified',
        scope_note: 'User-entered rate and user-verified route length; route length is not inferred from OSM proximity.',
      }] },
      renewable_screen: {
        usable_rooftop_area_sqm: 100, capacity_density_kwp_per_sqm: 0.15, annual_yield_kwh_per_kwp: 1400,
        solar_resource_source_name: 'User-provided illustrative yield assumption', solar_resource_source_url: null,
        solar_resource_publication_date: null, solar_resource_geographic_applicability: 'User-provided site assumption; verify source coverage',
        capacity_density_basis: 'User-provided design assumption; no default density applied.',
      },
    })
  })
})
