import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { tracedFetch } from '@/utils/traceHttp'

type Profile = {
  id: string
  label: string
  base_url: string
  model: string
  api_key_set: boolean
  temperature: number
}

type FormState = {
  label: string
  base_url: string
  model: string
  api_key: string
  temperature: string
}

const EMPTY_FORM: FormState = {
  label: '',
  base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  model: '',
  api_key: '',
  temperature: '0.2',
}

type Props = {
  open: boolean
  onClose: () => void
  onChanged: () => void   // parent reloads profile list
}

export function ManageProfilesModal({ open, onClose, onChanged }: Props) {
  const [profiles, setProfiles] = useState<Profile[]>([])
  const [editingId, setEditingId] = useState<string | null>(null)   // null = adding new
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [deleteProfileId, setDeleteProfileId] = useState<string | null>(null)
  const overlayRef = useRef<HTMLDivElement>(null)

  // DashScope 工具密钥（搜索/生图/识图）
  const [dashKey, setDashKey] = useState('')
  const [dashConfigured, setDashConfigured] = useState(false)
  const [dashSaving, setDashSaving] = useState(false)
  const [dashSaved, setDashSaved] = useState(false)

  async function loadProfiles() {
    try {
      const r = await tracedFetch('/api/settings/profiles', undefined, { source: 'ManageProfilesModal.loadProfiles' })
      if (r.ok) setProfiles(await r.json())
    } catch {}
  }

  async function loadDashscope() {
    try {
      const r = await tracedFetch('/api/settings/dashscope', undefined, { source: 'ManageProfilesModal.loadDashscope' })
      if (r.ok) setDashConfigured((await r.json()).configured)
    } catch {}
  }

  async function saveDashscope() {
    if (!dashKey.trim()) return
    setDashSaving(true)
    try {
      const r = await tracedFetch(
        '/api/settings/dashscope',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ api_key: dashKey.trim() }),
        },
        { source: 'ManageProfilesModal.saveDashscope' },
      )
      if (r.ok) {
        setDashConfigured(true)
        setDashKey('')
        setDashSaved(true)
        setTimeout(() => setDashSaved(false), 2000)
      }
    } finally {
      setDashSaving(false)
    }
  }

  useEffect(() => {
    if (open) {
      loadProfiles(); loadDashscope()
      setShowForm(false); setEditingId(null); setDashKey(''); setDashSaved(false)
    }
  }, [open])

  function openAdd() {
    setEditingId(null)
    setForm(EMPTY_FORM)
    setError('')
    setShowForm(true)
  }

  function openEdit(p: Profile) {
    setEditingId(p.id)
    setForm({
      label: p.label,
      base_url: p.base_url,
      model: p.model,
      api_key: '',           // keep blank — server retains old key if empty
      temperature: String(p.temperature),
    })
    setError('')
    setShowForm(true)
  }

  async function confirmDeleteProfile() {
    if (!deleteProfileId) return
    await tracedFetch(
      `/api/settings/profiles/${deleteProfileId}`,
      { method: 'DELETE' },
      { source: 'ManageProfilesModal.confirmDeleteProfile' },
    )
    setDeleteProfileId(null)
    await loadProfiles()
    onChanged()
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const body = {
        label: form.label,
        base_url: form.base_url,
        model: form.model,
        api_key: form.api_key,
        temperature: parseFloat(form.temperature) || 0.2,
      }
      const url = editingId ? `/api/settings/profiles/${editingId}` : '/api/settings/profiles'
      const method = editingId ? 'PUT' : 'POST'
      const r = await tracedFetch(
        url,
        {
          method,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
        { source: 'ManageProfilesModal.handleSave' },
      )
      if (!r.ok) throw new Error(await r.text())
      setShowForm(false)
      await loadProfiles()
      onChanged()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  if (!open) return null

  return (
    <>
      <AnimatePresence>
      <motion.div
        ref={overlayRef}
        className="fixed inset-0 z-[60] flex items-center justify-center p-4"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.18 }}
        style={{ backgroundColor: 'hsl(var(--background) / 0.6)', backdropFilter: 'blur(6px)' }}
        onMouseDown={(e) => { if (e.target === overlayRef.current) onClose() }}
      >
        <motion.div
          className="w-full max-w-sm rounded-2xl border border-border/60 bg-background/95 shadow-2xl"
          initial={{ scale: 0.96, y: 8, opacity: 0 }}
          animate={{ scale: 1, y: 0, opacity: 1 }}
          exit={{ scale: 0.96, y: 8, opacity: 0 }}
          transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
        >
          {/* header */}
          <div className="flex items-center justify-between border-b border-border/40 px-5 py-4">
            <span className="text-sm font-semibold">管理模型</span>
            <button
              onClick={onClose}
              className="rounded-md p-1 text-muted-foreground hover:bg-muted/60 hover:text-foreground transition-colors"
            >
              <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
                <path d="M1 1l12 12M13 1L1 13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
              </svg>
            </button>
          </div>

          {/* profile list */}
          <div className="max-h-56 overflow-y-auto px-3 py-2">
            {profiles.length === 0 && (
              <p className="px-2 py-3 text-xs text-muted-foreground">还没有配置任何模型</p>
            )}
            {profiles.map((p) => (
              <div
                key={p.id}
                className="group flex items-center justify-between rounded-lg px-2 py-2 hover:bg-muted/40 transition-colors"
              >
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium">{p.label}</p>
                  <p className="truncate text-[11px] text-muted-foreground">{p.model}</p>
                </div>
                <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    onClick={() => openEdit(p)}
                    className="rounded px-1.5 py-0.5 text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
                  >
                    编辑
                  </button>
                  <button
                    onClick={() => setDeleteProfileId(p.id)}
                    className="rounded px-1.5 py-0.5 text-[11px] text-red-400 hover:bg-red-500/10 transition-colors"
                  >
                    删除
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* inline add/edit form */}
          <AnimatePresence>
            {showForm && (
              <motion.form
                onSubmit={handleSave}
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: 'auto', opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="overflow-hidden border-t border-border/40"
              >
                <div className="space-y-3 px-5 py-4">
                  <p className="text-xs font-medium text-muted-foreground">
                    {editingId ? '编辑模型' : '添加模型'}
                  </p>

                  {[
                    { key: 'label', label: '名称', placeholder: 'Qwen Plus', required: true },
                    { key: 'base_url', label: 'Base URL', placeholder: 'https://dashscope…/v1', required: true },
                    { key: 'model', label: '模型 ID', placeholder: 'qwen-plus', required: true },
                  ].map(({ key, label, placeholder, required }) => (
                    <label key={key} className="block space-y-1">
                      <span className="text-[11px] text-muted-foreground">{label}</span>
                      <input
                        required={required}
                        className="w-full rounded-lg border border-border/60 bg-muted/30 px-3 py-1.5 text-xs outline-none focus:ring-1 focus:ring-border"
                        placeholder={placeholder}
                        value={form[key as keyof FormState]}
                        onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                      />
                    </label>
                  ))}

                  <label className="block space-y-1">
                    <span className="text-[11px] text-muted-foreground">
                      API Key{editingId ? '（留空保留旧值）' : ''}
                    </span>
                    <input
                      type="password"
                      required={!editingId}
                      className="w-full rounded-lg border border-border/60 bg-muted/30 px-3 py-1.5 text-xs outline-none focus:ring-1 focus:ring-border"
                      placeholder="sk-…"
                      value={form.api_key}
                      onChange={(e) => setForm((f) => ({ ...f, api_key: e.target.value }))}
                    />
                  </label>

                  {error && (
                    <p className="text-xs text-red-400 bg-red-500/10 px-2 py-1 rounded">{error}</p>
                  )}

                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setShowForm(false)}
                      className="flex-1 rounded-lg border border-border/60 py-1.5 text-xs text-muted-foreground hover:bg-muted/40 transition-colors"
                    >
                      取消
                    </button>
                    <button
                      type="submit"
                      disabled={saving}
                      className="flex-1 rounded-lg bg-foreground py-1.5 text-xs font-medium text-background hover:opacity-80 disabled:opacity-50 transition-opacity"
                    >
                      {saving ? '保存中…' : '保存'}
                    </button>
                  </div>
                </div>
              </motion.form>
            )}
          </AnimatePresence>

          {/* add button */}
          {!showForm && (
            <div className="border-t border-border/40 px-3 py-2">
              <button
                onClick={openAdd}
                className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs text-muted-foreground hover:bg-muted/50 hover:text-foreground transition-colors"
              >
                <span className="text-base leading-none">+</span>
                <span>添加模型</span>
              </button>
            </div>
          )}

          {/* DashScope 工具密钥：搜索 / 生图 / 识图 */}
          {!showForm && (
            <div className="border-t border-border/40 px-5 py-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium">工具密钥（DashScope）</span>
                {dashConfigured && (
                  <span className="text-[11px] text-green-400">✓ 已配置</span>
                )}
              </div>
              <p className="text-[11px] text-muted-foreground leading-relaxed">
                填一个阿里云 DashScope API Key，即可启用联网搜索、生成图片、识别图片。
              </p>
              <div className="flex gap-2">
                <input
                  type="password"
                  className="flex-1 rounded-lg border border-border/60 bg-muted/30 px-3 py-1.5 text-xs outline-none focus:ring-1 focus:ring-border"
                  placeholder={dashConfigured ? '已配置，可输入新 Key 覆盖' : 'sk-…'}
                  value={dashKey}
                  onChange={(e) => setDashKey(e.target.value)}
                />
                <button
                  onClick={saveDashscope}
                  disabled={dashSaving || !dashKey.trim()}
                  className="rounded-lg bg-foreground px-3 py-1.5 text-xs font-medium text-background hover:opacity-80 disabled:opacity-40 transition-opacity whitespace-nowrap"
                >
                  {dashSaving ? '保存中…' : dashSaved ? '已保存' : '保存'}
                </button>
              </div>
            </div>
          )}
        </motion.div>
      </motion.div>
      </AnimatePresence>
      <ConfirmDialog
        open={deleteProfileId !== null}
        title="删除模型配置"
        description="确认删除该模型配置？此操作无法撤销。"
        confirmLabel="删除"
        cancelLabel="取消"
        variant="danger"
        onConfirm={() => { void confirmDeleteProfile() }}
        onCancel={() => setDeleteProfileId(null)}
      />
    </>
  )
}
