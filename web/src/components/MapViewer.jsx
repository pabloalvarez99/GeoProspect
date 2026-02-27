import { memo, useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { fetchLayers } from '../api/jobs'
import { API_BASE } from '../api/client'
import LayerPanel from './LayerPanel'

const tileUrl = (jobId, layer) => {
  const token = localStorage.getItem('gp_token')
  const base = import.meta.env.VITE_API_URL ?? ''
  return `${base}/api/tiles/${jobId}/${layer}/{z}/{x}/{y}.png?token=${token}`
}

const MapViewer = memo(function MapViewer({ jobId, bbox, compareMode = false, onMapReady }) {
  const mapRef = useRef(null)
  const mapInstance = useRef(null)
  const [layers, setLayers] = useState([])
  const [activeLayer, setActiveLayer] = useState('prospectivity')
  const [opacity, setOpacity] = useState(0.8)
  const [coords, setCoords] = useState(null) // { lon, lat } while mouse over map

  // Re-create map when jobId or bbox changes
  useEffect(() => {
    if (!mapRef.current) return
    const initialCenter = bbox?.length === 4
      ? [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]
      : [-70.7, -30.5]
    const map = new maplibregl.Map({
      container: mapRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: 'raster',
            tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
            tileSize: 256,
            attribution: '© OpenStreetMap contributors',
          },
        },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
      },
      center: initialCenter,
      zoom: 8,
    })
    mapInstance.current = map

    map.on('load', async () => {
      // Fit to AOI bbox once the style is ready
      if (bbox && bbox.length === 4) {
        map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 40, animate: false })
      }
      const available = await fetchLayers(jobId)
      setLayers(available)

      if (onMapReady) {
        onMapReady((lon, lat) => map.flyTo({ center: [lon, lat], zoom: 14 }))
      }

      map.addSource('geo-raster', {
        type: 'raster',
        tiles: [tileUrl(jobId, 'prospectivity')],
        tileSize: 256,
      })
      map.addLayer({
        id: 'geo-raster',
        type: 'raster',
        source: 'geo-raster',
        paint: { 'raster-opacity': 0.8 },
      })

      // AOI bounding box rectangle
      if (bbox && bbox.length === 4) {
        const [w, s, e, n] = bbox
        map.addSource('aoi', {
          type: 'geojson',
          data: {
            type: 'Feature',
            geometry: {
              type: 'Polygon',
              coordinates: [[[w,s],[e,s],[e,n],[w,n],[w,s]]],
            },
          },
        })
        map.addLayer({
          id: 'aoi-outline',
          type: 'line',
          source: 'aoi',
          paint: { 'line-color': '#22c55e', 'line-width': 2, 'line-dasharray': [4, 3] },
        })
      }

      // Live coordinates on mouse move
      map.on('mousemove', (e) => {
        setCoords({ lon: e.lngLat.lng.toFixed(5), lat: e.lngLat.lat.toFixed(5) })
      })
      map.on('mouseout', () => setCoords(null))

      // Load targets GeoJSON (use API_BASE for Electron compatibility)
      const res = await fetch(`${API_BASE}/jobs/${jobId}/targets`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('gp_token')}` },
      })
      if (res.ok) {
        const geojson = await res.json()
        map.addSource('targets', { type: 'geojson', data: geojson })
        map.addLayer({
          id: 'targets-fill',
          type: 'fill',
          source: 'targets',
          paint: { 'fill-color': '#10b981', 'fill-opacity': 0.3 },
        })
        map.addLayer({
          id: 'targets-outline',
          type: 'line',
          source: 'targets',
          paint: { 'line-color': '#10b981', 'line-width': 2 },
        })
      }
    })

    return () => map.remove()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, bbox?.join(',')])

  // Swap raster tile source when active layer changes (no map reinit)
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !map.getSource('geo-raster')) return
    map.getSource('geo-raster').setTiles([tileUrl(jobId, activeLayer)])
  }, [activeLayer, jobId])

  // Update opacity without re-creating map
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !map.getLayer('geo-raster')) return
    map.setPaintProperty('geo-raster', 'raster-opacity', opacity)
  }, [opacity])

  return (
    <div className="flex-1 relative">
      <div ref={mapRef} className="w-full h-full" />
      <div className="absolute top-4 left-4 z-10">
        <LayerPanel
          jobId={jobId}
          layers={layers}
          activeLayer={activeLayer}
          opacity={opacity}
          onLayerChange={setActiveLayer}
          onOpacityChange={setOpacity}
        />
      </div>
      {/* Live coordinate display */}
      {coords && (
        <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-10 bg-gray-900/80 backdrop-blur-sm border border-gray-700 rounded-lg px-3 py-1.5 text-xs font-mono text-gray-300 pointer-events-none select-none">
          {coords.lat}°, {coords.lon}°
        </div>
      )}
    </div>
  )
})

export default MapViewer
