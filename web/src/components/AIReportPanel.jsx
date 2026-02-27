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

  /** Convert Markdown text to basic HTML string for PDF printing */
  const mdToHtml = (md) => {
    const lines = md.split('\n')
    const htmlLines = lines.map(line => {
      if (line.startsWith('## ')) return `<h2>${esc(line.slice(3))}</h2>`
      if (line.startsWith('# '))  return `<h1>${esc(line.slice(2))}</h1>`
      if (line.startsWith('### ')) return `<h3>${esc(line.slice(4))}</h3>`
      if (line.startsWith('- ') || line.startsWith('* '))
        return `<li>${inlineHtml(line.slice(2))}</li>`
      if (line.trim() === '') return '<br>'
      return `<p>${inlineHtml(line)}</p>`
    })
    return htmlLines.join('\n')
      .replace(/(<li>.*<\/li>\n?)+/g, m => `<ul>${m}</ul>`)
  }

  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

  const inlineHtml = (text) => {
    return esc(text).replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  }

  const printPdf = () => {
    const html = mdToHtml(reportMd)
    const date = new Date().toLocaleDateString('es-CL', { year: 'numeric', month: 'long', day: 'numeric' })
    const win = window.open('', '_blank', 'width=900,height=700')
    win.document.write(`<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Informe Geológico — ${esc(jobName)}</title>
  <style>
    @page { margin: 20mm 15mm; }
    body { font-family: Georgia, 'Times New Roman', serif; font-size: 11pt; color: #1a1a1a; line-height: 1.6; max-width: 800px; margin: 0 auto; }
    h1 { font-size: 18pt; color: #1a5c2a; border-bottom: 2px solid #1a5c2a; padding-bottom: 6px; margin-top: 0; }
    h2 { font-size: 13pt; color: #1a5c2a; margin-top: 24px; border-bottom: 1px solid #cce5d3; padding-bottom: 4px; }
    h3 { font-size: 11pt; font-weight: bold; color: #2d6a4f; margin-top: 16px; }
    p { margin: 6px 0; text-align: justify; }
    ul { margin: 6px 0; padding-left: 20px; }
    li { margin: 3px 0; }
    strong { color: #1a3a28; }
    .header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 24px; border-bottom: 3px solid #1a5c2a; padding-bottom: 12px; }
    .header-title { font-size: 22pt; font-weight: bold; color: #1a5c2a; }
    .header-meta { text-align: right; font-size: 9pt; color: #666; }
    .footer { margin-top: 32px; padding-top: 8px; border-top: 1px solid #ccc; font-size: 8pt; color: #888; text-align: center; }
    @media print { body { font-size: 10pt; } }
  </style>
</head>
<body>
  <div class="header">
    <div>
      <div class="header-title">GeoProspect</div>
      <div style="font-size:10pt;color:#444;margin-top:2px">Plataforma de Prospección Minera</div>
    </div>
    <div class="header-meta">
      Análisis: <strong>${esc(jobName)}</strong><br>
      Fecha: ${date}<br>
      Generado con Claude AI
    </div>
  </div>
  ${html}
  <div class="footer">Informe generado automáticamente por GeoProspect · Compañía Minera San Gerónimo · Distrito Talcuna-Tambillos, Región de Coquimbo</div>
</body>
</html>`)
    win.document.close()
    win.focus()
    setTimeout(() => { win.print(); win.close() }, 500)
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
                  onClick={printPdf}
                  className="text-xs bg-emerald-800 hover:bg-emerald-700 text-emerald-200 px-3 py-1.5 rounded-lg transition flex items-center gap-1"
                  title="Exportar como PDF (impresión del navegador)"
                >
                  🖨 PDF
                </button>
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
