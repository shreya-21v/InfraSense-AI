import { useState } from 'react'
import { Compass, MapPin, Search, Sparkles } from 'lucide-react'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { getNearbyInfrastructure } from '../services/api'
import type { InfrastructureResult } from '../types'

const PRESET_HUBS = [
  { name: 'Delhi / Okhla', lat: 28.528, lon: 77.279 },
  { name: 'Pune / Chakan MIDC', lat: 18.756, lon: 73.854 },
  { name: 'Gujarat / Sanand', lat: 22.986, lon: 72.378 },
  { name: 'Bangalore / Peenya', lat: 13.028, lon: 77.518 },
  { name: 'Chennai / Sriperumbudur', lat: 12.968, lon: 79.942 },
]

export function MapExplorerPage() {
  const [lat, setLat] = useState(28.528)
  const [lon, setLon] = useState(77.279)
  const [data, setData] = useState<InfrastructureResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load(customLat?: number, customLon?: number) {
    const targetLat = customLat ?? lat
    const targetLon = customLon ?? lon
    setBusy(true)
    setError(null)
    try {
      const res = await getNearbyInfrastructure(targetLat, targetLon)
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lookup failed')
      setData(null)
    } finally {
      setBusy(false)
    }
  }

  function handleSelectHub(hub: (typeof PRESET_HUBS)[0]) {
    setLat(hub.lat)
    setLon(hub.lon)
    load(hub.lat, hub.lon)
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <header className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="flex items-center gap-2">
          <Compass className="h-6 w-6 text-teal-400" />
          <h1 className="text-2xl font-bold text-white">Geospatial Grid Explorer</h1>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-400 sm:text-sm">
          Queries OpenStreetMap through the backend Overpass client. Distances are straight-line
          geodesic calculations. Proximity to mapped substations does not indicate available spare capacity.
        </p>

        {/* Quick Hub Presets */}
        <div className="mt-4 border-t border-slate-800/80 pt-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-300">
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            <span>Industrial Hub Presets:</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {PRESET_HUBS.map((hub) => (
              <button
                key={hub.name}
                type="button"
                onClick={() => handleSelectHub(hub)}
                className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-1 text-xs font-medium text-slate-300 transition-colors hover:border-teal-500/40 hover:bg-slate-800 hover:text-white"
              >
                📍 {hub.name}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Query Controls */}
      <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
        <label className="text-xs text-slate-400">
          Latitude
          <input
            className="input mt-1 font-mono"
            type="number"
            step="any"
            value={lat}
            onChange={(e) => setLat(Number(e.target.value))}
          />
        </label>
        <label className="text-xs text-slate-400">
          Longitude
          <input
            className="input mt-1 font-mono"
            type="number"
            step="any"
            value={lon}
            onChange={(e) => setLon(Number(e.target.value))}
          />
        </label>
        <button
          className="btn flex items-center gap-2"
          type="button"
          onClick={() => load()}
          disabled={busy}
        >
          <Search className="h-4 w-4" />
          <span>{busy ? 'Querying Overpass…' : 'Lookup Nearby Substations'}</span>
        </button>
      </div>

      {error ? (
        <StatusBanner tone="error" title="Lookup failed">
          {error}
        </StatusBanner>
      ) : null}

      {data && !data.available ? (
        <StatusBanner tone="warn" title="No live OSM features">
          {data.error ?? 'Unavailable'}
        </StatusBanner>
      ) : null}

      {data && data.available ? (
        <div className="rounded-xl border border-teal-500/30 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-300 flex items-center justify-between">
          <span>Found {data.features.length} mapped electrical features in 15 km perimeter</span>
          <span className="font-mono text-slate-400 text-[11px]">{data.license_attribution}</span>
        </div>
      ) : null}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 shadow-sm">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
          <span className="flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5 text-teal-400" />
            Click map to adjust search center
          </span>
          <span className="font-mono text-teal-300">
            Center: {lat.toFixed(4)}°N, {lon.toFixed(4)}°E
          </span>
        </div>
        <FacilityMap
          latitude={lat}
          longitude={lon}
          heightClass="h-[520px]"
          features={data?.features ?? []}
          onMove={(a, b) => {
            setLat(Number(a.toFixed(6)))
            setLon(Number(b.toFixed(6)))
          }}
        />
      </div>
    </div>
  )
}
