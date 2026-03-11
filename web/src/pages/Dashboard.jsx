import { lazy, Suspense, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import { useAuth } from '../context/AuthContext'
import JobCard from '../components/JobCard'
import Spinner from '../components/Spinner'

// Lazy-load wizard — defers the 1 MB maplibre-gl chunk until "Nuevo Análisis" is clicked
const NewAnalysisWizard = lazy(() => import('../components/NewAnalysisWizard'))

const STATS = [
  { key: 'total',    label: 'Total',       icon: '📋', cls: 'text-gray-200' },
  { key: 'complete', label: 'Completados', icon: '✓',  cls: 'text-emerald-400' },
  { key: 'running',  label: 'En proceso',  icon: '⟳',  cls: 'text-amber-400' },
  { key: 'failed',   label: 'Fallidos',    icon: '✕',  cls: 'text-red-400' },
]

export default function Dashboard() {
  const [showWizard, setShowWizard] = useState(false)
  const { logout } = useAuth()
  const { data: jobs = [], isLoading, refetch } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
    refetchOnWindowFocus: false,
    refetchInterval: (query) => {
      const data = query.state.data ?? []
      const hasActive = data.some(j => !['complete', 'failed'].includes(j.status))
      return hasActive ? 5000 : false
    },
  })

  const stats = {
    total:    jobs.length,
    complete: jobs.filter(j => j.status === 'complete').length,
    running:  jobs.filter(j => !['complete', 'failed'].includes(j.status)).length,
    failed:   jobs.filter(j => j.status === 'failed').length,
  }

  const sorted = [...jobs].sort((a, b) => {
    const rank = s => s === 'complete' ? 1 : s === 'failed' ? 3 : 0
    return rank(a.status) - rank(b.status)
  })

  return (
    <div className="min-h-screen flex flex-col safe-area-top bg-gray-950">
      {/* Header */}
      <header className="px-6 py-4 bg-gray-900 border-b border-gray-800 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-emerald-600 rounded-lg flex items-center justify-center text-base leading-none">
            ⛏
          </div>
          <div>
            <h1 className="text-base font-bold text-white leading-tight">GeoProspect</h1>
            <p className="text-xs text-gray-500 leading-tight">Prospección Mineral Satelital</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setShowWizard(true)}
            className="bg-emerald-600 hover:bg-emerald-500 active:bg-emerald-700 px-4 py-2 rounded-lg font-semibold transition text-sm flex items-center gap-1.5"
          >
            <span className="text-base leading-none">+</span>
            <span>Nuevo Análisis</span>
          </button>
          <button onClick={logout} className="text-gray-500 hover:text-gray-300 text-xs transition">
            Salir
          </button>
        </div>
      </header>

      <div className="flex-1 p-4 sm:p-6 max-w-5xl mx-auto w-full">
        {/* Stats row */}
        {jobs.length > 0 && (
          <div className="grid grid-cols-4 gap-3 mb-6">
            {STATS.map(s => (
              <div key={s.key} className="bg-gray-900 border border-gray-800 rounded-xl p-3 text-center">
                <div className={`text-xl font-bold ${s.cls}`}>{stats[s.key]}</div>
                <div className="text-xs text-gray-600 mt-0.5">{s.label}</div>
              </div>
            ))}
          </div>
        )}

        {isLoading ? (
          <div className="flex justify-center mt-20">
            <Spinner />
          </div>
        ) : jobs.length === 0 ? (
          <div className="text-center py-24">
            <div className="w-16 h-16 bg-gray-900 rounded-2xl flex items-center justify-center text-3xl mx-auto mb-4 border border-gray-800">
              🗺
            </div>
            <p className="text-base font-semibold text-gray-300">Sin análisis aún</p>
            <p className="text-sm mt-2 text-gray-600 max-w-xs mx-auto">
              Detecta zonas de interés minero a partir de imágenes satelitales
            </p>
            <button
              onClick={() => setShowWizard(true)}
              className="mt-6 bg-emerald-600 hover:bg-emerald-500 text-white px-6 py-2.5 rounded-xl text-sm font-semibold transition"
            >
              Crear primer análisis
            </button>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wide">
                Análisis Recientes
              </h2>
              <span className="text-xs text-gray-600">{jobs.length} total</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {sorted.map(job => <JobCard key={job.id} job={job} />)}
            </div>
          </>
        )}
      </div>

      {showWizard && (
        <Suspense fallback={null}>
          <NewAnalysisWizard
            onClose={() => setShowWizard(false)}
            onCreated={() => { setShowWizard(false); refetch() }}
          />
        </Suspense>
      )}
    </div>
  )
}
