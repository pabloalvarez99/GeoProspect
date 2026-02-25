import { useQuery } from '@tanstack/react-query'
import { fetchTargets } from '../api/jobs'
import { API_BASE, authHeaders } from '../api/client'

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
        <button
          onClick={async () => {
            const res = await fetch(`${API_BASE}/jobs/${jobId}/download/excel`, { headers: authHeaders() })
            if (!res.ok) return
            const blob = await res.blob()
            const url = URL.createObjectURL(blob)
            const a = document.createElement('a')
            a.href = url; a.download = 'excel.zip'; a.click()
            URL.revokeObjectURL(url)
          }}
          className="block w-full text-center text-xs bg-gray-700 hover:bg-gray-600 rounded py-2 transition"
        >
          ⬇ Download Excel
        </button>
        <button
          onClick={async () => {
            const res = await fetch(`${API_BASE}/jobs/${jobId}/download/report.pdf`, { headers: authHeaders() })
            if (!res.ok) return
            const blob = await res.blob()
            const url = URL.createObjectURL(blob)
            const a = document.createElement('a')
            a.href = url; a.download = 'report.pdf'; a.click()
            URL.revokeObjectURL(url)
          }}
          className="block w-full text-center text-xs bg-blue-800 hover:bg-blue-700 rounded py-2 transition"
        >
          ⬇ Download PDF Report
        </button>
      </div>
    </div>
  )
}
