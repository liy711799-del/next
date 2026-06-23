import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api, type AuthUser } from '@/api/client'
import { useTheme } from '@/context/ThemeContext'

export function AdminUsersPage() {
  const navigate = useNavigate()
  const { isDark, toggleTheme } = useTheme()
  const [users, setUsers] = useState<AuthUser[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [isActive, setIsActive] = useState(true)
  const [creating, setCreating] = useState(false)

  const refresh = async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await api.listUsers()
      setUsers(list)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'load_failed')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!username.trim() || !password) return
    setCreating(true)
    try {
      await api.createUser({
        username: username.trim(),
        password,
        is_admin: isAdmin,
        is_active: isActive,
      })
      setUsername('')
      setPassword('')
      setIsAdmin(false)
      setIsActive(true)
      await refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'create_failed')
    } finally {
      setCreating(false)
    }
  }

  const toggleActive = async (u: AuthUser) => {
    try {
      const updated = await api.updateUser(u.id, { is_active: !u.is_active })
      setUsers((prev) => prev.map((x) => (x.id === u.id ? updated : x)))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'update_failed')
    }
  }

  const toggleAdmin = async (u: AuthUser) => {
    try {
      const updated = await api.updateUser(u.id, { is_admin: !u.is_admin })
      setUsers((prev) => prev.map((x) => (x.id === u.id ? updated : x)))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'update_failed')
    }
  }

  return (
    <div className="min-h-screen w-full px-8 py-10">
      <div className="mx-auto max-w-3xl space-y-8">
        <div className="atoms-glass-surface rounded-2xl px-6 py-6">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => navigate('/')}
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
            <button
              type="button"
              onClick={toggleTheme}
              title={isDark ? 'Light mode' : 'Dark mode'}
              className="flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition-all duration-200 hover:bg-muted/50 hover:text-foreground active:scale-95"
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
          </div>
          <div className="mt-4 text-sm text-muted-foreground">Admin</div>
          <div className="mt-2 text-2xl font-semibold">用户管理</div>
          <div className="mt-1 text-sm text-muted-foreground">创建与管理登录用户</div>
        </div>

        <div className="atoms-glass-surface rounded-2xl px-6 py-6">
          <div className="text-sm font-medium mb-4">创建新用户</div>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-2">
            <input
              className="rounded-xl bg-background/70 border border-border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              placeholder="用户名"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
            <input
              className="rounded-xl bg-background/70 border border-border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              placeholder="密码"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              <input type="checkbox" checked={isAdmin} onChange={(e) => setIsAdmin(e.target.checked)} />
              管理员
            </label>
            <label className="flex items-center gap-2 text-sm text-muted-foreground">
              <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
              启用
            </label>
            <button
              type="submit"
              disabled={creating}
              className="col-span-full rounded-xl bg-foreground text-background text-sm font-medium py-2 transition-opacity disabled:opacity-60"
            >
              {creating ? '创建中…' : '创建用户'}
            </button>
          </form>
        </div>

        <div className="atoms-glass-surface rounded-2xl px-6 py-6">
          <div className="flex items-center justify-between">
            <div className="text-sm font-medium">用户列表</div>
            <button
              onClick={() => void refresh()}
              className="text-xs text-muted-foreground hover:text-foreground transition"
              disabled={loading}
            >
              刷新
            </button>
          </div>
          {error && <div className="mt-3 text-xs text-red-500">{error}</div>}
          <div className="mt-4 space-y-3">
            {users.map((u) => (
              <div key={u.id} className="flex items-center justify-between rounded-xl border border-border/60 px-4 py-3 text-sm">
                <div>
                  <div className="font-medium">{u.username}</div>
                  <div className="text-xs text-muted-foreground">{u.id}</div>
                </div>
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => void toggleAdmin(u)}
                    className={`px-2 py-1 rounded-lg text-xs ${u.is_admin ? 'bg-foreground text-background' : 'bg-muted'}`}
                  >
                    管理员
                  </button>
                  <button
                    onClick={() => void toggleActive(u)}
                    className={`px-2 py-1 rounded-lg text-xs ${u.is_active ? 'bg-muted' : 'bg-foreground text-background'}`}
                  >
                    {u.is_active ? '启用' : '禁用'}
                  </button>
                </div>
              </div>
            ))}
            {!loading && users.length === 0 && (
              <div className="text-xs text-muted-foreground">暂无用户</div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
