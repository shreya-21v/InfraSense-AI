import { PRODUCTION_UNITS, type FacilityPayload } from './types'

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
  if (values.area_value != null && values.area_value <= 0) {
    errors.area_value = 'Area must be greater than zero when provided.'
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
