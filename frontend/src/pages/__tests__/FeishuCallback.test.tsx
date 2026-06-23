import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

import { establishSessionUser, setAuthToken } from '@/api/client'
import { REFRESH_TOKEN_KEY } from '@/api/authSession'
import { FeishuCallback } from '@/pages/FeishuCallback'
import { AuthProvider, useAuth } from '@/store/auth'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    establishSessionUser: vi.fn(),
    api: {
      ...actual.api,
      me: vi.fn(),
    },
  }
})

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>()
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  }
})

function TokenReader() {
  const { token } = useAuth()
  return <span data-testid="token">{token ?? ''}</span>
}

describe('FeishuCallback', () => {
  beforeEach(() => {
    setAuthToken(null)
    localStorage.removeItem(REFRESH_TOKEN_KEY)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }))
    mockNavigate.mockReset()
    vi.mocked(establishSessionUser).mockResolvedValue({
      id: 'u1',
      username: 'feishu-user',
      is_admin: false,
      is_active: true,
      tenant_id: 'tenant-1',
    })
  })

  it('回调成功后 Context.token 非空', async () => {
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/login/callback?accessToken=feishu-tok']}>
          <Routes>
            <Route path="/login/callback" element={<FeishuCallback />} />
          </Routes>
          <TokenReader />
        </MemoryRouter>
      </AuthProvider>,
    )

    await waitFor(() => {
      expect(screen.getByTestId('token')).toHaveTextContent('feishu-tok')
    })
    expect(mockNavigate).toHaveBeenCalledWith('/', { replace: true })
  })

  it('回调 URL 含 refreshToken 时写入 localStorage', async () => {
    render(
      <AuthProvider>
        <MemoryRouter
          initialEntries={[
            '/login/callback?accessToken=feishu-tok&refreshToken=feishu-refresh&expiresIn=7200',
          ]}
        >
          <Routes>
            <Route path="/login/callback" element={<FeishuCallback />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    )

    await waitFor(() => {
      expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBe('feishu-refresh')
    })
    expect(mockNavigate).toHaveBeenCalledWith('/', { replace: true })
  })
})
