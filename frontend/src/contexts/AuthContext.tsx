import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, onAccessTokenChange, refreshSession, setAccessToken } from '../services/api'
import type { TokenResponse, User } from '../types/api'

interface AuthContextValue {
  user: User | null
  /** False until the initial refresh attempt has finished. */
  ready: boolean
  signIn: (email: string, password: string) => Promise<User>
  signUp: (input: {
    email: string
    password: string
    full_name: string
    role: 'patient' | 'caregiver'
    locale: 'en' | 'bn'
    phone?: string
  }) => Promise<User>
  signOut: () => Promise<void>
  refreshProfile: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)

  // A 401 anywhere in the app clears the token; mirror that here.
  useEffect(
    () =>
      onAccessTokenChange((token) => {
        if (token === null) setUser(null)
      }),
    [],
  )

  // Restore the session from the HttpOnly refresh cookie on first load.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const token = await refreshSession()
        if (token) {
          const me = await api.get<User>('/api/v1/auth/me')
          if (!cancelled) setUser(me)
        }
      } catch {
        if (!cancelled) setUser(null)
      } finally {
        if (!cancelled) setReady(true)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const signIn = useCallback(async (email: string, password: string) => {
    const result = await api.post<TokenResponse>('/api/v1/auth/login', { email, password })
    setAccessToken(result.access_token)
    setUser(result.user)
    return result.user
  }, [])

  const signUp = useCallback(
    async (input: {
      email: string
      password: string
      full_name: string
      role: 'patient' | 'caregiver'
      locale: 'en' | 'bn'
      phone?: string
    }) => {
      const result = await api.post<TokenResponse>('/api/v1/auth/register', input)
      setAccessToken(result.access_token)
      setUser(result.user)
      return result.user
    },
    [],
  )

  const signOut = useCallback(async () => {
    try {
      await api.post('/api/v1/auth/logout')
    } catch {
      /* the local session is cleared regardless */
    }
    setAccessToken(null)
    setUser(null)
  }, [])

  const refreshProfile = useCallback(async () => {
    try {
      const me = await api.get<User>('/api/v1/auth/me')
      setUser(me)
    } catch {
      setUser(null)
    }
  }, [])

  const value = useMemo(
    () => ({ user, ready, signIn, signUp, signOut, refreshProfile }),
    [user, ready, signIn, signUp, signOut, refreshProfile],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
