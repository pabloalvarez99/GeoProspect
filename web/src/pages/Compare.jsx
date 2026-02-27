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
  const { id1, id2: urlId2 } = useParams()
  const nav = useNavigate()
  const [layer1, setLayer1] = useState('prospectivity')
  const [layer2, setLayer2] = useState('prospectivity')
  const [selectedId2, setSelectedId2] = useState(urlId2 || '')

  const { data: jobs = [] } = useQuery({
    queryKey: ['jobs'],
    queryFn: fetchJobs,
  })

  const otherJobs = jobs.filter(j => j.status === 'complete' && j.id !== id1)
  const activeId2 = selectedId2 || (urlId2 && urlId2.length > 10 ? urlId2 : '')

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center justify-between p-3 bg-gray-900 border-b border-gray-800 gap-3 flex-wrap">
        <button onClick={() => nav(-1)} className="text-gray-400 hover:text-white text-sm">←</button>
        <h1 className="font-bold text-sm">Comparar</h1>

        <div className="flex gap-3 items-center flex-1 justify-center flex-wrap">
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">Capa A:</span>
            <select value={layer1} onChange={e => setLayer1(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">Comparar con:</span>
            <select value={selectedId2} onChange={e => setSelectedId2(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              <option value="">— seleccionar análisis —</option>
              {otherJobs.map(j => (
                <option key={j.id} value={j.id}>{j.name}</option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">Capa B:</span>
            <select value={layer2} onChange={e => setLayer2(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l.value} value={l.value}>{l.label}</option>)}
            </select>
          </div>
        </div>

        <div className="w-4" />
      </header>

      {activeId2
        ? <SplitMap jobId1={id1} jobId2={activeId2} layer1={layer1} layer2={layer2} />
        : (
          <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
            {otherJobs.length === 0
              ? 'Sin otros análisis completados para comparar.'
              : 'Selecciona un segundo análisis para comparar.'}
          </div>
        )
      }
    </div>
  )
}
