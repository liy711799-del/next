import { useMemo, useState, useEffect, useRef } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Check, ChevronDown, ChevronRight, Loader2, X } from 'lucide-react'

import type { Plan } from '@/components/PlanStrip'
import { ToolStatusItem, type ToolCallStatus } from '@/components/ToolStatusItem'
import type { PlanCachePrefixByToolCallId } from '@/utils/planToolDisplay'

function summarizeToolName(name: string) {
  if (!name) return 'Tool'
  return name
}

function extractHint(tc: ToolCallStatus) {
  const a = tc.arguments || {}
  const p = typeof a?.path === 'string' ? a.path : ''
  const pat = typeof a?.pattern === 'string' ? a.pattern : ''
  const hint = p || pat
  if (!hint) return ''
  return hint.length > 36 ? `${hint.slice(0, 36)}…` : hint
}

export function ToolStatusPill(props: {
  toolCalls: ToolCallStatus[]
  defaultOpen?: boolean
  projectId?: string
  runId?: string
  theme?: 'light' | 'dark'
  activePlan?: Plan | null
  planCachePrefixByToolCallId?: PlanCachePrefixByToolCallId
  onOpenFile?: (path: string) => void
  onDone?: () => void
}) {
  const { toolCalls, defaultOpen, projectId, runId, theme, activePlan, planCachePrefixByToolCallId = {}, onOpenFile, onDone } = props
  
  const needsAttention = useMemo(
    () => toolCalls.some(
      (tc) => tc.status === 'approval_required' || tc.status === 'rejected' || tc.status === 'running',
    ),
    [toolCalls],
  )

  const [open, setOpen] = useState(!!defaultOpen || needsAttention)
  const wasActiveRef = useRef(needsAttention)

  useEffect(() => {
    if (toolCalls.some((tc) => tc.status === 'approval_required')) {
      setOpen(true)
    }
    if (wasActiveRef.current && !needsAttention) {
      setOpen(false)
    }
    wasActiveRef.current = needsAttention
  }, [toolCalls, needsAttention])

  const meta = useMemo(() => {
    // Avoid Array.prototype.findLast for compatibility; we scan from tail.
    const running = [...toolCalls].reverse().find((t) => t.status === 'running')
    const failed = [...toolCalls].reverse().find((t) => t.status === 'error')
    const doneCount = toolCalls.filter((t) => t.status === 'done').length
    const total = toolCalls.length
    const state: 'running' | 'error' | 'done' = running ? 'running' : failed ? 'error' : 'done'

    if (state === 'running' && running) {
      const hint = extractHint(running)
      return {
        state,
        text: `${summarizeToolName(running.tool_name)}${hint ? ` · ${hint}` : ''}`,
        key: `running:${running.tool_call_id}`,
        total,
        doneCount,
      }
    }

    if (state === 'error' && failed) {
      return {
        state,
        text: `${summarizeToolName(failed.tool_name)} · failed`,
        key: `error:${failed.tool_call_id}`,
        total,
        doneCount,
      }
    }

    // done
    const hasApprovals = toolCalls.some(t => !!t.approval_id)
    return {
      state,
      text: hasApprovals ? `${total} actions (approved)` : `${total} actions`,
      key: `done:${total}:${doneCount}:${hasApprovals}`,
      total,
      doneCount,
    }
  }, [toolCalls])

  const icon =
    meta.state === 'running' ? (
      <Loader2 size={14} className="animate-spin text-muted-foreground/60" />
    ) : meta.state === 'error' ? (
      <X size={14} className="text-red-500/80" />
    ) : toolCalls.some(t => !!t.approval_id) ? (
      <Check size={14} className="text-emerald-600 font-bold" />
    ) : (
      <Check size={14} className="text-emerald-500/80" />
    )

  return (
    <div className="mb-6 w-full">
      <div className="flex w-full items-center">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={[
            'group flex w-fit items-center justify-between gap-3 rounded-full px-3 py-1.5 text-left text-xs transition-all border shadow-sm active:scale-[0.98]',
            meta.state === 'running'
              ? 'bg-muted/10 dark:bg-muted/5 border-muted/20 hover:bg-muted/20 dark:hover:bg-muted/10'
              : meta.state === 'error'
                ? 'bg-red-500/5 dark:bg-red-500/10 border-red-500/20 hover:bg-red-500/10 dark:hover:bg-red-500/20'
                : toolCalls.some(t => !!t.approval_id)
                  ? 'bg-emerald-500/5 dark:bg-emerald-500/10 border-emerald-500/20 hover:bg-emerald-500/10 dark:hover:bg-emerald-500/20 shadow-emerald-500/5'
                  : 'bg-muted/10 dark:bg-muted/5 border-muted/20 hover:bg-muted/20 dark:hover:bg-muted/10',
          ].join(' ')}
        >
          <div className="flex min-w-0 items-center gap-2">
            <div className="shrink-0">{icon}</div>
            <div className="relative min-w-0 overflow-hidden">
              <AnimatePresence mode="wait">
                <motion.div
                  key={meta.key}
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 6 }}
                  transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] as const }}
                  className="truncate text-[11px] font-semibold tracking-tight"
                >
                  {meta.state === 'running' ? (
                    <span className="text-muted-foreground/80">
                      <span className="text-foreground/90">Running</span> · {meta.text}
                    </span>
                  ) : meta.state === 'error' ? (
                    <span className="text-red-600 dark:text-red-400 font-bold uppercase tracking-wider text-[10px]">Error · {meta.text}</span>
                  ) : toolCalls.some(t => !!t.approval_id) ? (
                    <span className="text-emerald-700 dark:text-emerald-400 font-bold uppercase tracking-wider text-[10px]">Approved · {meta.text}</span>
                  ) : (
                    <span className="text-muted-foreground/80 font-medium">{meta.text}</span>
                  )}
                </motion.div>
              </AnimatePresence>
            </div>
          </div>
          <div className="shrink-0 text-muted-foreground/30 transition-colors group-hover:text-muted-foreground/60">
            {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
          </div>
        </button>
      </div>

      <AnimatePresence>
        {open ? (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] as const }}
            className="mt-3 overflow-hidden"
          >
            <div className="space-y-1.5">
              {toolCalls.map((tool) => (
                <ToolStatusItem
                  key={tool.tool_call_id}
                  tool={tool}
                  projectId={projectId}
                  runId={runId}
                  theme={theme}
                  activePlan={activePlan}
                  planCacheBefore={planCachePrefixByToolCallId[tool.tool_call_id] ?? {}}
                  onOpenFile={onOpenFile}
                  onDone={onDone}
                />
              ))}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  )
}

