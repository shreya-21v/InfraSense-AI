import { PRODUCTION_UNITS, type AssessmentOptionalInputs, type FacilityPayload } from './types'

const AREA_TO_SQM = { sqm: 1, sqft: 0.09290304 } as const
const MAX_BUILDING_FLOOR_AREA_SQM = 1_000_000

export type OptionalAssessmentFormValues = {
  lineQuantity: string
  lineUnit: 'm' | 'km'
  lineRate: string
  lineRateUnit: 'm' | 'km'
  lineSource: string
  lineUrl: string
  lineDate: string
  lineGeography: string
  roofArea: string
  capacityDensity: string
  annualYield: string
  solarSource: string
  solarUrl: string
  solarDate: string
  solarGeography: string
}

function enteredNumber(value: string): number | null {
  if (value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : Number.NaN
}

export function validateOptionalAssessmentForm(values: OptionalAssessmentFormValues): Record<string, string> {
  const errors: Record<string, string> = {}
  const quantity = enteredNumber(values.lineQuantity)
  const rate = enteredNumber(values.lineRate)

  if ((quantity == null) !== (rate == null)) {
    if (quantity == null) errors.lineQuantity = 'Enter the verified route length when a rate is provided.'
    if (rate == null) errors.lineRate = 'Enter the rate when a route length is provided.'
  }
  if (quantity != null && (!Number.isFinite(quantity) || quantity < 0 || quantity > 1e12)) {
    errors.lineQuantity = 'Route length must be a finite, non-negative value within the application input limit.'
  }
  if (rate != null && (!Number.isFinite(rate) || rate < 0 || rate > 1e15)) {
    errors.lineRate = 'Rate must be a finite, non-negative value within the application input limit.'
  }
  if (
    quantity == null && rate == null &&
    [values.lineSource, values.lineUrl, values.lineDate, values.lineGeography].some((value) => value.trim() !== '')
  ) {
    errors.lineQuantity = 'Enter both route length and rate to submit cost provenance.'
    errors.lineRate = 'Enter both route length and rate to submit cost provenance.'
  }

  const roofArea = enteredNumber(values.roofArea)
  const density = enteredNumber(values.capacityDensity)
  const yieldValue = enteredNumber(values.annualYield)
  if (roofArea != null && (!Number.isFinite(roofArea) || roofArea < 0 || roofArea > 1e9)) {
    errors.roofArea = 'Usable rooftop area must be finite, non-negative, and within the application input limit.'
  }
  if (density != null && (!Number.isFinite(density) || density < 0 || density > 1)) {
    errors.capacityDensity = 'Capacity density must be finite, non-negative, and within the application input limit.'
  }
  if (density != null && roofArea == null) {
    errors.capacityDensity = 'Enter usable rooftop area before capacity density.'
  }
  if (yieldValue != null && (!Number.isFinite(yieldValue) || yieldValue < 0 || yieldValue > 8760)) {
    errors.annualYield = 'Annual yield must be finite, non-negative, and within the application input limit.'
  }
  if (yieldValue != null && (roofArea == null || density == null)) {
    errors.annualYield = 'Enter usable rooftop area and capacity density before annual yield.'
  }
  if (
    yieldValue == null &&
    [values.solarSource, values.solarUrl, values.solarDate, values.solarGeography].some((value) => value.trim() !== '')
  ) {
    errors.annualYield = 'Enter an annual yield to submit its source details.'
  }
  return errors
}

export function buildAssessmentOptionalInputs(values: OptionalAssessmentFormValues): AssessmentOptionalInputs | undefined {
  const quantity = enteredNumber(values.lineQuantity)
  const rate = enteredNumber(values.lineRate)
  const roofArea = enteredNumber(values.roofArea)
  const density = enteredNumber(values.capacityDensity)
  const yieldValue = enteredNumber(values.annualYield)
  const hasCost = quantity != null && rate != null
  const hasSolar = roofArea != null || density != null || yieldValue != null

  if (!hasCost && !hasSolar) return undefined

  return {
    ...(hasCost ? {
      infrastructure_cost: {
        rates: [{
          component: 'line_extension',
          quantity,
          unit: values.lineUnit,
          rate_unit: values.lineRateUnit,
          rate_inr: rate,
          rate_basis: 'user_assumption',
          source_name: values.lineSource.trim() || 'User-provided rate assumption',
          source_url: values.lineUrl.trim() || null,
          publication_or_effective_date: values.lineDate.trim() || null,
          geographic_applicability: values.lineGeography.trim() || 'User-specified; not independently verified',
          scope_note: 'User-entered rate and user-verified route length; route length is not inferred from OSM proximity.',
        }],
      },
    } : {}),
    ...(hasSolar ? {
      renewable_screen: {
        usable_rooftop_area_sqm: roofArea,
        capacity_density_kwp_per_sqm: density,
        annual_yield_kwh_per_kwp: yieldValue,
        ...(yieldValue != null ? {
          solar_resource_source_name: values.solarSource.trim() || 'User-provided illustrative yield assumption',
          solar_resource_source_url: values.solarUrl.trim() || null,
          solar_resource_publication_date: values.solarDate.trim() || null,
          solar_resource_geographic_applicability: values.solarGeography.trim() || 'User-provided site assumption; verify source coverage',
        } : {}),
        ...(density != null ? { capacity_density_basis: 'User-provided design assumption; no default density applied.' } : {}),
      },
    } : {}),
  }
}

export function validateFacilityForm(
  values: FacilityPayload,
): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!values.name.trim()) errors.name = 'Facility name is required.'
  if (values.latitude < -90 || values.latitude > 90) {
    errors.latitude = 'Latitude must be between -90 and 90.'
  }
  if (values.longitude < -180 || values.longitude > 180) {
    errors.longitude = 'Longitude must be between -180 and 180.'
  }
  if (values.area_value != null && (!Number.isFinite(values.area_value) || values.area_value <= 0)) {
    errors.area_value = 'Building floor area must be a finite number greater than zero.'
  }
  if (values.area_value != null && !values.area_unit) {
    errors.area_unit = 'Choose a floor-area unit.'
  }
  if (values.area_value != null && (values.area_unit === 'sqm' || values.area_unit === 'sqft')) {
    if (values.area_value * AREA_TO_SQM[values.area_unit] > MAX_BUILDING_FLOOR_AREA_SQM) {
      errors.area_value = 'Building floor area exceeds the application input limit of 1,000,000 m².'
    }
  }
  if (
    values.operating_hours_per_day != null &&
    (values.operating_hours_per_day <= 0 || values.operating_hours_per_day > 24)
  ) {
    errors.operating_hours_per_day = 'Operating hours must be between 0 and 24 (exclusive of 0).'
  }
  if (
    values.operating_days_per_month != null &&
    (values.operating_days_per_month <= 0 || values.operating_days_per_month > 31)
  ) {
    errors.operating_days_per_month = 'Operating days must be between 0 and 31 (exclusive of 0).'
  }
  if (values.known_monthly_energy != null && values.known_monthly_energy < 0) {
    errors.known_monthly_energy = 'Energy cannot be negative.'
  }
  if (values.production_quantity != null && !values.production_unit) {
    errors.production_unit = 'Choose a production unit. Unknown units are not guessed.'
  }
  if (
    values.production_unit &&
    !PRODUCTION_UNITS.includes(values.production_unit) &&
    values.production_unit !== 'tonne' &&
    values.production_unit !== 't' &&
    values.production_unit !== 'unit' &&
    values.production_unit !== 'litre' &&
    values.production_unit !== 'piece'
  ) {
    errors.production_unit = 'Unknown production unit.'
  }
  if (values.user_sec_value != null && values.production_quantity == null) {
    errors.production_quantity = 'Production quantity is required when using a user-provided SEC.'
  }
  return errors
}

export function emptyFacility(): FacilityPayload {
  return {
    name: '',
    facility_type: 'manufacturing',
    industrial_sector: '',
    country: 'India',
    state: '',
    city: '',
    address: '',
    latitude: 28.6139,
    longitude: 77.209,
  }
}
