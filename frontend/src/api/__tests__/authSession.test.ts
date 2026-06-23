import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  clearAuthSession,
  DEFAULT_EXPIRES_IN_S,
  getAuthToken,
  getExpiresAt,
  getRefreshToken,
  isAccessTokenNearExpiry,
  msUntilProactiveRefresh,
  parseTokenFields,
  persistTokens,
  PROACTIVE_REFRESH_LEAD_MS,
} from '@/api/authSession'

describe('authSession', () => {
  beforeEach(() => {
    clearAuthSession()
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-06-18T10:00:00Z'))
  })

  afterEach(() => {
    clearAuthSession()
    vi.useRealTimers()
  })

  it('persistTokens 写入双 token 与过期时间', () => {
    persistTokens({
      accessToken: 'access-1',
      refreshToken: 'refresh-1',
      expiresIn: 7200,
    })
    expect(getAuthToken()).toBe('access-1')
    expect(getRefreshToken()).toBe('refresh-1')
    expect(getExpiresAt()).toBe(Date.now() + 7200 * 1000)
    expect(localStorage.getItem('atoms:token')).toBe('access-1')
    expect(localStorage.getItem('atoms:refresh_token')).toBe('refresh-1')
  })

  it('parseTokenFields 兼容 snake_case 与 camelCase', () => {
    expect(parseTokenFields({
      access_token: 'a1',
      refresh_token: 'r1',
      expires_in: 3600,
    })).toEqual({
      accessToken: 'a1',
      refreshToken: 'r1',
      expiresIn: 3600,
    })
    expect(parseTokenFields({
      accessToken: 'a2',
      refreshToken: 'r2',
      expiresIn: 1800,
    })).toEqual({
      accessToken: 'a2',
      refreshToken: 'r2',
      expiresIn: 1800,
    })
  })

  it('未带 expiresIn 时使用默认 TTL', () => {
    persistTokens({ accessToken: 'a', refreshToken: 'r' })
    expect(getExpiresAt()).toBe(Date.now() + DEFAULT_EXPIRES_IN_S * 1000)
  })

  it('主动续期窗口判断', () => {
    persistTokens({ accessToken: 'a', refreshToken: 'r', expiresIn: 3600 })
    const lead = PROACTIVE_REFRESH_LEAD_MS
    expect(msUntilProactiveRefresh()).toBe(3600 * 1000 - lead)
    vi.advanceTimersByTime(3600 * 1000 - lead)
    expect(isAccessTokenNearExpiry()).toBe(true)
  })

  it('clearAuthSession 清空存储', () => {
    persistTokens({ accessToken: 'a', refreshToken: 'r', expiresIn: 3600 })
    clearAuthSession()
    expect(getAuthToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
    expect(getExpiresAt()).toBeNull()
  })
})
