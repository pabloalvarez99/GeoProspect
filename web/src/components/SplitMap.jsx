import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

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
        tiles: [`/api/tiles/${jobId}/${layer}/{z}/{x}/{y}.png`],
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
        {label}
      </div>
    </div>
  )
}

export default function SplitMap({ jobId1, jobId2, layer1, layer2 }) {
  return (
    <div className="flex flex-1 overflow-hidden">
      <div className="flex-1 relative border-r-2 border-emerald-500">
        <SinglePane jobId={jobId1} layer={layer1} label={`Job A — ${layer1}`} />
      </div>
      <div className="flex-1 relative">
        <SinglePane jobId={jobId2} layer={layer2} label={`Job B — ${layer2}`} />
      </div>
    </div>
  )
}
