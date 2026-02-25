import { useState, useEffect } from 'react'
import { apiFetch } from '../api/client'

const LAYER_LABELS = {
  prospectivity:     'Prospectivity',
  ndvi:              'NDVI',
  iron_oxide:        'Iron Oxide',
  clay_mineral:      'Clay Mineral',
  hillshade:         'Hillshade',
  structural_density:'Struct. Density',
}

const LAYER_META = {
  prospectivity: {
    gradient: 'linear-gradient(to right, #1a9641, #ffffbf, #d7191c)',
    low: 'Low',
    high: 'High',
    desc: 'Mineral potential score',
  },
  ndvi: {
    gradient: 'linear-gradient(to right, #d7191c, #ffffbf, #1a9641)',
    low: 'Bare',
    high: 'Vegetation',
    desc: 'Normalized Difference Vegetation Index',
  },
  iron_oxide: {
    gradient: 'linear-gradient(to right, #ffffb2, #fd8d3c, #bd0026)',
    low: 'Low',
    high: 'High',
    desc: 'Iron oxide alteration index',
  },
  clay_mineral: {
    gradient: 'linear-gradient(to right, #ffffe5, #fe9929, #662506)',
    low: 'Low',
    high: 'High',
    desc: 'Clay / hydroxyl alteration index',
  },
  hillshade: {
    gradient: 'linear-gradient(to right, #222, #fff)',
    low: 'Shadow',
    high: 'Lit',
    desc: 'Topographic shading from DEM',
  },
  structural_density: {
    gradient: 'linear-gradient(to right, #f7fbff, #6baed6, #08306b)',
    low: 'Low',
    high: 'High',
    desc: 'Fault / lineament density',
  },
}

export default function LayerPanel({ jobId, layers, activeLayer, opacity, onLayerChange, onOpacityChange }) {
  const [stats, setStats] = useState({})

  useEffect(() => {
    if (!jobId) return
    apiFetch(`/jobs/${jobId}/stats`).then(setStats).catch(() => {})
  }, [jobId])

  const meta = LAYER_META[activeLayer]
  const layerStats = stats[activeLayer]

  return (
    <div className="bg-gray-900/90 backdrop-blur rounded-xl p-3 w-52 shadow-xl">
      <h3 className="text-xs font-semibold text-gray-400 mb-2 uppercase tracking-wide">Layers</h3>
      <div className="space-y-1">
        {layers.map(layer => (
          <button
            key={layer}
            onClick={() => onLayerChange(layer)}
            className={`w-full text-left text-xs px-2 py-1.5 rounded ${
              activeLayer === layer ? 'bg-emerald-700 text-white' : 'text-gray-300 hover:bg-gray-700'
            }`}
          >
            {LAYER_LABELS[layer] || layer}
          </button>
        ))}
      </div>

      {/* Legend for active layer */}
      {meta && (
        <div className="mt-3 pt-3 border-t border-gray-700">
          <p className="text-xs text-gray-400 mb-1">{meta.desc}</p>
          <div style={{ background: meta.gradient }} className="h-2 rounded w-full" />
          <div className="flex justify-between mt-0.5">
            <span className="text-[10px] text-gray-500">
              {layerStats ? layerStats.vmin.toFixed(3) : meta.low}
            </span>
            <span className="text-[10px] text-gray-500">
              {layerStats ? layerStats.vmax.toFixed(3) : meta.high}
            </span>
          </div>
        </div>
      )}

      <div className="mt-3 pt-3 border-t border-gray-700">
        <label className="text-xs text-gray-400">Opacity: {Math.round(opacity * 100)}%</label>
        <input type="range" min="0" max="1" step="0.05" value={opacity}
          onChange={e => onOpacityChange(+e.target.value)}
          className="w-full mt-1 accent-emerald-500" />
      </div>
    </div>
  )
}
