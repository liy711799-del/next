import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'

import { tracedFetch } from '@/utils/traceHttp'

interface LLMConfig {
  configured: boolean
  llm_base_url: string
  llm_model: string
}

export function SettingsPage() {
  const navigate = useNavigate()
  const [config, setConfig] = useState<LLMConfig | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [dashscopeKey, setDashscopeKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    tracedFetch('/api/settings/llm', undefined, { source: 'SettingsPage.loadConfig' })
      .then((r) => r.json())
      .then((d: LLMConfig) => {
        setConfig(d)
        setBaseUrl(d.llm_base_url || '')
        setModel(d.llm_model || '')
      })
      .catch(() => {})
  }, [])

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const res = await tracedFetch(
        '/api/settings/llm',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            llm_base_url: baseUrl,
            llm_model: model,
            llm_api_key: apiKey,
            dashscope_api_key: dashscopeKey || null,
          }),
        },
        { source: 'SettingsPage.handleSave' },
      )
      if (!res.ok) throw new Error(await res.text())
      setSaved(true)
      setTimeout(() => navigate('/'), 1500)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--bg)] p-6">
      <div className="w-full max-w-md bg-[var(--surface)] rounded-2xl shadow-xl p-8 space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">配置 ATOMS</h1>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            填写 LLM API 信息后即可开始使用。配置保存在本机用户数据目录，不会上传。
          </p>
        </div>

        {config && config.configured && (
          <div className="text-sm px-3 py-2 rounded-lg bg-green-500/10 text-green-400">
            已检测到有效配置，可直接使用或在此更新。
          </div>
        )}

        <form onSubmit={handleSave} className="space-y-4">
          <label className="block space-y-1">
            <span className="text-sm font-medium">LLM Base URL</span>
            <input
              required
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)]"
              placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">模型名称</span>
            <input
              required
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)]"
              placeholder="qwen-plus"
              value={model}
              onChange={(e) => setModel(e.target.value)}
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">API Key（LLM）</span>
            <input
              required
              type="password"
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)]"
              placeholder="sk-…"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">DashScope API Key（搜索/图像，可选）</span>
            <input
              type="password"
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[var(--accent)]"
              placeholder="sk-…（与上同时为 DashScope 时可不填）"
              value={dashscopeKey}
              onChange={(e) => setDashscopeKey(e.target.value)}
            />
          </label>

          {error && (
            <p className="text-sm text-red-400 bg-red-500/10 px-3 py-2 rounded-lg">{error}</p>
          )}
          {saved && (
            <p className="text-sm text-green-400 bg-green-500/10 px-3 py-2 rounded-lg">
              保存成功，正在返回…
            </p>
          )}

          <button
            type="submit"
            disabled={saving}
            className="w-full rounded-lg bg-[var(--accent)] text-white py-2 text-sm font-medium hover:opacity-90 disabled:opacity-50 transition-opacity"
          >
            {saving ? '保存中…' : '保存并启动'}
          </button>
        </form>
      </div>
    </div>
  )
}
