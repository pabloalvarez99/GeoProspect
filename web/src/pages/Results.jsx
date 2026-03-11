import { useRef, useState, lazy, Suspense } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchJob, retryJob, deleteJob } from '../api/jobs'
import { apiFetch, API_BASE } from '../api/client'
import { downloadFile } from '../utils/download'
import ProgressStream from '../components/ProgressStream'
import MapViewer from '../components/MapViewer'
import TargetTable from '../components/TargetTable'
import Spinner from '../components/Spinner'

const AIChatPanel   = lazy(() => import('../components/AIChatPanel'))
const AIReportPanel = lazy(() => import('../components/AIReportPanel'))

function FailedView({ error, onNew, onRetry }) {
  const [showDetails, setShowDetails] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const firstLine = error?.split('\n')[0] || 'Error desconocido'
  const isCancelled = error === 'Cancelled by user'
  const hasStack = !isCancelled && error?.includes('\n')

  const handleRetry = async () => {
    setRetrying(true)
    try { await onRetry() } finally { setRetrying(false) }
  }

  return (
    <div className="m-auto max-w-md p-8 text-center">
      <div className={`w-16 h-16 mx-auto mb-4 rounded-2xl flex items-center justify-center text-3xl ${
        isCancelled ? 'bg-gray-800' : 'bg-red-950'
      }`}>
        {isCancelled ? '🛑' : '⚠️'}
      </div>
      <p className="font-semibold text-base text-gray-200">
        {isCancelled ? 'Análisis cancelado' : 'El análisis falló'}
      </p>
      {!isCancelled && (
        <p className="text-sm text-red-400 mt-2 font-mono bg-red-950/30 border border-red-900/40 rounded-lg px-4 py-2.5">
          {firstLine}
        </p>
      )}
      {hasStack && (
        <button
          onClick={() => setShowDetails(v => !v)}
          className="text-xs text-gray-600 hover:text-gray-400 mt-2 transition"
        >
          {showDetails ? '▲ Ocultar traza' : '▼ Ver traza completa'}
        </button>
      )}
      {showDetails && (
        <pre className="mt-2 text-left text-xs text-gray-600 bg-gray-900 border border-gray-800 rounded-lg p-3 overflow-auto max-h-48 whitespace-pre-wrap">
          {error}
        </pre>
      )}
      <div className="flex gap-3 justify-center mt-6">
        {!isCancelled && (
          <button
            onClick={handleRetry}
            disabled={retrying}
            className="text-sm bg-gray-800 hover:bg-gray-700 border border-gray-700 disabled:opacity-50 px-4 py-2 rounded-xl transition"
          >
            {retrying ? 'Reintentando…' : '↺ Reintentar'}
          </button>
        )}
        <button
          onClick={onNew}
          className="text-sm bg-emerald-700 hover:bg-emerald-600 px-4 py-2 rounded-xl transition"
        >
          Nuevo análisis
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
  const [mobileTab, setMobileTab] = useState('map')

  const [dlOpen, setDlOpen] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [showChat, setShowChat] = useState(false)
  const [showReport, setShowReport] = useState(false)

  const handleCancel = async () => {
    setCancelling(true)
    try { await deleteJob(id) } catch { /* ignore */ }
    refetch()
    setCancelling(false)
  }

  const { data: job, isLoading, isError, refetch } = useQuery({
    queryKey: ['job', id],
    queryFn: () => fetchJob(id),
    retry: false,
    refetchOnWindowFocus: false,
    refetchInterval: (query) => {
      const s = query.state.data?.status
      return s === 'complete' || s === 'failed' ? false : 3000
    },
  })

  const { data: quality } = useQuery({
    queryKey: ['quality', id],
    queryFn: () => apiFetch(`/jobs/${id}/quality`).catch(() => null),
    retry: false,
    throwOnError: false,
    staleTime: Infinity,
    enabled: job?.status === 'complete',
  })

  const { data: aiStatus } = useQuery({
    queryKey: ['aiStatus', id],
    queryFn: () => apiFetch(`/jobs/${id}/ai/status`).catch(() => null),
    retry: false,
    throwOnError: false,
    staleTime: 60_000,
    enabled: job?.status === 'complete',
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
    <div className="min-h-screen flex flex-col safe-area-top">
      <header className="flex items-center justify-between px-3 py-3 bg-gray-900 border-b border-gray-800">
        <div className="flex items-center gap-3 min-w-0">
          <button
            onClick={() => nav('/dashboard')}
            className="text-gray-500 hover:text-white shrink-0 transition flex items-center gap-1"
            aria-label="Volver al panel"
          >
            ←
          </button>
          <div className="min-w-0">
            <h1 className="font-semibold text-sm truncate">{job.name}</h1>
          </div>
          <span className={`text-xs px-2 py-0.5 rounded-full font-medium shrink-0 ${
            job.status === 'complete' ? 'bg-emerald-900 text-emerald-300' :
            job.status === 'failed'   ? 'bg-red-900 text-red-300' :
            'bg-yellow-900/60 text-yellow-300'
          }`}>
            {STATUS_LABEL[job.status] ?? job.status}
          </span>
        </div>
        <div className="flex items-center gap-3">
          {isRunning && (
            <button
              onClick={handleCancel}
              disabled={cancelling}
              className="text-sm text-red-400 hover:text-red-300 disabled:opacity-40 transition"
            >
              {cancelling ? 'Cancelando…' : '✕ Cancelar'}
            </button>
          )}
          {quality && (
            <div className="hidden sm:flex items-center gap-2 text-xs text-gray-400">
              {quality.cloud_coverage_pct != null && (
                <span title="Cobertura de nubes estimada" className={`px-2 py-0.5 rounded ${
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
              {/* Download dropdown */}
              <div className="relative">
                <button
                  onClick={() => setDlOpen(v => !v)}
                  className="text-sm bg-gray-800 hover:bg-gray-700 border border-gray-700 px-3 py-1.5 rounded-lg transition flex items-center gap-1"
                  title="Descargar resultados"
                >
                  ↓ <span className="hidden sm:inline">Descargar</span>
                </button>
                {dlOpen && (
                  <>
                    {/* Backdrop */}
                    <div className="fixed inset-0 z-10" onClick={() => setDlOpen(false)} />
                    <div className="absolute right-0 top-full mt-1 z-20 bg-gray-900 border border-gray-700 rounded-xl shadow-xl min-w-[160px] py-1 text-sm">
                      <button
                        className="w-full text-left px-4 py-2 hover:bg-gray-800 transition flex items-center gap-2"
                        onClick={() => {
                          setDlOpen(false)
                          downloadFile(`${API_BASE}/jobs/${id}/download/report.pdf`, `${job.name}_report.pdf`)
                        }}
                      >
                        📄 Informe PDF
                      </button>
                      <button
                        className="w-full text-left px-4 py-2 hover:bg-gray-800 transition flex items-center gap-2"
                        onClick={() => {
                          setDlOpen(false)
                          downloadFile(`${API_BASE}/jobs/${id}/download/excel`, `${job.name}_targets.zip`)
                        }}
                      >
                        📊 Excel (.zip)
                      </button>
                      <button
                        className="w-full text-left px-4 py-2 hover:bg-gray-800 transition flex items-center gap-2"
                        onClick={() => {
                          setDlOpen(false)
                          downloadFile(`${API_BASE}/jobs/${id}/download/qgis`, `${job.name}_qgis.zip`)
                        }}
                      >
                        🗺 QGIS (.zip)
                      </button>
                    </div>
                  </>
                )}
              </div>
              {aiStatus?.available ? (
                <>
                  <button
                    onClick={() => setShowReport(true)}
                    className="text-sm text-purple-400 hover:text-purple-300 transition hidden sm:block"
                    title="Generar informe geológico con IA"
                  >
                    📄 Informe IA
                  </button>
                  <button
                    onClick={() => setShowChat(v => !v)}
                    className={`text-sm transition hidden sm:block ${showChat ? 'text-emerald-300' : 'text-emerald-400 hover:text-emerald-300'}`}
                    title="Asistente geológico IA"
                  >
                    🤖 Chat IA
                  </button>
                </>
              ) : aiStatus && !aiStatus.available ? (
                <span className="text-xs text-gray-600 hidden sm:block" title="ANTHROPIC_API_KEY no configurada">
                  IA no disponible
                </span>
              ) : null}
              <button onClick={() => nav(`/compare/${id}`)} className="text-sm text-gray-400 hover:text-white transition">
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
          <div className="flex flex-col flex-1 overflow-hidden">
            {/* Mobile tab bar — hidden on sm+ */}
            <div className="flex sm:hidden border-b border-gray-800 bg-gray-900 flex-shrink-0">
              <button
                onClick={() => setMobileTab('map')}
                className={`flex-1 py-2 text-sm font-medium transition ${
                  mobileTab === 'map'
                    ? 'text-emerald-400 border-b-2 border-emerald-400'
                    : 'text-gray-500 hover:text-gray-300'
                }`}
              >
                🗺 Mapa
              </button>
              <button
                onClick={() => setMobileTab('targets')}
                className={`flex-1 py-2 text-sm font-medium transition ${
                  mobileTab === 'targets'
                    ? 'text-emerald-400 border-b-2 border-emerald-400'
                    : 'text-gray-500 hover:text-gray-300'
                }`}
              >
                📍 Objetivos
              </button>
            </div>

            {/* Desktop: side-by-side. Mobile: show active tab only */}
            <div className="flex flex-1 overflow-hidden">
              <div className={`${mobileTab === 'map' ? 'flex' : 'hidden'} sm:flex flex-1 min-w-0`}>
                <MapViewer jobId={id} bbox={job.bbox} onMapReady={(fn) => { flyToRef.current = fn }} />
              </div>
              <div className={`${mobileTab === 'targets' ? 'flex' : 'hidden'} sm:flex flex-col overflow-hidden`}>
                <TargetTable jobId={id} onTargetClick={(lon, lat) => {
                  flyToRef.current?.(lon, lat)
                  setMobileTab('map')
                }} />
              </div>
              {/* AI Chat side panel — desktop only, slides in */}
              {showChat && (
                <Suspense fallback={null}>
                  <AIChatPanel jobId={id} onClose={() => setShowChat(false)} />
                </Suspense>
              )}
            </div>
          </div>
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

      {/* AI Report modal */}
      {showReport && (
        <Suspense fallback={null}>
          <AIReportPanel jobId={id} jobName={job.name} onClose={() => setShowReport(false)} />
        </Suspense>
      )}
    </div>
  )
}
