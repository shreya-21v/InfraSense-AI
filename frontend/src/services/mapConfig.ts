export type MapTileConfig = {
  url: string
  attribution: string
  maxZoom: number
}

/**
 * Returns the map tile configuration for Leaflet TileLayer.
 *
 * Defaults to OpenStreetMap standard raster tiles (https://tile.openstreetmap.org/{z}/{x}/{y}.png),
 * which is free and does not require an API key for academic demonstration and research.
 *
 * If VITE_CARTO_API_KEY is configured in the environment, CARTO Dark Matter raster tiles are used.
 * Custom tile endpoints can also be specified using VITE_MAP_TILE_URL and VITE_MAP_ATTRIBUTION.
 */
export function getMapTileConfig(): MapTileConfig {
  const customUrl = import.meta.env.VITE_MAP_TILE_URL
  const customAttribution = import.meta.env.VITE_MAP_ATTRIBUTION
  const cartoKey = import.meta.env.VITE_CARTO_API_KEY

  if (customUrl) {
    return {
      url: customUrl,
      attribution:
        customAttribution ||
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }
  }

  if (cartoKey) {
    return {
      url: `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(cartoKey)}`,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions" target="_blank" rel="noopener noreferrer">CARTO</a>',
      maxZoom: 19,
    }
  }

  return {
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
    maxZoom: 19,
  }
}
