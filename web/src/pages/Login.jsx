import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '../api/client'
import { useAuth } from '../context/AuthContext'

export default function Login() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const { saveToken } = useAuth()
  const nav = useNavigate()

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const { access_token } = await login(username, password)
      saveToken(access_token)
      nav('/dashboard')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950">
      {/* Background subtle grid pattern */}
      <div className="absolute inset-0 opacity-5 pointer-events-none"
        style={{ backgroundImage: 'radial-gradient(circle, #34d399 1px, transparent 1px)', backgroundSize: '32px 32px' }} />

      <form onSubmit={handleSubmit} className="relative bg-gray-900 border border-gray-800 p-8 rounded-2xl w-88 space-y-5 shadow-2xl" style={{ width: '22rem' }}>
        {/* Logo */}
        <div className="text-center mb-2">
          <div className="text-4xl mb-3">⛏</div>
          <h1 className="text-2xl font-bold text-emerald-400">GeoProspect</h1>
          <p className="text-xs text-gray-600 mt-1">Plataforma de Prospección Minera · Región de Coquimbo</p>
        </div>

        {error && (
          <div className="bg-red-900/40 border border-red-800 rounded-lg px-3 py-2">
            <p className="text-red-400 text-sm">{error}</p>
          </div>
        )}

        <div className="space-y-3">
          <input
            className="w-full bg-gray-800 border border-gray-700 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600 placeholder:text-gray-600"
            placeholder="Usuario" value={username} autoComplete="username"
            onChange={e => setUsername(e.target.value)} required
          />
          <input
            type="password"
            className="w-full bg-gray-800 border border-gray-700 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600 placeholder:text-gray-600"
            placeholder="Contraseña" value={password} autoComplete="current-password"
            onChange={e => setPassword(e.target.value)} required
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 rounded-xl py-2.5 font-semibold transition text-sm"
        >
          {loading ? 'Ingresando…' : 'Iniciar sesión'}
        </button>

        <p className="text-center text-xs text-gray-700">Compañía Minera San Gerónimo</p>
      </form>
    </div>
  )
}
