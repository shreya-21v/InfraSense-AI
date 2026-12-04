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

export type AreaUnit = 'sqm' | 'sqft' | 'acre' | 'hectare'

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
  area_unit?: AreaUnit | null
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

export type InfrastructureCategory = 'substation' | 'line' | 'plant' | 'transformer' | 'other'

export type InfraFeature = {
  osm_type: string
  osm_id: number
  category?: InfrastructureCategory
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
  distance_basis?: 'osm_node_coordinate' | 'overpass_bbox_center' | string
  source_identifier?: string | null
  tags?: Record<string, unknown>
  quality_flags: string[]
  retrieved_at?: string | null
  geometry?: {
    type: string
    coordinates: unknown
  } | null
  geometry_validation_status?: string | null
  geometry_distance_m?: number | null
  geometry_distance_basis?: string | null
  geometry_nearest_point?: number[] | null
  geometry_is_contained?: boolean | null
  geometry_distance_to_boundary_m?: number | null
  geometry_fallback_reason?: string | null
  raw_geometry?: Array<Record<string, unknown>> | null
}

export type InfrastructureResult = {
  available: boolean
  lookup_status?: 'success' | 'partial' | 'unavailable'
  source_name?: string
  source_url?: string | null
  license_attribution?: string
  retrieved_at?: string | null
  requested_at?: string | null
  source_data_timestamp?: string | null
  search_radius_m?: number
  query_center?: { latitude: number; longitude: number }
  features: InfraFeature[]
  nearest_by_category?: Record<Exclude<InfrastructureCategory, 'other'>, InfraFeature | null>
  warnings?: string[]
  error?: string | null
  distance_type?: string
  distance_basis?: string
  distance_basis_note?: string
  data_classification?: string
  diagnostics?: {
    attempts?: Array<{
      endpoint?: string
      status_code?: number | null
      error_type?: string
      timed_out?: boolean
      message?: string
    }>
    successful_endpoint?: string | null
    used_fallback?: boolean
    skipped_elements?: number
    upstream_remark?: string | null
    [key: string]: unknown
  } | null
}

export type GridAssetCategory =
  | 'substation'
  | 'power_transformer'
  | 'transmission_line'
  | 'distribution_feeder'
  | 'other_grid_asset'

export type RegisteredGridGeometryType = 'Point' | 'LineString' | 'Polygon' | 'MultiLineString' | 'MultiPolygon'

export type LeafletPosition = [latitude: number, longitude: number]

export type RegisteredGridGeometry =
  | { type: 'Point'; coordinates: LeafletPosition }
  | { type: 'LineString'; coordinates: LeafletPosition[] }
  | { type: 'Polygon'; coordinates: LeafletPosition[][] }
  | { type: 'MultiLineString'; coordinates: LeafletPosition[][] }
  | { type: 'MultiPolygon'; coordinates: LeafletPosition[][][] }

export type GridAssetVerificationStatus =
  | 'verified_official'
  | 'authorized_unverified'
  | 'community_mapped_unverified'
  | 'pending_verification'
  | 'conflicting_records'
  | 'missing_information'

export type GridAssetObservation = {
  id: string
  asset_id?: string | null
  source_provider: string
  external_asset_id: string | null
  source_reference: string | null
  source_publication_date: string | null
  retrieved_at: string
  coordinate_origin?: string | null
  coordinate_role?: string | null
  coordinate_crs?: string | null
  coordinate_accuracy_m?: number | null
  coordinate_accuracy_method?: string | null
  coordinate_verification_status?: string | null
  coordinate_verification_method?: string | null
  coordinate_verification_reference?: string | null
  coordinate_verified_at?: string | null
  observed_name: string | null
  observed_category: string | null
  observed_state: string | null
  observed_district: string | null
  observed_city: string | null
  observed_owner_utility: string | null
  observed_latitude: number | null
  observed_longitude: number | null
  observed_voltage_level: string | null
  observed_transformer_rating_mva: number | null
  observed_operational_status: string | null
  verification_status: GridAssetVerificationStatus
  data_quality_notes: string[]
  source_geometry_json?: string | null
  /** Normalized GeoJSON serialized as a JSON string by the existing API. */
  geometry_json?: string | null
  geometry_type?: string | null
  geometry_origin?: string | null
  geometry_role?: string | null
  geometry_source_crs?: string | null
  geometry_crs?: string | null
  geometry_transformation_method?: string | null
  geometry_validation_status?: string | null
  geometry_validation_issues?: string[]
  geometry_accuracy_m?: number | null
  geometry_accuracy_method?: string | null
  geometry_verification_status?: string | null
  geometry_verification_method?: string | null
  geometry_verification_reference?: string | null
  geometry_verified_at?: string | null
}

export type GridAsset = {
  id: string
  external_asset_id: string | null
  name: string | null
  category: GridAssetCategory
  state: string | null
  district: string | null
  city: string | null
  owner_utility: string | null
  latitude: number | null
  longitude: number | null
  voltage_level: string | null
  transformer_rating_mva: number | null
  operational_status: string
  source_provider: string | null
  source_reference: string | null
  source_publication_date: string | null
  imported_at: string
  verification_status: GridAssetVerificationStatus
  data_quality_notes: string[]
  observations: GridAssetObservation[]
  coordinate_source_observation_id?: string | null
  geometry_source_observation_id?: string | null
  geometry_lineage_status?: string | null
}

export type GridProximityAsset = Omit<GridAsset, 'id' | 'external_asset_id' | 'observations' | 'latitude' | 'longitude'> & {
  asset_id: string
  latitude: number
  longitude: number
  observation_conflict_detected: boolean
  confidence_summary: string
  last_observation_at: string | null
  distance_km: number
  source_observations: GridAssetObservation[]
  coordinate_source_observation_id?: string | null
  coordinate_lineage_status?: 'resolved' | 'not_recorded' | 'unresolved' | 'coordinates_mismatch'
  coordinate_origin?: string | null
  coordinate_role?: string | null
  coordinate_crs?: string | null
  coordinate_accuracy_m?: number | null
  coordinate_accuracy_method?: string | null
  coordinate_verification_status?: string | null
  coordinate_verification_method?: string | null
  coordinate_verification_reference?: string | null
  coordinate_verified_at?: string | null
  geometry_source_observation_id?: string | null
  geometry_lineage_status?: 'resolved' | 'not_recorded' | 'unresolved' | 'cross_asset' | 'invalid_geometry' | 'mismatch'
  geometry_type?: string | null
  geometry_origin?: string | null
  geometry_role?: string | null
  geometry_crs?: string | null
  geometry_validation_status?: string | null
  geometry_validation_issues?: string[]
  geometry_verification_status?: string | null
  geometry_verification_method?: string | null
  geometry_verification_reference?: string | null
  geometry_verified_at?: string | null
  geometry_accuracy_m?: number | null
  geometry_distance_m?: number | null
  geometry_distance_km?: number | null
  geometry_distance_methodology?: string | null
  geometry_nearest_point?: [number, number] | null
  geometry_is_contained?: boolean | null
  geometry_distance_to_boundary_m?: number | null
  geometry_unavailable_reason?: string | null
}

export type GridProximityResult = {
  search_location?: { latitude: number; longitude: number }
  search_radius_km: number | null
  status: 'evaluated' | 'insufficient_data' | 'not_recorded'
  classification:
    | 'very_close'
    | 'nearby'
    | 'moderate_distance'
    | 'beyond_25_km'
    | 'outside_search_radius'
    | 'insufficient_data'
  classification_basis: string
  total_assets: number
  coordinate_valid_asset_count: number
  closest_asset_distance_km: number | null
  closest_asset_category: GridAssetCategory | null
  nearest_geometry_type?: string | null
  nearest_geometry_distance_km?: number | null
  nearest_geometry_is_contained?: boolean | null
  nearest_geometry_validation_status?: string | null
  assets_by_category: Record<string, GridProximityAsset[]>
  limitations: string[]
}

export type GridAssetRegistrySummary = {
  total_registered_assets: number
  substation_count: number
  transformer_count: number
  assets_with_valid_coordinates: number
  verified_assets: number
  unverified_assets: number
  conflicting_assets: number
  incomplete_assets: number
  transmission_line_count: number
  distribution_feeder_count: number
  other_or_unknown_category_count: number
  coordinate_coverage: {
    valid_count: number
    missing_count: number
    invalid_count: number
    denominator: number
    percentage: number | null
  }
  voltage_coverage: GridAssetFieldCoverage
  source_provider_coverage: GridAssetFieldCoverage
  source_reference_coverage: GridAssetFieldCoverage
  source_information_coverage: GridAssetFieldCoverage
  source_publication_date_coverage: GridAssetFieldCoverage
  asset_name_coverage: GridAssetFieldCoverage
  verification_status_counts: Record<string, number>
  unknown_verification_status_count: number
  observation_coverage: {
    total_observations: number
    counts_by_source_provider: Record<string, number>
    assets_with_multiple_observations: number
    assets_with_conflicting_observations: number
  }
  assets_with_geometry?: number
  geometry_coverage?: GridAssetFieldCoverage | null
  geometry_type_counts?: Record<string, number>
  geometry_validation_status_counts?: Record<string, number>
  geometry_verification_status_counts?: Record<string, number>
  missing_metadata_counts: {
    coordinates: number
    voltage: number
    source_provider: number
    source_reference: number
    source_information: number
    source_publication_date: number
    asset_name: number
  }
}

export type GridAssetFieldCoverage = {
  present_count: number
  missing_count: number
  denominator: number
  percentage: number | null
}

export type LandIndicatorStatus =
  | 'evaluated'
  | 'no_feature_found'
  | 'data_unavailable'
  | 'lookup_failed'
  | 'inconclusive'

export type LandUseArea = {
  osm_type: 'area'
  osm_id: number
  name: string | null
  tags: Record<string, string>
}

export type MappedRoad = {
  osm_type: 'way'
  osm_id: number
  highway: string
  name: string | null
  distance_m: number
  distance_type: 'straight_line_to_road_geometry'
}

export type LandSuitabilityIndicator = {
  indicator_id: string
  status: LandIndicatorStatus
  message: string
  value: {
    mapped_areas?: LandUseArea[]
    nearest_road?: MappedRoad | null
  } | null
  method: string | null
  search_radius_m: number | null
  distance_type: string | null
  source_name: string | null
  source_url: string | null
  source_data_timestamp: string | null
  retrieved_at: string | null
  license_attribution: string | null
  spatial_resolution: string | null
  warnings: string[]
}

export type LandSuitabilityResult = {
  analysis_version: string | null
  query_center: { latitude: number; longitude: number } | null
  parameters: { road_search_radius_m?: number }
  indicators: {
    land_use: LandSuitabilityIndicator
    road_proximity: LandSuitabilityIndicator
    flood_hazard: LandSuitabilityIndicator
    terrain: LandSuitabilityIndicator
  }
  summary: {
    status_counts: Record<LandIndicatorStatus, number>
    message: string
    scored: false
  }
  limitations: string[]
}

export type EnergyResult = {
  available: boolean
  requirement_interpretation?: string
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
  average_power?: {
    available?: boolean
    monthly_operating_hours?: number | null
    formula?: string
    note?: string
    reason?: string
    [key: string]: unknown
  }
  ml_forecast?: EnergyForecastResult
}

export type EnergyForecastResult = {
  status: 'available' | 'unavailable'
  available: boolean
  prediction_kwh_per_month: number | null
  unit: 'kWh/month'
  method: string
  reason?: string | null
  target_definition?: string | null
  model?: {
    model_name?: string
    model_version?: string
    trained_at?: string
    algorithm?: string
    heldout_metrics?: { mae_kwh_per_month?: number; rmse_kwh_per_month?: number; r2?: number }
    heldout_api_average_metrics?: {
      mae_kwh_per_month?: number
      rmse_kwh_per_month?: number
      r2?: number
      building_count?: number
      independent_building_count?: number
      heldout_building_count?: number
      unavailable_outside_training_support_count?: number
      unavailable_actual_incomplete_count?: number
      evaluation_unit?: string
    }
    heldout_api_average_baselines?: Record<string, { mae_kwh_per_month?: number; rmse_kwh_per_month?: number; r2?: number }>
    heldout_all_complete_average_diagnostic?: {
      model?: { mae_kwh_per_month?: number; rmse_kwh_per_month?: number; r2?: number }
      baselines?: Record<string, { mae_kwh_per_month?: number; rmse_kwh_per_month?: number; r2?: number }>
      complete_actual_building_count?: number
      heldout_building_count?: number
      incomplete_actual_excluded_count?: number
      outside_training_area_support_count?: number
      evaluation_unit?: string
    }
    feature_importance?: Record<string, number>
    training_dataset?: {
      dataset_name?: string
      dataset_version?: string
      dataset_license?: string
      source_sha256?: string
    }
    limitations?: string[]
    [key: string]: unknown
  } | null
  limitations: string[]
  explanation?: string | null
  facility_type?: FacilityType | null
  floor_area_value?: number | null
  floor_area_unit?: AreaUnit | null
  floor_area_sqm?: number | null
}

export type CEARegionalObservation = {
  id: string
  geography_type: 'state' | 'region' | 'national' | 'system'
  geography_name: string
  parent_region: string | null
  metric_type: 'energy' | 'peak'
  reporting_month: number
  reporting_year: number
  actual_data_vintage_month: number | null
  actual_data_vintage_year: number | null
  actual_data_vintage_status: string | null
  reporting_period_start: string
  reporting_period_end: string
  cumulative_period_start: string
  cumulative_period_end: string
  monthly_energy_requirement_mu: number | null
  monthly_energy_supplied_mu: number | null
  monthly_energy_not_supplied_mu: number | null
  monthly_energy_not_supplied_percent: number | null
  cumulative_energy_requirement_mu: number | null
  cumulative_energy_supplied_mu: number | null
  cumulative_energy_not_supplied_mu: number | null
  cumulative_energy_not_supplied_percent: number | null
  monthly_peak_demand_mw: number | null
  monthly_peak_met_mw: number | null
  monthly_demand_not_met_mw: number | null
  monthly_demand_not_met_percent: number | null
  cumulative_peak_demand_mw: number | null
  cumulative_peak_met_mw: number | null
  cumulative_demand_not_met_mw: number | null
  cumulative_demand_not_met_percent: number | null
  unit: 'MU net' | 'MW net'
  revision_status: 'provisional' | 'revised' | 'unknown'
  source_provider: string
  source_document_name: string
  source_reference: string | null
  source_reporting_month: string
  source_publication_date: string | null
  source_vintage: string
  retrieved_at: string
  provenance_notes: string
  quality_notes: string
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

export type GridScreeningSource = {
  source_type: 'facility_input' | 'energy_assessment' | 'cea_regional_context' | 'registered_grid_asset' | 'openstreetmap'
  source_name: string
  source_record_id: string | null
  source_document_name: string | null
  source_reference: string | null
  reporting_period_or_vintage: string | null
  source_publication_date: string | null
  retrieved_at: string | null
  revision_status: string | null
  verification_status: GridAssetVerificationStatus | null
  quality_notes: string[]
}

export type GridScreeningFinding = {
  code: string
  title: string
  outcome: 'observed' | 'context_only' | 'unavailable' | 'conflicting' | 'not_established'
  summary: string
  supporting_evidence: string[]
  source_information: GridScreeningSource[]
  reporting_period_or_vintage: string | null
  quality_explanation: string
  limitations: string[]
  next_action: string | null
}

export type GridScreeningOSMFeature = InfraFeature & {
  tags: Record<string, unknown>
  retrieved_at: string | null
  source_name: string | null
  source_identifier: string | null
}

export type GridScreeningResult = {
  schema_version: '1.0'
  status: 'not_evaluated' | 'insufficient_data' | 'partially_evaluated' | 'evaluated'
  evaluated_at: string | null
  determination: 'Site-specific grid feasibility has not been determined.'
  facility_power_context: {
    status: 'available' | 'partially_available' | 'unavailable' | 'zero_recorded'
    energy_status: 'available' | 'zero_recorded' | 'unavailable'
    peak_status: 'available' | 'zero_recorded' | 'unavailable'
    monthly_energy_mwh: number | null
    average_operating_power_mw: number | null
    peak_demand_mw: number | null
    user_declared_peak_value: number | null
    user_declared_peak_unit: string | null
    energy_method: string | null
    energy_data_classification: string | null
    energy_provenance: Record<string, unknown>
    inputs_used: Record<string, unknown>
    quality_note: string
  }
  regional_electricity_context: {
    status: 'available' | 'partially_available' | 'unavailable'
    requested_state: string | null
    matched_state: string | null
    energy_observations: CEARegionalObservation[]
    peak_observations: CEARegionalObservation[]
    unavailable_reason: string | null
    quality_note: string
  }
  registered_asset_proximity: {
    status: 'evaluated' | 'insufficient_data' | 'not_recorded'
    snapshot: GridProximityResult
    quality_note: string
  }
  osm_infrastructure_observations: {
    status: 'not_recorded' | 'failed' | 'successful_empty' | 'available' | 'partial'
    source_name: string | null
    source_url: string | null
    data_classification: string | null
    lookup_status: string | null
    retrieved_at: string | null
    requested_at: string | null
    source_data_timestamp: string | null
    search_radius_m: number | null
    distance_type: string | null
    distance_basis: string | null
    distance_basis_note: string | null
    features: GridScreeningOSMFeature[]
    warnings: string[]
    error: string | null
    quality_flags: string[]
  }
  findings: GridScreeningFinding[]
  missing_information: string[]
  limitations: string[]
  recommended_next_actions: string[]
}

export type Assessment = {
  id: string
  facility_id: string
  created_at: string
  search_radius_m: number
  facility: Facility | null
  facility_snapshot?: {
    status: 'recorded' | 'not_recorded' | 'unavailable'
    schema_version: string | null
    captured_at: string | null
    profile: Facility | null
    message: string | null
  }
  energy: EnergyResult
  infrastructure_cost: InfrastructureCostResult
  renewable_assessment: RenewableAssessmentResult
  infrastructure: InfrastructureResult
  land_suitability?: LandSuitabilityResult
  grid_context: Record<string, unknown>
  grid_proximity?: GridProximityResult
  grid_screening?: GridScreeningResult
  screening: ScreeningResult
}

export type InfrastructureCostResult = {
  schema_version: string
  status: 'unavailable' | 'partial_illustrative' | 'partial_benchmark' | 'illustrative' | 'benchmark_based' | 'not_recorded' | string
  available: boolean
  currency?: 'INR'
  unit?: string
  component_costs?: Array<Record<string, unknown> & { component?: string; amount_inr?: number | null; rate_basis?: string; source_name?: string; source_url?: string | null }>
  subtotal_inr?: number | null
  total_estimated_cost_inr?: number | null
  assumptions?: string[]
  missing_information?: string[]
  limitations?: string[]
  uncertainty_explanation?: string
}

export type RenewableAssessmentResult = {
  schema_version: string
  status: 'scenario' | 'unavailable' | 'not_recorded' | string
  available: boolean
  estimate_type?: string
  rooftop_solar?: {
    capacity_kwp?: number | null
    generation_monthly_kwh?: number | null
    generation_annual_kwh?: number | null
    declared_demand_monthly_kwh?: number | null
    demand_offset_fraction?: number | null
    demand_offset_percent?: number | null
    usable_rooftop_area_sqm?: number | null
    capacity_density_kwp_per_sqm?: number | null
    annual_yield_kwh_per_kwp?: number | null
    demand_basis?: string
    resource_provenance?: Record<string, unknown> | null
  }
  recommendations?: Array<{ option: string; status: string; message: string; rationale?: string; provenance?: Record<string, unknown> }>
  assumptions?: string[]
  missing_information?: string[]
  limitations?: string[]
}

export type AssessmentOptionalInputs = {
  infrastructure_cost?: {
    rates?: Array<{
      component: 'line_extension'
      quantity: number
      unit: 'm' | 'km'
      rate_unit: 'm' | 'km'
      rate_inr: number
      rate_basis: 'user_assumption'
      source_name: string
      source_url?: string | null
      publication_or_effective_date?: string | null
      geographic_applicability: string
      scope_note: string
    }>
  }
  renewable_screen?: {
    usable_rooftop_area_sqm?: number | null
    capacity_density_kwp_per_sqm?: number | null
    annual_yield_kwh_per_kwp?: number | null
    solar_resource_source_name?: string | null
    solar_resource_source_url?: string | null
    solar_resource_publication_date?: string | null
    solar_resource_geographic_applicability?: string | null
    capacity_density_basis?: string | null
  }
}

export type ReportEvidenceType =
  | 'user_input'
  | 'source_observation'
  | 'calculation'
  | 'assumption'
  | 'unavailable'

export type ReportCoverageStatus =
  | 'available'
  | 'partially_available'
  | 'unavailable'
  | 'not_recorded'
  | 'not_implemented'
  | 'failed'
  | 'successful_empty'
  | 'partial'
  | 'evaluated'
  | 'insufficient_data'
  | 'not_evaluated'
  | 'partially_evaluated'

export type ReportFinding = {
  finding_id: string
  evidence_type: ReportEvidenceType
  title: string
  statement: string
  evidence_ids: string[]
  source_name: string | null
  source_record_id: string | null
  source_document_name: string | null
  source_reference: string | null
  source_publication_date: string | null
  retrieved_at: string | null
  reporting_period_or_vintage: string | null
  unit: string | null
  revision_status: string | null
  verification_status: string | null
  quality_notes: string[]
  assumptions: string[]
  limitations: string[]
  recommended_next_action: string | null
  details: Record<string, unknown>
}

export type ReportSection = {
  section_id: string
  title: string
  coverage_status: ReportCoverageStatus
  summary: string
  findings: ReportFinding[]
  missing_information: string[]
  limitations: string[]
  recommendations: string[]
}

export type ReportEvidence = {
  evidence_id: string
  evidence_type: ReportEvidenceType
  source_name: string
  source_record_id: string | null
  source_document_name: string | null
  source_reference: string | null
  source_publication_date: string | null
  retrieved_at: string | null
  reporting_period_or_vintage: string | null
  unit: string | null
  revision_status: string | null
  verification_status: string | null
  quality_notes: string[]
  details: Record<string, unknown>
}

export type OSMEvidenceSummary = {
  source_feature_count: number
  total_records: number
  included_in_report: number
  omitted_from_report: number
  exact_duplicates_deduplicated: number
  conflicting_identity_count: number
  default_detail_limit: number
  detail_endpoint: string
}

export type OSMEvidencePage = {
  assessment_id: string
  total: number
  offset: number
  limit: number
  records: ReportEvidence[]
}

export type RegulatoryClauseDiscoveryResult = {
  label: 'Exploratory document discovery — not a legal applicability determination.'
  document_id: string
  document_title: string
  issuing_authority: string
  instrument_type: string
  document_status: string
  source_status_basis: string
  clause_id: string
  clause_heading: string | null
  clause_number: string | null
  excerpt: string
  page_start: number
  page_end: number
  source_page_numbers: number[]
  retrieval_eligibility: string
  extraction_status: string
  extraction_confidence: string | null
  relevance_score: number
  relevance_explanation: string
  official_source_url: string
  source_pdf_path: string
  source_pdf_sha256: string
}

export type RegulatoryClauseSearchResponse = {
  query: string
  status: 'results_found' | 'no_matches' | 'no_eligible_documents' | 'corpus_unavailable'
  disclaimer: 'Exploratory document discovery — not a legal applicability determination.'
  searchable_document_count: number
  searchable_clause_count: number
  results: RegulatoryClauseDiscoveryResult[]
  source_status_warnings: string[]
  excluded_source_counts: Record<string, number>
}

export type RegulatoryDiscoveryStatus = {
  status: 'available' | 'no_eligible_documents' | 'corpus_unavailable'
  registry_document_count: number
  acquired_document_count: number
  searchable_document_count: number
  searchable_clause_count: number
  excluded_source_counts: Record<string, number>
  source_status_warnings: string[]
  disclaimer: 'Exploratory document discovery — not a legal applicability determination.'
}

export type ReportQualitySummary = {
  exact_duplicates_deduplicated: number
  conflicting_evidence_id_count: number
  conflicting_evidence_ids: string[]
}

export type FeasibilityReport = {
  report_schema_version: '1.1'
  assessment_id: string
  assessment_created_at: string
  assessment_created_at_timezone: 'UTC' | 'unknown'
  report_generated_at: string
  report_generated_at_timezone?: 'UTC'
  determination: 'Site-specific grid feasibility has not been determined.'
  executive_summary: {
    coverage_status: ReportCoverageStatus
    summary: string
    general_screening_label: string | null
    key_finding_ids: string[]
    determination: 'Site-specific grid feasibility has not been determined.'
  }
  facility_profile: {
    coverage_status: 'available' | 'not_recorded' | 'unavailable'
    captured_at: string | null
    profile: Partial<Facility> & Record<string, unknown> | null
    message: string | null
  }
  osm_evidence_summary: OSMEvidenceSummary
  report_quality?: ReportQualitySummary
  sections: ReportSection[]
  evidence_register: ReportEvidence[]
  technical_gaps_and_risks: Array<{
    issue_type: 'technical_gap' | 'risk' | 'limitation'
    description: string
    evidence_ids: string[]
  }>
  recommended_next_actions: Array<{
    action: string
    rationale: string | null
    evidence_ids: string[]
    origin?: string | null
    provenance?: Record<string, unknown> | null
  }>
  methodology_and_limitations: string[]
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
