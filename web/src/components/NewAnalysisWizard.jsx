import { useState, useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { createJob } from '../api/jobs'
import { apiFetch, fetchConfig } from '../api/client'

// ─── constants ───────────────────────────────────────────────────────────────

const MINERAL_PRESETS = [
  { id: 'copper',  label: '🟤 Cobre porfídico', desc: 'Alteración argílica + óxidos de hierro, Coquimbo', iron: 0.45, clay: 0.40, density: 0.15 },
  { id: 'iron',    label: '🔴 Hierro (IOCG)',   desc: 'Alta firma de óxidos de hierro y magnetita',       iron: 0.70, clay: 0.15, density: 0.15 },
  { id: 'gold',    label: '🟡 Oro epitermal',   desc: 'Zonas de alteración + control estructural',         iron: 0.35, clay: 0.30, density: 0.35 },
  { id: 'lithium', label: '⚪ Litio / Salares', desc: 'Minerales de arcilla en salares y cuencas',         iron: 0.15, clay: 0.70, density: 0.15 },
  { id: '',        label: '⚙️ Personalizado',   desc: 'Ajusta los pesos manualmente',                      iron: null, clay: null, density: null },
]

const MONTHS_ES = ['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
function autoName() {
  const d = new Date()
  return `Prospección ${d.getDate()} ${MONTHS_ES[d.getMonth()]} ${d.getFullYear()}`
}

const FALLBACK = {
  name: autoName(),
  tile: '',
  date: '',
  bbox: [-71.5, -31.5, -70.0, -29.5],
  ndvi_threshold: 0.3,
  weight_iron: 0.40,
  weight_clay: 0.35,
  weight_density: 0.25,
  score_threshold: 0.65,
  top_n: 10,
  min_area_ha: 1.0,
}

function fmtDate(iso) {
  if (!iso) return ''
  const [y, m, d] = iso.split('-')
  const months = ['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
  return `${+d} ${months[+m - 1]} ${y}`
}

function isoDate(d) { return d.toISOString().slice(0, 10) }

// ─── sub-components ──────────────────────────────────────────────────────────

function CloudBadge({ pct }) {
  const cls =
    pct < 10 ? 'bg-emerald-900/60 text-emerald-300' :
    pct < 25 ? 'bg-yellow-900/60 text-yellow-300'   :
               'bg-orange-900/60 text-orange-300'
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full ${cls}`}>
      {pct}% ☁
    </span>
  )
}

function AoiBboxMap({ bbox, onBboxChange }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)

  useEffect(() => {
    if (!containerRef.current) return
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: { osm: { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, attribution: '© OpenStreetMap' } },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
      },
      center: [-70.7, -30.5],
      zoom: 5,
      attributionControl: false,
    })
    map.on('load', () => {
      map.addSource('bbox-rect', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'bbox-fill', type: 'fill',   source: 'bbox-rect', paint: { 'fill-color': '#10b981', 'fill-opacity': 0.15 } })
      map.addLayer({ id: 'bbox-line', type: 'line',   source: 'bbox-rect', paint: { 'line-color': '#10b981', 'line-width': 2, 'line-dasharray': [4, 2] } })
    })
    mapRef.current = map
    return () => map.remove()
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !bbox || bbox.some(v => isNaN(v))) return
    const [lonMin, latMin, lonMax, latMax] = bbox
    if (lonMin >= lonMax || latMin >= latMax) return
    const geojson = {
      type: 'FeatureCollection',
      features: [{ type: 'Feature', geometry: { type: 'Polygon',
        coordinates: [[[lonMin, latMin],[lonMax, latMin],[lonMax, latMax],[lonMin, latMax],[lonMin, latMin]]],
      }}],
    }
    const apply = () => {
      const src = map.getSource('bbox-rect')
      if (src) { src.setData(geojson); map.fitBounds([[lonMin, latMin],[lonMax, latMax]], { padding: 30, animate: true, maxZoom: 12 }) }
    }
    if (map.loaded()) apply(); else map.once('load', apply)
  }, [bbox])

  function captureView() {
    const b = mapRef.current?.getBounds()
    if (b && onBboxChange) {
      onBboxChange([+b.getWest().toFixed(4), +b.getSouth().toFixed(4), +b.getEast().toFixed(4), +b.getNorth().toFixed(4)])
    }
  }

  return (
    <div className="relative mt-2">
      <div ref={containerRef} className="w-full h-52 rounded-lg overflow-hidden border border-gray-700" />
      {onBboxChange && (
        <button type="button" onClick={captureView}
          className="absolute bottom-2 right-2 bg-gray-900/85 text-emerald-400 text-xs px-3 py-1.5 rounded-lg border border-emerald-700 hover:bg-gray-800 backdrop-blur-sm font-medium">
          Usar esta zona
        </button>
      )}
    </div>
  )
}

// ─── main wizard ─────────────────────────────────────────────────────────────

export default function NewAnalysisWizard({ onClose, onCreated }) {
  const [step, setStep]   = useState(0)
  const [form, setForm]   = useState(FALLBACK)
  const [mineral, setMineral] = useState('copper')
  const [showWeights, setShowWeights] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Scene search state
  const todayStr = isoDate(new Date())
  const [scenes, setScenes]         = useState(null)   // null = not yet searched
  const [scenesLoading, setScenesLoading] = useState(false)
  const [scenesError, setScenesError]   = useState('')
  const [selectedScene, setSelectedScene] = useState(null)

  const { data: cfg } = useQuery({ queryKey: ['config'], queryFn: fetchConfig })
  useEffect(() => {
    if (!cfg) return
    setForm(f => ({
      ...f,
      bbox: cfg.default_bbox ?? f.bbox,
      weight_iron: cfg.default_weights?.iron_oxide ?? f.weight_iron,
      weight_clay: cfg.default_weights?.clay_mineral ?? f.weight_clay,
      weight_density: cfg.default_weights?.structural_density ?? f.weight_density,
      score_threshold: cfg.default_score_threshold ?? f.score_threshold,
      top_n: cfg.default_top_n ?? f.top_n,
    }))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cfg])

  // ── auto-search when entering step 1 ───────────────────────────────────────
  useEffect(() => {
    if (step !== 1) return
    searchScenes()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step])

  async function searchScenes(expandMonths = 6) {
    setScenesLoading(true)
    setScenesError('')
    setScenes(null)
    setSelectedScene(null)
    setForm(f => ({ ...f, tile: '', date: '' }))
    try {
      const dateFrom = isoDate(new Date(Date.now() - expandMonths * 30 * 86400_000))
      const [lonMin, latMin, lonMax, latMax] = form.bbox
      const data = await apiFetch(
        `/scenes?bbox=${lonMin},${latMin},${lonMax},${latMax}&date_from=${dateFrom}&date_to=${todayStr}&cloud_max=30`
      )
      setScenes(data)
      // Auto-expand range if no results
      if (data.length === 0 && expandMonths < 18) {
        searchScenes(expandMonths + 6)
      }
    } catch (e) {
      setScenesError('No se pudo conectar al catálogo de imágenes. ' + e.message)
      setScenes([])
    } finally {
      setScenesLoading(false)
    }
  }

  function selectScene(s) {
    setSelectedScene(s)
    setForm(f => ({ ...f, tile: s.tile, date: s.date }))
  }

  function handlePreset(id) {
    setMineral(id)
    const p = MINERAL_PRESETS.find(m => m.id === id)
    if (p?.iron !== null) setForm(f => ({ ...f, weight_iron: p.iron, weight_clay: p.clay, weight_density: p.density }))
  }

  // initialize with copper preset weights
  useEffect(() => { handlePreset('copper') }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function handleLaunch() {
    setLoading(true)
    setError('')
    try {
      await createJob({ ...form, data_sources: ['sentinel2'] })
      onCreated()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // ── validation ─────────────────────────────────────────────────────────────
  const sceneReady  = /^\d{2}[A-Z][A-Z]{2}$/.test(form.tile) && form.date >= '2015-06-23'
  const weightsOk   = Math.abs(form.weight_iron + form.weight_clay + form.weight_density - 1.0) < 0.05

  // ── step definitions ────────────────────────────────────────────────────────
  const steps = [
    {
      title: 'Zona de análisis',
      content: (
        <div className="space-y-4">
          <label className="block">
            <span className="text-sm text-gray-400">Nombre del proyecto</span>
            <input
              className="w-full bg-gray-800 rounded-lg px-3 py-2.5 text-sm mt-1 focus:outline-none focus:ring-1 focus:ring-emerald-500"
              placeholder="Ej: Prospección Norte Coquimbo"
              value={form.name}
              onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
            />
          </label>

          <div>
            <span className="text-sm text-gray-400">Área de interés</span>
            <p className="text-xs text-gray-600 mt-0.5">Navega el mapa y presiona <em>Usar esta zona</em> para capturar el área.</p>
            <AoiBboxMap bbox={form.bbox} onBboxChange={bbox => setForm(f => ({ ...f, bbox }))} />
            <p className="text-xs text-gray-600 mt-1 font-mono">
              [{form.bbox.map(v => v.toFixed(2)).join(', ')}]
            </p>
          </div>
        </div>
      ),
    },
    {
      title: 'Imagen satelital',
      content: (
        <div className="space-y-3">
          {scenesLoading && (
            <div className="flex flex-col items-center gap-3 py-8 text-gray-400">
              <svg className="animate-spin h-8 w-8 text-emerald-500" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"/>
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z"/>
              </svg>
              <span className="text-sm">Buscando imágenes disponibles…</span>
            </div>
          )}

          {scenesError && !scenesLoading && (
            <div className="bg-red-900/20 border border-red-800 rounded-lg p-3 text-sm text-red-300">
              {scenesError}
              <button type="button" onClick={() => searchScenes()} className="block mt-2 text-xs text-red-400 underline">
                Reintentar
              </button>
            </div>
          )}

          {!scenesLoading && scenes !== null && scenes.length === 0 && !scenesError && (
            <div className="text-center py-6 text-gray-400">
              <p className="text-2xl mb-2">🛰️</p>
              <p className="text-sm">Sin imágenes disponibles para esta zona.</p>
              <button type="button" onClick={() => searchScenes(18)} className="mt-3 text-xs text-emerald-400 underline">
                Buscar en período mayor
              </button>
            </div>
          )}

          {!scenesLoading && scenes && scenes.length > 0 && (
            <>
              <p className="text-sm text-gray-400">
                {selectedScene
                  ? 'Imagen seleccionada ✓ — puedes elegir otra:'
                  : 'Elige la imagen más reciente con menor nubosidad:'}
              </p>
              <div className="space-y-1.5 max-h-64 overflow-y-auto pr-1">
                {scenes.map(s => {
                  const active = selectedScene?.tile === s.tile && selectedScene?.date === s.date
                  return (
                    <button key={`${s.tile}-${s.date}`} type="button" onClick={() => selectScene(s)}
                      className={`w-full text-left px-4 py-3 rounded-xl text-sm flex items-center justify-between transition border ${active ? 'bg-emerald-900/40 border-emerald-500' : 'border-gray-700 hover:bg-gray-800'}`}>
                      <div>
                        <p className={`font-medium ${active ? 'text-emerald-300' : 'text-white'}`}>
                          {fmtDate(s.date)}
                        </p>
                        <p className="text-xs text-gray-500 mt-0.5">Sentinel-2</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <CloudBadge pct={s.cloud_cover} />
                        {active && <span className="text-emerald-400 text-lg">✓</span>}
                      </div>
                    </button>
                  )
                })}
              </div>
            </>
          )}

          {sceneReady && selectedScene && (
            <div className="bg-emerald-900/20 border border-emerald-800 rounded-lg px-4 py-2.5 text-sm flex items-center gap-3">
              <span className="text-emerald-400 text-lg">✓</span>
              <div>
                <p className="text-emerald-300 font-medium">{fmtDate(selectedScene.date)}</p>
                <p className="text-xs text-gray-500">Nubosidad: {selectedScene.cloud_cover}%</p>
              </div>
            </div>
          )}
        </div>
      ),
    },
    {
      title: 'Tipo de mineral',
      content: (
        <div className="space-y-4">
          <p className="text-sm text-gray-400">¿Qué mineral estás buscando?</p>
          <div className="space-y-2">
            {MINERAL_PRESETS.map(p => (
              <button key={p.id} type="button" onClick={() => handlePreset(p.id)}
                className={`w-full text-left px-4 py-3 rounded-xl border transition ${mineral === p.id ? 'bg-emerald-900/40 border-emerald-500' : 'border-gray-700 hover:bg-gray-800'}`}>
                <p className={`font-medium text-sm ${mineral === p.id ? 'text-emerald-300' : 'text-white'}`}>{p.label}</p>
                <p className="text-xs text-gray-500 mt-0.5">{p.desc}</p>
              </button>
            ))}
          </div>

          {mineral === '' && (
            <div className="space-y-2 pt-1">
              {[['Óxido de Hierro', 'weight_iron'], ['Mineral de Arcilla', 'weight_clay'], ['Densidad Estructural', 'weight_density']].map(([lbl, key]) => (
                <label key={key} className="block">
                  <div className="flex justify-between text-xs text-gray-400 mb-1">
                    <span>{lbl}</span><span>{form[key].toFixed(2)}</span>
                  </div>
                  <input type="range" min="0" max="1" step="0.05" value={form[key]}
                    onChange={e => setForm(f => ({ ...f, [key]: +e.target.value }))}
                    className="w-full accent-emerald-500" />
                </label>
              ))}
              <p className={`text-xs ${weightsOk ? 'text-gray-500' : 'text-red-400'}`}>
                Suma: {(form.weight_iron + form.weight_clay + form.weight_density).toFixed(2)} {weightsOk ? '✓' : '(debe ser 1.00)'}
              </p>
            </div>
          )}
        </div>
      ),
    },
    {
      title: 'Confirmar',
      content: (
        <div className="space-y-3">
          <div className="bg-gray-800 rounded-xl p-4 space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-gray-400">Proyecto</span>
              <span className="font-medium">{form.name}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-400">Imagen</span>
              <span>{fmtDate(form.date)} · <span className="text-gray-500">{selectedScene?.cloud_cover}% ☁</span></span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-400">Mineral</span>
              <span>{MINERAL_PRESETS.find(p => p.id === mineral)?.label ?? 'Personalizado'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-400">Zona</span>
              <span className="font-mono text-xs text-gray-400">[{form.bbox.map(v => v.toFixed(2)).join(', ')}]</span>
            </div>
          </div>

          <p className="text-xs text-gray-600 text-center">
            El análisis tarda aproximadamente 5–15 minutos en completarse.
          </p>

          {error && (
            <div className="bg-red-900/20 border border-red-800 rounded-lg p-3 text-sm text-red-300">
              {error}
            </div>
          )}
        </div>
      ),
    },
  ]

  const canNext =
    step < 3 &&
    (step !== 0 || form.name.trim()) &&
    (step !== 1 || sceneReady) &&
    (step !== 2 || weightsOk)

  const isLast = step === 3

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 rounded-2xl w-full max-w-lg shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="px-6 pt-6 pb-4 shrink-0">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-bold">Nuevo Análisis</h2>
            <button onClick={onClose} className="text-gray-500 hover:text-gray-300 text-xl leading-none">×</button>
          </div>
          {/* Progress bar */}
          <div className="flex gap-1.5 items-center">
            {steps.map((s, i) => (
              <div key={i} className={`h-1 flex-1 rounded-full transition-all ${i <= step ? 'bg-emerald-500' : 'bg-gray-700'}`} />
            ))}
          </div>
          <p className="text-xs text-gray-500 mt-2">Paso {step + 1} de {steps.length} — {steps[step].title}</p>
        </div>

        {/* Content */}
        <div className="overflow-y-auto px-6 pb-6 flex-1">
          {steps[step].content}
        </div>

        {/* Footer */}
        <div className="flex justify-between items-center px-6 pb-6 pt-4 border-t border-gray-800 shrink-0">
          {step > 0 ? (
            <button onClick={() => setStep(s => s - 1)} className="text-gray-400 text-sm hover:text-gray-200 flex items-center gap-1">
              ← Atrás
            </button>
          ) : (
            <button onClick={onClose} className="text-gray-500 text-sm hover:text-gray-300">Cancelar</button>
          )}

          {isLast ? (
            <button onClick={handleLaunch} disabled={loading}
              className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold disabled:opacity-40 transition">
              {loading ? 'Lanzando…' : '🚀 Lanzar Análisis'}
            </button>
          ) : (
            <button onClick={() => setStep(s => s + 1)} disabled={!canNext}
              className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-sm font-semibold disabled:opacity-40 transition">
              Siguiente →
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
