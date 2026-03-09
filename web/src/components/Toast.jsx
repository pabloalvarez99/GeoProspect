import { useState, createContext, useContext, useCallback } from 'react'

const ToastCtx = createContext(null)
export const useToast = () => useContext(ToastCtx)

const TYPE_STYLES = {
  error:   'bg-red-900 text-red-100 border-red-700',
  success: 'bg-emerald-900 text-emerald-100 border-emerald-700',
  info:    'bg-gray-800 text-gray-100 border-gray-600',
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const show = useCallback((msg, type = 'error') => {
    const id = Date.now()
    setToasts(t => [...t, { id, msg, type }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 4000)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {/* bottom-center on mobile, bottom-right on sm+ */}
      <div className="fixed bottom-4 left-1/2 -translate-x-1/2 sm:left-auto sm:right-4 sm:translate-x-0 flex flex-col gap-2 z-50 w-[90vw] sm:w-auto max-w-sm">
        {toasts.map(t => (
          <div key={t.id} className={`${TYPE_STYLES[t.type] ?? TYPE_STYLES.error} border px-4 py-3 rounded-xl text-sm shadow-lg`}>
            {t.msg}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}
