import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { fetchMe, login as apiLogin, setAccessToken, setUnauthorizedHandler, type User } from '../lib/api'
import { clearToken, loadToken, saveToken } from './session'

interface AuthState {
  user: User | null
  /** true mientras se valida un token guardado al abrir la app. */
  checking: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [checking, setChecking] = useState(() => loadToken() !== null)

  const logout = useCallback(() => {
    clearToken()
    setAccessToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    const saved = loadToken()
    if (saved) {
      setAccessToken(saved)
      fetchMe()
        .then(setUser)
        .catch(logout)
        .finally(() => setChecking(false))
    }
    return () => setUnauthorizedHandler(null)
  }, [logout])

  const login = useCallback(async (email: string, password: string) => {
    const result = await apiLogin(email, password)
    saveToken(result.access_token)
    setAccessToken(result.access_token)
    setUser(result.user)
  }, [])

  const value = useMemo(() => ({ user, checking, login, logout }), [user, checking, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth tiene que usarse dentro de AuthProvider')
  return ctx
}
