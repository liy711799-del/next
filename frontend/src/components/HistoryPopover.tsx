import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { Check, Pencil, Trash2 } from 'lucide-react'

import { api, type RunListItem } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { useAuth } from '@/store/auth'
import { buildChatPath, type ChatNavState } from '@/utils/chatRoute'
import { resolveTraceIdForCurrentRun } from '@/utils/trace'

function RunStatusDot({ status }: { status: string }) {
  if (status === 'running') {
    return (
      <span className="relative flex-shrink-0 inline-flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
      </span>
    )
  }
  if (status === 'queued') {
    return <span className="flex-shrink-0 h-2 w-2 rounded-full bg-sky-400/80" />
  }
  if (status === 'awaiting_approval') {
    return <span className="flex-shrink-0 h-2 w-2 rounded-full bg-amber-400/90" />
  }
  if (status === 'interrupted') {
    return <span className="flex-shrink-0 h-2 w-2 rounded-full bg-orange-400/70" />
  }
  if (status === 'error') {
    return <span className="flex-shrink-0 h-2 w-2 rounded-full bg-red-400/80" />
  }
  if (status === 'idle') {
    // idle — subtle dim dot so the row has consistent visual rhythm
    return <span className="flex-shrink-0 h-1.5 w-1.5 rounded-full bg-foreground/15" />
  }
  return <span className="flex-shrink-0 h-1.5 w-1.5 rounded-full bg-foreground/15" />
}

function useOnClickOutside(
  refs: Array<React.RefObject<HTMLElement>>,
  onOutside: () => void,
  enabled: boolean,
) {
  useEffect(() => {
    if (!enabled) return
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node | null
      if (!t) return
      for (const r of refs) {
        const el = r.current
        if (el && el.contains(t)) return
      }
      onOutside()
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [enabled, onOutside, refs])
}

function formatGroupLabel(d: Date) {
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const startOfThatDay = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  const diffDays = Math.floor((startOfToday.getTime() - startOfThatDay.getTime()) / (24 * 3600 * 1000))
  if (diffDays === 0) return 'Today'
  if (diffDays === 1) return 'Yesterday'
  if (diffDays <= 7) return 'Previous 7 Days'
  return 'Earlier'
}

export function HistoryPopover(props: {
  projectId: string
  projectName?: string
  isOpen: boolean
  onClose: () => void
  triggerRef: React.RefObject<HTMLButtonElement>
  onProjectIdChange?: (nextProjectId: string) => void
  anchorPosition?: 'top-left' | 'bottom-left'
}) {
  const { projectId, projectName, isOpen, onClose, triggerRef, onProjectIdChange, anchorPosition = 'top-left' } = props
  const navigate = useNavigate()
  const { user } = useAuth()
  const projectKey = user?.id ? `atoms:project_id:${user.id}` : 'atoms:project_id'
  const panelRef = useRef<HTMLDivElement>(null)
  const [position, setPosition] = useState<{ left: number; top: number | string; bottom: number | string }>({ left: 0, top: 0, bottom: 'auto' })

  const [runs, setRuns] = useState<RunListItem[]>([])
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [projectMissing, setProjectMissing] = useState(false)
  
  const [editingRunId, setEditingRunId] = useState<string | null>(null)
  const [editingName, setEditingName] = useState('')
  const [deleteRunId, setDeleteRunId] = useState<string | null>(null)

  useOnClickOutside([panelRef, triggerRef], () => {
    onClose()
    setEditingRunId(null)
  }, isOpen && deleteRunId === null)

  // Update position based on trigger button
  useEffect(() => {
    if (!isOpen || !triggerRef.current) return
    const updatePosition = () => {
      if (!triggerRef.current) return
      const rect = triggerRef.current.getBoundingClientRect()
      if (anchorPosition === 'bottom-left') {
        // Pop up from bottom
        setPosition({
          left: rect.left,
          top: 'auto',
          bottom: window.innerHeight - rect.top + 8,
        })
      } else {
        // Pop down from top (default)
        setPosition({
          left: rect.left,
          top: rect.bottom + 8,
          bottom: 'auto',
        })
      }
    }
    updatePosition()
    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)
    return () => {
      window.removeEventListener('resize', updatePosition)
      window.removeEventListener('scroll', updatePosition, true)
    }
  }, [isOpen, triggerRef, anchorPosition])

  useEffect(() => {
    if (!isOpen) return
    let cancelled = false
    setLoading(true)
    setErr(null)
    setProjectMissing(false)
    // DB-first: always fetch fresh from the database. The DB is the ground truth
    // and is always up-to-date (status is committed before SSE events are emitted).
    // Localhost latency is negligible so there is no need to pre-fill stale cache.
    ;(async () => {
      try {
        const data = await api.listRuns(projectId, 200)
        if (cancelled) return
        setRuns(data)
        api.setRunsCache(projectId, data)
      } catch (e) {
        if (cancelled) return
        const msg = e instanceof Error ? e.message : 'load_failed'
        setErr(msg)
        if (typeof msg === 'string' && msg.includes('project_not_found')) {
          setProjectMissing(true)
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [isOpen, projectId])

  useEffect(() => {
    if (!isOpen) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  const grouped = useMemo(() => {
    const groups = new Map<string, RunListItem[]>()
    for (const r of runs) {
      const d = new Date(r.updated_at)
      const label = formatGroupLabel(d)
      const arr = groups.get(label) || []
      arr.push(r)
      groups.set(label, arr)
    }
    return Array.from(groups.entries())
  }, [runs])

  const handleOpenRun = (runId: string, runName: string) => {
    onClose()
    const traceId = resolveTraceIdForCurrentRun(projectId, runId)
    const state: ChatNavState = { runName, traceId, chatEnterSource: 'history' }
    if (projectName?.trim()) state.projectName = projectName.trim()
    navigate(buildChatPath(projectId, runId), { state })
  }

  const startEditing = (runId: string, currentName: string) => {
    setEditingRunId(runId)
    setEditingName(currentName)
  }

  const saveEditing = async (runId: string) => {
    if (!editingName.trim()) return
    const name = editingName.trim()
    try {
      await api.patchRun(projectId, runId, { name })
      setRuns((prev) => prev.map((r) => (r.run_id === runId ? { ...r, name, updated_at: new Date().toISOString() } : r)))
    } catch (e) {
      console.error(e)
    } finally {
      setEditingRunId(null)
    }
  }

  const confirmDeleteRun = async () => {
    if (!deleteRunId) return
    const runId = deleteRunId
    setDeleteRunId(null)
    await api.deleteRun(projectId, runId)
    setRuns((prev) => prev.filter((r) => r.run_id !== runId))
  }

  const content = (
    <AnimatePresence>
      {isOpen ? (
        <motion.div className="fixed inset-0 z-[100]" aria-hidden={!isOpen} initial={{ opacity: 1 }} animate={{ opacity: 1 }} exit={{ opacity: 1 }}>
          {/* overlay: fade in + blur in */}
          <motion.div
            className="absolute inset-0 backdrop-blur-[2px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            style={{ 
              backgroundColor: 'hsl(var(--background) / 0.18)',
              willChange: 'opacity, backdrop-filter'
            }}
            data-atoms-overlay="history"
          />

          <div 
            className="fixed z-[101]"
            style={{
              left: `${position.left}px`,
              top: position.top !== 'auto' ? `${position.top}px` : 'auto',
              bottom: position.bottom !== 'auto' ? `${position.bottom}px` : 'auto',
            }}
          >
            <motion.div
              ref={panelRef}
              initial={{ opacity: 0, y: anchorPosition === 'bottom-left' ? 10 : -10, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: anchorPosition === 'bottom-left' ? 10 : -10, scale: 0.95 }}
              transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
              className="w-64 overflow-hidden rounded-xl border border-border/60 bg-background/95 shadow-[0_20px_70px_rgba(0,0,0,0.3)] backdrop-blur-2xl"
              style={{ willChange: 'transform, opacity' }}
            >
              <div className="px-3 pt-2 pb-1 text-[11px] font-medium text-muted-foreground/50">History</div>

              <div className="max-h-[320px] overflow-auto p-2">
                {loading ? (
                  <div className="p-3 text-xs text-muted-foreground">Loading…</div>
                ) : projectMissing ? (
                  <div className="p-3">
                    <div className="text-xs text-muted-foreground">当前 Project 不存在（可能你手动删除了 project.db）。</div>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          const { project_id } = await api.createProject('Recovered Project')
                          localStorage.setItem(projectKey, project_id)
                          onProjectIdChange?.(project_id)
                          setProjectMissing(false)
                          setErr(null)
                          const data = await api.listRuns(project_id, 50)
                          setRuns(data)
                        } catch (e) {
                          setErr(e instanceof Error ? e.message : 'recover_failed')
                        }
                      }}
                      className="mt-3 w-full rounded-lg bg-foreground px-3 py-2 text-xs text-background transition hover:opacity-90"
                    >
                      一键重建 Project
                    </button>
                  </div>
                ) : err ? (
                  <div className="p-3 text-xs text-muted-foreground">加载失败：{err}</div>
                ) : runs.length === 0 ? (
                  <div className="p-3 text-xs text-muted-foreground">暂无历史会话</div>
                ) : (
                  <div className="flex flex-col gap-3">
                    {grouped.map(([label, items]) => (
                      <div key={label}>
                        <div className="px-2 pb-1 text-[11px] font-medium text-muted-foreground/70">{label}</div>
                        <div className="flex flex-col gap-1">
                          {items.map((r) => (
                            <div
                              key={r.run_id}
                              className="group flex items-center justify-between gap-2 rounded-lg px-2 py-2 transition-colors hover:bg-muted/60"
                            >
                              {editingRunId === r.run_id ? (
                                <div className="flex w-full items-center gap-2">
                                  <input
                                    type="text"
                                    value={editingName}
                                    onChange={(e) => setEditingName(e.target.value)}
                                    onKeyDown={(e) => {
                                      if (e.key === 'Enter') void saveEditing(r.run_id)
                                      if (e.key === 'Escape') setEditingRunId(null)
                                    }}
                                    className="h-6 flex-1 rounded bg-muted/50 px-1 text-xs outline-none focus:ring-1 focus:ring-foreground/20"
                                    autoFocus
                                    onClick={(e) => e.stopPropagation()}
                                  />
                                  <button
                                    onClick={(e) => {
                                      e.stopPropagation()
                                      void saveEditing(r.run_id)
                                    }}
                                    className="flex h-5 w-5 shrink-0 items-center justify-center rounded text-foreground hover:bg-background"
                                  >
                                    <Check size={12} />
                                  </button>
                                </div>
                              ) : (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => handleOpenRun(r.run_id, r.name)}
                                    className="min-w-0 flex-1 text-left flex items-center gap-2"
                                    title={`${r.name}\n${r.run_id}`}
                                  >
                                    <RunStatusDot status={r.status} />
                                    <div className="min-w-0">
                                      <div className="truncate text-sm text-foreground/90">{r.name}</div>
                                      <div className="text-[10px] text-muted-foreground/40 font-mono leading-none mt-0.5">
                                        {r.run_id.slice(0, 12)}
                                      </div>
                                    </div>
                                  </button>

                                  <div className="flex items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100">
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        startEditing(r.run_id, r.name)
                                      }}
                                      className="flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-background hover:text-foreground"
                                      title="Rename"
                                    >
                                      <Pencil size={12} />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        setDeleteRunId(r.run_id)
                                      }}
                                      className="flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-red-500/10 hover:text-red-500"
                                      title="Delete"
                                    >
                                      <Trash2 size={12} />
                                    </button>
                                  </div>
                                </>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  )

  return createPortal(
    <>
      {content}
      <ConfirmDialog
        open={deleteRunId !== null}
        title="删除历史会话"
        description="确认删除这个会话？此操作无法撤销。"
        confirmLabel="删除"
        cancelLabel="取消"
        variant="danger"
        onConfirm={() => { void confirmDeleteRun() }}
        onCancel={() => setDeleteRunId(null)}
      />
    </>,
    document.body,
  )
}
