import { useState, useMemo } from 'react'
import L from 'leaflet'
import { MapContainer, TileLayer, Marker, Popup, useMapEvents } from 'react-leaflet'
import {
  Filter,
  ExternalLink,
  AlertTriangle,
} from 'lucide-react'
import { getMapTileConfig } from '../services/mapConfig'
import type { InfraFeature } from '../types'

type Props = {
  latitude: number
  longitude: number
  features?: InfraFeature[]
  onMove?: (lat: number, lon: number) => void
  heightClass?: string
}

function ClickCatcher({ onMove }: { onMove: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(event) {
      onMove(event.latlng.lat, event.latlng.lng)
    },
  })
  return null
}

type FeatureType = 'substation' | 'transformer' | 'line' | 'plant' | 'other'
type FeatureCategory = 'all' | FeatureType
type VoltageCategory = 'all' | 'ehv' | 'hv' | 'mv' | 'lv_or_unspecified'
type DistanceFilter = 'all' | '5' | '10' | '15'

function getFeatureCategory(feature: InfraFeature): FeatureType {
  const tag = (feature.power_tag ?? '').toLowerCase()
  if (tag === 'substation') return 'substation'
  if (tag === 'transformer') return 'transformer'
  if (tag === 'line' || tag === 'minor_line' || tag === 'cable' || tag === 'tower') return 'line'
  if (tag === 'plant' || tag === 'generator') return 'plant'
  return 'other'
}

function getVoltageCategory(feature: InfraFeature): VoltageCategory {
  const kvList = feature.voltage_kv
  if (!kvList || kvList.length === 0) {
    return 'lv_or_unspecified'
  }
  const maxKv = Math.max(...kvList)
  if (maxKv >= 132) return 'ehv'
  if (maxKv >= 33) return 'hv'
  if (maxKv >= 11) return 'mv'
  return 'lv_or_unspecified'
}

// Icon Definitions for Leaflet Markers
const ICONS_CONFIG: Record<
  string,
  { color: string; border: string; bg: string; svg: string; label: string }
> = {
  facility: {
    color: '#2dd4bf',
    border: '#14b8a6',
    bg: '#134e4a',
    label: 'Proposed Facility',
    svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>`,
  },
  substation: {
    color: '#fbbf24',
    border: '#d97706',
    bg: '#78350f',
    label: 'Substation',
    svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`,
  },
  transformer: {
    color: '#38bdf8',
    border: '#0284c7',
    bg: '#0c4a6e',
    label: 'Transformer',
    svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="12" r="5"/><circle cx="16" cy="12" r="5"/></svg>`,
  },
  line: {
    color: '#22d3ee',
    border: '#0891b2',
    bg: '#164e63',
    label: 'Transmission Line / Tower',
    svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v20M5 7h14M7 13h10M3 19h18M7 7l5 15M17 7l-5 15"/></svg>`,
  },
  plant: {
    color: '#fb7185',
    border: '#e11d48',
    bg: '#881337',
    label: 'Power Plant / Generator',
    svg: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 22h16M7 22l2-13 4 5 2-8 2 16"/></svg>`,
  },
  other: {
    color: '#94a3b8',
    border: '#64748b',
    bg: '#1e293b',
    label: 'Other Infrastructure',
    svg: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></svg>`,
  },
}

function makeLeafletIcon(key: string, isFacility = false) {
  const conf = ICONS_CONFIG[key] ?? ICONS_CONFIG.other
  const size = isFacility ? 34 : 28
  const half = size / 2
  const html = `
    <div style="
      display: flex;
      align-items: center;
      justify-content: center;
      width: ${size}px;
      height: ${size}px;
      border-radius: 50%;
      background: ${conf.bg};
      border: 2px solid ${conf.border};
      box-shadow: 0 0 10px ${conf.color}66;
      color: ${conf.color};
      cursor: pointer;
    ">
      ${conf.svg}
    </div>
  `
  return L.divIcon({
    html,
    className: 'leaflet-custom-div-icon',
    iconSize: [size, size],
    iconAnchor: [half, half],
    popupAnchor: [0, -half - 4],
  })
}

export function FacilityMap({
  latitude,
  longitude,
  features = [],
  onMove,
  heightClass = 'h-[440px]',
}: Props) {
  const [tileError, setTileError] = useState(false)
  const [typeFilter, setTypeFilter] = useState<FeatureCategory>('all')
  const [voltageFilter, setVoltageFilter] = useState<VoltageCategory>('all')
  const [distanceFilter, setDistanceFilter] = useState<DistanceFilter>('all')
  const [showControls, setShowControls] = useState(true)

  const tileConfig = getMapTileConfig()

  // Icons memoized
  const facilityIcon = useMemo(() => makeLeafletIcon('facility', true), [])
  const markerIcons: Record<FeatureType, L.DivIcon> = useMemo(() => {
    return {
      substation: makeLeafletIcon('substation'),
      transformer: makeLeafletIcon('transformer'),
      line: makeLeafletIcon('line'),
      plant: makeLeafletIcon('plant'),
      other: makeLeafletIcon('other'),
    }
  }, [])

  // Filter features
  const filteredFeatures = useMemo(() => {
    return features.filter((f) => {
      if (f.latitude == null || f.longitude == null) return false

      // Type filter
      if (typeFilter !== 'all') {
        const cat = getFeatureCategory(f)
        if (cat !== typeFilter) return false
      }

      // Voltage filter
      if (voltageFilter !== 'all') {
        const vcat = getVoltageCategory(f)
        if (vcat !== voltageFilter) return false
      }

      // Distance filter
      if (distanceFilter !== 'all') {
        const maxM = Number(distanceFilter) * 1000
        if (f.distance_m == null || f.distance_m > maxM) return false
      }

      return true
    })
  }, [features, typeFilter, voltageFilter, distanceFilter])

  // Count summaries for type filters
  const counts = useMemo(() => {
    const res: Record<FeatureCategory, number> = {
      all: features.length,
      substation: 0,
      transformer: 0,
      line: 0,
      plant: 0,
      other: 0,
    }
    for (const f of features) {
      const c = getFeatureCategory(f)
      res[c] = (res[c] ?? 0) + 1
    }
    return res
  }, [features])

  const hasActiveFilters =
    typeFilter !== 'all' || voltageFilter !== 'all' || distanceFilter !== 'all'

  return (
    <div className="relative flex flex-col space-y-2">
      {/* Map Filter & Legend Panel (Only shown if features exist) */}
      {features.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3 shadow-lg backdrop-blur-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wider text-teal-400">
                <Filter className="h-3.5 w-3.5" />
                Infrastructure Filters & Legend
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                Showing {filteredFeatures.length} of {features.length}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {hasActiveFilters && (
                <button
                  type="button"
                  onClick={() => {
                    setTypeFilter('all')
                    setVoltageFilter('all')
                    setDistanceFilter('all')
                  }}
                  className="rounded px-2 py-0.5 text-[11px] font-medium text-amber-400 hover:bg-amber-950/40"
                >
                  Reset filters
                </button>
              )}
              <button
                type="button"
                onClick={() => setShowControls(!showControls)}
                className="rounded px-2 py-0.5 text-[11px] text-slate-400 hover:text-white"
              >
                {showControls ? 'Collapse' : 'Expand'}
              </button>
            </div>
          </div>

          {showControls && (
            <div className="mt-3 space-y-2.5 border-t border-slate-800 pt-2.5">
              {/* Type Filter Buttons */}
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <span className="text-[11px] font-medium text-slate-400 mr-1">Type:</span>
                <button
                  type="button"
                  onClick={() => setTypeFilter('all')}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    typeFilter === 'all'
                      ? 'border border-teal-500/40 bg-teal-500/20 text-teal-200'
                      : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  All ({counts.all})
                </button>

                <button
                  type="button"
                  onClick={() => setTypeFilter('substation')}
                  className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    typeFilter === 'substation'
                      ? 'border border-amber-500/40 bg-amber-500/20 text-amber-200'
                      : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span className="inline-block h-2 w-2 rounded-full bg-amber-400" />
                  Substations ({counts.substation})
                </button>

                <button
                  type="button"
                  onClick={() => setTypeFilter('transformer')}
                  className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    typeFilter === 'transformer'
                      ? 'border border-sky-500/40 bg-sky-500/20 text-sky-200'
                      : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span className="inline-block h-2 w-2 rounded-full bg-sky-400" />
                  Transformers ({counts.transformer})
                </button>

                <button
                  type="button"
                  onClick={() => setTypeFilter('line')}
                  className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    typeFilter === 'line'
                      ? 'border border-cyan-500/40 bg-cyan-500/20 text-cyan-200'
                      : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span className="inline-block h-2 w-2 rounded-full bg-cyan-400" />
                  Lines ({counts.line})
                </button>

                <button
                  type="button"
                  onClick={() => setTypeFilter('plant')}
                  className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    typeFilter === 'plant'
                      ? 'border border-rose-500/40 bg-rose-500/20 text-rose-200'
                      : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <span className="inline-block h-2 w-2 rounded-full bg-rose-400" />
                  Plants ({counts.plant})
                </button>

                {counts.other > 0 && (
                  <button
                    type="button"
                    onClick={() => setTypeFilter('other')}
                    className={`flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                      typeFilter === 'other'
                        ? 'border border-slate-500/40 bg-slate-500/20 text-slate-200'
                        : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    <span className="inline-block h-2 w-2 rounded-full bg-slate-400" />
                    Other ({counts.other})
                  </button>
                )}
              </div>

              {/* Voltage & Distance Selectors */}
              <div className="flex flex-wrap items-center gap-3 pt-1 text-xs">
                <label className="flex items-center gap-1.5 text-slate-400">
                  <span className="text-[11px] font-medium">Voltage:</span>
                  <select
                    className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-teal-500 focus:outline-none"
                    value={voltageFilter}
                    onChange={(e) => setVoltageFilter(e.target.value as VoltageCategory)}
                  >
                    <option value="all">All Voltages</option>
                    <option value="ehv">Extra High Voltage (≥ 132 kV)</option>
                    <option value="hv">High Voltage (33 – 66 kV)</option>
                    <option value="mv">Medium Voltage (11 – 33 kV)</option>
                    <option value="lv_or_unspecified">Low / Unspecified (&lt; 11 kV or missing)</option>
                  </select>
                </label>

                <label className="flex items-center gap-1.5 text-slate-400">
                  <span className="text-[11px] font-medium">Max Distance:</span>
                  <select
                    className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1 text-xs text-slate-200 focus:border-teal-500 focus:outline-none"
                    value={distanceFilter}
                    onChange={(e) => setDistanceFilter(e.target.value as DistanceFilter)}
                  >
                    <option value="all">All in Radius</option>
                    <option value="5">Within 5 km</option>
                    <option value="10">Within 10 km</option>
                    <option value="15">Within 15 km</option>
                  </select>
                </label>

                {/* Legend Chips */}
                <div className="ml-auto hidden xl:flex items-center gap-3 text-[11px] text-slate-400">
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-full bg-teal-400" /> Proposed Site
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-full bg-amber-400" /> Substation
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-full bg-sky-400" /> Transformer
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-full bg-cyan-400" /> Line
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-full bg-rose-400" /> Plant
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Map View Container */}
      <div className={`relative ${heightClass} overflow-hidden rounded-xl border border-slate-800`}>
        {tileError ? (
          <div
            role="alert"
            aria-live="polite"
            className="absolute top-3 left-12 right-3 z-[1000] rounded-lg border border-amber-500/50 bg-slate-900/95 p-3 text-xs text-amber-200 shadow-xl backdrop-blur-sm"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-amber-300">Map tile loading notice</p>
                <p className="mt-0.5 text-slate-300">
                  Could not load map tiles. Please check your internet connection. (OpenStreetMap tiles are used under fair-use for academic demonstration).
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTileError(false)}
                className="ml-2 text-slate-400 hover:text-white"
                aria-label="Dismiss notice"
              >
                ✕
              </button>
            </div>
          </div>
        ) : null}

        <MapContainer
          center={[latitude, longitude]}
          zoom={11}
          className="h-full w-full"
          scrollWheelZoom
        >
          <TileLayer
            attribution={tileConfig.attribution}
            url={tileConfig.url}
            maxZoom={tileConfig.maxZoom}
            eventHandlers={{
              tileerror: () => setTileError(true),
            }}
          />

          {onMove ? <ClickCatcher onMove={onMove} /> : null}

          {/* Proposed Facility Pin */}
          <Marker position={[latitude, longitude]} icon={facilityIcon}>
            <Popup>
              <div className="max-w-[260px] p-1 text-slate-900">
                <div className="flex items-center gap-1.5 border-b border-slate-200 pb-1.5">
                  <span className="rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-bold text-teal-800">
                    PROPOSED FACILITY
                  </span>
                </div>
                <p className="mt-1.5 font-semibold text-xs text-slate-900">
                  Target Site Coordinates
                </p>
                <p className="font-mono text-xs text-slate-600">
                  {latitude.toFixed(5)}°N, {longitude.toFixed(5)}°E
                </p>
                <div className="mt-2 rounded bg-slate-100 p-1.5 text-[10px] text-slate-600 leading-tight">
                  Reference pin for straight-line geodesic distance calculations to nearby grid assets.
                </div>
              </div>
            </Popup>
          </Marker>

          {/* Mapped Infrastructure Markers */}
          {filteredFeatures.map((feature) => {
            if (feature.latitude == null || feature.longitude == null) return null
            const category = getFeatureCategory(feature)
            const icon = markerIcons[category] ?? markerIcons.other
            const title = feature.name ?? `Unnamed mapped ${category}`
            const voltageDisplay =
              feature.voltage_kv && feature.voltage_kv.length > 0
                ? `${feature.voltage_kv.join(', ')} kV`
                : feature.voltage_raw ?? 'Not available in source data'

            return (
              <Marker
                key={`${feature.osm_type}-${feature.osm_id}`}
                position={[feature.latitude, feature.longitude]}
                icon={icon}
              >
                <Popup>
                  <div className="min-w-[240px] max-w-[300px] p-1 text-slate-900">
                    {/* Header */}
                    <div className="flex items-center justify-between gap-1 border-b border-slate-200 pb-1.5">
                      <span className="font-semibold text-xs text-slate-900 leading-snug">
                        {title}
                      </span>
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-slate-700">
                        {category}
                      </span>
                    </div>

                    {/* Metadata Grid */}
                    <div className="mt-2 space-y-1 text-[11px] text-slate-700">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Nominal Voltage:</span>
                        <span className="font-semibold text-slate-900">{voltageDisplay}</span>
                      </div>

                      <div className="flex justify-between">
                        <span className="text-slate-500">Straight-line Distance:</span>
                        <span className="font-semibold font-mono text-teal-800">
                          {feature.distance_m != null
                            ? `${(feature.distance_m / 1000).toFixed(2)} km`
                            : 'Uncalculated'}
                        </span>
                      </div>

                      {feature.operator && (
                        <div className="flex justify-between">
                          <span className="text-slate-500">Operator:</span>
                          <span className="truncate max-w-[150px] font-medium">{feature.operator}</span>
                        </div>
                      )}

                      <div className="flex justify-between pt-0.5">
                        <span className="text-slate-500">Source Asset:</span>
                        <a
                          href={`https://www.openstreetmap.org/${feature.osm_type}/${feature.osm_id}`}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-center gap-0.5 font-mono text-[10px] text-teal-700 underline hover:text-teal-900"
                        >
                          <span>OSM {feature.osm_type}/{feature.osm_id}</span>
                          <ExternalLink className="h-2.5 w-2.5" />
                        </a>
                      </div>
                    </div>

                    {/* Quality Flags if any */}
                    {feature.quality_flags && feature.quality_flags.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {feature.quality_flags.map((flag, idx) => (
                          <span
                            key={idx}
                            className="rounded bg-slate-100 px-1 py-0.2 font-mono text-[9px] text-slate-600"
                          >
                            {flag}
                          </span>
                        ))}
                      </div>
                    )}

                    {/* Connection Availability & Spare Capacity Guardrail */}
                    <div className="mt-2.5 rounded-lg border border-amber-300 bg-amber-50 p-2 text-[10px] leading-tight text-amber-900">
                      <div className="flex items-center gap-1 font-semibold text-amber-950">
                        <AlertTriangle className="h-3 w-3 text-amber-700 shrink-0" />
                        <span>Mapped — Availability Unverified</span>
                      </div>
                      <p className="mt-1 text-[9.5px] text-amber-800">
                        Geodesic proximity does not establish electrical connectivity, spare capacity, or utility interconnection sanction. A formal DISCOM feasibility study is required.
                      </p>
                    </div>
                  </div>
                </Popup>
              </Marker>
            )
          })}
        </MapContainer>
      </div>
    </div>
  )
}
