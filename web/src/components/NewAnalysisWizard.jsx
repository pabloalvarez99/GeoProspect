import { useState, useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { createJob, uploadJobPhoto } from '../api/jobs'
import { fetchConfig } from '../api/client'

/** Shows UTM zone + lat band derived from bbox to help user find their MGRS tile. */
function TileHint({ bbox }) {
  if (!bbox || bbox.some(v => isNaN(v))) return null
  const [lonMin, latMin, lonMax, latMax] = bbox
  const lonC = (lonMin + lonMax) / 2
  const latC = (latMin + latMax) / 2
  const zone = Math.floor((lonC + 180) / 6) + 1
  const BANDS = 'CDEFGHJKLMNPQRSTUVWXX'
  const band = BANDS[Math.min(Math.floor((latC + 80) / 8), BANDS.length - 1)] ?? '?'
  return (
    <p className="text-xs text-gray-500 mt-1">
      Zona UTM <span className="text-emerald-400 font-mono">{zone}{band}</span> — encuentra tu tile en{' '}
      <a
        href="https://dataspace.copernicus.eu/browser/"
        target="_blank" rel="noreferrer"
        className="text-blue-400 hover:underline"
      >Copernicus Browser</a>
      . Formato: <span className="font-mono text-gray-400">19JCH</span> (zona + banda + 2 letras)
    </p>
  )
}

const DATA_SOURCES = [
  { id: 'sentinel2',  label: 'Sentinel-2',    note: 'Principal — 10m VNIR+SWIR', required: true },
  { id: 'landsat',    label: 'Landsat 8/9',   note: 'Índices SWIR adicionales 30m' },
  { id: 'sentinel1',  label: 'Sentinel-1 SAR', note: 'Capa estructural SAR C-band' },
  { id: 'aster',      label: 'ASTER',          note: 'Archivo SWIR 2000–2008 (requiere EarthData)' },
  { id: 'emit',       label: 'EMIT',           note: 'Hiperspectral ISS 60m (requiere EarthData)' },
  { id: 'alos',       label: 'ALOS PALSAR-2',  note: 'SAR L-band estructural (requiere EarthData)' },
]

const MINERAL_PRESETS = [
  { id: '',        label: 'Personalizado',    iron: null,  clay: null,  density: null },
  { id: 'copper',  label: 'Cobre porfídico',  iron: 0.45,  clay: 0.40,  density: 0.15 },
  { id: 'iron',    label: 'Hierro',           iron: 0.70,  clay: 0.15,  density: 0.15 },
  { id: 'gold',    label: 'Oro epitermal',    iron: 0.35,  clay: 0.30,  density: 0.35 },
  { id: 'lithium', label: 'Litio / Salares',  iron: 0.15,  clay: 0.70,  density: 0.15 },
]

const FALLBACK = {
  name: '',
  tile: '19JCH',
  date: '2023-10-15',
  bbox: [-71.5, -31.5, -70.0, -29.5],
  ndvi_threshold: 0.3,
  weight_iron: 0.40,
  weight_clay: 0.35,
  weight_density: 0.25,
  score_threshold: 0.65,
  top_n: 10,
  min_area_ha: 1.0,
}

/** Map showing the current AOI bbox. Pan/zoom freely; click "Capturar vista" to set bbox from view. */
function AoiBboxMap({ bbox, onBboxChange }) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)

  // Create the map once
  useEffect(() => {
    if (!containerRef.current) return
    const map = new maplibregl.Map({
      container: containerRef.current,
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
      zoom: 5,
      interactive: true,
      attributionControl: false,
    })
    map.on('load', () => {
      map.addSource('bbox-rect', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      map.addLayer({ id: 'bbox-fill', type: 'fill', source: 'bbox-rect',
        paint: { 'fill-color': '#10b981', 'fill-opacity': 0.15 } })
      map.addLayer({ id: 'bbox-line', type: 'line', source: 'bbox-rect',
        paint: { 'line-color': '#10b981', 'line-width': 2, 'line-dasharray': [4, 2] } })
    })
    mapRef.current = map
    return () => map.remove()
  }, [])

  // Update rectangle whenever bbox changes
  useEffect(() => {
    const map = mapRef.current
    if (!map || !bbox || bbox.some(v => isNaN(v))) return
    const [lonMin, latMin, lonMax, latMax] = bbox
    if (lonMin >= lonMax || latMin >= latMax) return
    const geojson = {
      type: 'FeatureCollection',
      features: [{ type: 'Feature', geometry: {
        type: 'Polygon',
        coordinates: [[[lonMin, latMin], [lonMax, latMin], [lonMax, latMax], [lonMin, latMax], [lonMin, latMin]]],
      } }],
    }
    const apply = () => {
      const src = map.getSource('bbox-rect')
      if (src) {
        src.setData(geojson)
        map.fitBounds([[lonMin, latMin], [lonMax, latMax]], { padding: 30, animate: true, maxZoom: 12 })
      }
    }
    if (map.loaded()) apply(); else map.once('load', apply)
  }, [bbox])

  function captureView() {
    const b = mapRef.current?.getBounds()
    if (b && onBboxChange) {
      onBboxChange([
        +b.getWest().toFixed(4), +b.getSouth().toFixed(4),
        +b.getEast().toFixed(4), +b.getNorth().toFixed(4),
      ])
    }
  }

  return (
    <div className="relative mt-2">
      <div ref={containerRef} className="w-full h-44 rounded-lg overflow-hidden border border-gray-700" />
      {onBboxChange && (
        <button
          type="button"
          onClick={captureView}
          className="absolute bottom-2 right-2 bg-gray-900/85 text-emerald-400 text-xs px-2 py-1 rounded border border-emerald-700 hover:bg-gray-800 backdrop-blur-sm"
        >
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
        <select
          value={mineral}
          onChange={e => onPreset(e.target.value)}
          className="w-full bg-gray-800 rounded px-3 py-2 text-sm"
        >
          {MINERAL_PRESETS.map(p => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>
      </div>
      {[
        ['Óxido de Hierro', 'weight_iron'],
        ['Mineral de Arcilla', 'weight_clay'],
        ['Densidad Estructural', 'weight_density'],
      ].map(([lbl, key]) => (
        <label key={key} className="block">
          <div className="flex justify-between text-sm">
            <span className="text-gray-400">{lbl}</span>
            <span>{form[key].toFixed(2)}</span>
          </div>
          <input type="range" min="0" max="1" step="0.05" value={form[key]}
            onChange={e => onWeightChange(key, e.target.value)}
            className="w-full accent-emerald-500" />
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
          onChange={e => onNdviChange(+e.target.value)}
          className="w-full accent-emerald-500" />
      </label>
      <label className="block">
        <span className="text-sm text-gray-400">Top-N Objetivos</span>
        <input type="number" min="1" max="50" value={form.top_n}
          onChange={e => onTopNChange(+e.target.value)}
          className="w-full bg-gray-800 rounded px-3 py-1 text-sm mt-1" />
      </label>
    </div>
  )
}

export default function NewAnalysisWizard({ onClose, onCreated }) {
  const [step, setStep] = useState(0)
  const [form, setForm] = useState(FALLBACK)
  const [sources, setSources] = useState(['sentinel2'])
  const [photo, setPhoto] = useState(null)
  const [photoPreview, setPhotoPreview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [mineral, setMineral] = useState('')

  function handlePhotoChange(e) {
    const file = e.target.files?.[0]
    if (!file) return
    setPhoto(file)
    setPhotoPreview(URL.createObjectURL(file))
  }

  function toggleSource(id) {
    setSources(prev =>
      prev.includes(id) ? prev.filter(s => s !== id) : [...prev, id]
    )
  }

  function handlePreset(id) {
    setMineral(id)
    const p = MINERAL_PRESETS.find(m => m.id === id)
    if (p && p.iron !== null) {
      setForm(f => ({ ...f, weight_iron: p.iron, weight_clay: p.clay, weight_density: p.density }))
    }
  }

  function handleWeightChange(key, val) {
    setMineral('')  // reset to Personalizado when user touches sliders manually
    setForm(f => ({ ...f, [key]: +val }))
  }

  const { data: cfg } = useQuery({ queryKey: ['config'], queryFn: fetchConfig })

  // Apply backend config defaults when they arrive (only on initial load)
  useEffect(() => {
    if (!cfg) return
    setForm(f => ({
      ...f,
      tile: cfg.default_tile ?? f.tile,
      date: cfg.default_date ?? f.date,
      bbox: cfg.default_bbox ?? f.bbox,
      weight_iron: cfg.default_weights?.iron_oxide ?? f.weight_iron,
      weight_clay: cfg.default_weights?.clay_mineral ?? f.weight_clay,
      weight_density: cfg.default_weights?.structural_density ?? f.weight_density,
      score_threshold: cfg.default_score_threshold ?? f.score_threshold,
      top_n: cfg.default_top_n ?? f.top_n,
    }))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cfg])

  const weightsOk = Math.abs(form.weight_iron + form.weight_clay + form.weight_density - 1.0) < 0.05

  // Sentinel-2 tile: 2 digits + 1 uppercase letter + 2 uppercase letters (e.g. 19JCH)
  const tileOk = /^\d{2}[A-Z][A-Z]{2}$/.test(form.tile)
  // Date: Sentinel-2A launched 2015-06-23; not in the future
  const today = new Date().toISOString().slice(0, 10)
  const dateOk = form.date >= '2015-06-23' && form.date <= today

  async function handleLaunch() {
    setLoading(true)
    setError('')
    try {
      const job = await createJob({ ...form, data_sources: sources })
      if (photo && job?.id) {
        try { await uploadJobPhoto(job.id, photo) } catch { /* non-fatal */ }
      }
      onCreated()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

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
          <div>
            <span className="text-sm text-gray-400">Foto de referencia (opcional)</span>
            <div className="mt-1 flex items-center gap-2">
              <label className="flex-1 flex items-center justify-center gap-2 bg-gray-800 hover:bg-gray-700 border border-dashed border-gray-600 rounded-lg px-3 py-2 cursor-pointer text-sm text-gray-400 transition">
                <span>📷</span> Cámara / Galería
                <input type="file" accept="image/*" capture="environment" className="hidden" onChange={handlePhotoChange} />
              </label>
              <label className="flex items-center justify-center gap-2 bg-gray-800 hover:bg-gray-700 border border-dashed border-gray-600 rounded-lg px-3 py-2 cursor-pointer text-sm text-gray-400 transition">
                <span>🖼</span> Archivo
                <input type="file" accept="image/*" className="hidden" onChange={handlePhotoChange} />
              </label>
            </div>
            {photoPreview && (
              <div className="relative mt-2">
                <img src={photoPreview} alt="preview" className="w-full h-32 object-cover rounded-lg border border-gray-700" />
                <button
                  type="button"
                  onClick={() => { setPhoto(null); setPhotoPreview(null) }}
                  className="absolute top-1 right-1 bg-gray-900/80 text-gray-400 hover:text-red-400 rounded-full w-6 h-6 flex items-center justify-center text-xs"
                >✕</button>
              </div>
            )}
          </div>
          <label className="block">
            <span className="text-sm text-gray-400">Área de interés [lon_min, lat_min, lon_max, lat_max]</span>
            <div className="grid grid-cols-2 gap-2 mt-1">
              {['Lon min', 'Lat min', 'Lon max', 'Lat max'].map((lbl, i) => (
                <input key={i} type="number" step="0.01"
                  className="bg-gray-800 rounded px-2 py-1 text-sm"
                  placeholder={lbl} value={form.bbox[i]}
                  onChange={e => {
                    const bbox = [...form.bbox]
                    bbox[i] = +e.target.value
                    setForm(f => ({ ...f, bbox }))
                  }} />
              ))}
            </div>
          </label>
          <AoiBboxMap
            bbox={form.bbox}
            onBboxChange={bbox => setForm(f => ({ ...f, bbox }))}
          />
        </div>
      ),
    },
    {
      title: 'Datos',
      content: (
        <div className="space-y-3">
          <label className="block">
            <span className="text-sm text-gray-400">Tile MGRS Sentinel-2</span>
            <input className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1 font-mono uppercase"
              placeholder="e.g. 19JCH"
              value={form.tile} onChange={e => setForm(f => ({ ...f, tile: e.target.value.toUpperCase() }))} />
            {form.tile && !tileOk && (
              <p className="text-xs text-red-400 mt-1">Formato incorrecto — debe ser 5 caracteres: 2 dígitos + 3 letras (ej: 19JCH)</p>
            )}
            <TileHint bbox={form.bbox} />
          </label>
          <label className="block">
            <span className="text-sm text-gray-400">Fecha</span>
            <input type="date" className="w-full bg-gray-800 rounded px-3 py-2 text-sm mt-1"
              value={form.date} onChange={e => setForm(f => ({ ...f, date: e.target.value }))} />
            {form.date && !dateOk && (
              <p className="text-xs text-red-400 mt-1">
                {form.date > today ? 'La fecha no puede ser futura' : 'Sentinel-2 disponible desde 2015-06-23'}
              </p>
            )}
          </label>
          <p className="text-xs text-gray-500">MDE: COP-DEM GLO-30 (automático)</p>
          <div>
            <label className="block text-xs font-semibold text-gray-400 uppercase tracking-wide mb-2">Fuentes de datos</label>
            <div className="space-y-1.5">
              {DATA_SOURCES.map(s => (
                <label key={s.id} className={`flex items-start gap-2 p-2 rounded-lg cursor-pointer transition ${sources.includes(s.id) ? 'bg-emerald-900/30 border border-emerald-700' : 'border border-gray-700 hover:bg-gray-800'}`}>
                  <input
                    type="checkbox"
                    checked={sources.includes(s.id)}
                    onChange={() => toggleSource(s.id)}
                    disabled={s.required}
                    className="mt-0.5 accent-emerald-500"
                  />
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
      content: <WeightsStep form={form} mineral={mineral} onPreset={handlePreset} onWeightChange={handleWeightChange} onNdviChange={v => setForm(f => ({ ...f, ndvi_threshold: v }))} onTopNChange={v => setForm(f => ({ ...f, top_n: v }))} />,
    },
    {
      title: 'Confirmar',
      content: (
        <div className="space-y-2 text-sm">
          <p><span className="text-gray-400">Nombre:</span> {form.name}</p>
          <p><span className="text-gray-400">Tile:</span> <span className="font-mono">{form.tile}</span> · {form.date}</p>
          <p><span className="text-gray-400">BBox:</span> <span className="font-mono text-xs">[{form.bbox.map(v => v.toFixed(2)).join(', ')}]</span></p>
          <p>
            <span className="text-gray-400">Mineral objetivo:</span>{' '}
            {MINERAL_PRESETS.find(p => p.id === mineral)?.label ?? 'Personalizado'}
          </p>
          <p><span className="text-gray-400">Fuentes:</span>{' '}
            {sources.map(s => DATA_SOURCES.find(d => d.id === s)?.label ?? s).join(', ')}
          </p>
          <p><span className="text-gray-400">Pesos:</span> Fe {form.weight_iron} / Ar {form.weight_clay} / Est {form.weight_density}</p>
          <p><span className="text-gray-400">Umbral NDVI:</span> {form.ndvi_threshold} · <span className="text-gray-400">Top-N:</span> {form.top_n}</p>
          {error && <p className="text-red-400">{error}</p>}
        </div>
      ),
    },
  ]

  const canNext = step < 3
    && (step !== 0 || form.name.trim())
    && (step !== 1 || (tileOk && dateOk))
    && (step !== 2 || weightsOk)

  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-4">
      <div className="bg-gray-900 rounded-xl w-full max-w-lg shadow-2xl flex flex-col max-h-[90vh]">
        <div className="flex items-center justify-between px-4 sm:px-8 pt-6 pb-4 sm:pt-8 sm:pb-6 shrink-0">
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
              <button onClick={() => setStep(s => s - 1)}
                className="px-4 py-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-sm">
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
