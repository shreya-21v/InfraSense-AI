import { MapContainer, TileLayer, CircleMarker, Popup, useMapEvents } from 'react-leaflet'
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

const COLORS: Record<string, string> = {
  substation: '#fbbf24',
  plant: '#f472b6',
  transformer: '#38bdf8',
  line: '#94a3b8',
}

export function FacilityMap({
  latitude,
  longitude,
  features = [],
  onMove,
  heightClass = 'h-[420px]',
}: Props) {
  return (
    <div className={`${heightClass} overflow-hidden rounded-xl border border-slate-800`}>
      <MapContainer
        center={[latitude, longitude]}
        zoom={11}
        className="h-full w-full"
        scrollWheelZoom
      >
        <TileLayer
          attribution='&copy; OpenStreetMap contributors &copy; CARTO'
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
        />
        {onMove ? <ClickCatcher onMove={onMove} /> : null}
        <CircleMarker
          center={[latitude, longitude]}
          radius={10}
          pathOptions={{ color: '#2dd4bf', fillColor: '#2dd4bf', fillOpacity: 0.9 }}
        >
          <Popup>Proposed facility</Popup>
        </CircleMarker>
        {features.map((feature) => {
          if (feature.latitude == null || feature.longitude == null) return null
          const color = COLORS[feature.power_tag ?? ''] ?? '#64748b'
          return (
            <CircleMarker
              key={`${feature.osm_type}-${feature.osm_id}`}
              center={[feature.latitude, feature.longitude]}
              radius={7}
              pathOptions={{ color, fillColor: color, fillOpacity: 0.8 }}
            >
              <Popup>
                <div className="text-sm text-slate-900">
                  <p className="font-semibold">{feature.name ?? 'Unnamed mapped feature'}</p>
                  <p>OSM {feature.osm_type}/{feature.osm_id}</p>
                  <p>power={feature.power_tag ?? 'unknown'}</p>
                  {feature.distance_m != null ? (
                    <p>
                      {(feature.distance_m / 1000).toFixed(2)} km straight-line geodesic
                    </p>
                  ) : null}
                  <p className="mt-1 text-xs">
                    Mapped geography only — not proof of an electrical connection.
                  </p>
                </div>
              </Popup>
            </CircleMarker>
          )
        })}
      </MapContainer>
    </div>
  )
}
