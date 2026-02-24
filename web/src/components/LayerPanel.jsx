const LAYER_LABELS = {
  prospectivity: 'Prospectivity',
  ndvi: 'NDVI',
  iron_oxide: 'Iron Oxide',
  clay_mineral: 'Clay Mineral',
  hillshade: 'Hillshade',
  structural_density: 'Struct. Density',
}

export default function LayerPanel({ layers, activeLayer, opacity, onLayerChange, onOpacityChange }) {
  return (
    <div className="bg-gray-900/90 backdrop-blur rounded-xl p-3 w-48 shadow-xl">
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
      <div className="mt-3 pt-3 border-t border-gray-700">
        <label className="text-xs text-gray-400">Opacity: {Math.round(opacity * 100)}%</label>
        <input type="range" min="0" max="1" step="0.05" value={opacity}
          onChange={e => onOpacityChange(+e.target.value)}
          className="w-full mt-1 accent-emerald-500" />
      </div>
    </div>
  )
}
