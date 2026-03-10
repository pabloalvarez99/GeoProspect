import { useEffect, useState } from 'react'
import { getToken, API_BASE } from '../api/client'

const STAGES = ['downloading', 'preprocessing', 'spectral', 'structural', 'prospectivity', 'ranking']

/** Derive stage states from the polled job.status so dots survive SSE drops. */
function statesFromJobStatus(jobStatus) {
  if (!jobStatus) return {}
  const idx = STAGES.indexOf(jobStatus)
  const states = {}
  STAGES.forEach((s, i) => {
    if (i < idx) states[s] = 'complete'
    else if (i === idx) states[s] = 'running'
  })
  return states
}

export default function ProgressStream({ jobId, jobStatus, onComplete }) {
  const [events, setEvents] = useState(() => statesFromJobStatus(jobStatus))
  const [messages, setMessages] = useState({})
  const [queued, setQueued] = useState(false)

  // Keep dots in sync with polled job.status (handles SSE reconnects / drops)
  useEffect(() => {
    setEvents(prev => {
      const derived = statesFromJobStatus(jobStatus)
      // Merge: SSE events take precedence for stages the SSE has spoken about
      return { ...derived, ...prev }
    })
  }, [jobStatus])

  useEffect(() => {
    let es = null
    let retryTimeout = null
    let closed = false
    let retryDelay = 3000

    const connect = () => {
      if (closed) return
      const token = getToken()
      es = new EventSource(`${API_BASE}/jobs/${jobId}/progress?token=${token}`)

      es.onmessage = (e) => {
        retryDelay = 3000  // reset backoff on successful message
        const data = JSON.parse(e.data)
        if (data.stage === 'pipeline' && data.status === 'queued') {
          setQueued(true)
          return
        }
        setQueued(false)
        setEvents(prev => ({ ...prev, [data.stage]: data.status }))
        if (data.message) setMessages(prev => ({ ...prev, [data.stage]: data.message }))
        if (data.stage === 'pipeline' && (data.status === 'complete' || data.status === 'failed')) {
          closed = true
          es.close()
          onComplete?.(data.status)
        }
      }
      es.onerror = () => {
        es.close()
        if (!closed) {
          retryTimeout = setTimeout(connect, retryDelay)
          retryDelay = Math.min(retryDelay * 2, 60000)  // exponential backoff, max 60s
        }
      }
    }

    connect()
    return () => { closed = true; es?.close(); clearTimeout(retryTimeout) }
  }, [jobId])

  return (
    <div className="space-y-2 p-4 bg-gray-900 rounded-xl">
      <h3 className="font-semibold text-sm text-gray-300 mb-3">Progreso del Pipeline</h3>
      {queued && (
        <div className="text-xs text-yellow-400 bg-yellow-900/30 rounded px-2 py-1.5 mb-2">
          En cola — esperando trabajo en curso
        </div>
      )}
      {STAGES.map(stage => {
        const s = events[stage]
        const msg = messages[stage]
        const STAGE_LABELS = {
          downloading:   'Descargando',
          preprocessing: 'Preprocesando',
          spectral:      'Índices espectrales',
          structural:    'Análisis estructural',
          prospectivity: 'Prospectividad',
          ranking:       'Ranking',
        }
        return (
          <div key={stage} className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full flex-shrink-0 ${
              s === 'complete' ? 'bg-emerald-400' :
              s === 'running'  ? 'bg-yellow-400 animate-pulse' :
              s === 'failed'   ? 'bg-red-500' :
              'bg-gray-700'
            }`} />
            <div>
              <span className="text-sm text-gray-300">{STAGE_LABELS[stage] || stage}</span>
              {msg && s === 'running' && (
                <p className="text-xs text-gray-500 leading-tight">{msg}</p>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
