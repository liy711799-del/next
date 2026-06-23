import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'

import {
  clearAuthSession,
  getAuthToken,
  msUntilProactiveRefresh,
  onSessionExpired,
  onTokensUpdated,
  parseTokenFields,
  persistTokens,
  type TokenPair,
} from '@/api/authSession'
import {
  api,
  establishSessionUser,
  extractLoginTokens,
  type AuthUser,
} from '@/api/client'
import { proactiveRefreshIfNeeded } from '@/api/httpClient'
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
  /** 统一写入登录态：同步双 Token、localStorage 与 React state，避免 SSE 无 token。 */
  setSession: (token: string, user: AuthUser, tokens?: Partial<TokenPair>) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function redirectToLogin(): void {
  if (typeof window === 'undefined') return
  const path = window.location.pathname
  if (path.startsWith('/login')) return
  window.location.assign('/login')
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [token, setToken] = useState<string | null>(getAuthToken())
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const refreshTimerRef = useRef<number | null>(null)

  const clearRefreshTimer = useCallback(() => {
    if (refreshTimerRef.current !== null) {
      window.clearTimeout(refreshTimerRef.current)
      refreshTimerRef.current = null
    }
  }, [])

  const scheduleProactiveRefresh = useCallback(() => {
    clearRefreshTimer()
    const delay = msUntilProactiveRefresh()
    if (delay === null || !getAuthToken()) return
    const waitMs = Math.max(delay, 0)
    refreshTimerRef.current = window.setTimeout(() => {
      void proactiveRefreshIfNeeded()
    }, waitMs)
  }, [clearRefreshTimer])

  const setSession = useCallback((nextToken: string, nextUser: AuthUser, tokens?: Partial<TokenPair>) => {
    persistTokens({
      accessToken: nextToken,
      refreshToken: tokens?.refreshToken ?? null,
      expiresIn: tokens?.expiresIn ?? null,
    })
    setToken(nextToken)
    setUser(nextUser)
    scheduleProactiveRefresh()
  }, [scheduleProactiveRefresh])

  const bootstrap = useCallback(async () => {
    const existing = getAuthToken()
    if (!existing) {
      try {
        const res = await tracedFetch(
          '/api/auth/auto-login',
          undefined,
          { source: 'AuthProvider.bootstrap', skipStatuses: [404] },
        )
        if (res.ok) {
          const data = await res.json() as Record<string, unknown> & { user: AuthUser }
          const parsed = parseTokenFields(data)
          if (parsed) {
            setSession(parsed.accessToken, data.user, parsed)
            setLoading(false)
            return
          }
        }
      } catch {
        /* dev auto-login unavailable */
      }
      setLoading(false)
      return
    }
    try {
      const me = await establishSessionUser(existing)
      setSession(existing, me)
    } catch {
      clearAuthSession()
      setToken(null)
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [setSession])

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  useEffect(() => {
    const unsubExpired = onSessionExpired(() => {
      clearRefreshTimer()
      setToken(null)
      setUser(null)
      setError(null)
      redirectToLogin()
    })
    const unsubTokens = onTokensUpdated((accessToken) => {
      setToken(accessToken)
      scheduleProactiveRefresh()
    })
    return () => {
      unsubExpired()
      unsubTokens()
    }
  }, [clearRefreshTimer, scheduleProactiveRefresh])

  useEffect(() => {
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        void proactiveRefreshIfNeeded()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  useEffect(() => {
    if (token) scheduleProactiveRefresh()
    else clearRefreshTimer()
    return clearRefreshTimer
  }, [token, scheduleProactiveRefresh, clearRefreshTimer])

  const login = useCallback(async (tenantId: string, username: string, password: string) => {
    setLoading(true)
    setError(null)
    try {
      const res = await api.login(tenantId, username, password)
      const tokens = extractLoginTokens(res)
      persistTokens(tokens)
      const me = await establishSessionUser(tokens.accessToken, tokens)
      setSession(tokens.accessToken, me, tokens)
      setStoredTenantId(tenantId)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'login_failed')
      clearAuthSession()
      setToken(null)
      setUser(null)
      throw e
    } finally {
      setLoading(false)
    }
  }, [setSession])

  const logout = useCallback(() => {
    clearRefreshTimer()
    clearAuthSession()
    setToken(null)
    setUser(null)
    setError(null)
  }, [clearRefreshTimer])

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
