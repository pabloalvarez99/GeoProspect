import { useRef, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchJob, retryJob } from '../api/jobs'
import { apiFetch } from '../api/client'
import ProgressStream from '../components/ProgressStream'
import MapViewer from '../components/MapViewer'
import TargetTable from '../components/TargetTable'
import AIChatPanel from '../components/AIChatPanel'
import AIReportPanel from '../components/AIReportPanel'
import Spinner from '../components/Spinner'

function FailedView({ error, onNew, onRetry }) {
  const [showDetails, setShowDetails] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const firstLine = error?.split('\n')[0] || 'Unknown error'
  const isCancelled = error === 'Cancelled by user'

  const handleRetry = async () => {
    setRetrying(true)
    try { await onRetry() } finally { setRetrying(false) }
  }

  return (
    <div className="m-auto max-w-lg p-8 text-center">
      <div className="text-4xl mb-4">{isCancelled ? '🛑' : '⚠️'}</div>
      <p className="font-semibold text-lg text-red-400">
        {isCancelled ? 'Análisis cancelado' : 'Pipeline falló'}
      </p>
      {!isCancelled && (
        <p className="text-sm text-gray-400 mt-2 font-mono bg-gray-800 rounded px-3 py-2">
          {firstLine}
        </p>
      )}
      {!isCancelled && error && error.includes('\n') && (
        <button
          onClick={() => setShowDetails(v => !v)}
          className="text-xs text-gray-500 hover:text-gray-300 mt-2 transition"
        >
          {showDetails ? '▲ Ocultar detalles' : '▼ Ver detalles'}
        </button>
      )}
      {showDetails && (
        <pre className="mt-2 text-left text-xs text-gray-500 bg-gray-900 rounded p-3 overflow-auto max-h-48 whitespace-pre-wrap">
          {error}
        </pre>
      )}
      <div className="flex gap-3 justify-center mt-6">
        <button
          onClick={handleRetry}
          disabled={retrying}
          className="text-sm bg-blue-700 hover:bg-blue-600 disabled:opacity-50 px-4 py-2 rounded-lg transition"
        >
          {retrying ? 'Reintentando…' : '↺ Reintentar'}
        </button>
        <button
          onClick={onNew}
          className="text-sm bg-emerald-700 hover:bg-emerald-600 px-4 py-2 rounded-lg transition"
        >
          ← Nuevo Análisis
        </button>
      </div>
    </div>
  )
}

const STATUS_LABEL = {
  queued: 'En Cola', downloading: 'Descargando', preprocessing: 'Preprocesando',
  spectral: 'Espectral', structural: 'Estructural', prospectivity: 'Prospectividad',
  ranking: 'Ranking', complete: 'Completo', failed: 'Fallido',
}

export default function Results() {
  const { id } = useParams()
  const nav = useNavigate()
  const flyToRef = useRef(null)
  const [showAI, setShowAI] = useState(false)
  const [showReport, setShowReport] = useState(false)
  const { data: job, isLoading, isError, refetch } = useQuery({
    queryKey: ['job', id],
    queryFn: () => fetchJob(id),
    retry: false,
    refetchInterval: (data) =>
      data?.status === 'complete' || data?.status === 'failed' ? false : 3000,
  })
  const isComplete = job?.status === 'complete'
  const { data: aiStatus } = useQuery({
    queryKey: ['ai-status', id],
    queryFn: () => apiFetch(`/jobs/${id}/ai/status`),
    retry: false,
    enabled: isComplete,
  })
  const { data: quality } = useQuery({
    queryKey: ['quality', id],
    queryFn: () => apiFetch(`/jobs/${id}/quality`),
    retry: false,
    enabled: isComplete,
  })

  if (isLoading) return (
    <div className="flex items-center justify-center h-screen">
      <Spinner />
    </div>
  )

  if (isError || !job) return (
    <div className="flex items-center justify-center h-screen text-red-400">
      <div className="text-center">
        <p className="font-semibold">Análisis no encontrado</p>
        <p className="text-sm text-gray-500 mt-1">Este análisis puede haber sido eliminado.</p>
        <button onClick={() => nav('/dashboard')} className="mt-4 text-sm text-emerald-400 hover:text-emerald-300">
          ← Volver al Panel
        </button>
      </div>
    </div>
  )

  const isRunning = !['complete', 'failed'].includes(job.status)

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center justify-between p-4 bg-gray-900 border-b border-gray-800">
        <div className="flex items-center gap-3 min-w-0">
          <button onClick={() => nav('/dashboard')} className="text-gray-400 hover:text-white shrink-0">← Panel</button>
          <div className="min-w-0">
            <h1 className="font-bold truncate">{job.name}</h1>
            {(job.tile || job.date) && (
              <p className="text-xs text-gray-500 font-mono mt-0.5">
                {[job.tile, job.date].filter(Boolean).join(' · ')}
              </p>
            )}
          </div>
          <span className={`text-xs px-2 py-0.5 rounded-full text-white shrink-0 ${
            job.status === 'complete' ? 'bg-emerald-600' :
            job.status === 'failed' ? 'bg-red-600' :
            'bg-yellow-600'
          }`}>
            {STATUS_LABEL[job.status] ?? job.status}
          </span>
        </div>
        <div className="flex items-center gap-3">
          {quality && (
            <div className="flex items-center gap-2 text-xs text-gray-400">
              {quality.cloud_coverage_pct != null && (
                <span title="Estimated cloud coverage" className={`px-2 py-0.5 rounded ${
                  quality.cloud_coverage_pct > 30 ? 'bg-red-900/60 text-red-300' :
                  quality.cloud_coverage_pct > 10 ? 'bg-yellow-900/60 text-yellow-300' :
                  'bg-emerald-900/60 text-emerald-300'
                }`}>
                  ☁ {quality.cloud_coverage_pct}%
                </span>
              )}
              {quality.target_count != null && (
                <span className="text-gray-500">{quality.target_count} objetivos</span>
              )}
            </div>
          )}
          {job.status === 'complete' && (
            <>
              {aiStatus && !aiStatus.available && (
                <span className="text-xs text-amber-400 bg-amber-900/40 px-2 py-1 rounded-lg" title={aiStatus.message}>
                  ⚠ IA no configurada
                </span>
              )}
              <button
                onClick={() => setShowReport(true)}
                disabled={aiStatus && !aiStatus.available}
                className="text-sm px-3 py-1.5 rounded-lg bg-gray-800 text-gray-300 hover:bg-gray-700 transition flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed"
                title={aiStatus?.available ? "Generar informe geológico completo con IA" : (aiStatus?.message ?? "Cargando...")}
              >
                📄 Informe IA
              </button>
              <button
                onClick={() => setShowAI(v => !v)}
                disabled={aiStatus && !aiStatus.available}
                className={`text-sm px-3 py-1.5 rounded-lg transition flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed ${
                  showAI
                    ? 'bg-emerald-700 text-white'
                    : 'bg-gray-800 text-gray-300 hover:bg-gray-700'
                }`}
                title={aiStatus?.available ? "Asistente Geológico IA" : (aiStatus?.message ?? "Cargando...")}
              >
                🤖 Asistente IA
              </button>
              <button onClick={() => nav(`/compare/${id}/`)} className="text-sm text-emerald-400 hover:text-emerald-300">
                Comparar →
              </button>
            </>
          )}
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {isRunning ? (
          <div className="m-auto w-80">
            <ProgressStream jobId={id} jobStatus={job.status} onComplete={refetch} />
          </div>
        ) : job.status === 'complete' ? (
          <>
            <MapViewer jobId={id} bbox={job.bbox} onMapReady={(fn) => { flyToRef.current = fn }} />
            <TargetTable jobId={id} onTargetClick={(lon, lat) => flyToRef.current?.(lon, lat)} />
            {showAI && (
              <AIChatPanel jobId={id} onClose={() => setShowAI(false)} />
            )}
            {showReport && (
              <AIReportPanel jobId={id} jobName={job.name} onClose={() => setShowReport(false)} />
            )}
          </>
        ) : (
          <FailedView
            error={job.error}
            onNew={() => nav('/dashboard')}
            onRetry={async () => {
              const newJob = await retryJob(id)
              nav(`/results/${newJob.id}`)
            }}
          />
        )}
      </div>
    </div>
  )
}
