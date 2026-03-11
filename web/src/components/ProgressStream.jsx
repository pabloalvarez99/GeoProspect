import { useEffect, useState, useRef } from 'react'
import { getToken, API_BASE } from '../api/client'

const STAGES = ['downloading', 'preprocessing', 'spectral', 'structural', 'prospectivity', 'ranking']

const STAGE_META = {
  downloading:   { label: 'Descargando imagen',       icon: '⬇' },
  preprocessing: { label: 'Preprocesando bandas',      icon: '⚙' },
  spectral:      { label: 'Índices espectrales',        icon: '🔬' },
  structural:    { label: 'Análisis estructural',       icon: '📐' },
  prospectivity: { label: 'Mapa de prospectividad',    icon: '🗺' },
  ranking:       { label: 'Clasificando objetivos',    icon: '🏆' },
}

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

function useElapsedTimer(running) {
  const [elapsed, setElapsed] = useState(0)
  const startRef = useRef(Date.now())

  useEffect(() => {
    if (!running) return
    startRef.current = Date.now()
    const id = setInterval(() => {
      setElapsed(Math.floor((Date.now() - startRef.current) / 1000))
    }, 1000)
    return () => clearInterval(id)
  }, [running])

  const m = Math.floor(elapsed / 60)
  const s = elapsed % 60
  return m > 0
    ? `${m}m ${String(s).padStart(2, '0')}s`
    : `${elapsed}s`
}

export default function ProgressStream({ jobId, jobStatus, onComplete }) {
  const [events, setEvents] = useState(() => statesFromJobStatus(jobStatus))
  const [messages, setMessages] = useState({})
  const [queued, setQueued] = useState(false)

  const isRunning = !['complete', 'failed'].includes(jobStatus)
  const elapsedStr = useElapsedTimer(isRunning)

  // Keep stages in sync with polled job.status (handles SSE drops)
  useEffect(() => {
    setEvents(prev => {
      const derived = statesFromJobStatus(jobStatus)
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
        retryDelay = 3000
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
          retryDelay = Math.min(retryDelay * 2, 60000)
        }
      }
    }

    connect()
    return () => { closed = true; es?.close(); clearTimeout(retryTimeout) }
  }, [jobId])

  const completedCount = STAGES.filter(s => events[s] === 'complete').length
  const totalProgress = Math.round((completedCount / STAGES.length) * 100)

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
      {/* Top progress bar */}
      <div className="h-1 bg-gray-800">
        <div
          className="h-1 bg-emerald-500 transition-all duration-700"
          style={{ width: `${totalProgress}%` }}
        />
      </div>

      <div className="p-5">
        {/* Header */}
        <div className="flex items-center justify-between mb-5">
          <div>
            <h3 className="font-semibold text-sm text-white">Procesando análisis</h3>
            {queued ? (
              <p className="text-xs text-yellow-400 mt-0.5">En cola — esperando capacidad</p>
            ) : (
              <p className="text-xs text-gray-500 mt-0.5">{completedCount} de {STAGES.length} etapas</p>
            )}
          </div>
          {isRunning && (
            <span className="text-xs font-mono text-gray-500 bg-gray-800 px-2 py-1 rounded-lg">
              {elapsedStr}
            </span>
          )}
        </div>

        {/* Timeline */}
        <div className="space-y-0">
          {STAGES.map((stage, i) => {
            const s = events[stage]
            const isComplete = s === 'complete'
            const isActive   = s === 'running'
            const isFailed   = s === 'failed'
            const isPending  = !s
            const meta = STAGE_META[stage]
            const msg  = messages[stage]
            const isLast = i === STAGES.length - 1

            return (
              <div key={stage} className="flex gap-3">
                {/* Icon + connector */}
                <div className="flex flex-col items-center">
                  <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs flex-shrink-0 transition-all ${
                    isComplete ? 'bg-emerald-600 text-white' :
                    isActive   ? 'bg-yellow-500/20 border-2 border-yellow-400 text-yellow-400' :
                    isFailed   ? 'bg-red-900/50 border border-red-600 text-red-400' :
                                 'bg-gray-800 border border-gray-700 text-gray-600'
                  }`}>
                    {isComplete ? '✓' :
                     isFailed   ? '✕' :
                     isActive   ? <span className="animate-pulse">{meta.icon}</span> :
                                  meta.icon}
                  </div>
                  {!isLast && (
                    <div className={`w-px flex-1 my-1 ${
                      isComplete ? 'bg-emerald-700' : 'bg-gray-800'
                    }`} style={{ minHeight: '16px' }} />
                  )}
                </div>

                {/* Label */}
                <div className={`pb-4 pt-1 flex-1 min-w-0 ${isLast ? '' : ''}`}>
                  <p className={`text-sm leading-snug ${
                    isComplete ? 'text-gray-400' :
                    isActive   ? 'text-white font-medium' :
                    isFailed   ? 'text-red-400' :
                                 'text-gray-600'
                  }`}>
                    {meta.label}
                    {isActive && (
                      <span className="ml-2 inline-block w-1.5 h-1.5 rounded-full bg-yellow-400 animate-pulse align-middle" />
                    )}
                  </p>
                  {msg && isActive && (
                    <p className="text-xs text-gray-500 mt-0.5 truncate">{msg}</p>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        <p className="text-xs text-gray-700 text-center mt-2">
          Tiempo estimado: 5–15 minutos
        </p>
      </div>
    </div>
  )
}
