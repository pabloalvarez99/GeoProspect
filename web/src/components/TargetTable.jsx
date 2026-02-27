import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchTargets } from '../api/jobs'
import { API_BASE, authHeaders, apiFetch } from '../api/client'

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
  return `${d}°${String(m).padStart(2, '0')}'${String(s).padStart(2, '0')}"${dir}`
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
      const res = await fetch(`${API_BASE}/jobs/${jobId}/download/${fmt}`, { headers: authHeaders() })
      if (!res.ok) { setState('error'); setTimeout(() => setState('idle'), 3000); return }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url; a.download = filename
      document.body.appendChild(a); a.click(); document.body.removeChild(a)
      URL.revokeObjectURL(url)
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

/** One-shot AI interpretation card for a single target. */
function InterpretCard({ jobId, clusterId, onClose }) {
  const [state, setState] = React.useState('loading') // loading | done | error
  const [text, setText] = React.useState('')

  React.useEffect(() => {
    let cancelled = false
    apiFetch(`/jobs/${jobId}/targets/${clusterId}/interpret`, { method: 'POST' })
      .then(data => { if (!cancelled) { setText(data.interpretation); setState('done') } })
      .catch(err => { if (!cancelled) { setText(err.message); setState('error') } })
    return () => { cancelled = true }
  }, [jobId, clusterId])

  return (
    <div
      className="mx-4 mb-3 bg-gray-800 rounded-xl p-3 text-xs text-gray-200 border border-gray-700"
      onClick={e => e.stopPropagation()}
    >
      <div className="flex justify-between items-center mb-2">
        <span className="text-emerald-400 font-medium flex items-center gap-1">
          🤖 Interpretación IA
        </span>
        <button onClick={onClose} className="text-gray-500 hover:text-white text-sm">×</button>
      </div>
      {state === 'loading' && (
        <div className="flex items-center gap-2 text-gray-400">
          <span className="inline-flex gap-0.5">
            {[0, 150, 300].map(d => (
              <span key={d} className="animate-bounce w-1 h-1 bg-gray-400 rounded-full" style={{ animationDelay: `${d}ms` }} />
            ))}
          </span>
          Analizando…
        </div>
      )}
      {state === 'error' && <p className="text-red-400">⚠️ {text}</p>}
      {state === 'done' && (
        <div className="space-y-1.5">
          {text.split(/\n+/).filter(Boolean).map((para, i) => (
            <p key={i} className="leading-relaxed text-gray-200">{para}</p>
          ))}
        </div>
      )}
    </div>
  )
}

export default function TargetTable({ jobId, onTargetClick }) {
  const [sortBy, setSortBy] = React.useState('score_mean')
  const [openInterpret, setOpenInterpret] = React.useState(null) // cluster_id | null
  const [copiedId, setCopiedId] = React.useState(null)

  const copyCoords = (e, p, id) => {
    e.stopPropagation()
    const text = p.lat != null
      ? `${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}`
      : `${p.x_centroid?.toFixed(0)}, ${p.y_centroid?.toFixed(0)}`
    navigator.clipboard.writeText(text).then(() => {
      setCopiedId(id)
      setTimeout(() => setCopiedId(null), 1500)
    })
  }

  const { data } = useQuery({
    queryKey: ['targets', jobId],
    queryFn: () => fetchTargets(jobId),
  })

  const features = data?.features || []
  const sorted = [...features].sort((a, b) => {
    const va = a.properties[sortBy] ?? a.properties.score_mean ?? 0
    const vb = b.properties[sortBy] ?? b.properties.score_mean ?? 0
    return vb - va
  })

  return (
    <div className="w-72 bg-gray-900 border-l border-gray-800 flex flex-col">
      <div className="p-4 border-b border-gray-800">
        <h3 className="font-semibold text-sm">Objetivos de Exploración</h3>
        <p className="text-xs text-gray-400 mt-1">{features.length} zonas identificadas</p>
        <select
          value={sortBy}
          onChange={e => setSortBy(e.target.value)}
          className="mt-2 w-full bg-gray-800 text-xs rounded px-2 py-1"
        >
          {SORT_OPTIONS.map(o => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>
      <div className="overflow-y-auto flex-1">
        {sorted.map((f, i) => {
          const p = f.properties
          const badge = dominantIndex(p)
          return (
            <div key={i} className="border-b border-gray-800">
            <div
              className="px-4 py-3 hover:bg-gray-800 cursor-pointer"
              onClick={() => onTargetClick?.(p.lon, p.lat)}
            >
              <div className="flex justify-between items-center">
                <span className="text-sm font-medium">Objetivo #{p.rank ?? p.cluster_id}</span>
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
              {[
                { key: 'iron_oxide',         abbr: 'Fe', cls: 'bg-orange-500' },
                { key: 'clay_mineral',       abbr: 'Ar', cls: 'bg-yellow-500' },
                { key: 'ndvi',               abbr: 'ND', cls: 'bg-green-500' },
                { key: 'structural_density', abbr: 'Es', cls: 'bg-blue-500' },
              ].filter(o => p[o.key] != null).length > 0 && (
                <div className="mt-1.5 space-y-0.5">
                  {[
                    { key: 'iron_oxide',         abbr: 'Fe', cls: 'bg-orange-500' },
                    { key: 'clay_mineral',       abbr: 'Ar', cls: 'bg-yellow-500' },
                    { key: 'ndvi',               abbr: 'ND', cls: 'bg-green-500' },
                    { key: 'structural_density', abbr: 'Es', cls: 'bg-blue-500' },
                  ].filter(o => p[o.key] != null).map(o => (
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
              {/* Interpret button */}
              <button
                className="mt-2 w-full text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded-lg py-1.5 flex items-center justify-center gap-1.5 transition"
                onClick={e => {
                  e.stopPropagation()
                  const cid = p.cluster_id ?? p.rank
                  setOpenInterpret(openInterpret === cid ? null : cid)
                }}
              >
                🤖 {openInterpret === (p.cluster_id ?? p.rank) ? 'Ocultar interpretación' : 'Interpretar con IA'}
              </button>
            </div>
            {/* Interpretation card */}
            {openInterpret === (p.cluster_id ?? p.rank) && (
              <InterpretCard
                jobId={jobId}
                clusterId={p.cluster_id ?? p.rank}
                onClose={() => setOpenInterpret(null)}
              />
            )}
          </div>
          )
        })}
      </div>
      <div className="p-3 border-t border-gray-800 space-y-2">
        <DownloadBtn jobId={jobId} fmt="excel" filename="excel.zip" label="⬇ Excel" />
        <DownloadBtn jobId={jobId} fmt="qgis" filename="qgis.zip" label="⬇ Proyecto QGIS" />
        <DownloadBtn jobId={jobId} fmt="report.pdf" filename="report.pdf" label="⬇ Reporte PDF" mime="application/pdf" blue />
      </div>
    </div>
  )
}
