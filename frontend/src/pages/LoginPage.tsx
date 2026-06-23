import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'

import { BrandHero } from '@/components/BrandHero'
import { useTheme } from '@/context/ThemeContext'
import { api } from '@/api/client'
import { useAuth } from '@/store/auth'
import { getStoredTenantId, parseTenantId, setStoredTenantId } from '@/utils/tenantStorage'

export function LoginPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { user, login, loading, error } = useAuth()
  const { isDark, toggleTheme } = useTheme()
  const tenantIdFromUrl = useMemo(() => {
    return parseTenantId(searchParams.get('tenantId'))
  }, [searchParams])
  const [tenantId, setTenantId] = useState<string>(() => tenantIdFromUrl ?? getStoredTenantId() ?? '')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [feishuLoading, setFeishuLoading] = useState(false)
  const [feishuError, setFeishuError] = useState<string | null>(null)
  const feishuErrorFromUrl = searchParams.get('feishu_error')

  useEffect(() => {
    if (user) navigate('/', { replace: true })
  }, [user, navigate])

  useEffect(() => {
    if (feishuErrorFromUrl) {
      setFeishuError(`飞书登录失败：${feishuErrorFromUrl}`)
    }
  }, [feishuErrorFromUrl])

  useEffect(() => {
    setTenantId(tenantIdFromUrl ?? getStoredTenantId() ?? '')
  }, [tenantIdFromUrl])

  const handleFeishuLogin = async () => {
    const normalizedTenantId = parseTenantId(tenantId)
    if (!normalizedTenantId) {
      setFeishuError('请先填写租户 ID 再使用飞书登录')
      return
    }
    setFeishuLoading(true)
    setFeishuError(null)
    try {
      const callbackUrl = `${window.location.origin}/login/callback`
      const { authorize_url } = await api.getFeishuLoginUrl({ tenantId: normalizedTenantId, callbackUrl })
      if (!authorize_url) {
        setFeishuError('飞书登录初始化失败：未获取到授权地址')
        return
      }
      setStoredTenantId(normalizedTenantId)
      window.location.assign(authorize_url)
    } catch {
      setFeishuError('飞书登录初始化失败，请稍后重试')
      setFeishuLoading(false)
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const normalizedTenantId = parseTenantId(tenantId)
    if (!normalizedTenantId || !username.trim() || !password) return
    setSubmitting(true)
    try {
      await login(normalizedTenantId, username.trim(), password)
      navigate('/', { replace: true })
    } catch {
      // error state is handled in auth context
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="relative min-h-screen w-full flex items-center justify-center px-6 py-12">
      <div className="absolute left-6 top-6 flex items-center gap-2">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="flex items-center gap-2 rounded-md px-2 py-1 text-xs text-muted-foreground transition hover:bg-muted/50 hover:text-foreground"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M15 18l-6-6 6-6" />
          </svg>
          返回
        </button>
      </div>
      <button
        type="button"
        onClick={toggleTheme}
        title={isDark ? 'Light mode' : 'Dark mode'}
        className="absolute right-6 top-6 flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition-all duration-200 hover:bg-muted/50 hover:text-foreground active:scale-95"
      >
        {isDark ? (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2" />
            <path d="M12 20v2" />
            <path d="m4.93 4.93 1.41 1.41" />
            <path d="m17.66 17.66 1.41 1.41" />
            <path d="M2 12h2" />
            <path d="M20 12h2" />
            <path d="m6.34 17.66-1.41 1.41" />
            <path d="m19.07 4.93-1.41 1.41" />
          </svg>
        ) : (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
          </svg>
        )}
      </button>
      <div className="w-full max-w-md atoms-glass-surface rounded-2xl px-8 py-10">
        <div className="mb-8">
          <BrandHero size="compact" />
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          {!tenantIdFromUrl && (
            <div>
              <label className="block text-sm text-muted-foreground mb-2">租户 ID</label>
              <input
                value={tenantId}
                onChange={(e) => setTenantId(e.target.value)}
                className="w-full rounded-xl bg-background/70 border border-border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                placeholder="IAM 租户 ID（与登录接口 tenantId 一致）"
                autoComplete="organization"
                inputMode="numeric"
              />
            </div>
          )}
          <div>
            <label className="block text-sm text-muted-foreground mb-2">用户名</label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl bg-background/70 border border-border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              placeholder="请输入用户名"
              autoComplete="username"
            />
          </div>
          <div>
            <label className="block text-sm text-muted-foreground mb-2">密码</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl bg-background/70 border border-border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              placeholder="请输入密码"
              autoComplete="current-password"
            />
          </div>
          {error && <div className="text-xs text-red-500">{error}</div>}
          <button
            type="submit"
            disabled={submitting || loading}
            className="w-full rounded-xl bg-foreground text-background text-sm font-medium py-2 transition-opacity disabled:opacity-60"
          >
            {submitting || loading ? '登录中…' : '登录'}
          </button>
        </form>

        <div className="mt-6">
          <div className="relative flex items-center gap-3 my-4">
            <div className="flex-1 h-px bg-border" />
            <span className="text-xs text-muted-foreground">其他登录方式</span>
            <div className="flex-1 h-px bg-border" />
          </div>
          {feishuError && (
            <div className="mb-3 text-xs text-red-500 text-center">{feishuError}</div>
          )}
          <button
            type="button"
            onClick={handleFeishuLogin}
            disabled={feishuLoading || submitting || loading}
            className="w-full flex items-center justify-center gap-2 rounded-xl border border-border bg-background/70 px-4 py-2 text-sm text-foreground transition hover:bg-muted/50 disabled:opacity-60"
          >
            {feishuLoading ? '跳转中…' : '使用飞书登录'}
          </button>
        </div>
      </div>
    </div>
  )
}
