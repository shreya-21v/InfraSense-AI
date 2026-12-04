import { useState, useMemo } from 'react'
import L from 'leaflet'
import { MapContainer, TileLayer, Marker, Popup, useMapEvents } from 'react-leaflet'
import {
  Filter,
  ExternalLink,
  AlertTriangle,
} from 'lucide-react'
import { getMapTileConfig } from '../services/mapConfig'
import type { InfraFeature, InfrastructureCategory } from '../types'
import type { GridAssetCategory, GridAssetVerificationStatus, GridProximityAsset } from '../types'
import {
  getInfrastructureCategory,
  hasValidFeatureCoordinates,
} from '../services/infrastructure'
import { distanceBasisDescription } from '../services/assessmentDisplay'
import { RegisteredGridGeometryLayer, geometryDisplayStatusLabel } from './RegisteredGridGeometryLayer'
import {
  formatGeometryValue,
  getLinkedGridGeometryObservation,
  parseRegisteredGridAssetGeometry,
} from '../services/gridAssetGeometry'

type Props = {
  latitude: number
  longitude: number
  proposedLatitude?: number
  proposedLongitude?: number
  features?: InfraFeature[]
  registeredAssets?: GridProximityAsset[]
  onMove?: (lat: number, lon: number) => void
  onSelectProposed?: (lat: number, lon: number) => void
  heightClass?: string
}

function ClickCatcher({
  onMove,
  onSelectProposed,
}: {
  onMove?: (lat: number, lon: number) => void
  onSelectProposed?: (lat: number, lon: number) => void
}) {
  useMapEvents({
    click(event) {
      if (onSelectProposed) {
        onSelectProposed(event.latlng.lat, event.latlng.lng)
      } else if (onMove) {
        onMove(event.latlng.lat, event.latlng.lng)
      }
    },
  })
  return null
}

type FeatureType = InfrastructureCategory
type FeatureCategory = 'all' | FeatureType
type VoltageCategory = 'all' | 'ehv' | 'hv' | 'mv' | 'lv_or_unspecified'
type DistanceFilter = 'all' | '5' | '10' | '15'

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
  proposed: {
    color: '#f59e0b',
    border: '#d97706',
    bg: '#78350f',
    label: 'Proposed Map Location (Unconfirmed)',
    svg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9" stroke-dasharray="3 3"/><path d="M12 8v4M12 16h.01"/></svg>`,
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
    label: 'Power Line / Cable',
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

function makeRegisteredGridIcon(category: GridAssetCategory) {
  const substation = category === 'substation'
  const color = substation ? '#fbbf24' : '#38bdf8'
  const html = `<div aria-label="Registered ${substation ? 'substation' : 'grid asset'}" style="width:20px;height:20px;border:3px solid #e2e8f0;border-radius:${substation ? '4px' : '50%'};background:${color};box-shadow:0 0 0 2px #0f172a,0 0 10px ${color}99"></div>`
  return L.divIcon({ html, className: 'registered-grid-asset-icon', iconSize: [20, 20], iconAnchor: [10, 10], popupAnchor: [0, -10] })
}

function coordinateKey(latitude: number, longitude: number) {
  return `${latitude}|${longitude}`
}

export function FacilityMap({
  latitude,
  longitude,
  proposedLatitude,
  proposedLongitude,
  features = [],
  registeredAssets,
  onMove,
  onSelectProposed,
  heightClass = 'h-[440px]',
}: Props) {
  const [tileError, setTileError] = useState(false)
  const [typeFilter, setTypeFilter] = useState<FeatureCategory>('all')
  const [voltageFilter, setVoltageFilter] = useState<VoltageCategory>('all')
  const [distanceFilter, setDistanceFilter] = useState<DistanceFilter>('all')
  const [gridCategoryFilter, setGridCategoryFilter] = useState<GridAssetCategory | 'all'>('all')
  const [gridVerificationFilter, setGridVerificationFilter] = useState<GridAssetVerificationStatus | 'all'>('all')
  const [showRegisteredGeometry, setShowRegisteredGeometry] = useState(true)
  const [showRegisteredPoints, setShowRegisteredPoints] = useState(true)
  const [showRegisteredLines, setShowRegisteredLines] = useState(true)
  const [showRegisteredAreas, setShowRegisteredAreas] = useState(true)
  const [showControls, setShowControls] = useState(true)

  const tileConfig = getMapTileConfig()

  // Icons memoized
  const facilityIcon = useMemo(() => makeLeafletIcon('facility', true), [])
  const proposedIcon = useMemo(() => makeLeafletIcon('proposed', true), [])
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
      if (!hasValidFeatureCoordinates(f)) return false

      // Type filter
      if (typeFilter !== 'all') {
        const cat = getInfrastructureCategory(f)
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

  const validRegisteredAssets = useMemo(() => (registeredAssets ?? []).filter((asset) =>
    Number.isFinite(asset.latitude) && Number.isFinite(asset.longitude) &&
    asset.latitude >= -90 && asset.latitude <= 90 && asset.longitude >= -180 && asset.longitude <= 180,
  ), [registeredAssets])

  const filteredRegisteredAssets = useMemo(() => validRegisteredAssets.filter((asset) =>
    (gridCategoryFilter === 'all' || asset.category === gridCategoryFilter) &&
    (gridVerificationFilter === 'all' || asset.verification_status === gridVerificationFilter),
  ), [validRegisteredAssets, gridCategoryFilter, gridVerificationFilter])

  const registeredGeometryItems = useMemo(
    () => filteredRegisteredAssets.map(parseRegisteredGridAssetGeometry),
    [filteredRegisteredAssets],
  )

  const registeredMarkerGroups = useMemo(() => {
    const groups = new Map<string, { latitude: number; longitude: number; assets: GridProximityAsset[]; features: InfraFeature[] }>()
    const add = (latitude: number, longitude: number) => {
      const key = coordinateKey(latitude, longitude)
      if (!groups.has(key)) groups.set(key, { latitude, longitude, assets: [], features: [] })
      return groups.get(key)!
    }
    filteredRegisteredAssets.forEach((asset) => add(asset.latitude, asset.longitude).assets.push(asset))
    filteredFeatures.filter(hasValidFeatureCoordinates).forEach((feature) => {
      const group = groups.get(coordinateKey(feature.latitude!, feature.longitude!))
      if (group) group.features.push(feature)
    })
    return groups
  }, [filteredFeatures, filteredRegisteredAssets])

  const coLocatedFeatureKeys = useMemo(() => {
    const keys = new Set<string>()
    registeredMarkerGroups.forEach((group) => group.features.forEach((feature) => keys.add(`${feature.osm_type}-${feature.osm_id}`)))
    return keys
  }, [registeredMarkerGroups])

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
      const c = getInfrastructureCategory(f)
      res[c] = (res[c] ?? 0) + 1
    }
    return res
  }, [features])

  const hasActiveFilters =
    typeFilter !== 'all' || voltageFilter !== 'all' || distanceFilter !== 'all' ||
    gridCategoryFilter !== 'all' || gridVerificationFilter !== 'all'

  return (
    <div className="relative flex flex-col space-y-2">
      {/* Map Filter & Legend Panel (Only shown if features exist) */}
      {(features.length > 0 || validRegisteredAssets.length > 0) && (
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
                    setGridCategoryFilter('all')
                    setGridVerificationFilter('all')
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
                    <option value="ehv">≥ 132 kV</option>
                    <option value="hv">33 to &lt; 132 kV</option>
                    <option value="mv">11 to &lt; 33 kV</option>
                    <option value="lv_or_unspecified">&lt; 11 kV / Unspecified</option>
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

      {validRegisteredAssets.length > 0 ? (
        <section aria-label="Registered grid asset map filters" className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900/90 p-3 text-xs">
          <strong className="mr-1 text-teal-300">Registered assets: showing {filteredRegisteredAssets.length} of {validRegisteredAssets.length}</strong>
          <label className="text-slate-400">Asset category
            <select aria-label="Registered asset category filter" className="ml-2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-slate-200" value={gridCategoryFilter} onChange={(event) => setGridCategoryFilter(event.target.value as GridAssetCategory | 'all')}>
              <option value="all">All</option><option value="substation">Substations</option><option value="power_transformer">Transformers</option><option value="transmission_line">Transmission lines</option><option value="distribution_feeder">Distribution feeders</option><option value="other_grid_asset">Other</option>
            </select>
          </label>
          <label className="text-slate-400">Verification status
            <select aria-label="Registered asset verification filter" className="ml-2 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-slate-200" value={gridVerificationFilter} onChange={(event) => setGridVerificationFilter(event.target.value as GridAssetVerificationStatus | 'all')}>
              <option value="all">All statuses</option><option value="verified_official">Verified official</option><option value="authorized_unverified">Authorized, unverified</option><option value="community_mapped_unverified">Community-mapped, unverified</option><option value="pending_verification">Pending verification</option><option value="conflicting_records">Conflicting records</option><option value="missing_information">Missing information</option>
            </select>
          </label>
          {filteredRegisteredAssets.length === 0 ? <span className="text-slate-400">No registry markers match these filters.</span> : null}
          <fieldset className="w-full border-t border-slate-700 pt-2">
            <legend className="mb-1 font-semibold text-slate-300">Registered geometry layers</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-2">
              <label className="inline-flex items-center gap-1.5 text-slate-200">
                <input aria-label="Show registered geometry" type="checkbox" checked={showRegisteredGeometry} onChange={(event) => setShowRegisteredGeometry(event.target.checked)} className="accent-teal-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300" />
                Show registered geometry
              </label>
              <label className="inline-flex items-center gap-1.5 text-slate-300">
                <input aria-label="Show registered point geometries" type="checkbox" checked={showRegisteredPoints} disabled={!showRegisteredGeometry} onChange={(event) => setShowRegisteredPoints(event.target.checked)} className="accent-teal-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300" />
                Points
              </label>
              <label className="inline-flex items-center gap-1.5 text-slate-300">
                <input aria-label="Show registered line geometries" type="checkbox" checked={showRegisteredLines} disabled={!showRegisteredGeometry} onChange={(event) => setShowRegisteredLines(event.target.checked)} className="accent-teal-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300" />
                Lines
              </label>
              <label className="inline-flex items-center gap-1.5 text-slate-300">
                <input aria-label="Show registered area geometries" type="checkbox" checked={showRegisteredAreas} disabled={!showRegisteredGeometry} onChange={(event) => setShowRegisteredAreas(event.target.checked)} className="accent-teal-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-300" />
                Areas
              </label>
            </div>
            <p className="mt-2 text-[11px] text-slate-400">Geometry is limited to registered assets returned by this proximity response and its search radius; this is not complete registry coverage.</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400" aria-label="Map legend">
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full border-2 border-white bg-teal-500" />Facility location</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full border-2 border-white bg-amber-500" />Registered point assets</span>
              <span className="inline-flex items-center gap-1"><span className="h-1 w-5 border-t-2 border-dashed border-amber-500" />Registered line assets</span>
              <span className="inline-flex items-center gap-1"><span className="h-3 w-4 border border-amber-500 bg-amber-500/20" />Registered area assets</span>
              <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-cyan-400" />Existing OSM features</span>
              <span className="text-slate-500">Solid: source-reported · dashed: derived · dotted: other or unrecorded origin</span>
            </div>
            {registeredGeometryItems.some((item) => item.status !== 'ready') ? (
              <details className="mt-2 rounded bg-slate-950/60 p-2 text-[11px] text-slate-300">
                <summary className="cursor-pointer font-medium">Geometry not drawn ({registeredGeometryItems.filter((item) => item.status !== 'ready').length})</summary>
                <ul className="mt-1 max-h-32 space-y-1 overflow-auto">
                  {registeredGeometryItems.filter((item) => item.status !== 'ready').map((item) => (
                    <li key={item.asset.asset_id}>
                      <span className="font-medium">{item.asset.name ?? item.asset.asset_id}</span>: {geometryDisplayStatusLabel(item)}
                      {item.issues.length ? <span className="text-slate-400"> — {item.issues.join('; ')}</span> : null}
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </fieldset>
        </section>
      ) : registeredAssets !== undefined ? (
        <div role="status" className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs text-slate-400">No registered grid assets with usable coordinates are available inside this search radius. This proximity response is radius-limited and does not represent complete registry coverage. OSM markers remain separately sourced and are not registry assets.</div>
      ) : null}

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

          {onSelectProposed || onMove ? (
            <ClickCatcher onMove={onMove} onSelectProposed={onSelectProposed} />
          ) : null}

          {/* Current Saved Facility Pin */}
          <Marker position={[latitude, longitude]} icon={facilityIcon}>
            <Popup>
              <div className="max-w-[260px] p-1 text-slate-900">
                <div className="flex items-center gap-1.5 border-b border-slate-200 pb-1.5">
                  <span className="rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-bold text-teal-800">
                    CURRENT FACILITY PIN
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

          {/* Proposed Map Selection Pin (Awaiting Confirmation) */}
          {proposedLatitude != null && proposedLongitude != null && (
            <Marker position={[proposedLatitude, proposedLongitude]} icon={proposedIcon}>
              <Popup>
                <div className="max-w-[260px] p-1 text-slate-900">
                  <div className="flex items-center gap-1.5 border-b border-amber-200 pb-1.5">
                    <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">
                      PROPOSED SELECTION
                    </span>
                    <span className="text-[10px] text-amber-600 font-medium">Unconfirmed</span>
                  </div>
                  <p className="mt-1.5 font-semibold text-xs text-slate-900">
                    Clicked Map Location
                  </p>
                  <p className="font-mono text-xs text-slate-600">
                    {proposedLatitude.toFixed(5)}°N, {proposedLongitude.toFixed(5)}°E
                  </p>
                  <p className="mt-1 text-[10px] text-slate-500">
                    Confirm in the advisory panel to apply these coordinates.
                  </p>
                </div>
              </Popup>
            </Marker>
          )}

          {/* Exact-coordinate grouping prevents stacked duplicate markers without reconciling source records. */}
          {Array.from(registeredMarkerGroups.entries()).map(([key, group]) => (
            <Marker key={`registered-${key}`} position={[group.latitude, group.longitude]} icon={makeRegisteredGridIcon(group.assets[0].category)}>
              <Popup>
                <div className="max-h-80 min-w-[240px] max-w-[340px] overflow-y-auto p-1 text-slate-900">
                  <p className="border-b border-slate-200 pb-1 text-xs font-bold">Registered grid asset records at this coordinate</p>
                  {group.assets.map((asset) => (
                    <article key={asset.asset_id} className="border-b border-slate-100 py-2 text-[11px]">
                      <p className="font-semibold">{asset.name ?? 'Name not recorded'} <span className="capitalize text-slate-500">· {asset.category.replaceAll('_', ' ')}</span></p>
                      <p>Voltage: {asset.voltage_level ?? 'Not recorded'} · Distance: {asset.distance_km.toFixed(2)} km</p>
                      <p>Verification: {asset.verification_status.replaceAll('_', ' ')}</p>
                      <p>Source: {asset.source_provider ?? 'Not recorded'}{asset.source_reference ? <> · <a href={asset.source_reference} target="_blank" rel="noreferrer" className="text-teal-700 underline">Reference</a></> : null}</p>
                      {(() => {
                        const linked = getLinkedGridGeometryObservation(asset)
                        const parsed = registeredGeometryItems.find((item) => item.asset.asset_id === asset.asset_id)
                        const pointMatches = parsed?.geometry?.type === 'Point' && parsed.geometry.coordinates[0] === asset.latitude && parsed.geometry.coordinates[1] === asset.longitude
                        return <div className="mt-1 rounded bg-slate-50 p-1.5 text-slate-600">
                          <p>Geometry: {geometryDisplayStatusLabel(parsed ?? { asset, observation: linked, geometry: null, status: asset.geometry_lineage_status === 'resolved' ? 'not_validated' : asset.geometry_lineage_status === 'not_recorded' ? 'not_recorded' : 'unresolved', issues: asset.geometry_validation_issues ?? [] })}{pointMatches ? ' · represented by this registered coordinate marker' : ''}</p>
                          <p>Geometry source: {linked?.source_provider ?? 'Not recorded'}</p>
                          <p>Origin: {formatGeometryValue(linked?.geometry_origin)} · Role: {formatGeometryValue(linked?.geometry_role)} · CRS: {formatGeometryValue(linked?.geometry_crs)}</p>
                          {linked?.geometry_verification_status ? <p>Geometry verification: {linked.geometry_verification_status.replaceAll('_', ' ')}</p> : null}
                          <p>Coordinate provenance: {formatGeometryValue(asset.coordinate_origin)} · {formatGeometryValue(asset.coordinate_role)} · {formatGeometryValue(asset.coordinate_verification_status)}</p>
                          {asset.geometry_unavailable_reason ? <p>{asset.geometry_unavailable_reason}</p> : null}
                          {asset.geometry_validation_issues?.length ? <details className="mt-1"><summary className="cursor-pointer">Validation issues</summary><ul className="list-disc pl-4">{asset.geometry_validation_issues.map((issue, index) => <li key={`${asset.asset_id}-geometry-issue-${index}`}>{issue}</li>)}</ul></details> : null}
                        </div>
                      })()}
                      {asset.observation_conflict_detected ? <p className="font-semibold text-amber-800">Source observations conflict; no observation is selected as authoritative.</p> : null}
                      {asset.data_quality_notes.map((note, index) => <p key={`${asset.asset_id}-quality-${index}`} className="text-slate-600">{note}</p>)}
                    </article>
                  ))}
                  {group.features.length > 0 ? <div className="pt-2 text-[10px] text-slate-600"><p className="font-semibold">OSM records at the exact same coordinate (separate source records)</p>{group.features.map((feature) => <p key={`${feature.osm_type}-${feature.osm_id}`}>{feature.name ?? feature.power_tag ?? 'Mapped power feature'} · <a href={`https://www.openstreetmap.org/${feature.osm_type}/${feature.osm_id}`} target="_blank" rel="noreferrer" className="text-teal-700 underline">OSM {feature.osm_type}/{feature.osm_id}</a></p>)}</div> : null}
                  <p className="mt-2 rounded bg-amber-50 p-1.5 text-[10px] text-amber-900">Proximity is not proof of connectivity, available capacity, power availability, or approval.</p>
                </div>
              </Popup>
            </Marker>
          ))}

          {/* Mapped Infrastructure Markers */}
          {filteredFeatures.map((feature) => {
            if (!hasValidFeatureCoordinates(feature)) return null
            if (coLocatedFeatureKeys.has(`${feature.osm_type}-${feature.osm_id}`)) return null
            const category = getInfrastructureCategory(feature)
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
                        <span className="text-slate-500">{distanceBasisDescription(feature)}</span>
                        <span className="font-semibold font-mono text-teal-800">
                          {feature.distance_m != null
                            ? `${(feature.distance_m / 1000).toFixed(2)} km`
                            : 'Uncalculated'}
                        </span>
                      </div>

                      <div className="flex justify-between">
                        <span className="text-slate-500">OSM power tag:</span>
                        <span className="font-medium">{feature.power_tag ?? 'Not tagged'}</span>
                      </div>

                      {feature.geometry_type ? (
                        <div className="flex justify-between">
                          <span className="text-slate-500">Geometry basis:</span>
                          <span className="font-medium">{feature.geometry_type}</span>
                        </div>
                      ) : null}

                      <p className="rounded bg-slate-100 p-1.5 text-[10px] leading-tight text-slate-600">
                        Mapped OpenStreetMap feature only; proximity does not establish electrical connectivity or spare grid capacity.
                      </p>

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

                      {feature.tags && Object.keys(feature.tags).length > 0 ? (
                        <details className="rounded bg-slate-100 p-1.5 text-[10px]">
                          <summary className="cursor-pointer font-medium text-slate-700">Original OSM tags</summary>
                          <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap break-all text-[9px] text-slate-600">
                            {JSON.stringify(feature.tags, null, 2)}
                          </pre>
                        </details>
                      ) : null}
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

          <RegisteredGridGeometryLayer
            items={registeredGeometryItems}
            visible={showRegisteredGeometry}
            showPoints={showRegisteredPoints}
            showLines={showRegisteredLines}
            showAreas={showRegisteredAreas}
          />
        </MapContainer>
      </div>
    </div>
  )
}
