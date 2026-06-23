import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { api, extractLoginTokens, setAuthToken } from '@/api/client'
import { clearAuthSession, getRefreshToken } from '@/api/authSession'
import { AuthProvider, useAuth } from '@/store/auth'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    api: {
      ...actual.api,
      me: vi.fn(),
      login: vi.fn(),
    },
  }
})

function TokenProbe() {
  const { token, setSession, user } = useAuth()
  return (
    <div>
      <span data-testid="token">{token ?? ''}</span>
      <span data-testid="user">{user?.username ?? ''}</span>
      <button
        type="button"
        onClick={() =>
          setSession('tok_probe', { id: 'u1', username: 'probe', is_admin: false, is_active: true }, {
            refreshToken: 'refresh_probe',
            expiresIn: 3600,
          })
        }
      >
        setSession
      </button>
    </div>
  )
}

describe('AuthProvider setSession', () => {
  beforeEach(() => {
    clearAuthSession()
    vi.mocked(api.me).mockReset()
    vi.mocked(api.login).mockReset()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }))
  })

  it('setSession 同时写入 Context token、refresh token 与 user', async () => {
    render(
      <AuthProvider>
        <TokenProbe />
      </AuthProvider>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'setSession' }))

    expect(screen.getByTestId('token')).toHaveTextContent('tok_probe')
    expect(screen.getByTestId('user')).toHaveTextContent('probe')
    expect(localStorage.getItem('atoms:token')).toBe('tok_probe')
    expect(getRefreshToken()).toBe('refresh_probe')
  })

  it('bootstrap 成功后 token 可用', async () => {
    setAuthToken('stored-tok')
    vi.mocked(api.me).mockResolvedValue({
      id: 'u1',
      username: 'alice',
      is_admin: false,
      is_active: true,
      tenant_id: 'tenant-1',
    })

    render(
      <AuthProvider>
        <TokenProbe />
      </AuthProvider>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('token')).toHaveTextContent('stored-tok')
    })
  })

  it('extractLoginTokens 兼容 camelCase 登录响应', () => {
    const tokens = extractLoginTokens({
      accessToken: 'acc',
      refreshToken: 'ref',
      expiresIn: 7200,
      user: { id: '1', username: 'u', is_admin: false, is_active: true },
    })
    expect(tokens).toEqual({
      accessToken: 'acc',
      refreshToken: 'ref',
      expiresIn: 7200,
    })
  })
})
