import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchJobs } from '../api/jobs'
import SplitMap from '../components/SplitMap'

const LAYERS = [
  { value: 'prospectivity',     label: 'Prospectividad' },
  { value: 'ndvi',              label: 'NDVI' },
  { value: 'iron_oxide',        label: 'Óxido de Hierro' },
  { value: 'clay_mineral',      label: 'Arcilla' },
  { value: 'hillshade',         label: 'Relieve' },
  { value: 'structural_density',label: 'Dens. Estructural' },
]

export default function Compare() {
  const { id1 } = useParams()
  const nav = useNavigate()
  const [layer1, setLayer1] = useState('prospectivity')
  const [layer2, setLayer2] = useState('prospectivity')
  const [selectedId2, setSelectedId2] = useState('')

  const { data: jobs = [] } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
  })

  const otherJobs = jobs.filter(j => j.status === 'complete' && j.id !== id1)
  const job1 = jobs.find(j => j.id === id1)
  const job2 = jobs.find(j => j.id === selectedId2)

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center gap-3 px-3 py-2.5 bg-gray-900 border-b border-gray-800 flex-wrap">
        <button
          onClick={() => nav(-1)}
          className="text-gray-500 hover:text-white transition shrink-0"
          aria-label="Volver"
        >
          ←
        </button>

        {/* Analysis A */}
        <div className="flex items-center gap-2 bg-gray-800 rounded-lg px-3 py-1.5">
          <span className="text-xs text-gray-500 shrink-0">A</span>
          <span className="text-xs text-gray-300 max-w-[120px] truncate">{job1?.name ?? '—'}</span>
          <select
            value={layer1}
            onChange={e => setLayer1(e.target.value)}
            className="bg-gray-700 text-xs rounded px-2 py-0.5 text-gray-200 border-none outline-none"
          >
            {LAYERS.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}
          </select>
        </div>

        <span className="text-gray-600 text-xs hidden sm:block">vs</span>

        {/* Analysis B selector + layer */}
        <div className="flex items-center gap-2 bg-gray-800 rounded-lg px-3 py-1.5">
          <span className="text-xs text-gray-500 shrink-0">B</span>
          <select
            value={selectedId2}
            onChange={e => setSelectedId2(e.target.value)}
            className="bg-gray-700 text-xs rounded px-2 py-0.5 text-gray-200 border-none outline-none max-w-[140px]"
          >
            <option value="">— elegir análisis —</option>
            {otherJobs.map(j => (
              <option key={j.id} value={j.id}>{j.name}</option>
            ))}
          </select>
          {selectedId2 && (
            <select
              value={layer2}
              onChange={e => setLayer2(e.target.value)}
              className="bg-gray-700 text-xs rounded px-2 py-0.5 text-gray-200 border-none outline-none"
            >
              {LAYERS.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          )}
        </div>
      </header>

      {selectedId2
        ? <SplitMap jobId1={id1} jobId2={selectedId2} layer1={layer1} layer2={layer2} />
        : (
          <div className="flex-1 flex flex-col items-center justify-center text-center gap-3 p-6">
            <div className="text-4xl">⚖</div>
            <p className="text-gray-300 font-medium">Comparar análisis</p>
            <p className="text-sm text-gray-500 max-w-xs">
              {otherJobs.length === 0
                ? 'Completa al menos dos análisis para poder compararlos.'
                : 'Selecciona un segundo análisis para visualizar ambos mapas en paralelo.'}
            </p>
          </div>
        )
      }
    </div>
  )
}
