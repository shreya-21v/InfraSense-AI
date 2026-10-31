export type FacilityType =
  | 'manufacturing'
  | 'warehouse'
  | 'data_centre'
  | 'food_processing'
  | 'textile'
  | 'cement'
  | 'steel'
  | 'pharmaceutical'
  | 'other'

export type Facility = {
  id: string
  name: string
  facility_type: FacilityType
  industrial_sector?: string | null
  country?: string | null
  state?: string | null
  city?: string | null
  address?: string | null
  latitude: number
  longitude: number
  area_value?: number | null
  area_unit?: string | null
  number_of_machines?: number | null
  operating_hours_per_day?: number | null
  operating_days_per_month?: number | null
  production_quantity?: number | null
  production_unit?: string | null
  known_monthly_energy?: number | null
  known_monthly_energy_unit?: string | null
  monthly_energy_classification?: string | null
  known_annual_energy?: number | null
  known_annual_energy_unit?: string | null
  annual_energy_classification?: string | null
  known_peak_power?: number | null
  known_peak_power_unit?: string | null
  user_sec_value?: number | null
  user_sec_basis?: string | null
  user_sec_energy_unit?: string | null
  created_at: string
  updated_at: string
}

export type FacilityPayload = Omit<Facility, 'id' | 'created_at' | 'updated_at'>

export type InfraFeature = {
  osm_type: string
  osm_id: number
  power_tag?: string | null
  name?: string | null
  operator?: string | null
  voltage_raw?: string | null
  voltage_kv?: number[] | null
  geometry_type?: string
  latitude?: number | null
  longitude?: number | null
  distance_m?: number | null
  distance_type?: string
  quality_flags: string[]
}

export type InfrastructureResult = {
  available: boolean
  source_name?: string
  license_attribution?: string
  retrieved_at?: string
  search_radius_m?: number
  features: InfraFeature[]
  error?: string | null
  distance_type?: string
  data_classification?: string
}

export type EnergyResult = {
  available: boolean
  method: string
  monthly_energy_mwh: number | null
  average_operating_power_mw: number | null
  peak_demand_mw: number | null
  peak: Record<string, unknown>
  formula?: string | null
  explanation?: string | null
  assumptions: string[]
  limitations: string[]
  benchmark?: Record<string, unknown>
  provenance?: Record<string, unknown>
  intermediate_values?: Record<string, unknown>
}

export type ScreeningResult = {
  category: string
  category_label: string
  category_reason: string
  disclaimer: string
  rules: Array<{
    id: string
    title: string
    status: string
    summary: string
    missing?: string | null
  }>
  positive_indicators: string[]
  risks_and_uncertainties: string[]
  missing_information: string[]
  recommended_next_steps: string[]
  site_specific_capacity: {
    evaluated: boolean
    confirmed_spare_capacity: boolean
    official_approval: boolean
    available_connection: boolean
    message: string
  }
  distance_type: string
  distance_type_note: string
}

export type Assessment = {
  id: string
  facility_id: string
  created_at: string
  search_radius_m: number
  facility: Facility
  energy: EnergyResult
  infrastructure: InfrastructureResult
  grid_context: Record<string, unknown>
  screening: ScreeningResult
}

export const FACILITY_TYPES: { value: FacilityType; label: string }[] = [
  { value: 'manufacturing', label: 'Manufacturing facility' },
  { value: 'warehouse', label: 'Warehouse' },
  { value: 'data_centre', label: 'Data centre' },
  { value: 'food_processing', label: 'Food processing plant' },
  { value: 'textile', label: 'Textile industry' },
  { value: 'cement', label: 'Cement facility' },
  { value: 'steel', label: 'Steel facility' },
  { value: 'pharmaceutical', label: 'Pharmaceutical facility' },
  { value: 'other', label: 'Other industrial or commercial' },
]

export const PRODUCTION_UNITS = [
  'tonnes',
  'kg',
  'units',
  'm3',
  'litres',
  'pieces',
]
