import { useState } from 'react'
import { FacilityMap } from '../components/FacilityMap'
import { StatusBanner } from '../components/StatusBanner'
import { getNearbyInfrastructure } from '../services/api'
import type { InfrastructureResult } from '../types'

export function MapExplorerPage() {
  const [lat, setLat] = useState(28.6139)
  const [lon, setLon] = useState(77.209)
  const [data, setData] = useState<InfrastructureResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    setBusy(true)
    setError(null)
    try {
      setData(await getNearbyInfrastructure(lat, lon))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lookup failed')
      setData(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <header>
        <p className="text-xs tracking-[0.2em] text-teal-400 uppercase">Geospatial screening</p>
        <h2 className="mt-1 text-2xl font-semibold text-white">Mapped electricity features</h2>
        <p className="mt-2 text-sm text-slate-400">
          Queries OpenStreetMap through the backend Overpass client. Distances are straight-line
          geodesic. Nearby mapped features are not an available connection.
        </p>
      </header>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-slate-400">
          Latitude
          <input className="input mt-1" type="number" step="any" value={lat} onChange={(e) => setLat(Number(e.target.value))} />
        </label>
        <label className="text-xs text-slate-400">
          Longitude
          <input className="input mt-1" type="number" step="any" value={lon} onChange={(e) => setLon(Number(e.target.value))} />
        </label>
        <button className="btn" type="button" onClick={load} disabled={busy}>
          {busy ? 'Querying Overpass…' : 'Lookup nearby features'}
        </button>
      </div>
      {error ? <StatusBanner tone="error" title="Lookup failed" children={error} /> : null}
      {data && !data.available ? (
        <StatusBanner tone="warn" title="No live OSM features" children={data.error ?? 'Unavailable'} />
      ) : null}
      <FacilityMap
        latitude={lat}
        longitude={lon}
        features={data?.features ?? []}
        onMove={(a, b) => {
          setLat(Number(a.toFixed(6)))
          setLon(Number(b.toFixed(6)))
        }}
      />
    </div>
  )
}
