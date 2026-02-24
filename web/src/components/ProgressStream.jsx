import { useEffect, useState } from 'react'
import { getToken, API_BASE } from '../api/client'

const STAGES = ['downloading', 'preprocessing', 'spectral', 'structural', 'prospectivity', 'ranking']

export default function ProgressStream({ jobId, onComplete }) {
  const [events, setEvents] = useState({})

  useEffect(() => {
    const token = getToken()
    const es = new EventSource(`${API_BASE}/jobs/${jobId}/progress?token=${token}`)

    es.onmessage = (e) => {
      const data = JSON.parse(e.data)
      setEvents(prev => ({ ...prev, [data.stage]: data.status }))
      if (data.stage === 'pipeline' && (data.status === 'complete' || data.status === 'failed')) {
        es.close()
        onComplete?.(data.status)
      }
    }
    es.onerror = () => es.close()
    return () => es.close()
  }, [jobId])

  return (
    <div className="space-y-2 p-4 bg-gray-900 rounded-xl">
      <h3 className="font-semibold text-sm text-gray-300 mb-3">Pipeline Progress</h3>
      {STAGES.map(stage => {
        const s = events[stage]
        return (
          <div key={stage} className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full flex-shrink-0 ${
              s === 'complete' ? 'bg-emerald-400' :
              s === 'running' ? 'bg-yellow-400 animate-pulse' :
              'bg-gray-700'
            }`} />
            <span className="text-sm capitalize text-gray-300">{stage}</span>
          </div>
        )
      })}
    </div>
  )
}
