import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import { useAuth } from '../context/AuthContext'
import JobCard from '../components/JobCard'
import NewAnalysisWizard from '../components/NewAnalysisWizard'
import Spinner from '../components/Spinner'

export default function Dashboard() {
  const [showWizard, setShowWizard] = useState(false)
  const { logout } = useAuth()
  const { data: jobs = [], isLoading, refetch } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
    refetchInterval: 5000,
  })

  return (
    <div className="min-h-screen p-6">
      <header className="flex items-center justify-between mb-8">
        <h1 className="text-2xl font-bold text-emerald-400">GeoProspect</h1>
        <div className="flex gap-3">
          <button
            onClick={() => setShowWizard(true)}
            className="bg-emerald-600 hover:bg-emerald-500 px-4 py-2 rounded-lg font-semibold transition text-sm"
          >
            + Nuevo Análisis
          </button>
          <button onClick={logout} className="text-gray-400 hover:text-white text-sm">
            Cerrar sesión
          </button>
        </div>
      </header>

      {isLoading ? (
        <div className="flex justify-center mt-20">
          <Spinner />
        </div>
      ) : jobs.length === 0 ? (
        <div className="text-center py-16 text-gray-500">
          <p className="text-lg">Sin análisis aún</p>
          <p className="text-sm mt-1">Haz clic en "+ Nuevo Análisis" para comenzar</p>
        </div>
      ) : (
        <div className="grid gap-4 max-w-2xl mx-auto">
          {jobs.map(job => <JobCard key={job.id} job={job} />)}
        </div>
      )}

      {showWizard && (
        <NewAnalysisWizard
          onClose={() => setShowWizard(false)}
          onCreated={() => { setShowWizard(false); refetch() }}
        />
      )}
    </div>
  )
}
