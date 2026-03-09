import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Results from './pages/Results'
import Compare from './pages/Compare'
import ErrorBoundary from './components/ErrorBoundary'
import { useAndroidBack } from './hooks/useAndroidBack'

function ProtectedRoute({ children }) {
  const { token } = useAuth()
  return token ? children : <Navigate to="/login" replace />
}

export default function App() {
  useAndroidBack()

  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<ErrorBoundary><Login /></ErrorBoundary>} />
        <Route path="/dashboard" element={<ProtectedRoute><ErrorBoundary><Dashboard /></ErrorBoundary></ProtectedRoute>} />
        <Route path="/results/:id" element={<ProtectedRoute><ErrorBoundary><Results /></ErrorBoundary></ProtectedRoute>} />
        <Route path="/compare/:id1/:id2" element={<ProtectedRoute><ErrorBoundary><Compare /></ErrorBoundary></ProtectedRoute>} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AuthProvider>
  )
}
