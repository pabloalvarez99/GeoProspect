import React, { useState } from 'react'
import { API_BASE, authHeaders } from '../api/client'

/**
 * Modal panel that generates and displays a full geological prospecting report
 * using Claude Sonnet, streamed as Markdown text.
 */
export default function AIReportPanel({ jobId, jobName, onClose }) {
  const [status, setStatus] = useState('idle') // idle | streaming | done | error
  const [reportMd, setReportMd] = useState('')
  const abortRef = React.useRef(null)

  const generateReport = async () => {
    setStatus('streaming')
    setReportMd('')
    abortRef.current = new AbortController()

    try {
      const res = await fetch(`${API_BASE}/jobs/${jobId}/report`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        signal: abortRef.current.signal,
      })

      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        setReportMd(`⚠️ Error: ${err.detail || res.statusText}`)
        setStatus('error')
        return
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const raw = line.slice(6).trim()
          if (raw === '[DONE]') { setStatus('done'); break }
          try {
            const { text, error } = JSON.parse(raw)
            if (error) { setReportMd(prev => prev + `\n\n⚠️ ${error}`); setStatus('error'); break }
            if (text) setReportMd(prev => prev + text)
          } catch { /* ignore */ }
        }
      }
      setStatus(s => s === 'streaming' ? 'done' : s)
    } catch (err) {
      if (err.name !== 'AbortError') {
        setStatus('error')
        setReportMd('⚠️ Error de conexión. Verifica que el servidor esté activo.')
      }
    }
  }

  const downloadMd = () => {
    const blob = new Blob([reportMd], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `informe-geologico-${jobName.replace(/\s+/g, '-').toLowerCase()}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const downloadTxt = () => {
    const blob = new Blob([reportMd], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `informe-geologico-${jobName.replace(/\s+/g, '-').toLowerCase()}.txt`
    a.click()
    URL.revokeObjectURL(url)
  }

  // Simple markdown → styled text (headers, bold, bullets)
  const renderMd = (md) => {
    const lines = md.split('\n')
    return lines.map((line, i) => {
      if (line.startsWith('## ')) return <h2 key={i} className="text-base font-bold text-emerald-400 mt-5 mb-2">{line.slice(3)}</h2>
      if (line.startsWith('# ')) return <h1 key={i} className="text-lg font-bold text-white mt-4 mb-2">{line.slice(2)}</h1>
      if (line.startsWith('### ')) return <h3 key={i} className="text-sm font-semibold text-gray-300 mt-3 mb-1">{line.slice(4)}</h3>
      if (line.startsWith('- ') || line.startsWith('* ')) {
        return (
          <li key={i} className="text-sm text-gray-300 ml-4 list-disc my-0.5">
            {renderInline(line.slice(2))}
          </li>
        )
      }
      if (line.trim() === '') return <div key={i} className="h-2" />
      return <p key={i} className="text-sm text-gray-300 leading-relaxed my-0.5">{renderInline(line)}</p>
    })
  }

  const renderInline = (text) => {
    // Handle **bold**
    const parts = text.split(/(\*\*[^*]+\*\*)/)
    return parts.map((part, i) => {
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={i} className="text-white font-semibold">{part.slice(2, -2)}</strong>
      }
      return part
    })
  }

  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-gray-900 rounded-2xl w-full max-w-3xl max-h-[90vh] flex flex-col shadow-2xl border border-gray-700"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <div>
            <h2 className="font-bold text-lg flex items-center gap-2">
              <span>📄</span> Informe Geológico IA
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">{jobName} · Powered by Claude Sonnet</p>
          </div>
          <div className="flex items-center gap-3">
            {status === 'done' && (
              <>
                <button
                  onClick={downloadMd}
                  className="text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 px-3 py-1.5 rounded-lg transition flex items-center gap-1"
                >
                  ⬇ .md
                </button>
                <button
                  onClick={downloadTxt}
                  className="text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 px-3 py-1.5 rounded-lg transition flex items-center gap-1"
                >
                  ⬇ .txt
                </button>
              </>
            )}
            <button onClick={onClose} className="text-gray-500 hover:text-white text-xl leading-none">×</button>
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {status === 'idle' && (
            <div className="flex flex-col items-center justify-center h-48 gap-4">
              <div className="text-5xl">🗺</div>
              <p className="text-gray-400 text-sm text-center max-w-sm">
                Claude generará un informe técnico-geológico completo con interpretación de targets,
                hipótesis de mineralización y recomendaciones para la Región de Coquimbo.
              </p>
              <button
                onClick={generateReport}
                className="bg-emerald-700 hover:bg-emerald-600 text-white px-6 py-2.5 rounded-xl text-sm font-semibold transition"
              >
                🤖 Generar Informe
              </button>
            </div>
          )}

          {(status === 'streaming' || status === 'done' || status === 'error') && (
            <div className="prose-like">
              {renderMd(reportMd)}
              {status === 'streaming' && (
                <span className="inline-flex gap-0.5 ml-1 align-middle">
                  <span className="animate-bounce w-1.5 h-1.5 bg-emerald-400 rounded-full" style={{ animationDelay: '0ms' }} />
                  <span className="animate-bounce w-1.5 h-1.5 bg-emerald-400 rounded-full" style={{ animationDelay: '150ms' }} />
                  <span className="animate-bounce w-1.5 h-1.5 bg-emerald-400 rounded-full" style={{ animationDelay: '300ms' }} />
                </span>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        {status === 'done' && (
          <div className="px-6 py-3 border-t border-gray-800 flex items-center justify-between">
            <span className="text-xs text-gray-600">Informe generado con Claude Sonnet · Usa tu criterio profesional</span>
            <button
              onClick={generateReport}
              className="text-xs text-gray-500 hover:text-gray-300 transition"
            >
              ↺ Regenerar
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
