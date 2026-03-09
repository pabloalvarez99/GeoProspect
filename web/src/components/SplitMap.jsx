import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

const LAYER_LABELS = {
  prospectivity:     'Prospectividad',
  ndvi:              'NDVI',
  iron_oxide:        'Óxido de Hierro',
  clay_mineral:      'Arcilla',
  hillshade:         'Relieve',
  structural_density:'Dens. Estructural',
}

function tileUrl(jobId, layer) {
  const token = localStorage.getItem('gp_token')
  const base = import.meta.env.VITE_API_URL ?? ''
  return `${base}/api/tiles/${jobId}/${layer}/{z}/{x}/{y}.png?token=${token}`
}

function SinglePane({ jobId, layer, label }) {
  const ref = useRef(null)

  useEffect(() => {
    const map = new maplibregl.Map({
      container: ref.current,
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

    map.on('load', () => {
      map.addSource('raster', {
        type: 'raster',
        tiles: [tileUrl(jobId, layer)],
        tileSize: 256,
      })
      map.addLayer({
        id: 'raster',
        type: 'raster',
        source: 'raster',
        paint: { 'raster-opacity': 0.8 },
      })
    })

    return () => map.remove()
  }, [jobId, layer])

  return (
    <div className="relative w-full h-full">
      <div ref={ref} className="w-full h-full" />
      <div className="absolute top-2 left-2 bg-gray-900/80 text-xs px-2 py-1 rounded text-emerald-300">
        {label} — {LAYER_LABELS[layer] ?? layer}
      </div>
    </div>
  )
}

export default function SplitMap({ jobId1, jobId2, layer1, layer2 }) {
  return (
    <div className="flex flex-col sm:flex-row flex-1 overflow-hidden">
      <div className="flex-1 relative border-b-2 sm:border-b-0 sm:border-r-2 border-emerald-500 min-h-[200px]">
        <SinglePane jobId={jobId1} layer={layer1} label="A" />
      </div>
      <div className="flex-1 relative min-h-[200px]">
        <SinglePane jobId={jobId2} layer={layer2} label="B" />
      </div>
    </div>
  )
}
