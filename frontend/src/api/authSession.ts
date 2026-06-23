export const ACCESS_TOKEN_KEY = 'atoms:token'
export const REFRESH_TOKEN_KEY = 'atoms:refresh_token'
export const EXPIRES_AT_KEY = 'atoms:token_expires_at'

/** 默认 access token 有效期（秒），登录响应未带 expiresIn 时使用 */
export const DEFAULT_EXPIRES_IN_S = 3600

/** 主动续期：在过期前多少毫秒触发 refresh */
export const PROACTIVE_REFRESH_LEAD_MS = 60_000

export type TokenPair = {
  accessToken: string
  refreshToken?: string | null
  expiresIn?: number | null
}

let _accessToken: string | null = null
let _refreshToken: string | null = null
let _expiresAt: number | null = null

const sessionExpiredHandlers = new Set<() => void>()
const tokensUpdatedHandlers = new Set<(accessToken: string) => void>()

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStorage(key: string, value: string | null): void {
  try {
    if (value) localStorage.setItem(key, value)
    else localStorage.removeItem(key)
  } catch {
    /* ignore quota / private mode */
  }
}

/** best-effort 清理可能存在的 auth cookie */
function clearAuthCookies(): void {
  if (typeof document === 'undefined') return
  const cookieNames = ['accessToken', 'refreshToken', 'token', 'atoms_token', 'atoms_refresh_token']
  for (const name of cookieNames) {
    document.cookie = `${name}=; Max-Age=0; path=/`
  }
}

export function getAuthToken(): string | null {
  if (_accessToken) return _accessToken
  const stored = readStorage(ACCESS_TOKEN_KEY)
  _accessToken = stored
  return stored
}

export function getRefreshToken(): string | null {
  if (_refreshToken) return _refreshToken
  const stored = readStorage(REFRESH_TOKEN_KEY)
  _refreshToken = stored
  return stored
}

export function getExpiresAt(): number | null {
  if (_expiresAt !== null) return _expiresAt
  const raw = readStorage(EXPIRES_AT_KEY)
  if (!raw) return null
  const parsed = Number(raw)
  _expiresAt = Number.isFinite(parsed) ? parsed : null
  return _expiresAt
}

export function persistTokens(tokens: TokenPair): void {
  const { accessToken, refreshToken, expiresIn } = tokens
  _accessToken = accessToken
  writeStorage(ACCESS_TOKEN_KEY, accessToken)

  if (refreshToken) {
    _refreshToken = refreshToken
    writeStorage(REFRESH_TOKEN_KEY, refreshToken)
  }

  const ttlSec = typeof expiresIn === 'number' && expiresIn > 0 ? expiresIn : DEFAULT_EXPIRES_IN_S
  _expiresAt = Date.now() + ttlSec * 1000
  writeStorage(EXPIRES_AT_KEY, String(_expiresAt))

  for (const handler of tokensUpdatedHandlers) {
    handler(accessToken)
  }
}

/** 仅更新 access token（refresh 响应可能不轮换 refresh token） */
export function persistAccessToken(accessToken: string, expiresIn?: number | null): void {
  persistTokens({
    accessToken,
    refreshToken: getRefreshToken(),
    expiresIn,
  })
}

export function setAuthToken(token: string | null): void {
  if (token) {
    persistTokens({ accessToken: token })
  } else {
    clearAuthSession()
  }
}

export function clearAuthSession(): void {
  _accessToken = null
  _refreshToken = null
  _expiresAt = null
  writeStorage(ACCESS_TOKEN_KEY, null)
  writeStorage(REFRESH_TOKEN_KEY, null)
  writeStorage(EXPIRES_AT_KEY, null)
  clearAuthCookies()
}

export function onSessionExpired(handler: () => void): () => void {
  sessionExpiredHandlers.add(handler)
  return () => sessionExpiredHandlers.delete(handler)
}

export function onTokensUpdated(handler: (accessToken: string) => void): () => void {
  tokensUpdatedHandlers.add(handler)
  return () => tokensUpdatedHandlers.delete(handler)
}

export function notifySessionExpired(): void {
  clearAuthSession()
  for (const handler of sessionExpiredHandlers) {
    handler()
  }
}

/** 从登录 / refresh 响应中提取 token 字段（兼容 snake_case 与 camelCase） */
export function parseTokenFields(data: Record<string, unknown>): TokenPair | null {
  const accessToken = String(data.accessToken ?? data.access_token ?? '').trim()
  if (!accessToken) return null
  const refreshTokenRaw = data.refreshToken ?? data.refresh_token
  const refreshToken = refreshTokenRaw != null ? String(refreshTokenRaw).trim() || null : null
  const expiresInRaw = data.expiresIn ?? data.expires_in
  const expiresIn = typeof expiresInRaw === 'number' ? expiresInRaw : null
  return { accessToken, refreshToken, expiresIn }
}

export function msUntilProactiveRefresh(): number | null {
  const expiresAt = getExpiresAt()
  if (!expiresAt) return null
  return expiresAt - Date.now() - PROACTIVE_REFRESH_LEAD_MS
}

export function isAccessTokenNearExpiry(): boolean {
  const remaining = msUntilProactiveRefresh()
  return remaining !== null && remaining <= 0
}
