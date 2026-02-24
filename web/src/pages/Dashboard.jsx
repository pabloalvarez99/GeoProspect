import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import { useAuth } from '../context/AuthContext'
import JobCard from '../components/JobCard'
import NewAnalysisWizard from '../components/NewAnalysisWizard'

export default function Dashboard() {
  const [showWizard, setShowWizard] = useState(false)
  const { logout } = useAuth()
  const { data: jobs = [], refetch } = useQuery({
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
            + New Analysis
          </button>
          <button onClick={logout} className="text-gray-400 hover:text-white text-sm">
            Sign out
          </button>
        </div>
      </header>

      {jobs.length === 0 && (
        <p className="text-gray-500 text-center mt-20">
          No analyses yet. Click "New Analysis" to start.
        </p>
      )}

      <div className="grid gap-4 max-w-2xl mx-auto">
        {jobs.map(job => <JobCard key={job.id} job={job} />)}
      </div>

      {showWizard && (
        <NewAnalysisWizard
          onClose={() => setShowWizard(false)}
          onCreated={() => { setShowWizard(false); refetch() }}
        />
      )}
    </div>
  )
}
