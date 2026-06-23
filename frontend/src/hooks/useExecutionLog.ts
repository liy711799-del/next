import { startTransition, useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { api, type ExecutionLogItem, type ProgressInfo } from '@/api/client'
import { type ToolCallEvidence } from '@/components/CrystalTrace'
import { truncateTraceText } from '@/utils/traceLog'

function toEvidence(item: ExecutionLogItem): ToolCallEvidence | null {
  const tcId = String(item.tool_call_id || '')
  if (!tcId) return null
  const toolName = String(item.tool_name || '')

  // Backend doesn't persist ms timestamps; for ordering we synthesize a stable-ish value from seq.
  // This is enough to render historical ordering deterministically for one run.
  const startSeq = typeof item.start_seq === 'number' ? item.start_seq : 0

  let status: ToolCallEvidence['status'] = 'running'
  const s = typeof item.status === 'string' ? item.status : ''
  if (s === 'finished') status = 'finished'
  else if (s === 'error') status = 'error'
  else if (s === 'approval_required') status = 'approval'

  const rawOutput = typeof item.output === 'string' ? item.output : ''
  const rawLog = typeof item.log === 'string' ? item.log : ''
  const rawStderr = typeof item.stderr === 'string' ? item.stderr : ''

  const evidence: ToolCallEvidence = {
    tool_call_id: tcId,
    tool_name: toolName || 'Tool',
    status,
    output: truncateTraceText(rawOutput),
    startTime: startSeq,
    endTime: typeof item.end_seq === 'number' ? item.end_seq : undefined,
    arguments: item.arguments,
  }

  // Support new channel-based fields
  if (rawLog) evidence.log = truncateTraceText(rawLog)
  if (rawStderr) evidence.stderr = truncateTraceText(rawStderr)
  if (typeof (item as any).args_text === 'string' && (item as any).args_text) {
    evidence.streamingArgs = (item as any).args_text
  }
  if (item.progress && typeof item.progress === 'object') {
    evidence.progress = item.progress as ProgressInfo
  }
  
  return evidence
}

type HydrationMode = 'summary' | 'full'

export type UseExecutionLogOptions = {
  autoHydrate?: boolean
  summaryOnly?: boolean
  maxPages?: number
  batchLimit?: number
}

type HydrateOptions = Omit<UseExecutionLogOptions, 'autoHydrate'> & {
  force?: boolean
}

export function useExecutionLog(
  projectId: string | null,
  runId: string | null,
  options: UseExecutionLogOptions = {},
) {
  const [toolEvidences, setToolEvidences] = useState<Map<string, ToolCallEvidence>>(new Map())
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Keep last hydrated seq for optional incremental refresh usage later.
  const lastHydratedSeqRef = useRef<number>(0)
  const hydratedModeRef = useRef<HydrationMode | null>(null)

  const hydrateGenRef = useRef(0)

  const autoHydrate = options.autoHydrate ?? true
  const defaultSummaryOnly = options.summaryOnly ?? false
  const defaultMaxPages = options.maxPages ?? (defaultSummaryOnly ? 1 : 50)
  const defaultBatchLimit = options.batchLimit ?? (defaultSummaryOnly ? 200 : 5000)

  const hydrate = useCallback(async (hydrateOptions?: HydrateOptions) => {
    if (!projectId || !runId) return
    const summaryOnly = hydrateOptions?.summaryOnly ?? defaultSummaryOnly
    const mode: HydrationMode = summaryOnly ? 'summary' : 'full'
    const currentMode = hydratedModeRef.current
    if (!hydrateOptions?.force) {
      if (mode === 'summary' && currentMode) return
      if (mode === 'full' && currentMode === 'full') return
    }

    const gen = ++hydrateGenRef.current
    setLoading(true)
    setError(null)
    try {
      let nextSeq = 0
      let hasMore = true
      let loopCount = 0
      const maxPages = Math.max(1, hydrateOptions?.maxPages ?? defaultMaxPages)
      const batchLimit = Math.max(1, hydrateOptions?.batchLimit ?? defaultBatchLimit)
      const accumulated = new Map<string, ToolCallEvidence>()

      while (hasMore && loopCount < maxPages) {
        if (gen !== hydrateGenRef.current) return
        const res = await api.getExecutionLog(projectId, runId, {
          since_seq: nextSeq,
          limit: batchLimit,
          include_output: !summaryOnly,
        })
        if (gen !== hydrateGenRef.current) return

        for (const it of res.items || []) {
          const ev = toEvidence(it)
          if (!ev) continue
          accumulated.set(ev.tool_call_id, ev)
        }

        if (res.has_more && typeof res.next_seq === 'number') {
          nextSeq = res.next_seq
          hasMore = true
        } else {
          hasMore = false
        }
        loopCount++
      }

      if (gen !== hydrateGenRef.current) return
      lastHydratedSeqRef.current = nextSeq
      hydratedModeRef.current = mode
      startTransition(() => {
        setToolEvidences(new Map(accumulated))
      })
    } catch (e) {
      if (gen !== hydrateGenRef.current) return
      setError(e instanceof Error ? e.message : 'hydrate_failed')
    } finally {
      if (gen === hydrateGenRef.current) setLoading(false)
    }
  }, [defaultBatchLimit, defaultMaxPages, defaultSummaryOnly, projectId, runId])

  const hydrateSummary = useCallback(() => {
    return hydrate({ summaryOnly: true, maxPages: 1, batchLimit: 200 })
  }, [hydrate])

  const hydrateFull = useCallback(() => {
    return hydrate({ summaryOnly: false, maxPages: 5, batchLimit: 5000 })
  }, [hydrate])

  useEffect(() => {
    hydratedModeRef.current = null
    setToolEvidences(new Map())
    if (autoHydrate) void hydrate()
    return () => {
      hydrateGenRef.current += 1
    }
  }, [autoHydrate, projectId, runId, hydrate])

  const applyToolStarted = useCallback((tcId: string, toolName: string, args: any) => {
    if (!tcId || !toolName) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      const baseStart = existing?.startTime ?? Date.now()
      next.set(tcId, {
        tool_call_id: tcId,
        tool_name: toolName,
        status: 'running',
        output: existing?.output || '',
        log: existing?.log || '',
        stderr: existing?.stderr || '',
        progress: existing?.progress,
        startTime: baseStart,
        arguments: args ?? existing?.arguments,
        streamingArgs: existing?.streamingArgs,
      })
      return next
    })
  }, [])

  const applyToolOutput = useCallback((tcId: string, chunk: string) => {
    if (!tcId || !chunk) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        const logText = truncateTraceText((existing.log || '') + chunk)
        next.set(tcId, {
          ...existing,
          log: logText,
          output: logText + (existing.stderr ? '\n' + existing.stderr : ''),
        })
      } else {
        const logText = truncateTraceText(chunk)
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: logText,
          log: logText,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolStderr = useCallback((tcId: string, chunk: string) => {
    if (!tcId || !chunk) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        const stderrText = truncateTraceText((existing.stderr || '') + chunk)
        next.set(tcId, {
          ...existing,
          stderr: stderrText,
          output: (existing.log || '') + (stderrText ? '\n' + stderrText : ''),
        })
      } else {
        const stderrText = truncateTraceText(chunk)
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: stderrText,
          stderr: stderrText,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolProgress = useCallback((tcId: string, progress: ProgressInfo) => {
    if (!tcId || !progress) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        next.set(tcId, { ...existing, progress })
      } else {
        // Create if not exists
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: '',
          progress,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolArgsDelta = useCallback((tcId: string, delta: string, toolName?: string) => {
    if (!tcId || !delta) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        // Limit total size to avoid UI lag for massive patches (keep last 32KB)
        const current = existing.streamingArgs || ''
        const combined = current + delta
        const truncated = truncateTraceText(combined)
        next.set(tcId, {
          ...existing,
          tool_name: toolName || existing.tool_name,
          streamingArgs: truncated,
        })
      } else {
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: toolName || 'Tool',
          status: 'running',
          output: '',
          streamingArgs: delta,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolResult = useCallback((tcId: string, result: any, toolName?: string) => {
    if (!tcId) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)

      // Align with backend semantics: ApprovalRequired is still pending.
      let status: ToolCallEvidence['status'] = 'finished'
      let rejectMessage = ''
      if (result && typeof result === 'object' && result.ok === false) {
        const et = String(result.error_type || '')
        if (et === 'ApprovalRequired') status = 'approval'
        // UserRejected is an intentional human action; do not treat as an error glow.
        else if (et === 'UserRejected') {
          status = 'finished'
          // Generate friendly rejection message
          const args = existing?.arguments || result?.arguments || {}
          const command = args.command || args.path || args.pattern || ''
          const preview = command ? `\n\n被拒绝的操作：\n${command}` : ''
          rejectMessage = `❌ 已拒绝\n\n此操作已被用户手动拒绝。如需继续，请在对话框中补充修正信息。${preview}`
        }
        else status = 'error'
      }

      if (existing) {
        const effectiveToolName = toolName || existing.tool_name
        let finalLog = rejectMessage || existing.log || ''
        
        // Fallback for tools that might not have emitted logs during execution
        if (!finalLog && result?.ok === true) {
          if (effectiveToolName === 'WriteFile') {
            finalLog = `Successfully written file to ${result.path || existing.arguments?.path || 'target path'}.`
          }
        }

        next.set(tcId, {
          ...existing,
          tool_name: effectiveToolName,
          status,
          log: finalLog,
          output: finalLog || (existing.stderr ? '\n' + existing.stderr : '') || '',
          endTime: Date.now(),
          result,
        })
      } else {
        const effectiveToolName = toolName || 'Tool'
        let finalLog = rejectMessage || ''
        
        if (!finalLog && result?.ok === true) {
          if (effectiveToolName === 'WriteFile') {
            finalLog = `Successfully written file to ${result.path || 'target path'}.`
          }
        }

        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: effectiveToolName,
          status,
          output: finalLog,
          log: finalLog,
          stderr: '',
          startTime: Date.now(),
          endTime: Date.now(),
          arguments: result?.arguments,
          result,
        })
      }
      return next
    })
  }, [])

  const applyToolFailed = useCallback((tcId: string, errorType: string, errorMessage: string) => {
    if (!tcId) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      const errText = `\n[ERROR] ${errorType}${errorMessage ? `: ${errorMessage}` : ''}`
      if (existing) {
        const stderrText = truncateTraceText((existing.stderr || '') + errText)
        next.set(tcId, {
          ...existing,
          status: 'error',
          stderr: stderrText,
          output: (existing.log || '') + (stderrText ? '\n' + stderrText : ''),
          endTime: Date.now(),
        })
      } else {
        const stderrText = truncateTraceText(errText)
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'error',
          output: stderrText,
          stderr: stderrText,
          startTime: Date.now(),
          endTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const stats = useMemo(() => {
    const values = Array.from(toolEvidences.values()).sort((a, b) => a.startTime - b.startTime)
    const hasRunning = values.some((e) => e.status === 'running')
    const hasApproval = values.some((e) => e.status === 'approval')
    const lastEvidence = values[values.length - 1]
    
    let heartbeatStatus: 'idle' | 'thinking' | 'executing' | 'approval' | 'success' | 'error' = 'idle'
    
    if (hasRunning) {
      heartbeatStatus = 'executing'
    } else if (hasApproval) {
      heartbeatStatus = 'approval'
    } else if (lastEvidence) {
      heartbeatStatus = lastEvidence.status === 'error' ? 'error' : 'success'
    }

    return { hasRunning, hasApproval, count: values.length, heartbeatStatus, lastEvidence }
  }, [toolEvidences])

  return {
    toolEvidences,
    setToolEvidences,
    hydrate,
    hydrateSummary,
    hydrateFull,
    loading,
    error,
    stats,
    // SSE incremental appliers:
    applyToolStarted,
    applyToolOutput,
    applyToolStderr,
    applyToolProgress,
    applyToolArgsDelta,
    applyToolResult,
    applyToolFailed,
    lastHydratedSeqRef,
  }
}

