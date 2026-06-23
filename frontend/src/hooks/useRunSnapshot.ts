import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { api, type ExecutionLogResponse, type RunGetResponse } from '@/api/client'

export type ApprovalSnapshotItem = {
  id: string
  run_id: string
  tool_call_id: string
  tool_name: string
  status: 'pending' | 'approved' | 'rejected' | 'executed' | string
  created_at?: string
  decided_at?: string
  executed_at?: string
  arguments?: any
  preview?: any
}

export type RunSnapshot = {
  runMeta: RunGetResponse | null
  approvals: ApprovalSnapshotItem[]
  execLog: ExecutionLogResponse | null
  refreshedAt: number
}

export function useRunSnapshot(
  projectId: string | null,
  runId: string | null,
  options?: { skipInitialFetch?: boolean },
) {
  const skipInitialFetch = options?.skipInitialFetch ?? false
  const emptySnapshot = useMemo<RunSnapshot>(
    () => ({ runMeta: null, approvals: [], execLog: null, refreshedAt: 0 }),
    [],
  )
  const [snapshot, setSnapshot] = useState<RunSnapshot>(emptySnapshot)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  /** 并发 refresh 合并为同一 Promise，并返回本次落库快照供调用方复用（避免重复 listApprovals）。 */
  const refreshPromiseRef = useRef<Promise<RunSnapshot | null> | null>(null)

  const refresh = useCallback(async (): Promise<RunSnapshot | null> => {
    if (!projectId || !runId) return null
    if (refreshPromiseRef.current) return refreshPromiseRef.current

    const p = (async (): Promise<RunSnapshot | null> => {
      setLoading(true)
      setError(null)
      try {
        const [runMeta, approvals, execLog] = await Promise.all([
          api.getRun(projectId, runId),
          api.listApprovals(projectId, runId),
          api.getExecutionLog(projectId, runId, { since_seq: 0, limit: 200, include_output: false }),
        ])
        const next: RunSnapshot = {
          runMeta,
          approvals: Array.isArray(approvals) ? (approvals as ApprovalSnapshotItem[]) : [],
          execLog: execLog || null,
          refreshedAt: Date.now(),
        }
        setSnapshot(next)
        return next
      } catch (e) {
        setError(e instanceof Error ? e.message : 'snapshot_refresh_failed')
        return null
      } finally {
        setLoading(false)
        refreshPromiseRef.current = null
      }
    })()

    refreshPromiseRef.current = p
    return p
  }, [projectId, runId])

  const seedSnapshot = useCallback((partial: Partial<Omit<RunSnapshot, 'refreshedAt'>>) => {
    setSnapshot((prev) => ({
      ...prev,
      ...partial,
      approvals: partial.approvals ?? prev.approvals,
      execLog: partial.execLog ?? prev.execLog,
      refreshedAt: Date.now(),
    }))
  }, [])

  // Clear stale snapshot when switching runs.
  useEffect(() => {
    setSnapshot(emptySnapshot)
    setError(null)
  }, [projectId, runId, emptySnapshot])

  // Mount hydration (ChatPage seeds via refresh after its own hydrate when skipInitialFetch)
  useEffect(() => {
    if (skipInitialFetch) return
    void refresh()
  }, [refresh, skipInitialFetch])

  // Focus/visibility: only refresh when returning to the page after a potentially
  // long absence (tab hidden). This is a lightweight safety net for missed SSE events.
  useEffect(() => {
    if (!projectId || !runId) return
    let lastHidden = 0
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') {
        lastHidden = Date.now()
      } else if (document.visibilityState === 'visible') {
        // Only re-fetch if the tab was hidden for more than 30s (missed events likely).
        if (Date.now() - lastHidden > 30_000) void refresh()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [projectId, runId, refresh])

  const derived = useMemo(() => {
    const approvals = snapshot.approvals || []
    const pending = approvals.filter((a) => String(a.status) === 'pending')
    const rejected = approvals.filter((a) => String(a.status) === 'rejected')

    // runningLatest is used only for capsule text in the island (which tool is running).
    const items = snapshot.execLog?.items || []
    const runningLatest = [...items]
      .filter((it) => String(it.status || '') === 'running')
      .sort((a, b) => Number(b.start_seq || 0) - Number(a.start_seq || 0))[0]

    const pendingLatest = [...pending].sort((a, b) => {
      const ta = Date.parse(String(a.created_at || '')) || 0
      const tb = Date.parse(String(b.created_at || '')) || 0
      return tb - ta
    })[0]

    const rejectedLatest = [...rejected].sort((a, b) => {
      const ta = Date.parse(String(a.decided_at || a.created_at || '')) || 0
      const tb = Date.parse(String(b.decided_at || b.created_at || '')) || 0
      return tb - ta
    })[0]

    return { runningLatest, pending, pendingLatest, rejectedLatest }
  }, [snapshot])

  return { snapshot, derived, refresh, seedSnapshot, loading, error }
}

