import { describe, expect, it } from 'vitest'

import { isAuthExcludedUrl } from '@/api/httpClient'

describe('httpClient helpers', () => {
  it('isAuthExcludedUrl 排除登录/注册/refresh 路径', () => {
    expect(isAuthExcludedUrl('/api/auth/login')).toBe(true)
    expect(isAuthExcludedUrl('/api/auth/register')).toBe(true)
    expect(isAuthExcludedUrl('/api/v1/auth/token/refresh')).toBe(true)
    expect(isAuthExcludedUrl('/api/auth/me')).toBe(false)
    expect(isAuthExcludedUrl('/api/projects/p1/runs')).toBe(false)
  })
})
