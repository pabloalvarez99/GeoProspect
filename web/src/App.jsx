import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import ErrorBoundary from './components/ErrorBoundary'
import Spinner from './components/Spinner'
import { useAndroidBack } from './hooks/useAndroidBack'

// Lazy-load map pages — defers the 1 MB maplibre-gl chunk until needed
const Results = lazy(() => import('./pages/Results'))
const Compare = lazy(() => import('./pages/Compare'))

function ProtectedRoute({ children }) {
  const { token } = useAuth()
  return token ? children : <Navigate to="/login" replace />
}

function MapFallback() {
  return (
    <div className="flex-1 flex items-center justify-center">
      <Spinner size="lg" />
    </div>
  )
}

export default function App() {
  useAndroidBack()

  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<ErrorBoundary><Login /></ErrorBoundary>} />
        <Route path="/dashboard" element={<ProtectedRoute><ErrorBoundary><Dashboard /></ErrorBoundary></ProtectedRoute>} />
        <Route path="/results/:id" element={
          <ProtectedRoute><ErrorBoundary>
            <Suspense fallback={<MapFallback />}><Results /></Suspense>
          </ErrorBoundary></ProtectedRoute>
        } />
        <Route path="/compare/:id1/:id2" element={
          <ProtectedRoute><ErrorBoundary>
            <Suspense fallback={<MapFallback />}><Compare /></Suspense>
          </ErrorBoundary></ProtectedRoute>
        } />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AuthProvider>
  )
}
