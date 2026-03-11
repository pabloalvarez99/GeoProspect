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

/** Compute [sw, ne] bounds from a FeatureCollection of polygons. */
function geojsonBounds(geojson) {
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity
  for (const f of geojson.features) {
    const rings = f.geometry.type === 'Polygon'
      ? f.geometry.coordinates
      : f.geometry.coordinates.flat(1)      // MultiPolygon
    for (const ring of rings) {
      for (const [lon, lat] of ring) {
        if (lon < minLon) minLon = lon
        if (lat < minLat) minLat = lat
        if (lon > maxLon) maxLon = lon
        if (lat > maxLat) maxLat = lat
      }
    }
  }
  if (!isFinite(minLon)) return null
  return [[minLon, minLat], [maxLon, maxLat]]
}

const MapViewer = memo(function MapViewer({ jobId, bbox, compareMode = false, onMapReady }) {
  const mapRef = useRef(null)
  const mapInstance = useRef(null)
  const dataBoundsRef = useRef(null)   // bounds of loaded targets for "Centrar" button
  const opacityRef = useRef(0.8)       // always-current opacity for layer swaps
  const [layers, setLayers] = useState([])
  const [activeLayer, setActiveLayer] = useState('prospectivity')
  const [opacity, setOpacity] = useState(0.8)
  const [coords, setCoords] = useState(null)
  const [hasData, setHasData] = useState(false) // true once targets are loaded

  // Re-create map when jobId or bbox changes
  useEffect(() => {
    if (!mapRef.current) return
    dataBoundsRef.current = null
    setHasData(false)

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
      // Fit to AOI bbox first; will zoom tighter once targets load
      if (bbox && bbox.length === 4) {
        map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 40, animate: false })
      }

      const available = await fetchLayers(jobId)
      setLayers(available)

      if (onMapReady) {
        onMapReady((lon, lat) => map.flyTo({ center: [lon, lat], zoom: 14 }))
      }

      // Raster layer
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

      // AOI bounding box outline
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
          paint: { 'line-color': '#22c55e', 'line-width': 1.5, 'line-dasharray': [4, 3] },
        })
      }

      // Live coordinates on mouse move
      map.on('mousemove', (e) => {
        setCoords({ lon: e.lngLat.lng.toFixed(5), lat: e.lngLat.lat.toFixed(5) })
      })
      map.on('mouseout', () => setCoords(null))

      // Load targets GeoJSON
      const res = await fetch(`${API_BASE}/jobs/${jobId}/targets`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('gp_token')}` },
      })
      if (!res.ok) return

      const geojson = await res.json()
      if (!geojson.features?.length) return

      map.addSource('targets', { type: 'geojson', data: geojson })

      // Filled polygons with semi-transparent green
      map.addLayer({
        id: 'targets-fill',
        type: 'fill',
        source: 'targets',
        paint: { 'fill-color': '#10b981', 'fill-opacity': 0.25 },
      })
      // Crisp outline
      map.addLayer({
        id: 'targets-outline',
        type: 'line',
        source: 'targets',
        paint: { 'line-color': '#10b981', 'line-width': 1.5 },
      })
      // Rank labels in the center of each polygon
      map.addLayer({
        id: 'targets-label',
        type: 'symbol',
        source: 'targets',
        layout: {
          'text-field': ['concat', '#', ['to-string', ['coalesce', ['get', 'rank'], ['get', 'cluster_id']]]],
          'text-size': 11,
          'text-anchor': 'center',
          'text-allow-overlap': false,
        },
        paint: {
          'text-color': '#d1fae5',
          'text-halo-color': '#064e3b',
          'text-halo-width': 1.5,
        },
      })

      // Popup on target click
      const popup = new maplibregl.Popup({ closeButton: false, offset: 8, className: 'gp-popup' })
      map.on('click', 'targets-fill', (e) => {
        const p = e.features[0]?.properties
        if (!p) return
        const rank = p.rank ?? p.cluster_id
        const score = p.score_mean != null ? (+p.score_mean).toFixed(3) : '—'
        const area  = p.area_ha != null ? `${(+p.area_ha).toFixed(1)} ha` : ''
        popup.setLngLat(e.lngLat)
          .setHTML(`
            <div style="font-family:sans-serif;font-size:12px;color:#d1fae5;background:#111827;padding:8px 10px;border-radius:8px;border:1px solid #1f2937;min-width:120px;">
              <div style="font-weight:700;font-size:13px;margin-bottom:4px;">Objetivo #${rank}</div>
              <div style="color:#6b7280;">Prospectividad: <span style="color:#34d399;font-weight:600;">${score}</span></div>
              ${area ? `<div style="color:#6b7280;margin-top:2px;">${area}</div>` : ''}
            </div>
          `)
          .addTo(map)
      })
      map.on('mouseenter', 'targets-fill', () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', 'targets-fill', () => { map.getCanvas().style.cursor = '' })

      // Auto-fit to the actual data extent (targets bbox), overriding the broad AOI bbox
      const bounds = geojsonBounds(geojson)
      if (bounds) {
        dataBoundsRef.current = bounds
        map.fitBounds(bounds, { padding: 100, maxZoom: 13, animate: true })
        setHasData(true)
      }
    })

    return () => map.remove()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, bbox?.join(',')])

  // Swap raster layer when active layer changes — remove+re-add is more stable
  // than setTiles() on Android WebView's WebGL renderer
  useEffect(() => {
    const map = mapInstance.current
    if (!map || !map.getSource('geo-raster')) return
    if (map.getLayer('geo-raster')) map.removeLayer('geo-raster')
    map.removeSource('geo-raster')
    map.addSource('geo-raster', {
      type: 'raster',
      tiles: [tileUrl(jobId, activeLayer)],
      tileSize: 256,
    })
    // Insert below targets so they remain visible on top
    const beforeId = map.getLayer('targets-fill') ? 'targets-fill' : undefined
    map.addLayer({
      id: 'geo-raster',
      type: 'raster',
      source: 'geo-raster',
      paint: { 'raster-opacity': opacityRef.current },
    }, beforeId)
  }, [activeLayer, jobId])

  // Update opacity without re-creating map
  useEffect(() => {
    opacityRef.current = opacity
    const map = mapInstance.current
    if (!map || !map.getLayer('geo-raster')) return
    map.setPaintProperty('geo-raster', 'raster-opacity', opacity)
  }, [opacity])

  const handleCenter = () => {
    const map = mapInstance.current
    const bounds = dataBoundsRef.current
    if (map && bounds) {
      map.fitBounds(bounds, { padding: 100, maxZoom: 13 })
    } else if (map && bbox?.length === 4) {
      map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 40 })
    }
  }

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

      {/* Centrar button — appears once targets are loaded */}
      {hasData && (
        <button
          onClick={handleCenter}
          title="Centrar en objetivos"
          className="absolute top-4 right-4 z-10 bg-gray-900/80 hover:bg-gray-800 backdrop-blur-sm border border-gray-700 text-gray-300 text-xs px-3 py-1.5 rounded-lg transition select-none"
        >
          ⊕ Centrar
        </button>
      )}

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
