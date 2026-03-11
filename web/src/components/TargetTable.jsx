import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchTargets, interpretTarget } from '../api/jobs'
import { API_BASE } from '../api/client'
import { downloadFile } from '../utils/download'

const INDEX_BARS = [
  { key: 'iron_oxide',         abbr: 'Fe', cls: 'bg-orange-500' },
  { key: 'clay_mineral',       abbr: 'Ar', cls: 'bg-yellow-500' },
  { key: 'ndvi',               abbr: 'ND', cls: 'bg-green-500' },
  { key: 'structural_density', abbr: 'Es', cls: 'bg-blue-500' },
]

const SORT_OPTIONS = [
  { value: 'score_mean',         label: 'Prospectividad' },
  { value: 'iron_oxide',         label: 'Óxido de Hierro' },
  { value: 'clay_mineral',       label: 'Arcilla' },
  { value: 'ndvi',               label: 'Vegetación (NDVI)' },
  { value: 'structural_density', label: 'Densidad Estructural' },
]

/** Convert decimal degrees to DMS string, e.g. 29°52'12"S */
function toDMS(deg, isLat) {
  const abs = Math.abs(deg)
  let d = Math.floor(abs)
  const mAll = (abs - d) * 60
  let m = Math.floor(mAll)
  let s = Math.round((mAll - m) * 60)
  if (s === 60) { s = 0; m += 1 }
  if (m === 60) { m = 0; d += 1 }
  const dir = isLat ? (deg >= 0 ? 'N' : 'S') : (deg >= 0 ? 'E' : 'W')
  return `${d}°${String(m).padStart(2, '0')}'${String(s).padStart(2, '00')}"${dir}`
}

function dominantIndex(p) {
  const opts = [
    { key: 'iron_oxide',         label: 'Fe', color: 'bg-orange-800 text-orange-300' },
    { key: 'clay_mineral',       label: 'Ar', color: 'bg-yellow-800 text-yellow-300' },
    { key: 'ndvi',               label: 'ND', color: 'bg-green-800 text-green-300' },
    { key: 'structural_density', label: 'Es', color: 'bg-blue-800 text-blue-300' },
  ]
  const available = opts.filter(o => p[o.key] != null)
  if (!available.length) return null
  return available.reduce((a, b) => (p[a.key] > p[b.key] ? a : b))
}

function DownloadBtn({ jobId, fmt, filename, label, blue = false }) {
  const [state, setState] = React.useState('idle') // idle | loading | error

  const handleClick = async (e) => {
    e.stopPropagation()
    setState('loading')
    try {
      await downloadFile(`${API_BASE}/jobs/${jobId}/download/${fmt}`, filename)
      setState('idle')
    } catch {
      setState('error'); setTimeout(() => setState('idle'), 3000)
    }
  }
  const label_ = state === 'loading' ? '...' : state === 'error' ? '✗ Error' : label
  return (
    <button
      onClick={handleClick}
      disabled={state === 'loading'}
      className={`block w-full text-center text-xs rounded py-2 transition disabled:opacity-50 ${
        state === 'error' ? 'bg-red-800' :
        blue ? 'bg-blue-800 hover:bg-blue-700' : 'bg-gray-700 hover:bg-gray-600'
      }`}
    >{label_}</button>
  )
}

export default function TargetTable({ jobId, onTargetClick }) {
  const [sortBy, setSortBy] = React.useState('score_mean')
  const [copiedId, setCopiedId] = React.useState(null)
  const [activeId, setActiveId] = React.useState(null)
  const [minScore, setMinScore] = React.useState(0)
  // interpret: { [targetId]: { status: 'loading'|'done'|'error', text: string } }
  const [interpretations, setInterpretations] = React.useState({})

  const interpret = async (e, targetId) => {
    e.stopPropagation()
    if (interpretations[targetId]) {
      // Toggle off if already shown
      setInterpretations(prev => {
        const next = { ...prev }
        delete next[targetId]
        return next
      })
      return
    }
    setInterpretations(prev => ({ ...prev, [targetId]: { status: 'loading' } }))
    try {
      const res = await interpretTarget(jobId, targetId)
      setInterpretations(prev => ({ ...prev, [targetId]: { status: 'done', text: res.interpretation } }))
    } catch (err) {
      setInterpretations(prev => ({ ...prev, [targetId]: { status: 'error', text: err.message } }))
    }
  }

  const copyCoords = (e, p, id) => {
    e.stopPropagation()
    const text = p.lat != null
      ? `${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}`
      : `${p.x_centroid?.toFixed(0)}, ${p.y_centroid?.toFixed(0)}`
    navigator.clipboard.writeText(text).then(() => {
      setCopiedId(id)
      setTimeout(() => setCopiedId(null), 1500)
    }).catch(() => {})
  }

  const { data } = useQuery({
    queryKey: ['targets', jobId],
    queryFn: () => fetchTargets(jobId),
  })

  const features = data?.features || []
  const sorted = [...features]
    .filter(f => (f.properties.score_mean ?? 0) >= minScore)
    .sort((a, b) => {
      const va = a.properties[sortBy] ?? a.properties.score_mean ?? 0
      const vb = b.properties[sortBy] ?? b.properties.score_mean ?? 0
      return vb - va
    })

  return (
    <div className="w-full sm:w-72 bg-gray-900 border-l border-gray-800 flex flex-col">
      <div className="p-4 border-b border-gray-800 space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold text-sm">Objetivos</h3>
          <span className="text-xs text-gray-500">
            {sorted.length}{sorted.length !== features.length ? `/${features.length}` : ''} zonas
          </span>
        </div>
        <select
          value={sortBy}
          onChange={e => setSortBy(e.target.value)}
          className="w-full bg-gray-800 text-xs rounded px-2 py-1.5 border border-gray-700"
        >
          {SORT_OPTIONS.map(o => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
        {features.length > 0 && (
          <div>
            <div className="flex justify-between text-xs text-gray-500 mb-1">
              <span>Mín. prospectividad</span>
              <span className="font-mono">{minScore.toFixed(2)}</span>
            </div>
            <input
              type="range" min="0" max="0.95" step="0.05" value={minScore}
              onChange={e => setMinScore(+e.target.value)}
              className="w-full accent-emerald-500"
            />
          </div>
        )}
      </div>
      <div className="overflow-y-auto flex-1">
        {sorted.map((f, i) => {
          const p = f.properties
          const targetId = p.cluster_id ?? p.rank ?? i
          const badge = dominantIndex(p)
          const isActive = activeId === targetId
          return (
            <div
              key={i}
              className={`px-4 py-3 border-b cursor-pointer transition-colors ${
                isActive
                  ? 'bg-emerald-950 border-emerald-800'
                  : 'border-gray-800 hover:bg-gray-800'
              }`}
              onClick={() => {
                setActiveId(targetId)
                onTargetClick?.(p.lon, p.lat)
              }}
            >
              <div className="flex justify-between items-center">
                <span className={`text-sm font-medium ${isActive ? 'text-emerald-300' : ''}`}>
                  Objetivo #{p.rank ?? p.cluster_id}
                </span>
                <button
                  onClick={(e) => interpret(e, targetId)}
                  title="Interpretar con IA"
                  className={`text-xs px-2 py-0.5 rounded transition ml-2 shrink-0 ${
                    interpretations[targetId]
                      ? 'bg-purple-800/60 text-purple-300'
                      : 'bg-gray-800 text-gray-500 hover:text-purple-300 hover:bg-purple-900/40'
                  }`}
                >
                  {interpretations[targetId]?.status === 'loading' ? '…' : '🤖'}
                </button>
                <div className="flex gap-1 items-center">
                  {badge && (
                    <span className={`text-xs px-1.5 py-0.5 rounded ${badge.color}`} title={badge.label}>
                      {badge.label}
                    </span>
                  )}
                  <span className="text-xs bg-emerald-800 text-emerald-300 px-1.5 py-0.5 rounded">
                    {p.score_mean?.toFixed(3)}
                  </span>
                </div>
              </div>
              <p className="text-xs text-gray-400 mt-1">{p.area_ha?.toFixed(1)} ha</p>
              <div className="flex items-center gap-1 mt-0.5">
                <p
                  className="text-xs text-gray-500 font-mono flex-1"
                  title={p.lat != null ? `${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}` : undefined}
                >
                  {p.lat != null
                    ? `${toDMS(p.lat, true)} ${toDMS(p.lon, false)}`
                    : `X: ${p.x_centroid?.toFixed(0)} Y: ${p.y_centroid?.toFixed(0)}`}
                </p>
                <button
                  onClick={(e) => copyCoords(e, p, p.cluster_id ?? p.rank)}
                  title="Copiar coordenadas decimales"
                  className="text-gray-600 hover:text-gray-300 transition text-[10px] leading-none px-1"
                >
                  {copiedId === (p.cluster_id ?? p.rank) ? '✓' : '⎘'}
                </button>
              </div>
              {INDEX_BARS.filter(o => p[o.key] != null).length > 0 && (
                <div className="mt-1.5 space-y-0.5">
                  {INDEX_BARS.filter(o => p[o.key] != null).map(o => (
                    <div key={o.key} className="flex items-center gap-1">
                      <span className="text-gray-600 w-4 text-right" style={{ fontSize: '9px' }}>{o.abbr}</span>
                      <div className="flex-1 bg-gray-800 rounded-full h-1.5">
                        <div
                          className={`${o.cls} h-1.5 rounded-full transition-all`}
                          style={{ width: `${Math.min(100, Math.max(0, (p[o.key] ?? 0) * 100))}%` }}
                        />
                      </div>
                      <span className="text-gray-500 w-7 text-right" style={{ fontSize: '9px' }}>
                        {p[o.key].toFixed(2)}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Inline AI interpretation card */}
              {interpretations[targetId] && interpretations[targetId].status !== 'loading' && (
                <div className={`mt-2 text-xs rounded-lg px-3 py-2 leading-relaxed ${
                  interpretations[targetId].status === 'error'
                    ? 'bg-red-900/20 text-red-400'
                    : 'bg-purple-950/40 border border-purple-900/40 text-gray-300'
                }`}>
                  {interpretations[targetId].text}
                </div>
              )}
            </div>
          )
        })}
      </div>
      <div className="p-3 border-t border-gray-800 space-y-2">
        <DownloadBtn jobId={jobId} fmt="excel" filename="excel.zip" label="⬇ Excel" />
        <DownloadBtn jobId={jobId} fmt="qgis" filename="qgis.zip" label="⬇ Proyecto QGIS" />
        <DownloadBtn jobId={jobId} fmt="report.pdf" filename="report.pdf" label="⬇ Reporte PDF" blue />
      </div>
    </div>
  )
}
