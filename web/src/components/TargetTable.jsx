import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchTargets } from '../api/jobs'
import { API_BASE, authHeaders } from '../api/client'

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

export default function TargetTable({ jobId, onTargetClick }) {
  const { data } = useQuery({
    queryKey: ['targets', jobId],
    queryFn: () => fetchTargets(jobId),
  })

  const features = data?.features || []

  return (
    <div className="w-72 bg-gray-900 border-l border-gray-800 flex flex-col">
      <div className="p-4 border-b border-gray-800">
        <h3 className="font-semibold text-sm">Exploration Targets</h3>
        <p className="text-xs text-gray-400 mt-1">{features.length} zones identified</p>
      </div>
      <div className="overflow-y-auto flex-1">
        {features.map((f, i) => {
          const p = f.properties
          return (
            <div
              key={i}
              className="px-4 py-3 border-b border-gray-800 hover:bg-gray-800 cursor-pointer"
              onClick={() => onTargetClick?.(p.lon, p.lat)}
            >
              <div className="flex justify-between items-center">
                <span className="text-sm font-medium">Target #{p.rank}</span>
                <span className="text-xs bg-emerald-800 text-emerald-300 px-1.5 py-0.5 rounded">
                  {p.score_mean?.toFixed(3)}
                </span>
              </div>
              <p className="text-xs text-gray-400 mt-1">{p.area_ha?.toFixed(1)} ha</p>
              <p className="text-xs text-gray-500">
                {p.lat != null
                  ? `${p.lat.toFixed(4)}°, ${p.lon.toFixed(4)}°`
                  : `X: ${p.x_centroid?.toFixed(0)} Y: ${p.y_centroid?.toFixed(0)}`}
              </p>
            </div>
          )
        })}
      </div>
      <div className="p-3 border-t border-gray-800 space-y-2">
        <DownloadBtn jobId={jobId} fmt="excel" filename="excel.zip" label="⬇ Excel" />
        <DownloadBtn jobId={jobId} fmt="qgis" filename="qgis.zip" label="⬇ QGIS Project" />
        <DownloadBtn jobId={jobId} fmt="report.pdf" filename="report.pdf" label="⬇ PDF Report" mime="application/pdf" blue />
      </div>
    </div>
  )
}
