import { createContext, useContext, useState } from 'react'
import { getToken } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(getToken)

  function saveToken(t) {
    localStorage.setItem('gp_token', t)
    setToken(t)
  }

  function logout() {
    localStorage.removeItem('gp_token')
    setToken(null)
  }

  return (
    <AuthContext.Provider value={{ token, saveToken, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
