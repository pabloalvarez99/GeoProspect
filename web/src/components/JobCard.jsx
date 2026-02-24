import { useNavigate } from 'react-router-dom'

const STATUS_COLOR = {
  pending: 'bg-gray-500',
  downloading: 'bg-blue-500 animate-pulse',
  preprocessing: 'bg-blue-500 animate-pulse',
  spectral: 'bg-yellow-500 animate-pulse',
  structural: 'bg-yellow-500 animate-pulse',
  prospectivity: 'bg-orange-500 animate-pulse',
  ranking: 'bg-orange-500 animate-pulse',
  complete: 'bg-emerald-500',
  failed: 'bg-red-500',
}

export default function JobCard({ job }) {
  const nav = useNavigate()
  return (
    <div
      onClick={() => nav(`/results/${job.id}`)}
      className={`bg-gray-900 rounded-xl p-4 cursor-pointer hover:bg-gray-800 transition border border-gray-800 ${job.status === 'complete' ? '' : 'opacity-80'}`}
    >
      <div className="flex items-center justify-between mb-2">
        <h3 className="font-semibold">{job.name}</h3>
        <span className={`text-xs px-2 py-0.5 rounded-full text-white ${STATUS_COLOR[job.status] || 'bg-gray-500'}`}>
          {job.status}
        </span>
      </div>
      <p className="text-gray-400 text-xs">{new Date(job.created_at).toLocaleString()}</p>
      {job.error && <p className="text-red-400 text-xs mt-1">{job.error}</p>}
    </div>
  )
}
