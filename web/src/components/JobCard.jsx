import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { deleteJob, jobImageUrl } from '../api/jobs'

const STATUS_COLOR = {
  pending:       'bg-gray-500',
  queued:        'bg-yellow-600 animate-pulse',
  downloading:   'bg-blue-500 animate-pulse',
  preprocessing: 'bg-blue-500 animate-pulse',
  spectral:      'bg-yellow-500 animate-pulse',
  structural:    'bg-yellow-500 animate-pulse',
  prospectivity: 'bg-orange-500 animate-pulse',
  ranking:       'bg-orange-500 animate-pulse',
  complete:      'bg-emerald-500',
  failed:        'bg-red-500',
}

const STATUS_LABEL = {
  queued:        'En Cola',
  downloading:   'Descargando',
  preprocessing: 'Preprocesando',
  spectral:      'Espectral',
  structural:    'Estructural',
  prospectivity: 'Prospectividad',
  ranking:       'Ranking',
  complete:      'Completo',
  failed:        'Fallido',
}

export default function JobCard({ job }) {
  const nav = useNavigate()
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState(false)
  const [imgVisible, setImgVisible] = useState(true)

  const { mutate: remove, isPending } = useMutation({
    mutationFn: () => deleteJob(job.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })

  return (
    <div
      onClick={() => nav(`/results/${job.id}`)}
      className={`bg-gray-900 rounded-xl overflow-hidden cursor-pointer hover:bg-gray-800 transition border border-gray-800 ${job.status === 'complete' ? '' : 'opacity-80'}`}
    >
      {imgVisible && (
        <img
          src={jobImageUrl(job.id)}
          alt=""
          onError={() => setImgVisible(false)}
          className="w-full h-28 object-cover"
        />
      )}
      <div className="flex items-center justify-between mb-2 px-4 pt-4">
        <h3 className="font-semibold truncate mr-2">{job.name}</h3>
        <div className="flex items-center gap-2 flex-shrink-0">
          <span className={`text-xs px-2 py-0.5 rounded-full text-white ${STATUS_COLOR[job.status] || 'bg-gray-500'}`}>
            {STATUS_LABEL[job.status] || job.status}
          </span>
          {!confirm ? (
            <button
              onClick={e => { e.stopPropagation(); setConfirm(true) }}
              className="text-gray-600 hover:text-red-400 text-sm leading-none transition"
              title="Delete job"
            >✕</button>
          ) : (
            <div className="flex gap-1" onClick={e => e.stopPropagation()}>
              <button
                onClick={() => remove()}
                disabled={isPending}
                className="text-xs bg-red-700 hover:bg-red-600 px-2 py-0.5 rounded transition"
              >Eliminar</button>
              <button
                onClick={() => setConfirm(false)}
                className="text-xs text-gray-400 hover:text-white px-1 transition"
              >Cancelar</button>
            </div>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2 mt-1 flex-wrap px-4 pb-4">
        <p className="text-gray-400 text-xs">{new Date(job.created_at).toLocaleDateString()}</p>
        {job.tile && (
          <span className="text-gray-500 text-xs font-mono">{job.tile}</span>
        )}
        {job.date && (
          <span className="text-gray-600 text-xs">{job.date}</span>
        )}
        {job.bbox && !job.tile && (
          <p className="text-gray-600 text-xs">
            [{job.bbox[0].toFixed(1)}°, {job.bbox[1].toFixed(1)}°]
          </p>
        )}
      </div>
      {job.error && job.error !== 'Cancelled by user' && (
        <p className="text-red-400 text-xs mt-1 truncate px-4 pb-3" title={job.error}>{job.error}</p>
      )}
    </div>
  )
}
