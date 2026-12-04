import L, { type LatLngExpression } from 'leaflet'
import { Fragment } from 'react'
import { Marker, Polygon, Polyline, Popup } from 'react-leaflet'
import type { GridProximityAsset } from '../types'
import {
  formatGeometryValue,
  type ParsedGridAssetGeometry,
} from '../services/gridAssetGeometry'

type Props = {
  items: ParsedGridAssetGeometry<GridProximityAsset>[]
  visible: boolean
  showPoints: boolean
  showLines: boolean
  showAreas: boolean
}

const CATEGORY_COLORS: Record<string, string> = {
  substation: '#d97706',
  power_transformer: '#0284c7',
  transmission_line: '#0891b2',
  distribution_feeder: '#0f766e',
  other_grid_asset: '#64748b',
}

const REGISTERED_POINT_ICONS = Object.fromEntries(Object.entries(CATEGORY_COLORS).map(([category, color]) => [
  category,
  L.divIcon({
    className: 'registered-grid-geometry-point',
    html: `<span style="display:block;width:14px;height:14px;border:3px solid #fff;border-radius:50%;background:${color};box-shadow:0 0 0 2px #334155"></span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  }),
])) as Record<string, L.DivIcon>

function geometryColor(item: ParsedGridAssetGeometry<GridProximityAsset>): string {
  return item.observation?.geometry_origin === 'derived'
    ? '#d97706'
    : CATEGORY_COLORS[item.asset.category] ?? CATEGORY_COLORS.other_grid_asset
}

function geometryDashArray(item: ParsedGridAssetGeometry<GridProximityAsset>): string | undefined {
  if (item.observation?.geometry_origin === 'source_reported') return undefined
  return item.observation?.geometry_origin === 'derived' ? '7 6' : '2 5'
}

function GeometryPopup({ item }: { item: ParsedGridAssetGeometry<GridProximityAsset> }) {
  const { asset, observation } = item
  const origin = observation?.geometry_origin
  const originLabel = origin === 'derived'
    ? 'Derived geometry'
    : origin === 'source_reported'
      ? 'Source-reported geometry'
      : origin ? origin.replaceAll('_', ' ') : 'Not recorded'
  const distance = 'geometry_distance_m' in asset ? asset.geometry_distance_m : null
  const methodology = 'geometry_distance_methodology' in asset ? asset.geometry_distance_methodology : null

  return (
    <div className="max-h-80 min-w-[220px] max-w-[320px] overflow-y-auto p-1 text-slate-900">
      <h3 className="border-b border-slate-200 pb-1 text-xs font-bold">{asset.name ?? 'Name not recorded'}</h3>
      <dl className="mt-2 space-y-1 text-[11px]">
        <div><dt className="inline text-slate-500">Category: </dt><dd className="inline">{asset.category.replaceAll('_', ' ')}</dd></div>
        <div><dt className="inline text-slate-500">Geometry source: </dt><dd className="inline">{observation?.source_provider ?? asset.source_provider ?? 'Not recorded'}</dd></div>
        <div><dt className="inline text-slate-500">Voltage: </dt><dd className="inline">{asset.voltage_level ?? 'Not recorded'}</dd></div>
        <div><dt className="inline text-slate-500">Transformer rating: </dt><dd className="inline">{asset.transformer_rating_mva == null ? 'Not recorded' : `${asset.transformer_rating_mva} MVA nameplate`}</dd></div>
        <div><dt className="inline text-slate-500">Asset verification: </dt><dd className="inline">{asset.verification_status.replaceAll('_', ' ')}</dd></div>
        <div><dt className="inline text-slate-500">Geometry type: </dt><dd className="inline">{item.geometry?.type ?? formatGeometryValue(asset.geometry_type)}</dd></div>
        <div><dt className="inline text-slate-500">Geometry validation: </dt><dd className="inline">{formatGeometryValue(asset.geometry_validation_status ?? observation?.geometry_validation_status)}</dd></div>
        <div><dt className="inline text-slate-500">Geometry origin: </dt><dd className="inline">{originLabel}</dd></div>
        <div><dt className="inline text-slate-500">Geometry role: </dt><dd className="inline">{formatGeometryValue(observation?.geometry_role ?? asset.geometry_role)}</dd></div>
        <div><dt className="inline text-slate-500">CRS: </dt><dd className="inline">{formatGeometryValue(observation?.geometry_crs ?? asset.geometry_crs)}</dd></div>
        <div><dt className="inline text-slate-500">Geometry verification: </dt><dd className="inline">{formatGeometryValue(observation?.geometry_verification_status ?? asset.geometry_verification_status)}</dd></div>
        <div><dt className="inline text-slate-500">Coordinate provenance: </dt><dd className="inline">{formatGeometryValue(asset.coordinate_origin)} · {formatGeometryValue(asset.coordinate_role)}</dd></div>
        <div><dt className="inline text-slate-500">Coordinate verification: </dt><dd className="inline">{formatGeometryValue(asset.coordinate_verification_status)}</dd></div>
        {observation?.geometry_verification_method ? <div><dt className="inline text-slate-500">Verification method: </dt><dd className="inline">{observation.geometry_verification_method}</dd></div> : null}
        {observation?.geometry_verified_at ? <div><dt className="inline text-slate-500">Verified at: </dt><dd className="inline">{observation.geometry_verified_at}</dd></div> : null}
        {observation?.geometry_accuracy_m != null ? <div><dt className="inline text-slate-500">Recorded accuracy: </dt><dd className="inline">{observation.geometry_accuracy_m} m{observation.geometry_accuracy_method ? ` (${observation.geometry_accuracy_method})` : ''}</dd></div> : null}
        {distance != null ? <div><dt className="inline text-slate-500">Supplementary geometry distance: </dt><dd className="inline">{(distance / 1000).toFixed(2)} km{methodology ? ` · ${methodology}` : ''}</dd></div> : null}
      </dl>
      {item.issues.length > 0 || observation?.geometry_validation_issues?.length || observation?.geometry_verification_reference ? (
        <details className="mt-2 rounded bg-slate-100 p-1.5 text-[10px]">
          <summary className="cursor-pointer font-semibold">Geometry provenance and validation details</summary>
          {observation?.geometry_verification_reference ? <p className="mt-1 break-words">Verification reference: {observation.geometry_verification_reference}</p> : null}
          {item.issues.length > 0 ? <ul className="mt-1 list-disc pl-4">{item.issues.map((issue, index) => <li key={`asset-issue-${index}`}>{issue}</li>)}</ul> : null}
        </details>
      ) : null}
      <p className="mt-2 rounded bg-amber-50 p-1.5 text-[10px] text-amber-900">Mapped proximity does not establish electrical connectivity. Geometry is shown with its recorded provenance and role.</p>
    </div>
  )
}

function registeredPointIcon(category: string) {
  return REGISTERED_POINT_ICONS[category] ?? REGISTERED_POINT_ICONS.other_grid_asset
}

function isSameScalarPoint(item: ParsedGridAssetGeometry<GridProximityAsset>): boolean {
  if (item.geometry?.type !== 'Point') return false
  const asset = item.asset
  const latitude = asset.latitude
  const longitude = asset.longitude
  return Number.isFinite(latitude) && Number.isFinite(longitude) &&
    item.geometry.coordinates[0] === latitude && item.geometry.coordinates[1] === longitude
}

export function RegisteredGridGeometryLayer({ items, visible, showPoints, showLines, showAreas }: Props) {
  if (!visible) return null

  return <>
    {items.map((item) => {
      if (item.status !== 'ready' || !item.geometry) return null
      const { geometry, asset } = item
      const color = geometryColor(item)
      const dashArray = geometryDashArray(item)
      const commonKey = `${asset.asset_id}-${geometry.type}`

      if (geometry.type === 'Point') {
        if (!showPoints || isSameScalarPoint(item)) return null
        return (
          <Marker key={commonKey} position={geometry.coordinates} icon={registeredPointIcon(asset.category)} title={`${asset.name ?? 'Registered grid asset'} geometry point`} alt={`${asset.category.replaceAll('_', ' ')} geometry point`}>
            <Popup><GeometryPopup item={item} /></Popup>
          </Marker>
        )
      }
      if (geometry.type === 'LineString' || geometry.type === 'MultiLineString') {
        if (!showLines) return null
        if (geometry.type === 'MultiLineString') {
          return <Fragment key={commonKey}>{geometry.coordinates.map((line, index) => (
            <Polyline
              key={`${commonKey}-part-${index}`}
              positions={line as LatLngExpression[]}
              pathOptions={{ color, weight: 4, opacity: 0.9, dashArray }}
            >
              <Popup><GeometryPopup item={item} /></Popup>
            </Polyline>
          ))}</Fragment>
        }
        return (
          <Polyline
            key={commonKey}
            positions={geometry.coordinates as LatLngExpression[]}
            pathOptions={{ color, weight: 4, opacity: 0.9, dashArray }}
          >
            <Popup><GeometryPopup item={item} /></Popup>
          </Polyline>
        )
      }
      if (!showAreas) return null
      if (geometry.type === 'MultiPolygon') {
        return <Fragment key={commonKey}>{geometry.coordinates.map((polygon, index) => (
          <Polygon
            key={`${commonKey}-part-${index}`}
            positions={polygon as LatLngExpression[][]}
            pathOptions={{ color, weight: 2, opacity: 0.9, fillColor: color, fillOpacity: 0.14, dashArray }}
          >
            <Popup><GeometryPopup item={item} /></Popup>
          </Polygon>
        ))}</Fragment>
      }
      return (
        <Polygon
          key={commonKey}
          positions={geometry.coordinates as LatLngExpression[][]}
          pathOptions={{ color, weight: 2, opacity: 0.9, fillColor: color, fillOpacity: 0.14, dashArray }}
        >
          <Popup><GeometryPopup item={item} /></Popup>
        </Polygon>
      )
    })}
  </>
}

export function geometryDisplayStatusLabel(item: ParsedGridAssetGeometry): string {
  switch (item.status) {
    case 'ready': return item.geometry ? `${item.geometry.type} geometry available` : 'Geometry unavailable'
    case 'not_recorded': return 'Geometry not recorded'
    case 'unresolved': return 'Geometry lineage unresolved'
    case 'cross_asset': return 'Geometry reference belongs to another asset'
    case 'invalid': return 'Geometry invalid'
    case 'unavailable': return 'Geometry unavailable'
    case 'not_validated': return 'Geometry not validated'
    case 'mismatch': return 'Geometry type mismatch'
    case 'unsupported': return 'Geometry type unsupported'
  }
}
