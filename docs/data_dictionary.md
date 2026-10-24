# Data Dictionary — InfraSense AI

Canonical units used internally: **MWh** (energy), **MW** (power), **hours**, **metres** (distance), **kV** (voltage when parseable).

## Facilities

| Field | Type | Required | Notes |
|---|---|---|---|
| id | UUID string | yes (assigned) | Primary key |
| name | string | yes | 1–200 chars |
| facility_type | enum | yes | See facility types |
| industrial_sector | string | no | Free text |
| country | string | no | Default India in UI, not forced |
| state | string | no | Used only as display / Atlas state slug hint |
| city | string | no | |
| address | string | no | |
| latitude | float | yes | −90 to 90 |
| longitude | float | yes | −180 to 180 |
| area_value | float | no | Must be > 0 if set |
| area_unit | enum | no | sqm, sqft, acre, hectare |
| number_of_machines | int | no | ≥ 0 |
| operating_hours_per_day | float | no | 0–24 |
| operating_days_per_month | float | no | 0–31 |
| production_quantity | float | no | Monthly; > 0 if set |
| production_unit | string | no | Unknown units are rejected, not guessed |
| known_monthly_energy | float | no | ≥ 0 |
| known_monthly_energy_unit | enum | no | kWh, MWh, GWh |
| monthly_energy_classification | enum | no | measured, estimated, user_provided |
| known_annual_energy | float | no | ≥ 0 |
| known_annual_energy_unit | enum | no | kWh, MWh, GWh |
| annual_energy_classification | enum | no | measured, estimated, user_provided |
| known_peak_power | float | no | ≥ 0 |
| known_peak_power_unit | enum | no | kW, MW |
| user_sec_value | float | no | User-supplied SEC; **not** an official benchmark |
| user_sec_basis | enum | no | per_unit, per_1000_units |
| user_sec_energy_unit | enum | no | kWh, MWh, GWh |
| created_at / updated_at | datetime UTC | yes | |

## Assessments

| Field | Type | Notes |
|---|---|---|
| id | UUID | |
| facility_id | UUID FK | |
| created_at | datetime UTC | |
| search_radius_m | int | Overpass around-radius |
| energy_result_json | JSON | Full energy provenance |
| screening_result_json | JSON | Rules + category |
| infrastructure_json | JSON | Features + source metadata |
| grid_context_json | JSON | Optional Atlas snapshot; classification official/unavailable |

## Infrastructure feature (API)

| Field | Notes |
|---|---|
| osm_type / osm_id | Source identifiers |
| power_tag | OSM `power=*` |
| name | May be missing |
| voltage_raw | Original tag |
| voltage_kv | Parsed list or null |
| geometry_type | point, linestring, polygon, unknown |
| lat / lon | Representative point |
| distance_m | Geodesic to facility |
| distance_type | always `straight_line_geodesic` in Phase 1 |
| quality_flags | e.g. missing_name, missing_voltage, unparseable_voltage |
| retrieved_at | UTC |

## Data classification values

`official` | `measured` | `user_provided` | `modelled` | `derived` | `estimated` | `demonstration` | `unavailable`
