import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

import { api, establishSessionUser, getAuthToken, setAuthToken, type AuthUser } from '@/api/client'
import { setStoredTenantId } from '@/utils/tenantStorage'
import { tracedFetch } from '@/utils/traceHttp'

type AuthContextValue = {
  user: AuthUser | null
  token: string | null
  loading: boolean
  error: string | null
  login: (tenantId: string, username: string, password: string) => Promise<void>
  logout: () => void
  setUser: (user: AuthUser | null) => void
  /** 统一写入登录态：同步内存/localStorage（setAuthToken）与 React state（token/user），避免漏写导致 SSE 无 token。 */
  setSession: (token: string, user: AuthUser) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [token, setToken] = useState<string | null>(getAuthToken())
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const setSession = useCallback((nextToken: string, nextUser: AuthUser) => {
    setAuthToken(nextToken)
    setToken(nextToken)
    setUser(nextUser)
  }, [])

  const bootstrap = useCallback(async () => {
    const existing = getAuthToken()
    if (!existing) {
      // Dev/desktop mode: try passwordless auto-login before showing login page.
      // In production (no dev_shim), this endpoint returns 404 and we fall through.
      try {
        const res = await tracedFetch(
          '/api/auth/auto-login',
          undefined,
          { source: 'AuthProvider.bootstrap', skipStatuses: [404] },
        )
        if (res.ok) {
          const data = await res.json() as { access_token: string; user: AuthUser }
          setSession(data.access_token, data.user)
          setLoading(false)
          return
        }
      } catch {}
      setLoading(false)
      return
    }
    try {
      const me = await establishSessionUser(existing)
      setSession(existing, me)
    } catch (e) {
      setAuthToken(null)
      setToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [setSession])

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  const login = useCallback(async (tenantId: string, username: string, password: string) => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.login(tenantId, username, password)
      const me = await establishSessionUser(res.access_token)
      setSession(res.access_token, me)
      setStoredTenantId(tenantId)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'login_failed')
      setAuthToken(null)
      setToken(null)
      setUser(null)
      throw e
    } finally {
      setLoading(false)
    }
  }, [setSession])

  const logout = useCallback(() => {
    setAuthToken(null)
    setToken(null)
    setUser(null)
    setError(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({ user, token, loading, error, login, logout, setUser, setSession }),
    [user, token, loading, error, login, logout, setSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('AuthProvider missing')
  return ctx
}
