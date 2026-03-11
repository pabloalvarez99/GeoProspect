import { useState, createContext, useContext, useCallback } from 'react'

const ToastCtx = createContext(null)
export const useToast = () => useContext(ToastCtx)

const TYPE_STYLES = {
  error:   'bg-red-950 text-red-100 border-red-800',
  success: 'bg-emerald-950 text-emerald-100 border-emerald-800',
  info:    'bg-gray-800 text-gray-100 border-gray-700',
}

const TYPE_ICON = {
  error: '✕',
  success: '✓',
  info: 'ℹ',
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts(t => t.filter(x => x.id !== id))
  }, [])

  const show = useCallback((msg, type = 'error') => {
    const id = Date.now()
    setToasts(t => [...t, { id, msg, type }])
    setTimeout(() => dismiss(id), 4500)
  }, [dismiss])

  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div className="fixed bottom-4 left-1/2 -translate-x-1/2 sm:left-auto sm:right-4 sm:translate-x-0 flex flex-col gap-2 z-50 w-[90vw] sm:w-auto max-w-sm">
        {toasts.map(t => (
          <div
            key={t.id}
            className={`${TYPE_STYLES[t.type] ?? TYPE_STYLES.error} border px-4 py-3 rounded-xl text-sm shadow-xl flex items-start gap-3 animate-[fadeInUp_0.2s_ease-out]`}
          >
            <span className="text-xs opacity-60 mt-0.5 shrink-0">{TYPE_ICON[t.type]}</span>
            <span className="flex-1">{t.msg}</span>
            <button
              onClick={() => dismiss(t.id)}
              className="text-xs opacity-40 hover:opacity-80 transition shrink-0 mt-0.5"
              aria-label="Cerrar"
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
