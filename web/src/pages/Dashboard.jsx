import { lazy, Suspense, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import { useAuth } from '../context/AuthContext'
import JobCard from '../components/JobCard'
import Spinner from '../components/Spinner'

// Lazy-load wizard — defers the 1 MB maplibre-gl chunk until "Nuevo Análisis" is clicked
const NewAnalysisWizard = lazy(() => import('../components/NewAnalysisWizard'))

export default function Dashboard() {
  const [showWizard, setShowWizard] = useState(false)
  const { logout } = useAuth()
  const { data: jobs = [], isLoading, refetch } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
    // Only poll while there are active jobs — saves battery on mobile
    refetchInterval: (query) => {
      const data = query.state.data ?? []
      const hasActive = data.some(j => !['complete', 'failed'].includes(j.status))
      return hasActive ? 5000 : false
    },
  })

  const stats = {
    total: jobs.length,
    complete: jobs.filter(j => j.status === 'complete').length,
    running: jobs.filter(j => !['complete', 'failed'].includes(j.status)).length,
    failed: jobs.filter(j => j.status === 'failed').length,
  }

  // Sort: in-progress first, then complete (newest first), then failed
  const sorted = [...jobs].sort((a, b) => {
    const rank = s => s === 'complete' ? 1 : s === 'failed' ? 3 : 0
    return rank(a.status) - rank(b.status)
  })

  return (
    <div className="min-h-screen flex flex-col safe-area-top">
      {/* Header */}
      <header className="px-6 py-4 bg-gray-900 border-b border-gray-800 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-xl">⛏</span>
          <div>
            <h1 className="text-lg font-bold text-emerald-400 leading-tight">GeoProspect</h1>
            <p className="text-xs text-gray-600 leading-tight">Plataforma de Prospección Minera</p>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <button
            onClick={() => setShowWizard(true)}
            className="bg-emerald-600 hover:bg-emerald-500 px-4 py-2 rounded-lg font-semibold transition text-sm"
          >
            + Nuevo Análisis
          </button>
          <button onClick={logout} className="text-gray-500 hover:text-white text-xs transition">
            Cerrar sesión
          </button>
        </div>
      </header>

      <div className="flex-1 p-6 max-w-3xl mx-auto w-full">
        {/* Stats bar */}
        {jobs.length > 0 && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
            {[
              { label: 'Total', value: stats.total, cls: 'text-gray-300' },
              { label: 'Completados', value: stats.complete, cls: 'text-emerald-400' },
              { label: 'En proceso', value: stats.running, cls: 'text-yellow-400' },
              { label: 'Fallidos', value: stats.failed, cls: 'text-red-400' },
            ].map(s => (
              <div key={s.label} className="bg-gray-900 border border-gray-800 rounded-xl p-3 text-center min-w-[120px]">
                <p className={`text-2xl font-bold ${s.cls}`}>{s.value}</p>
                <p className="text-xs text-gray-600 mt-0.5">{s.label}</p>
              </div>
            ))}
          </div>
        )}

        {isLoading ? (
          <div className="flex justify-center mt-20">
            <Spinner />
          </div>
        ) : jobs.length === 0 ? (
          <div className="text-center py-20 text-gray-500">
            <div className="text-5xl mb-4">🗺</div>
            <p className="text-lg font-medium text-gray-400">Sin análisis aún</p>
            <p className="text-sm mt-2 text-gray-600">Inicia un nuevo análisis para detectar zonas de interés minero</p>
            <button
              onClick={() => setShowWizard(true)}
              className="mt-6 bg-emerald-700 hover:bg-emerald-600 text-white px-6 py-2.5 rounded-xl text-sm font-semibold transition"
            >
              + Crear primer análisis
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {sorted.map(job => <JobCard key={job.id} job={job} />)}
          </div>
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
