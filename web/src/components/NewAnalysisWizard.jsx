import { useState, useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { createJob } from '../api/jobs'
import { apiFetch, fetchConfig } from '../api/client'

// ─── constants ───────────────────────────────────────────────────────────────

const DATA_SOURCES = [
  { id: 'sentinel2',  label: 'Sentinel-2',     note: 'Principal — 10m VNIR+SWIR', required: true },
  { id: 'landsat',    label: 'Landsat 8/9',    note: 'Índices SWIR adicionales 30m' },
  { id: 'sentinel1',  label: 'Sentinel-1 SAR', note: 'Capa estructural SAR C-band' },
  { id: 'aster',      label: 'ASTER',          note: 'Archivo SWIR 2000–2008 (requiere EarthData)' },
  { id: 'emit',       label: 'EMIT',           note: 'Hiperspectral ISS 60m (requiere EarthData)' },
  { id: 'alos',       label: 'ALOS PALSAR-2',  note: 'SAR L-band estructural (requiere EarthData)' },
]

const MINERAL_PRESETS = [
  { id: '',        label: 'Personalizado',   iron: null,  clay: null,  density: null },
  { id: 'copper',  label: 'Cobre porfídico', iron: 0.45,  clay: 0.40,  density: 0.15 },
  { id: 'iron',    label: 'Hierro',          iron: 0.70,  clay: 0.15,  density: 0.15 },
  { id: 'gold',    label: 'Oro epitermal',   iron: 0.35,  clay: 0.30,  density: 0.35 },
  { id: 'lithium', label: 'Litio / Salares', iron: 0.15,  clay: 0.70,  density: 0.15 },
]

const FALLBACK = {
  name: '',
  tile: '',         // populated by scene selection
  date: '',         // populated by scene selection
  bbox: [-71.5, -31.5, -70.0, -29.5],
  ndvi_threshold: 0.3,
  weight_iron: 0.40,
  weight_clay: 0.35,
  weight_density: 0.25,
  score_threshold: 0.65,
  top_n: 10,
  min_area_ha: 1.0,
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
      <div ref={containerRef} className="w-full h-44 rounded-lg overflow-hidden border border-gray-700" />
      {onBboxChange && (
        <button type="button" onClick={captureView}
          className="absolute bottom-2 right-2 bg-gray-900/85 text-emerald-400 text-xs px-2 py-1 rounded border border-emerald-700 hover:bg-gray-800 backdrop-blur-sm">
          Capturar vista
        </button>
      )}
    </div>
  )
}

function WeightsStep({ form, mineral, onPreset, onWeightChange, onNdviChange, onTopNChange }) {
  const total = +(form.weight_iron + form.weight_clay + form.weight_density).toFixed(4)
  return (
    <div className="space-y-4">
      <div>
        <label className="block text-sm text-gray-400 mb-1">Mineral objetivo</label>
        <select value={mineral} onChange={e => onPreset(e.target.value)} className="w-full bg-gray-800 rounded px-3 py-2 text-sm">
          {MINERAL_PRESETS.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </div>
      {[['Óxido de Hierro','weight_iron'],['Mineral de Arcilla','weight_clay'],['Densidad Estructural','weight_density']].map(([lbl, key]) => (
        <label key={key} className="block">
          <div className="flex justify-between text-sm">
            <span className="text-gray-400">{lbl}</span>
            <span>{form[key].toFixed(2)}</span>
          </div>
          <input type="range" min="0" max="1" step="0.05" value={form[key]}
            onChange={e => onWeightChange(key, e.target.value)} className="w-full accent-emerald-500" />
        </label>
      ))}
      <div className={`text-xs ${Math.abs(total - 1) < 0.05 ? 'text-gray-500' : 'text-red-400'}`}>
        Suma de pesos: {total.toFixed(2)}{Math.abs(total - 1) >= 0.05 ? ' (debe ser 1.00)' : ''}
      </div>
      <label className="block">
        <div className="flex justify-between text-sm">
          <span className="text-gray-400">Umbral NDVI (vegetación)</span>
          <span>{form.ndvi_threshold.toFixed(2)}</span>
        </div>
        <input type="range" min="0" max="1" step="0.05" value={form.ndvi_threshold}
          onChange={e => onNdviChange(+e.target.value)} className="w-full accent-emerald-500" />
      </label>
      <label className="block">
        <span className="text-sm text-gray-400">Top-N Objetivos</span>
        <input type="number" min="1" max="50" value={form.top_n}
          onChange={e => onTopNChange(+e.target.value)} className="w-full bg-gray-800 rounded px-3 py-1 text-sm mt-1" />
      </label>
    </div>
  )
}

// ─── main wizard ─────────────────────────────────────────────────────────────

export default function NewAnalysisWizard({ onClose, onCreated }) {
  const [step, setStep]     = useState(0)
  const [form, setForm]     = useState(FALLBACK)
  const [sources, setSources]   = useState(['sentinel2'])
  const [mineral, setMineral]   = useState('')
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')

  // Scene search state
  const today90 = isoDate(new Date(Date.now() - 90 * 86400_000))
  const todayStr = isoDate(new Date())
  const [dateFrom, setDateFrom]         = useState(today90)
  const [dateTo, setDateTo]             = useState(todayStr)
  const [cloudMax, setCloudMax]         = useState(20)
  const [scenes, setScenes]             = useState(null)   // null = not searched yet
  const [scenesLoading, setScenesLoading] = useState(false)
  const [scenesError, setScenesError]   = useState('')
  const [selectedScene, setSelectedScene] = useState(null)

  function toggleSource(id) {
    setSources(prev => prev.includes(id) ? prev.filter(s => s !== id) : [...prev, id])
  }

  function handlePreset(id) {
    setMineral(id)
    const p = MINERAL_PRESETS.find(m => m.id === id)
    if (p?.iron !== null) setForm(f => ({ ...f, weight_iron: p.iron, weight_clay: p.clay, weight_density: p.density }))
  }

  function handleWeightChange(key, val) { setMineral(''); setForm(f => ({ ...f, [key]: +val })) }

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

  // ── scene search ────────────────────────────────────────────────────────
  async function handleSearchScenes() {
    setScenesLoading(true)
    setScenesError('')
    setScenes(null)
    setSelectedScene(null)
    setForm(f => ({ ...f, tile: '', date: '' }))
    try {
      const [lonMin, latMin, lonMax, latMax] = form.bbox
      const data = await apiFetch(
        `/scenes?bbox=${lonMin},${latMin},${lonMax},${latMax}&date_from=${dateFrom}&date_to=${dateTo}&cloud_max=${cloudMax}`
      )
      setScenes(data)
    } catch (e) {
      setScenesError(e.message)
      setScenes([])
    } finally {
      setScenesLoading(false)
    }
  }

  function selectScene(s) {
    setSelectedScene(s)
    setForm(f => ({ ...f, tile: s.tile, date: s.date }))
  }

  // ── validation ──────────────────────────────────────────────────────────
  const tileOk = /^\d{2}[A-Z][A-Z]{2}$/.test(form.tile)
  const dateOk = form.date >= '2015-06-23' && form.date <= todayStr
  const sceneReady = tileOk && dateOk   // true if either scene selected or manual valid
  const weightsOk = Math.abs(form.weight_iron + form.weight_clay + form.weight_density - 1.0) < 0.05

  async function handleLaunch() {
    setLoading(true)
    setError('')
    try {
      await createJob({ ...form, data_sources: sources })
      onCreated()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  // ── step definitions ────────────────────────────────────────────────────
  const steps = [
    {
      title: 'AOI',
      content: (
        <div className="space-y-3">
          <label className="block">
            <span className="text-sm text-gray-400">Nombre del proyecto</span>
            <input className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1"
              value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} />
          </label>
          <label className="block">
            <span className="text-sm text-gray-400">Área de interés [lon_min, lat_min, lon_max, lat_max]</span>
            <div className="grid grid-cols-2 gap-2 mt-1">
              {['Lon min','Lat min','Lon max','Lat max'].map((lbl, i) => (
                <input key={i} type="number" step="0.01" className="bg-gray-800 rounded px-2 py-1 text-sm"
                  placeholder={lbl} value={form.bbox[i]}
                  onChange={e => { const bbox = [...form.bbox]; bbox[i] = +e.target.value; setForm(f => ({ ...f, bbox })) }} />
              ))}
            </div>
          </label>
          <AoiBboxMap bbox={form.bbox} onBboxChange={bbox => setForm(f => ({ ...f, bbox }))} />
        </div>
      ),
    },
    {
      title: 'Imagen',
      content: (
        <div className="space-y-3">
          {/* Date range + cloud cover */}
          <div className="grid grid-cols-2 gap-2">
            <label className="block">
              <span className="text-xs text-gray-400">Desde</span>
              <input type="date" min="2015-06-23" max={todayStr}
                className="w-full bg-gray-800 rounded px-2 py-1 text-sm mt-1"
                value={dateFrom} onChange={e => setDateFrom(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-xs text-gray-400">Hasta</span>
              <input type="date" min="2015-06-23" max={todayStr}
                className="w-full bg-gray-800 rounded px-2 py-1 text-sm mt-1"
                value={dateTo} onChange={e => setDateTo(e.target.value)} />
            </label>
          </div>

          <label className="block">
            <div className="flex justify-between text-xs">
              <span className="text-gray-400">Nubosidad máxima</span>
              <span className="text-white">{cloudMax}%</span>
            </div>
            <input type="range" min="5" max="80" step="5" value={cloudMax}
              onChange={e => setCloudMax(+e.target.value)} className="w-full accent-emerald-500" />
          </label>

          <button type="button" onClick={handleSearchScenes} disabled={scenesLoading}
            className="w-full py-2 rounded-lg bg-blue-700 hover:bg-blue-600 disabled:opacity-40 text-sm font-medium transition">
            {scenesLoading ? 'Buscando…' : '🔍 Buscar imágenes disponibles'}
          </button>

          {scenesError && <p className="text-red-400 text-xs">{scenesError}</p>}

          {scenes !== null && scenes.length === 0 && !scenesError && (
            <p className="text-gray-500 text-sm text-center py-1">
              Sin imágenes para este período. Amplía el rango de fechas o sube la nubosidad máxima.
            </p>
          )}

          {scenes && scenes.length > 0 && (
            <div className="space-y-1 max-h-48 overflow-y-auto pr-1">
              <p className="text-xs text-gray-500 mb-1">Selecciona una imagen ({scenes.length} disponibles)</p>
              {scenes.map(s => {
                const active = selectedScene?.tile === s.tile && selectedScene?.date === s.date
                return (
                  <button key={`${s.tile}-${s.date}`} type="button" onClick={() => selectScene(s)}
                    className={`w-full text-left px-3 py-2 rounded-lg text-sm flex items-center justify-between transition border ${active ? 'bg-emerald-900/40 border-emerald-500' : 'border-gray-700 hover:bg-gray-800'}`}>
                    <span>
                      <span className="font-mono text-emerald-400 mr-2">{s.tile}</span>
                      <span className="text-gray-300">{s.date}</span>
                    </span>
                    <div className="flex items-center gap-2">
                      <CloudBadge pct={s.cloud_cover} />
                      {active && <span className="text-emerald-400 text-xs">✓</span>}
                    </div>
                  </button>
                )
              })}
            </div>
          )}

          {/* Manual fallback */}
          <details className="border border-gray-700 rounded-lg">
            <summary className="px-3 py-2 text-xs text-gray-500 cursor-pointer hover:text-gray-300 select-none">
              Introducir tile y fecha manualmente
            </summary>
            <div className="px-3 pb-3 pt-1 space-y-2">
              <p className="text-xs text-gray-500">Útil si conoces el tile MGRS y la fecha exacta de la imagen.</p>
              <label className="block">
                <span className="text-xs text-gray-400">Tile MGRS (ej: 19JCH)</span>
                <input className="w-full bg-gray-800 rounded px-3 py-1 text-sm mt-1 font-mono uppercase"
                  placeholder="19JCH" value={form.tile}
                  onChange={e => { setSelectedScene(null); setForm(f => ({ ...f, tile: e.target.value.toUpperCase() })) }} />
                {form.tile && !tileOk && <p className="text-xs text-red-400 mt-1">Formato: 2 dígitos + 3 letras mayúsculas</p>}
              </label>
              <label className="block">
                <span className="text-xs text-gray-400">Fecha exacta del pasaje</span>
                <input type="date" className="w-full bg-gray-800 rounded px-3 py-1 text-sm mt-1"
                  value={form.date}
                  onChange={e => { setSelectedScene(null); setForm(f => ({ ...f, date: e.target.value })) }} />
              </label>
            </div>
          </details>

          {sceneReady && (
            <div className="flex items-center gap-2 text-sm bg-emerald-900/20 border border-emerald-800 rounded-lg px-3 py-2">
              <span className="text-emerald-400">✓</span>
              <span className="font-mono text-emerald-300">{form.tile}</span>
              <span className="text-gray-400">·</span>
              <span className="text-gray-300">{form.date}</span>
              {selectedScene && <CloudBadge pct={selectedScene.cloud_cover} />}
            </div>
          )}

          {/* Data sources */}
          <div className="pt-1">
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-2">Fuentes adicionales</p>
            <div className="space-y-1.5">
              {DATA_SOURCES.map(s => (
                <label key={s.id} className={`flex items-start gap-2 p-2 rounded-lg cursor-pointer transition ${sources.includes(s.id) ? 'bg-emerald-900/30 border border-emerald-700' : 'border border-gray-700 hover:bg-gray-800'}`}>
                  <input type="checkbox" checked={sources.includes(s.id)} onChange={() => toggleSource(s.id)}
                    disabled={s.required} className="mt-0.5 accent-emerald-500" />
                  <div>
                    <p className="text-sm font-medium leading-tight">{s.label}</p>
                    <p className="text-xs text-gray-500">{s.note}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>
        </div>
      ),
    },
    {
      title: 'Parámetros',
      content: <WeightsStep form={form} mineral={mineral} onPreset={handlePreset}
        onWeightChange={handleWeightChange}
        onNdviChange={v => setForm(f => ({ ...f, ndvi_threshold: v }))}
        onTopNChange={v => setForm(f => ({ ...f, top_n: v }))} />,
    },
    {
      title: 'Confirmar',
      content: (
        <div className="space-y-2 text-sm">
          <p><span className="text-gray-400">Nombre:</span> {form.name}</p>
          <p><span className="text-gray-400">Imagen:</span> <span className="font-mono">{form.tile}</span> · {form.date}
            {selectedScene && <span className="ml-2"><CloudBadge pct={selectedScene.cloud_cover} /></span>}
          </p>
          <p><span className="text-gray-400">BBox:</span> <span className="font-mono text-xs">[{form.bbox.map(v => v.toFixed(2)).join(', ')}]</span></p>
          <p><span className="text-gray-400">Mineral:</span> {MINERAL_PRESETS.find(p => p.id === mineral)?.label ?? 'Personalizado'}</p>
          <p><span className="text-gray-400">Fuentes:</span> {sources.map(s => DATA_SOURCES.find(d => d.id === s)?.label ?? s).join(', ')}</p>
          <p><span className="text-gray-400">Pesos:</span> Fe {form.weight_iron} / Ar {form.weight_clay} / Est {form.weight_density}</p>
          <p><span className="text-gray-400">Umbral NDVI:</span> {form.ndvi_threshold} · <span className="text-gray-400">Top-N:</span> {form.top_n}</p>
          {error && <p className="text-red-400">{error}</p>}
        </div>
      ),
    },
  ]

  const canNext =
    step < 3 &&
    (step !== 0 || form.name.trim()) &&
    (step !== 1 || sceneReady) &&
    (step !== 2 || weightsOk)

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 rounded-xl w-full max-w-lg shadow-2xl flex flex-col max-h-[90vh]">
        <div className="flex items-center justify-between px-4 sm:px-8 pt-6 pb-4 shrink-0">
          <h2 className="text-lg font-bold">Nuevo Análisis — {steps[step].title}</h2>
          <div className="flex gap-1">
            {steps.map((s, i) => (
              <div key={i} className={`w-2 h-2 rounded-full ${i === step ? 'bg-emerald-400' : i < step ? 'bg-emerald-700' : 'bg-gray-700'}`} />
            ))}
          </div>
        </div>

        <div className="overflow-y-auto px-4 sm:px-8 pb-6 flex-1">{steps[step].content}</div>

        <div className="flex justify-between px-4 sm:px-8 pb-6 pt-4 border-t border-gray-800 shrink-0">
          <button onClick={onClose} className="text-gray-500 text-sm hover:text-gray-300">Cancelar</button>
          <div className="flex gap-2">
            {step > 0 && (
              <button onClick={() => setStep(s => s - 1)} className="px-4 py-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-sm">
                Atrás
              </button>
            )}
            {step < 3 ? (
              <button onClick={() => setStep(s => s + 1)} disabled={!canNext}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm disabled:opacity-40">
                Siguiente
              </button>
            ) : (
              <button onClick={handleLaunch} disabled={loading}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm disabled:opacity-40">
                {loading ? 'Lanzando…' : 'Lanzar Análisis'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
