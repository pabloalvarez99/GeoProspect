import React, { useState, useRef, useEffect } from 'react'
import { API_BASE, authHeaders } from '../api/client'

/**
 * Contextual AI chat panel for geological interpretation of job results.
 * Streams responses from Claude via the /api/jobs/{id}/chat endpoint.
 */
export default function AIChatPanel({ jobId, onClose }) {
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: '¡Hola! Soy tu asistente de exploración geológica, especializado en la franja metalogénica de Coquimbo.\n\nTengo acceso completo a los resultados de este análisis: targets identificados, scores de prospectividad, índices espectrales (Óxido de Fe, Arcilla-Mineral, NDVI) y densidad de lineamientos estructurales.\n\nUsa las consultas frecuentes de abajo o escribe cualquier pregunta sobre los resultados.',
    },
  ])
  const [input, setInput] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const bottomRef = useRef(null)
  const inputRef = useRef(null)
  const abortRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    inputRef.current?.focus()
    return () => abortRef.current?.abort()
  }, [])

  const sendMessage = async (overrideText) => {
    const text = (overrideText ?? input).trim()
    if (!text || isStreaming) return

    const userMsg = { role: 'user', content: text }
    const allMessages = [...messages, userMsg]
    setMessages(allMessages)
    if (!overrideText) setInput('')
    setIsStreaming(true)

    // Add empty assistant placeholder for streaming
    setMessages(prev => [...prev, { role: 'assistant', content: '' }])

    abortRef.current = new AbortController()

    try {
      const res = await fetch(`${API_BASE}/jobs/${jobId}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          // Send full conversation minus the empty placeholder
          messages: allMessages.map(m => ({ role: m.role, content: m.content })),
        }),
        signal: abortRef.current.signal,
      })

      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        setMessages(prev => {
          const updated = [...prev]
          updated[updated.length - 1] = {
            role: 'assistant',
            content: `⚠️ Error: ${err.detail || res.statusText}`,
          }
          return updated
        })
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
          if (raw === '[DONE]') break
          try {
            const { text, error } = JSON.parse(raw)
            if (error) {
              setMessages(prev => {
                const updated = [...prev]
                updated[updated.length - 1] = {
                  role: 'assistant',
                  content: `⚠️ ${error}`,
                }
                return updated
              })
              break
            }
            if (text) {
              setMessages(prev => {
                const updated = [...prev]
                updated[updated.length - 1] = {
                  ...updated[updated.length - 1],
                  content: updated[updated.length - 1].content + text,
                }
                return updated
              })
            }
          } catch { /* ignore parse errors */ }
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        setMessages(prev => {
          const updated = [...prev]
          updated[updated.length - 1] = {
            role: 'assistant',
            content: '⚠️ Error de conexión. Verifica que el servidor esté activo.',
          }
          return updated
        })
      }
    } finally {
      setIsStreaming(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  const clearChat = () => {
    abortRef.current?.abort()
    setMessages([{
      role: 'assistant',
      content: 'Conversación reiniciada. ¿En qué puedo ayudarte?',
    }])
    setIsStreaming(false)
  }

  const QUICK_PROMPTS = [
    { label: '🎯 Target prioritario', text: '¿Cuál es el target más prometedor? Justifica con los scores e índices espectrales.' },
    { label: '⛏ Tipo de depósito', text: '¿Qué estilo de mineralización sugieren las firmas espectrales? Considera el contexto de Coquimbo (IOCG, skarn, pórfido Cu-Au).' },
    { label: '🗺 Plan de terreno', text: 'Basado en los targets, ¿qué tipo de trabajo de terreno recomendarías como siguiente paso?' },
    { label: '📋 Informe ejecutivo', text: 'Redacta un resumen ejecutivo de los resultados para presentar a la gerencia. Incluye conclusiones y recomendaciones.' },
  ]

  return (
    <div className="w-96 bg-gray-900 border-l border-gray-800 flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-gray-800 shrink-0">
        <div className="flex items-center gap-2">
          <span className="text-base">🤖</span>
          <div>
            <h3 className="text-sm font-semibold">Asistente Geológico IA</h3>
            <p className="text-xs text-gray-500">Powered by Claude</p>
          </div>
        </div>
        <div className="flex gap-2">
          <button
            onClick={clearChat}
            className="text-xs text-gray-500 hover:text-gray-300 transition"
            title="Limpiar conversación"
          >
            ↺
          </button>
          <button
            onClick={onClose}
            className="text-gray-500 hover:text-white transition text-lg leading-none"
          >
            ×
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm leading-relaxed whitespace-pre-wrap ${
                msg.role === 'user'
                  ? 'bg-emerald-700 text-white rounded-br-sm'
                  : 'bg-gray-800 text-gray-100 rounded-bl-sm'
              }`}
            >
              {msg.content}
              {msg.role === 'assistant' && isStreaming && i === messages.length - 1 && (
                <span className="inline-flex gap-0.5 ml-1 align-middle">
                  <span className="animate-bounce w-1 h-1 bg-gray-400 rounded-full" style={{ animationDelay: '0ms' }} />
                  <span className="animate-bounce w-1 h-1 bg-gray-400 rounded-full" style={{ animationDelay: '150ms' }} />
                  <span className="animate-bounce w-1 h-1 bg-gray-400 rounded-full" style={{ animationDelay: '300ms' }} />
                </span>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Quick prompts (show only at start) */}
      {messages.length <= 1 && (
        <div className="px-4 py-2 border-t border-gray-800 space-y-1 shrink-0">
          <p className="text-xs text-gray-600 mb-1.5">Consultas frecuentes:</p>
          {QUICK_PROMPTS.map((p, i) => (
            <button
              key={i}
              onClick={() => sendMessage(p.text)}
              className="w-full text-left text-xs bg-gray-800 hover:bg-gray-700 text-gray-300 rounded-lg px-3 py-2 transition"
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="px-4 py-3 border-t border-gray-800 shrink-0">
        <div className="flex gap-2 items-end">
          <textarea
            ref={inputRef}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Pregunta sobre los resultados…"
            rows={1}
            disabled={isStreaming}
            className="flex-1 bg-gray-800 text-sm rounded-xl px-3 py-2 resize-none outline-none focus:ring-1 focus:ring-emerald-600 disabled:opacity-50 max-h-28 overflow-y-auto"
            style={{ lineHeight: '1.5' }}
          />
          <button
            onClick={sendMessage}
            disabled={isStreaming || !input.trim()}
            className="bg-emerald-700 hover:bg-emerald-600 disabled:opacity-40 rounded-xl p-2 transition shrink-0"
            title="Enviar (Enter)"
          >
            <svg className="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
            </svg>
          </button>
        </div>
        <p className="text-xs text-gray-700 mt-1.5 text-center">Enter para enviar · Shift+Enter nueva línea</p>
      </div>
    </div>
  )
}
