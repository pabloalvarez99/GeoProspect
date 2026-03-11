import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { deleteJob } from '../api/jobs'

const STAGE_PROGRESS = {
  pending: 2, queued: 5, downloading: 18, preprocessing: 35,
  spectral: 52, structural: 67, prospectivity: 80, ranking: 92,
  complete: 100, failed: 100,
}

const STATUS_LABEL = {
  queued: 'En Cola', downloading: 'Descargando', preprocessing: 'Preprocesando',
  spectral: 'Espectral', structural: 'Estructural', prospectivity: 'Prospectividad',
  ranking: 'Ranking', complete: 'Completo', failed: 'Fallido',
}

const STATUS_STYLE = {
  complete:      { dot: 'bg-emerald-500', text: 'text-emerald-400', bar: 'bg-emerald-500' },
  failed:        { dot: 'bg-red-500',     text: 'text-red-400',     bar: 'bg-red-500'     },
  queued:        { dot: 'bg-yellow-500 animate-pulse', text: 'text-yellow-400', bar: 'bg-yellow-500' },
  downloading:   { dot: 'bg-blue-400 animate-pulse',  text: 'text-blue-400',   bar: 'bg-blue-400'   },
  preprocessing: { dot: 'bg-blue-400 animate-pulse',  text: 'text-blue-400',   bar: 'bg-blue-400'   },
  spectral:      { dot: 'bg-amber-400 animate-pulse', text: 'text-amber-400',  bar: 'bg-amber-400'  },
  structural:    { dot: 'bg-amber-400 animate-pulse', text: 'text-amber-400',  bar: 'bg-amber-400'  },
  prospectivity: { dot: 'bg-orange-400 animate-pulse',text: 'text-orange-400', bar: 'bg-orange-400' },
  ranking:       { dot: 'bg-orange-400 animate-pulse',text: 'text-orange-400', bar: 'bg-orange-400' },
  pending:       { dot: 'bg-gray-500',                text: 'text-gray-400',   bar: 'bg-gray-600'   },
}

const MONTHS_ES = ['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
function fmtDate(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getDate()} ${MONTHS_ES[d.getMonth()]} ${d.getFullYear()}`
}

export default function JobCard({ job }) {
  const nav = useNavigate()
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState(false)

  const { mutate: remove, isPending } = useMutation({
    mutationFn: () => deleteJob(job.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })

  const style = STATUS_STYLE[job.status] || STATUS_STYLE.pending
  const progress = STAGE_PROGRESS[job.status] ?? 0
  const isRunning = !['complete', 'failed'].includes(job.status)

  return (
    <div
      onClick={() => nav(`/results/${job.id}`)}
      className="group bg-gray-900 rounded-xl cursor-pointer border border-gray-800 hover:border-gray-600 transition-all overflow-hidden"
    >
      {/* Progress bar — always visible, shows 100% when complete */}
      <div className="h-0.5 bg-gray-800">
        <div
          className={`h-0.5 ${style.bar} transition-all duration-700`}
          style={{ width: `${progress}%` }}
        />
      </div>

      <div className="p-4">
        <div className="flex items-start justify-between gap-2 mb-2">
          <h3 className="font-semibold text-sm leading-snug truncate">{job.name}</h3>
          <div className="flex items-center gap-2 flex-shrink-0">
            {/* Status badge */}
            <div className="flex items-center gap-1.5">
              <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${style.dot}`} />
              <span className={`text-xs ${style.text}`}>
                {STATUS_LABEL[job.status] || job.status}
              </span>
            </div>
            {/* Delete button */}
            {!confirm ? (
              <button
                onClick={e => { e.stopPropagation(); setConfirm(true) }}
                className="text-gray-700 hover:text-red-400 text-xs leading-none transition opacity-0 group-hover:opacity-100"
                title="Eliminar análisis"
                aria-label="Eliminar análisis"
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
                >✕</button>
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-gray-500 flex-wrap">
          <span>{fmtDate(job.created_at)}</span>
          {job.bbox && !job.tile && (
            <span className="font-mono">
              {job.bbox[0].toFixed(1)}°, {job.bbox[1].toFixed(1)}°
            </span>
          )}
        </div>

        {/* Running stage label */}
        {isRunning && (
          <div className="mt-2 flex items-center gap-2">
            <div className="flex-1 bg-gray-800 rounded-full h-1">
              <div
                className={`${style.bar} h-1 rounded-full transition-all duration-700`}
                style={{ width: `${progress}%` }}
              />
            </div>
            <span className="text-xs text-gray-500 w-8 text-right">{progress}%</span>
          </div>
        )}

        {job.error && job.error !== 'Cancelled by user' && (
          <p className="text-red-400 text-xs mt-2 truncate" title={job.error}>{job.error}</p>
        )}
      </div>
    </div>
  )
}
