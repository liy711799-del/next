import { useCallback, useEffect, useRef, useState } from 'react'

import { ExternalLink, Loader2, Trash2 } from 'lucide-react'

import { api } from '@/api/client'
import { message } from '@/components/message'
import { FeishuSyncFileList } from '@/components/project/FeishuSyncFileList'
import type { ProjectFeishuDocument } from '@/types/project'
import {
  aggregateFeishuSyncState,
  fetchEnrichedFeishuLinks,
  feishuErrorMessage,
  POLL_INTERVAL_MS,
  retryFeishuLink,
  validateFeishuUrlForAdd,
  type FeishuLinkUi,
} from '@/utils/feishuSync'

export interface ProjectFeishuDocImportProps {
  projectId: string
  disabled?: boolean
  onError?: (message: string) => void
  onSyncStateChange?: (state: { hasSyncing: boolean; hasFailed: boolean }) => void
  onAllSettled?: (hasAnyFailed: boolean) => void
}

export const ProjectFeishuDocImport = ({
  projectId,
  disabled = false,
  onError,
  onSyncStateChange,
  onAllSettled,
}: ProjectFeishuDocImportProps) => {
  const [documents, setDocuments] = useState<ProjectFeishuDocument[]>([])
  const [linkMeta, setLinkMeta] = useState<Map<string, FeishuLinkUi>>(new Map())
  const [loadingList, setLoadingList] = useState(false)
  const [linkInput, setLinkInput] = useState('')
  const [importing, setImporting] = useState(false)
  const [removingId, setRemovingId] = useState<string | null>(null)
  const [retryingId, setRetryingId] = useState<string | null>(null)
  const syncStartedRef = useRef<Map<string, number>>(new Map())
  const settledNotifiedRef = useRef(false)

  const reportError = useCallback(
    (text: string) => {
      if (onError) {
        onError(text)
      } else {
        message.error(text)
      }
    },
    [onError],
  )

  const mergeStatusToDocuments = useCallback((links: FeishuLinkUi[]) => {
    setDocuments(
      links.map((link) => ({
        id: link.link_id,
        url: link.url,
        title: link.title,
        created_at: link.added_at,
        sync_status: link.sync_status,
        estimated_files: link.estimated_files,
        estimated_seconds: link.estimated_seconds,
        timeout_seconds: link.timeout_seconds,
        files_count: link.files_count,
        last_error: link.last_error,
      })),
    )
    setLinkMeta(new Map(links.map((l) => [l.link_id, l])))
  }, [])

  const refreshFromStatus = useCallback(async () => {
    const pid = projectId.trim()
    if (!pid) return
    const applied = await fetchEnrichedFeishuLinks(pid, syncStartedRef)
    mergeStatusToDocuments(applied)
    const agg = aggregateFeishuSyncState(applied)
    onSyncStateChange?.({ hasSyncing: agg.hasSyncing, hasFailed: agg.hasFailed })
    if (agg.allSettled && !settledNotifiedRef.current) {
      settledNotifiedRef.current = true
      onAllSettled?.(agg.hasFailed)
    } else if (!agg.allSettled) {
      settledNotifiedRef.current = false
    }
    return applied
  }, [mergeStatusToDocuments, onAllSettled, onSyncStateChange, projectId])

  const loadDocuments = useCallback(async () => {
    const pid = projectId.trim()
    if (!pid) return
    setLoadingList(true)
    try {
      await refreshFromStatus()
    } catch (e) {
      reportError(e instanceof Error ? e.message : '加载飞书文档列表失败')
    } finally {
      setLoadingList(false)
    }
  }, [projectId, refreshFromStatus, reportError])

  useEffect(() => {
    settledNotifiedRef.current = false
    syncStartedRef.current = new Map()
    void loadDocuments()
  }, [loadDocuments])

  useEffect(() => {
    const pid = projectId.trim()
    if (!pid) return
    const hasSyncing = documents.some((d) => d.sync_status === 'syncing')
    if (!hasSyncing) return

    const id = window.setInterval(() => {
      void refreshFromStatus().catch(() => {})
    }, POLL_INTERVAL_MS)
    return () => window.clearInterval(id)
  }, [documents, projectId, refreshFromStatus])

  const handleImport = async () => {
    const pid = projectId.trim()
    const url = linkInput.trim()
    if (!pid) {
      reportError('项目 ID 缺失，无法导入')
      return
    }
    const validationError = validateFeishuUrlForAdd(url, documents.map((d) => d.url))
    if (validationError) {
      reportError(validationError)
      return
    }
    settledNotifiedRef.current = false
    setImporting(true)
    try {
      const link = await api.addFeishuLink(pid, url)
      syncStartedRef.current.set(link.link_id, Date.now())
      setLinkInput('')
      await refreshFromStatus()
    } catch (e) {
      const msg = e instanceof Error ? e.message : ''
      reportError(feishuErrorMessage(msg) || '导入飞书文档失败，请重试')
    } finally {
      setImporting(false)
    }
  }

  const handleRemove = async (doc: ProjectFeishuDocument) => {
    const pid = projectId.trim()
    if (!pid) return
    setRemovingId(doc.id)
    try {
      await api.deleteFeishuLink(pid, doc.id)
      syncStartedRef.current.delete(doc.id)
      await refreshFromStatus()
    } catch (e) {
      reportError(e instanceof Error ? e.message : '移除文档失败，请重试')
    } finally {
      setRemovingId(null)
    }
  }

  const handleRetry = async (doc: ProjectFeishuDocument) => {
    const pid = projectId.trim()
    if (!pid) return
    settledNotifiedRef.current = false
    setRetryingId(doc.id)
    try {
      await retryFeishuLink(pid, doc.id, syncStartedRef.current)
      await refreshFromStatus()
    } catch (e) {
      reportError(e instanceof Error ? e.message : '重试同步失败，请稍后再试')
    } finally {
      setRetryingId(null)
    }
  }

  const busy = disabled || importing || removingId !== null || retryingId !== null

  return (
    <div>
      <div className="mb-2 text-xs font-medium text-muted-foreground/70">导入飞书文档</div>
      <div className="flex gap-2">
        <input
          value={linkInput}
          onChange={(e) => setLinkInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !busy) {
              e.preventDefault()
              void handleImport()
            }
          }}
          disabled={busy}
          placeholder="粘贴飞书文档链接，如 https://xxx.feishu.cn/wiki/..."
          className="h-10 min-w-0 flex-1 rounded-xl border border-border/50 bg-background/60 px-3 text-xs text-foreground outline-none placeholder:text-muted-foreground/35 transition focus:border-border/70 disabled:opacity-50"
        />
        <button
          type="button"
          disabled={busy || !linkInput.trim()}
          onClick={() => void handleImport()}
          className="shrink-0 rounded-xl border border-border/50 bg-foreground px-3 py-2 text-xs font-medium text-background transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {importing ? (
            <span className="inline-flex items-center gap-1">
              <Loader2 size={12} className="animate-spin" />
              导入中
            </span>
          ) : (
            '导入'
          )}
        </button>
      </div>

      <div className="mt-2 flex items-center justify-between gap-2">
        <div className="text-[10px] text-muted-foreground/55">已引入的文档</div>
        {loadingList ? <Loader2 size={11} className="animate-spin text-muted-foreground/50" /> : null}
      </div>
      <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto rounded-xl border border-border/50 bg-background/40 p-1">
        {documents.length === 0 && !loadingList ? (
          <li className="px-3 py-4 text-center text-xs text-muted-foreground/50">暂无已引入文档</li>
        ) : (
          documents.map((doc) => {
            const meta = linkMeta.get(doc.id)
            const linkUi: FeishuLinkUi =
              meta ??
              ({
                link_id: doc.id,
                url: doc.url,
                title: doc.title ?? '',
                sync_status: doc.sync_status ?? 'idle',
                estimated_files: doc.estimated_files,
                estimated_seconds: doc.estimated_seconds,
                timeout_seconds: doc.timeout_seconds,
                files_count: doc.files_count,
              } satisfies FeishuLinkUi)
            const label = (doc.title || doc.url).trim()
            const isRemoving = removingId === doc.id
            const isRetrying = retryingId === doc.id
            const status = doc.sync_status ?? 'idle'

            return (
              <li key={doc.id} className="rounded-lg px-3 py-2 text-xs">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <FeishuSyncFileList link={linkUi} showFiles={false} />
                    {status === 'failed' ? (
                      <div className="mt-1 flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={busy || isRetrying}
                          onClick={() => void handleRetry(doc)}
                          className="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] text-blue-500/90 transition hover:bg-blue-500/10 disabled:opacity-40"
                        >
                          {isRetrying ? <Loader2 size={12} className="animate-spin" /> : '重试'}
                        </button>
                        <button
                          type="button"
                          disabled={busy || isRemoving}
                          onClick={() => void handleRemove(doc)}
                          className="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] text-red-500/80 transition hover:bg-red-500/10 disabled:opacity-40"
                        >
                          移除
                        </button>
                      </div>
                    ) : null}
                  </div>
                  {status !== 'failed' ? (
                    <div className="flex shrink-0 items-center gap-0.5 pt-0.5">
                      <a
                        href={doc.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded-md p-1 text-muted-foreground/55 transition hover:bg-muted/50 hover:text-foreground"
                        aria-label={`在新窗口打开 ${label}`}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <ExternalLink size={13} />
                      </a>
                      <button
                        type="button"
                        disabled={busy || isRemoving || status === 'syncing'}
                        onClick={() => void handleRemove(doc)}
                        className="rounded-md p-1 text-red-400/55 transition hover:bg-red-500/10 hover:text-red-500/85 disabled:opacity-40 dark:text-red-400/50"
                        aria-label={`移除 ${label}`}
                      >
                        {isRemoving ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                      </button>
                    </div>
                  ) : null}
                </div>
              </li>
            )
          })
        )}
      </ul>
    </div>
  )
}
