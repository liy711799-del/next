import { memo, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ChevronUp, ChevronDown, ArrowDownCircle } from 'lucide-react'
import { VList, type VListHandle } from 'virtua'

import { type ProgressInfo } from '@/api/client'
import { Markdown } from '@/components/markdown/Markdown'
import { WorkspacePathChip } from '@/components/WorkspacePathChip'
import { canonicalPhaseFromEvidence, canonicalPhaseTraceBadge } from '@/utils/toolCanonicalPhase'
import { formatToolStatus } from '@/utils/toolUtils'
import { formatTraceParameters, formatDuration, summarizeToolResult } from '@/utils/traceDisplay'
import { isNearScrollEnd, traceContentFingerprint } from '@/utils/traceScroll'



export type HeartbeatStatus = 'idle' | 'thinking' | 'executing' | 'approval' | 'success' | 'error'

export function CrystalHeartbeat({ status, size = 8, className = "" }: { status: HeartbeatStatus, size?: number, className?: string }) {
  const baseClasses = "relative flex rounded-full shrink-0"
  const sizeStyle = { width: size, height: size }

  // High-intensity glow color
  const emeraldGlow = "shadow-[0_0_12px_rgba(16,185,129,0.8),0_0_4px_rgba(16,185,129,0.4)]"
  const amberGlow = "shadow-[0_0_12px_rgba(245,158,11,0.8),0_0_4px_rgba(245,158,11,0.4)]"
  const redGlow = "shadow-[0_0_12px_rgba(239,68,68,0.8),0_0_4px_rgba(239,68,68,0.4)]"

  switch (status) {
    case 'thinking':
      return (
        <div className={`${baseClasses} ${className}`} style={sizeStyle}>
          {/* Outer Burst */}
          <motion.span
            animate={{ 
              scale: [1, 2.2, 1.2],
              opacity: [0.5, 0, 0.5],
            }}
            transition={{ 
              duration: 0.8, 
              repeat: Infinity, 
              ease: "circOut",
              times: [0, 0.4, 1]
            }}
            className="absolute inline-flex h-full w-full rounded-full bg-emerald-400/40"
          />
          {/* Secondary Pulse */}
          <motion.span
            animate={{ 
              scale: [1, 1.6, 1],
              opacity: [0.8, 0.3, 0.8],
            }}
            transition={{ 
              duration: 0.4, 
              repeat: Infinity, 
              ease: "linear"
            }}
            className="absolute inline-flex h-full w-full rounded-full bg-emerald-500/60"
          />
          {/* Core */}
          <span className={`relative inline-flex rounded-full h-full w-full bg-emerald-500 ${emeraldGlow}`}></span>
        </div>
      )
    case 'executing':
      return (
        <div className={`${baseClasses} items-center justify-center ${className}`} style={sizeStyle}>
          {/* Subtle Pulse Wave */}
          <motion.span
            animate={{ 
              scale: [1, 2.5],
              opacity: [0.5, 0],
            }}
            transition={{ 
              duration: 1.5, 
              repeat: Infinity, 
              ease: "circOut"
            }}
            className="absolute inline-flex h-full w-full rounded-full bg-emerald-400/30"
          />
          {/* Breathing Core */}
          <motion.span 
            animate={{ 
              scale: [0.9, 1.1, 0.9],
              opacity: [0.8, 1, 0.8]
            }}
            transition={{ 
              duration: 2, 
              repeat: Infinity, 
              ease: "easeInOut"
            }}
            className={`relative inline-flex rounded-full h-full w-full bg-emerald-400 ${emeraldGlow}`}
          />
        </div>
      )
    case 'approval':
      return (
        <div className={`${baseClasses} ${className}`} style={sizeStyle}>
          <motion.span
            animate={{ 
              opacity: [1, 0.4, 1],
              scale: [1, 1.5, 1]
            }}
            transition={{ duration: 1.2, repeat: Infinity, ease: "backOut" }}
            className="absolute inline-flex h-full w-full rounded-full bg-amber-500/40"
          />
          <span className={`relative inline-flex rounded-full h-full w-full bg-amber-500 ${amberGlow}`}></span>
        </div>
      )
    case 'success':
      return (
        <div className={`${baseClasses} ${className}`} style={sizeStyle}>
          <span className={`relative inline-flex rounded-full h-full w-full bg-emerald-500 ${emeraldGlow}`}></span>
        </div>
      )
    case 'error':
      return (
        <div className={`${baseClasses} ${className}`} style={sizeStyle}>
          <motion.span 
            animate={{ scale: [1, 1.4, 1], opacity: [0.7, 0.2, 0.7] }}
            transition={{ duration: 0.5, repeat: Infinity, ease: "circOut" }}
            className="absolute inline-flex h-full w-full rounded-full bg-red-500 opacity-75"
          />
          <span className={`relative inline-flex rounded-full h-full w-full bg-red-500 ${redGlow}`}></span>
        </div>
      )
    default: // idle
      return (
        <div className={`${baseClasses} ${className}`} style={sizeStyle}>
          <span className="relative inline-flex rounded-full h-full w-full bg-muted-foreground/20"></span>
        </div>
      )
  }
}

export interface ToolCallEvidence {
  tool_call_id: string
  tool_name: string
  status: 'running' | 'finished' | 'error' | 'approval'
  output: string  // Backward compatibility: concatenated log + stderr
  log?: string  // Standard output channel
  stderr?: string  // Error output channel
  progress?: ProgressInfo  // Latest progress snapshot
  startTime: number
  endTime?: number
  arguments?: any
  streamingArgs?: string
  /** 后端结构化 result（仅实时 SSE 会话内有值；刷新水合不携带） */
  result?: any
}

function ProgressBar({ progress }: { progress: ProgressInfo }) {
  const { percent, current, total, unit, label } = progress
  
  let displayText = ''
  if (percent !== undefined && percent !== null) {
    displayText = `${Math.round(percent)}%`
    if (current !== undefined && total !== undefined && unit) {
      displayText += ` (${current}/${total} ${unit})`
    } else if (label) {
      displayText += ` · ${label}`
    }
  } else if (current !== undefined && total !== undefined) {
    displayText = `${current}/${total}${unit ? ` ${unit}` : ''}`
    if (label) displayText += ` · ${label}`
  } else if (label) {
    displayText = label
  }
  
  if (!displayText) return null
  
  return (
    <div className="px-4 py-2 border-b border-white/5">
      <div className="flex items-center gap-3">
        {percent !== undefined && percent !== null ? (
          <>
            <div className="flex-1 h-1.5 bg-white/10 rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-500/60 transition-all duration-300"
                style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
              />
            </div>
            <span className="text-[10px] font-medium text-muted-foreground/70 whitespace-nowrap">
              {displayText}
            </span>
          </>
        ) : (
          <span className="text-[10px] font-medium text-muted-foreground/70">{displayText}</span>
        )}
      </div>
    </div>
  )
}

/** 大字段（WriteFile content / SearchReplace diff）：独立滚动区 + 默认折叠，避免撑破布局。 */
function TraceBigFieldBlock({ label, value, charCount, truncated, isDark, defaultOpen }: {
  label: string; value: string; charCount: number; truncated: boolean; isDark: boolean; defaultOpen: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className={`rounded-xl border ${isDark ? 'bg-white/[0.02] border-white/5' : 'bg-black/[0.02] border-black/5'}`}>
      <button
        onClick={() => setOpen((v) => !v)}
        className={`w-full flex items-center justify-between px-4 py-2 text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-zinc-500' : 'text-zinc-400'}`}
      >
        <span>{label} · {charCount.toLocaleString()} chars{truncated ? ' (truncated)' : ''}</span>
        {open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
      </button>
      {open && (
        <pre className={`px-4 pb-4 text-[11px] font-mono leading-relaxed whitespace-pre-wrap break-all max-h-[360px] overflow-auto custom-scrollbar ${isDark ? 'text-zinc-400' : 'text-zinc-500'}`}>
          {value}
        </pre>
      )}
    </div>
  )
}

/** Raw parameters：默认折叠的原始 JSON（大字段已被占位）。 */
function RawJsonBlock({ rawJson, isDark }: { rawJson: string; isDark: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <div className={`rounded-xl border ${isDark ? 'bg-white/[0.02] border-white/5' : 'bg-black/[0.02] border-black/5'}`}>
      <button
        onClick={() => setOpen((v) => !v)}
        className={`w-full flex items-center justify-between px-4 py-2 text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-zinc-600' : 'text-zinc-400'}`}
      >
        <span>Raw parameters</span>
        {open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
      </button>
      {open && (
        <pre className={`px-4 pb-4 text-[11px] font-mono leading-relaxed whitespace-pre-wrap break-all max-h-[280px] overflow-auto custom-scrollbar ${isDark ? 'text-zinc-400' : 'text-zinc-500'}`}>
          {rawJson}
        </pre>
      )}
    </div>
  )
}

interface EvidenceBlockProps {
  evidence: ToolCallEvidence
  isDark: boolean
  defaultExpanded?: boolean
  onOpenFile?: (path: string) => void
}

const EvidenceBlock = memo(function EvidenceBlock({ evidence, isDark, defaultExpanded = false, onOpenFile }: EvidenceBlockProps) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded)
  const { tool_name, output, log, stderr, progress, status, arguments: args, streamingArgs, result } = evidence

  const phase = useMemo(() => canonicalPhaseFromEvidence(evidence), [evidence.status])
  const logText = log || (stderr ? '' : output) || ''
  const stderrText = stderr || ''
  const isFinished = phase === 'succeeded'
  /** 工具级失败 vs「已完成但带 stderr」分层，避免 FINISHED 徽章与 RUNTIME ERROR 同行混淆 */
  const isError = phase === 'failed'
  const stderrOnlyWhileOk = isFinished && stderrText.trim().length > 0

  // Show streaming args for long-running write/search/bash/plan tools
  const isStreamingArgsVisible = status === 'running' && !!streamingArgs && (
    tool_name === 'WriteFile' || 
    tool_name === 'SearchReplace' || 
    tool_name === 'Bash' ||
    tool_name === 'DeleteFile' ||
    tool_name === 'RestoreFile' ||
    tool_name === 'PermanentDeleteFile' ||
    tool_name === 'CreatePlan' ||
    tool_name === 'Write' || 
    tool_name === 'StrReplace'
  )

  // Lightweight content extraction for streaming JSON
  const cleanedArgs = useMemo(() => {
    if (!streamingArgs) return ''
    const s = streamingArgs.trim()
    
    // 1. Try to extract specific fields if it looks like a JSON object
    if (s.startsWith('{')) {
      try {
        // Find the first occurrence of common field names
        // Note: streamingArgs might be partial JSON, so we use regex for soft extraction
        if (tool_name === 'WriteFile' || tool_name === 'Write') {
          const match = s.match(/"content"\s*:\s*"([\s\S]*)"/)
          if (match) return match[1].replace(/\\n/g, '\n').replace(/\\"/g, '"').replace(/\\\\/g, '\\')
        }
        if (tool_name === 'SearchReplace' || tool_name === 'StrReplace') {
          const match = s.match(/"diff"\s*:\s*"([\s\S]*)"/) || s.match(/"new_string"\s*:\s*"([\s\S]*)"/)
          if (match) return `\`\`\`diff\n${match[1].replace(/\\n/g, '\n').replace(/\\"/g, '"').replace(/\\\\/g, '\\')}\n\`\`\``
        }
        if (tool_name === 'Bash') {
          const match = s.match(/"command"\s*:\s*"([\s\S]*)"/)
          if (match) return `\`\`\`bash\n${match[1].replace(/\\n/g, '\n').replace(/\\"/g, '"').replace(/\\\\/g, '\\')}\n\`\`\``
        }
      } catch (e) { /* ignore */ }
    }
    
    // 2. Fallback: Wrap in code block if it's a tool that likely produces code/config
    if (tool_name === 'CreatePlan') {
      return `\`\`\`json\n${s}\n\`\`\``
    }
    
    return s
  }, [streamingArgs, tool_name])

  const streamingLabel = useMemo(() => {
    // Use the same status formatter to keep copy consistent.
    const fmt = formatToolStatus({ phase: 'preparing', tool_name, arguments: args, streamingArgs })
    return fmt.traceHeader.endsWith('…') ? fmt.traceHeader : `${fmt.traceHeader}…`
  }, [tool_name, args, streamingArgs])

  const headerText = useMemo(() => {
    const fmtPhase =
      phase === 'running'
        ? 'running'
        : phase === 'pending_approval'
          ? 'approval'
          : phase === 'failed'
            ? 'error'
            : phase === 'planned'
              ? 'preparing'
              : 'success'
    const fmt = formatToolStatus({ phase: fmtPhase, tool_name, arguments: args, streamingArgs, progress })
    return fmt.traceHeader
  }, [phase, tool_name, args, streamingArgs, progress])

  // 参数拆分：摘要行 + 大字段（截断）+ rawJson（大字段占位），避免 27KB 撑破布局/阻塞主线程
  const params = useMemo(() => formatTraceParameters(tool_name, args), [tool_name, args])
  // 结构化 result 摘要（UseSkill plan_trigger / CreatePlan message 等）
  const resultRows = useMemo(() => summarizeToolResult(tool_name, result), [tool_name, result])
  const durationText = useMemo(() => formatDuration(evidence.startTime, evidence.endTime), [evidence.startTime, evidence.endTime])
  // 流式 Markdown 渲染做并发合批，SSE 密集时不阻塞
  const deferredCleanedArgs = useDeferredValue(cleanedArgs)

  return (
    <div className="flex flex-col mb-1 last:mb-0 group/item transition-all">
      {/* Premium Crystal Header */}
      <div 
        className={`flex items-center gap-4 py-2.5 px-6 cursor-pointer transition-all ${
          isDark ? 'hover:bg-white/[0.03]' : 'hover:bg-black/[0.02]'
        }`}
        onClick={() => setIsExpanded(!isExpanded)}
      >
        {/* Glow Status Pulse */}
        <div className={`w-1.5 h-1.5 rounded-full transition-all duration-700 ${
          isError
            ? 'bg-red-500 shadow-[0_0_10px_rgba(239,68,68,0.8)]'
            : isFinished
              ? stderrOnlyWhileOk
                ? 'bg-amber-500 shadow-[0_0_10px_rgba(245,158,11,0.5)]'
                : 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.6)]'
              : 'bg-amber-500 shadow-[0_0_10px_rgba(245,158,11,0.6)] animate-pulse'
        }`} />

        <div className="flex items-baseline gap-3 flex-1 min-w-0">
          <span className={`text-[13px] font-bold tracking-tight font-mono ${isDark ? 'text-zinc-100' : 'text-zinc-800'}`}>
            {headerText || tool_name}
          </span>
        </div>

        <div className="flex items-center gap-4">
          {durationText && (
            <span className={`text-[10px] font-mono tabular-nums ${isDark ? 'text-zinc-600' : 'text-zinc-400'}`}>
              {durationText}
            </span>
          )}
          <span className={`text-[10px] font-bold font-mono tracking-widest px-2 py-0.5 rounded-md border ${
            isError
              ? 'text-red-500/80 border-red-500/20 bg-red-500/5'
              : isFinished
                ? stderrOnlyWhileOk
                  ? 'text-amber-500/80 border-amber-500/20 bg-amber-500/5'
                  : 'text-emerald-500/80 border-emerald-500/20 bg-emerald-500/5'
                : 'text-amber-500/80 border-amber-500/20 bg-amber-500/5'
          }`}>
            {canonicalPhaseTraceBadge(phase)}
            {stderrOnlyWhileOk ? ' · STDERR' : ''}
          </span>
          <div className={`transition-all duration-300 ${isExpanded ? 'rotate-0 opacity-40' : 'rotate-0 opacity-0 group-hover/item:opacity-40'}`}>
            {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </div>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {isExpanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="px-6 pb-6 flex flex-col gap-4">
              {/* Arguments — 摘要行 + 大字段（截断/折叠）+ Raw JSON（折叠） */}
              {args && (
                <div className={`p-4 rounded-xl border flex flex-col gap-3 ${
                  isDark ? 'bg-white/[0.02] border-white/5 shadow-inner' : 'bg-black/[0.02] border-black/5 shadow-inner'
                }`}>
                  <div className={`text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-zinc-600' : 'text-zinc-400'}`}>Parameters</div>

                  {params.summaryRows.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      {params.summaryRows.map((row, i) => (
                        <div key={i} className="flex items-baseline gap-2 text-[11px] font-mono">
                          <span className={`shrink-0 ${isDark ? 'text-zinc-600' : 'text-zinc-400'}`}>{row.label}</span>
                          {row.isPath && onOpenFile ? (
                            <WorkspacePathChip path={row.value} onOpen={(p) => onOpenFile(p)} variant="compact" />
                          ) : (
                            <span className={`break-all ${isDark ? 'text-zinc-300' : 'text-zinc-600'}`}>{row.value}</span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {params.bigFields.map((f) => (
                    <TraceBigFieldBlock
                      key={f.label}
                      label={f.label}
                      value={f.value}
                      charCount={f.charCount}
                      truncated={f.truncated}
                      isDark={isDark}
                      defaultOpen={false}
                    />
                  ))}

                  {(params.summaryRows.length > 0 || params.bigFields.length > 0) ? (
                    <RawJsonBlock rawJson={params.rawJson} isDark={isDark} />
                  ) : (
                    <pre className={`text-[11px] font-mono leading-relaxed whitespace-pre-wrap break-all max-h-[280px] overflow-auto custom-scrollbar ${isDark ? 'text-zinc-400' : 'text-zinc-500'}`}>
                      {params.rawJson}
                    </pre>
                  )}
                </div>
              )}

              {/* Result summary — UseSkill plan_trigger / CreatePlan message 等高价值证据 */}
              {resultRows.length > 0 && (
                <div className={`p-4 rounded-xl border flex flex-col gap-2 ${
                  isDark ? 'bg-white/[0.02] border-white/5' : 'bg-black/[0.02] border-black/5'
                }`}>
                  <div className={`text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-zinc-600' : 'text-zinc-400'}`}>Result</div>
                  {resultRows.map((row, i) => (
                    <div key={i} className={`flex items-baseline gap-2 text-[11px] ${
                      row.error ? 'text-red-400/80' : row.emphasis ? 'text-emerald-500/90' : isDark ? 'text-zinc-300' : 'text-zinc-600'
                    }`}>
                      <span className={`shrink-0 font-mono font-bold ${row.emphasis ? 'text-emerald-500/70' : isDark ? 'text-zinc-600' : 'text-zinc-400'}`}>{row.label}</span>
                      <span className="break-words leading-relaxed">{row.value}</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Streaming Arguments Preview */}
              {isStreamingArgsVisible && (
                <div className={`p-4 rounded-xl border ${
                  isDark ? 'bg-white/[0.02] border-white/5' : 'bg-black/[0.02] border-black/5'
                } border-dashed`}>
                  <div className="flex items-center justify-between mb-2">
                    <div className={`text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-emerald-500/60' : 'text-emerald-600/60'}`}>
                      {streamingLabel}
                    </div>
                    <div className="flex gap-1">
                      <div className="w-1 h-1 rounded-full bg-emerald-500/40 animate-pulse" />
                      <div className="w-1 h-1 rounded-full bg-emerald-500/40 animate-pulse [animation-delay:0.2s]" />
                      <div className="w-1 h-1 rounded-full bg-emerald-500/40 animate-pulse [animation-delay:0.4s]" />
                    </div>
                  </div>
                  <div className={`text-[11px] font-mono leading-relaxed max-h-[400px] overflow-y-auto overflow-x-auto custom-scrollbar ${isDark ? 'text-emerald-500/40' : 'text-emerald-600/40'}`}>
                    <Markdown
                      content={deferredCleanedArgs}
                      theme={isDark ? 'dark' : 'light'}
                    />
                  </div>
                </div>
              )}

              {progress && <div className="py-1"><ProgressBar progress={progress} /></div>}
              
              {/* Stdout - Minimalist Terminal */}
              {logText.trim() && (
                <div className={`rounded-xl border overflow-hidden ${
                  isDark ? 'bg-[#080808] border-white/5 shadow-2xl' : 'bg-[#121212] border-black/10 shadow-lg'
                }`}>
                  <div className="flex items-center justify-between px-4 py-2 border-b border-white/5 bg-white/[0.02]">
                    <div className="flex gap-1.5">
                      <div className="w-2 h-2 rounded-full bg-zinc-700" />
                      <div className="w-2 h-2 rounded-full bg-zinc-700" />
                      <div className="w-2 h-2 rounded-full bg-zinc-700" />
                    </div>
                    <span className="text-[9px] font-bold text-zinc-600 uppercase tracking-[0.2em]">Console Output</span>
                  </div>
                  <pre className="p-5 whitespace-pre-wrap font-mono text-[11px] leading-relaxed break-all custom-scrollbar max-h-[600px] overflow-y-auto text-emerald-500/90 selection:bg-emerald-500/20">
                    {logText}
                  </pre>
                </div>
              )}

              {stderrText.trim() && (
                <div
                  className={`p-4 rounded-xl border font-mono text-[11px] leading-relaxed ${
                    isError
                      ? 'border-red-500/10 bg-red-500/5 text-red-400/80'
                      : 'border-amber-500/15 bg-amber-500/5 text-amber-800/80 dark:text-amber-200/80'
                  }`}
                >
                  <div className="mb-1 text-[9px] font-bold uppercase opacity-40 tracking-widest">
                    {isError ? 'Runtime Error' : 'Stderr'}
                  </div>
                  <pre className="whitespace-pre-wrap break-all">{stderrText}</pre>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}, (prev, next) => {
  // 仅当影响渲染的关键字段变化时才重渲染——长 run 下避免任一工具更新触发全部 block 重渲染
  const a = prev.evidence
  const b = next.evidence
  return (
    prev.isDark === next.isDark &&
    prev.defaultExpanded === next.defaultExpanded &&
    prev.onOpenFile === next.onOpenFile &&
    a.tool_call_id === b.tool_call_id &&
    a.status === b.status &&
    a.endTime === b.endTime &&
    (a.log?.length || 0) === (b.log?.length || 0) &&
    (a.stderr?.length || 0) === (b.stderr?.length || 0) &&
    (a.streamingArgs?.length || 0) === (b.streamingArgs?.length || 0) &&
    a.arguments === b.arguments &&
    a.result === b.result &&
    a.progress === b.progress
  )
})

// Separate component for the Side Panel version to be used in FlexibleLayout's rightPanel
/**
 * 心跳只对「最新一次执行状态」负责：running > approval > 最后一条 evidence 的结果。
 * 这样 Agent 中途出错、随后自动修复成功后，灯不会一直停在红色。
 */
export function deriveTraceHeartbeat(evidences: ToolCallEvidence[]): HeartbeatStatus {
  if (evidences.length === 0) return 'idle'
  if (evidences.some((e) => e.status === 'running')) return 'executing'
  if (evidences.some((e) => e.status === 'approval')) return 'approval'
  const last = evidences[evidences.length - 1]
  return last.status === 'error' ? 'error' : 'success'
}

export const CrystalTraceSidePanel = memo(function CrystalTraceSidePanel({
  toolEvidences,
  isDark,
  onOpenFile,
}: {
  toolEvidences: Map<string, ToolCallEvidence>
  isDark: boolean
  onOpenFile?: (path: string) => void
}) {
  const vListRef = useRef<VListHandle>(null)
  const [isTailLocked, setIsTailLocked] = useState(true)

  const evidences = useMemo(() => Array.from(toolEvidences.values()).sort((a, b) => a.startTime - b.startTime), [toolEvidences])
  const fingerprint = useMemo(() => traceContentFingerprint(evidences), [evidences])

  useEffect(() => {
    setIsTailLocked(true)
    const len = evidences.length
    if (len > 0) vListRef.current?.scrollToIndex(len - 1, { align: 'end' })
  }, [])

  useEffect(() => {
    if (!isTailLocked) return
    const len = evidences.length
    if (len > 0) vListRef.current?.scrollToIndex(len - 1, { align: 'end' })
  }, [fingerprint, isTailLocked, evidences.length])

  const scrollToEnd = () => {
    setIsTailLocked(true)
    const len = evidences.length
    if (len > 0) vListRef.current?.scrollToIndex(len - 1, { align: 'end', smooth: true })
  }

  return (
    <div className="flex flex-col h-full relative">
      <VList
        ref={vListRef}
        className="flex-1 min-h-0 py-6 custom-scrollbar relative"
        bufferSize={800}
        style={{
          maskImage: 'linear-gradient(to bottom, black calc(100% - 64px), transparent 100%)',
          WebkitMaskImage: 'linear-gradient(to bottom, black calc(100% - 64px), transparent 100%)',
        }}
        onScroll={(offset) => {
          const v = vListRef.current
          if (!v) return
          setIsTailLocked(isNearScrollEnd(offset, v.scrollSize, v.viewportSize))
        }}
      >
        {evidences.map((ev) => (
          <div key={ev.tool_call_id}>
            <EvidenceBlock
              evidence={ev}
              isDark={isDark}
              defaultExpanded={ev.status === 'running' || ev.status === 'error' || ev.status === 'approval'}
              onOpenFile={onOpenFile}
            />
          </div>
        ))}
        <div className="h-16 w-full shrink-0" />
      </VList>

      {/* Follow Tail Button - Side Panel Style */}
      <AnimatePresence>
        {!isTailLocked && (
          <motion.button
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.9 }}
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={scrollToEnd}
            className={`absolute bottom-10 right-10 z-30 flex items-center gap-2 px-4 py-2 rounded-2xl border backdrop-blur-xl shadow-2xl transition-all ${
              isDark 
                ? 'bg-white/10 border-white/10 text-white shadow-black/40' 
                : 'bg-black/5 border-black/5 text-black shadow-zinc-200'
            }`}
          >
            <ArrowDownCircle size={16} className="animate-bounce" />
            <span className="text-[11px] font-bold uppercase tracking-[0.1em]">Jump to End</span>
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  )
})
