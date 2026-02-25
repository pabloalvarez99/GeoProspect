import { memo, useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { fetchLayers } from '../api/jobs'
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

  // Re-create map only when jobId changes
  useEffect(() => {
    if (!mapRef.current) return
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
      center: [-70.7, -30.5],
      zoom: 8,
    })
    // Zoom to AOI if bbox is available
    if (bbox && bbox.length === 4) {
      map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 40, animate: false })
    }
    mapInstance.current = map

    map.on('load', async () => {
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

      // Load targets GeoJSON
      const res = await fetch(`/api/jobs/${jobId}/targets`, {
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
  }, [jobId])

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
    </div>
  )
})

export default MapViewer
