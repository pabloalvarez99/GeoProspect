const BASE = (import.meta.env.VITE_API_URL ?? '') + '/api'

export const API_BASE = BASE

export function getToken() {
  return localStorage.getItem('gp_token')
}

export function authHeaders() {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}

export async function apiFetch(path, options = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...authHeaders(), ...options.headers },
    })
  } catch {
    throw new Error('Sin conexión — verifica tu red e intenta nuevamente')
  }
  if (!res.ok) {
    if (res.status === 401) {
      // Token expired — clear auth and redirect to login
      localStorage.removeItem('gp_token')
      window.location.href = '/login'
    }
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    const detail = err.detail
    const msg = Array.isArray(detail)
      ? detail.map(e => e.msg || JSON.stringify(e)).join('; ')
      : detail || res.statusText
    throw new Error(msg)
  }
  if (res.status === 204 || res.headers.get('content-length') === '0') return null
  return res.json()
}

export async function login(username, password) {
  const body = new URLSearchParams({ username, password })
  let res
  try {
    res = await fetch(`${BASE}/auth/login`, { method: 'POST', body })
  } catch {
    throw new Error('Sin conexión — verifica tu red e intenta nuevamente')
  }
  if (!res.ok) throw new Error('Credenciales incorrectas')
  return res.json()
}

export const fetchConfig = () => apiFetch('/config')
