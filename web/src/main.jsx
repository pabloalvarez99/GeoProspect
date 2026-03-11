import React, { useState } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider, QueryCache } from '@tanstack/react-query'
import App from './App'
import { ToastProvider, useToast } from './components/Toast'
import './index.css'

function AppWithQuery() {
  const toast = useToast()
  const [queryClient] = useState(() => new QueryClient({
    queryCache: new QueryCache({
      // Suppress expected errors for queries that handle their own 404s silently.
      // 'quality' queries use .catch(() => null) but this provides a second layer.
      onError: (error, query) => {
        const key = query.queryKey[0]
        if (key === 'quality') return
        toast(error.message || 'Error inesperado')
      },
    }),
  }))
  return (
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <AppWithQuery />
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
)
