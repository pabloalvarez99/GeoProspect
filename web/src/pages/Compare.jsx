import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import SplitMap from '../components/SplitMap'

const LAYERS = ['prospectivity', 'ndvi', 'iron_oxide', 'clay_mineral', 'hillshade', 'structural_density']

export default function Compare() {
  const { id1, id2 } = useParams()
  const nav = useNavigate()
  const [layer1, setLayer1] = useState('prospectivity')
  const [layer2, setLayer2] = useState('prospectivity')

  const hasSecond = id2 && id2.length > 10

  return (
    <div className="min-h-screen flex flex-col">
      <header className="flex items-center justify-between p-3 bg-gray-900 border-b border-gray-800 gap-4">
        <button onClick={() => nav(-1)} className="text-gray-400 hover:text-white text-sm">←</button>
        <h1 className="font-bold text-sm">Compare</h1>
        <div className="flex gap-4 flex-1 justify-center">
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">A:</span>
            <select value={layer1} onChange={e => setLayer1(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400">B:</span>
            <select value={layer2} onChange={e => setLayer2(e.target.value)}
              className="bg-gray-800 text-xs rounded px-2 py-1">
              {LAYERS.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          </div>
        </div>
        <div className="w-16" />
      </header>

      {hasSecond
        ? <SplitMap jobId1={id1} jobId2={id2} layer1={layer1} layer2={layer2} />
        : (
          <div className="flex-1 flex items-center justify-center text-gray-400 text-sm">
            Navigate here from two different results pages to compare.
          </div>
        )
      }
    </div>
  )
}
