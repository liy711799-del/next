/**
 * ChatPage — 主聊天页
 *
 * 负责：对话列表、SSE 流式消息、@ 提及 / 技能选择、输入框、右侧 Inspector Dock
 * （Live Trace + 文件查看）、审批卡片、LLM Debug 等。单文件体积较大，建议按拆分方案逐步模块化。
 */
import { startTransition, useEffect, useMemo, useRef, useState, useCallback, memo } from 'react'
import { flushSync } from 'react-dom'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { VList, type VListHandle } from 'virtua'

import { AnimatePresence, motion } from 'framer-motion'
import { FileText, GitBranch, Paperclip, Sparkles, Square, Wrench, Zap } from 'lucide-react'

import { api, type FileTreeNode } from '@/api/client'
import { AttachmentCard } from '@/components/AttachmentCard'
import { ContextShelf } from '@/components/ContextShelf'
import { RightDock } from '@/components/dock/RightDock'
import { message } from '@/components/message'
import { FlexibleLayout } from '@/components/layout/FlexibleLayout'
import { MentionPicker } from '@/components/MentionPicker'
import { ToolApprovalCard } from '@/components/ToolApprovalCard'
import { ToolStatusItem, type ToolCallStatus } from '@/components/ToolStatusItem'
import { ToolStatusPill } from '@/components/ToolStatusPill'
import { Markdown } from '@/components/markdown/Markdown'
import { WorkspacePathChip } from '@/components/WorkspacePathChip'
import {
  collectSkillsFromTree,
  extractSkillPickerSummary,
  formatSkillZhLabel,
  parseSkillFrontmatter,
} from '@/utils/skillPicker'
import {
  formatWorkspaceMentionRelPath,
  mentionInputChipClass,
  tokenizeMentions,
} from '@/utils/workspaceMentions'
import { syncMentionFromInput } from '@/utils/mentionFromInput'
import { useExecutionLog } from '@/hooks/useExecutionLog'
import { useRightDock, normalizeDockPath, LLM_DEBUG_TAB_ID } from '@/hooks/useRightDock'
import { shouldOpenPreviewInNewTab } from '@/utils/fileKind'
import { openPreviewInNewTab } from '@/utils/previewUrl'
import { traceContentFingerprint } from '@/utils/traceScroll'
import { useFeishuSyncOnEnter } from '@/hooks/useFeishuSyncOnEnter'
import { useRunSnapshot } from '@/hooks/useRunSnapshot'
import { useTraceContext } from '@/hooks/useTraceContext'
import { type Plan } from '@/components/PlanStrip'
import { PlanStartButton } from '@/components/PlanStartButton'
import { computePlanSignature, normalizePlan, promotePlanIfAllStepsDone } from '@/utils/planSignature'
import { toPendingApprovals } from '@/utils/pendingApprovals'
import { type LLMInteractionEvent } from '@/components/LLMDebugDrawer'
import { type HeartbeatStatus } from '@/components/CrystalTrace'
import { ManageProfilesModal } from '@/components/ManageProfilesModal'
import { ProductFeedbackPanel } from '@/components/feedback/ProductFeedbackPanel'
import { ChatMessage, ChatBlock, StreamEnvelope } from '@/types/chat'
import { hydrateTurns, applyTurnEvents, syncApprovalsIntoMessages } from '@/utils/TurnAssembler'
import {
  isActiveTextSelection,
  isNearScrollEnd,
  mergeStreamingMessages,
  messageStreamFingerprint,
  shouldLoadOlderHistory,
  shouldSkipTimelineSeq,
} from '@/utils/chatScroll'
import { filterQueueItemsNotInTimeline, pruneQueuedInputByTurnId } from '@/utils/runQueueSync'
import { downloadRunDebugLog } from '@/utils/downloadRunDebugLog'
import {
  buildChatPath,
  type ChatNavState,
  DEFAULT_RUN_NAME,
  isPlaceholderRunName,
  resolveRunDisplayName,
} from '@/utils/chatRoute'
import {
  clearActiveTraceId,
  resolveTraceIdForCurrentRun,
  setActiveTraceId,
  trackTraceEvent,
} from '@/utils/trace'
import { sanitizeUrl } from '@/utils/traceSanitize'
import {
  formatSessionElapsed,
  isActiveRunStatus,
  parseSessionTimestamp,
  resolveCurrentTurnStartMs,
} from '@/utils/formatSessionElapsed'
import { ChatClickEvent } from '@/constants/analyticsEvents'
import { LEGACY_REQUIRED_PROTOCOL } from '@/constants/agent'
import { usePageAnalytics } from '@/hooks/usePageAnalytics'
import { useTheme } from '@/context/ThemeContext'
import { useAuth } from '@/store/auth'
import { filterLLMProfilesByProtocol } from '@/utils/llmProfiles'
import {
  type PlanCachePrefixByToolCallId,
  buildPlanCachePrefixByToolCallId,
} from '@/utils/planToolDisplay'

/** LLM 模型档位：id + 展示用 label */
type LLMProfile = {
  id: string
  label: string
  protocol?: string | null
}

// #region Utils
/** 从工具完成态提取被修改的文件路径（WriteFile / SearchReplace）。 */
function extractChangedToolPath(toolName: string, state: Record<string, unknown>): string | null {
  if (toolName !== 'WriteFile' && toolName !== 'SearchReplace') return null
  const result = state.result as Record<string, unknown> | undefined
  const args = (state.arguments ?? result?.arguments) as Record<string, unknown> | undefined
  const p = result?.path ?? args?.path
  return typeof p === 'string' && p.trim() ? p : null
}

/** 将相对路径格式化为 @ 提及字符串，含空格等用 @「path」 */
function formatMention(relPath: string): string {
  if (!relPath) return ''
  if (relPath.includes(' ') || relPath.includes('「') || relPath.includes('」')) {
    return `@「${relPath}」`
  }
  return `@${relPath}`
}

/** 技能选择浮层：基于文件树列出 atoms/skills 下的 SKILL.md，点击插入 @ 提及 */
function SkillPicker({
  open,
  onClose,
  onSelect,
  onPreview,
  tree,
  projectId,
}: {
  open: boolean
  onClose: () => void
  onSelect: (path: string) => void
  onPreview: (path: string) => void
  tree: FileTreeNode | null
  projectId: string | null
}) {
  const skills = useMemo(() => collectSkillsFromTree(tree), [tree])
  const [summaries, setSummaries] = useState<Record<string, string>>({})
  const loadedSummaryPathsRef = useRef<Set<string>>(new Set())

  useEffect(() => {
    if (!open) {
      loadedSummaryPathsRef.current = new Set()
      return
    }
    if (!projectId || skills.length === 0) return

    let cancelled = false
    const pathsToLoad = skills
      .map((s) => s.path)
      .filter((p) => !loadedSummaryPathsRef.current.has(p))
    if (pathsToLoad.length === 0) return

    void Promise.all(
      pathsToLoad.map(async (path) => {
        try {
          const res = await api.filesContent(projectId, path, { limit: 25 })
          const { description } = parseSkillFrontmatter(res.content || '')
          const summary = extractSkillPickerSummary(description)
          return { path, summary }
        } catch {
          return { path, summary: '' }
        }
      }),
    ).then((results) => {
      if (cancelled) return
      for (const { path } of results) loadedSummaryPathsRef.current.add(path)
      setSummaries((prev) => {
        const next = { ...prev }
        for (const { path, summary } of results) {
          next[path] = summary
        }
        return next
      })
    })

    return () => {
      cancelled = true
    }
  }, [open, projectId, skills])

  if (!open) return null

  return (
    <AnimatePresence>
      <div key="skillpicker-backdrop" className="fixed inset-0 z-40" onClick={onClose} />
      <motion.div
        key="skillpicker-panel"
        initial={{ opacity: 0, y: 10, scale: 0.95 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 10, scale: 0.95 }}
        className="absolute bottom-full left-12 z-50 mb-3 w-80 overflow-hidden rounded-2xl border border-border/40 bg-background/95 p-2 shadow-2xl backdrop-blur-xl"
      >
        <div className="mb-2 border-b border-border/30 px-2 py-1.5">
          <div className="text-xs font-semibold text-foreground">技能列表</div>
          <div className="mt-0.5 text-[10px] text-muted-foreground">
            选择技能后自动填入对话输入框
          </div>
        </div>
        <div className="max-h-60 space-y-0.5 overflow-y-auto">
          {skills.length === 0 ? (
            <div className="px-2 py-4 text-center text-xs text-muted-foreground/40">
              未发现技能手册
            </div>
          ) : (
            skills.map((s) => (
              <div
                key={s.path}
                className="flex w-full items-start gap-2 rounded-xl px-2 py-2 transition-colors hover:bg-muted/50"
              >
                <Wrench size={14} className="mt-0.5 flex-shrink-0 text-purple-500/50" />
                <button
                  type="button"
                  onClick={() => onSelect(s.path)}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="text-xs font-medium text-foreground">
                    {formatSkillZhLabel(s.name)}
                  </div>
                  <div className="mt-0.5 truncate text-[10px] text-muted-foreground/60">
                    {s.path in summaries ? summaries[s.path] : '…'}
                  </div>
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation()
                    onPreview(s.path)
                  }}
                  className="mt-0.5 flex-shrink-0 rounded-md p-1 text-muted-foreground/50 transition-colors hover:bg-muted hover:text-foreground"
                  title="查看技能手册"
                >
                  <FileText size={14} />
                </button>
              </div>
            ))
          )}
        </div>
      </motion.div>
    </AnimatePresence>
  )
}
// #endregion Utils

// #region Components
/** 输入框 overlay 用：将内容按 token 渲染，mention 显示为技能/文件夹/文件等样式 */
function renderInputTokens(content: string, tree: FileTreeNode | null) {
  if (!content) return null
  const tokens = tokenizeMentions(content)
  return tokens.map((token, i) => {
    if (token.type === 'mention') {
      const path = token.path || ''
      return (
        <span key={i} className={mentionInputChipClass(path, tree)}>
          {token.content}
        </span>
      )
    }
    return <span key={i}>{token.content}</span>
  })
}

/** 思考中动效：三个小点 bounce */
function ThinkDots() {
  return (
    <div className="flex items-center gap-0.5">
      <div className="h-1 w-1 animate-bounce rounded-full bg-current [animation-delay:-0.32s]" />
      <div className="h-1 w-1 animate-bounce rounded-full bg-current [animation-delay:-0.16s]" />
      <div className="h-1 w-1 animate-bounce rounded-full bg-current" />
    </div>
  )
}

/** 灯泡图标，用于 Thinking 开关与思考过程展示 */
function ThinkingIcon(props: { size?: number; className?: string }) {
  const size = props.size ?? 16
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={props.className}
    >
      <path d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 1 1 7.072 0l-.548.547A3.374 3.374 0 0 1 14 18.469V19a2 2 0 1 1-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547Z" />
    </svg>
  )
}

/** 消息操作按钮：复制、重试等，统一样式与阻止冒泡 */
function ActionIcon(props: { title: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      title={props.title}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        props.onClick()
      }}
      className="flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground/60 transition-colors hover:bg-muted/50 hover:text-foreground active:scale-95"
    >
      {props.children}
    </button>
  )
}

/** Header dot: reflects run status via state machine, falls back to SSE connectivity. */
function RunStatusIndicator({ runStatus, connected }: { runStatus: string; connected: boolean }) {
  if (!connected) {
    return <span className="h-2 w-2 rounded-full bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.4)] transition-colors duration-500" />
  }
  if (runStatus === 'running' || runStatus === 'queued') {
    return (
      <span className="relative inline-flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
      </span>
    )
  }
  if (runStatus === 'awaiting_approval') {
    return (
      <span className="relative inline-flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-amber-500" />
      </span>
    )
  }
  if (runStatus === 'interrupted') {
    return <span className="h-2 w-2 rounded-full bg-orange-400/80 transition-colors duration-500" />
  }
  if (runStatus === 'error') {
    return <span className="h-2 w-2 rounded-full bg-red-400/80 shadow-[0_0_8px_rgba(239,68,68,0.4)] transition-colors duration-500" />
  }
  // idle — just show SSE-connected emerald
  return <span className="h-2 w-2 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.4)] transition-colors duration-500" />
}

/** 点击任意 ref 外部时触发 onOutside；enabled 为 false 时不监听 */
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
// #endregion Components

/**
 * Throttle a fast-changing string to ~12fps while `active` (streaming). Markdown is memo'd on
 * `content`, so capping how often the content changes turns per-token full re-parse + Prism
 * re-highlight (O(n²) over a long answer) into a bounded ~12 renders/sec. When streaming ends
 * (`active` flips false) the latest value is shown immediately so no trailing tokens are lost.
 */
function useThrottledValue(value: string, ms: number, active: boolean): string {
  const [shown, setShown] = useState(value)
  const lastRef = useRef(0)
  const timerRef = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (!active) {
      if (timerRef.current) window.clearTimeout(timerRef.current)
      setShown(value)
      return
    }
    const now = Date.now()
    const elapsed = now - lastRef.current
    if (elapsed >= ms) {
      lastRef.current = now
      setShown(value)
    } else {
      if (timerRef.current) window.clearTimeout(timerRef.current)
      timerRef.current = window.setTimeout(() => {
        lastRef.current = Date.now()
        setShown(value)
      }, ms - elapsed)
    }
    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current)
    }
  }, [value, ms, active])
  return active ? shown : value
}

/** 会话已进行时长，每秒刷新。 */
function useSessionElapsedMs(startedAtMs: number | null): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!startedAtMs) return
    const tick = () => {
      if (document.visibilityState === 'hidden') return
      setNow(Date.now())
    }
    const syncOnVisible = () => {
      if (document.visibilityState === 'visible') setNow(Date.now())
    }
    syncOnVisible()
    const id = window.setInterval(tick, 1000)
    document.addEventListener('visibilitychange', syncOnVisible)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', syncOnVisible)
    }
  }, [startedAtMs])
  if (!startedAtMs) return 0
  return Math.max(0, now - startedAtMs)
}

const SessionElapsedBar = memo(function SessionElapsedBar(props: { startedAtMs: number }) {
  const currentTurnElapsedMs = useSessionElapsedMs(props.startedAtMs)
  return (
    <div className="shrink-0 border-t border-border/30 px-6 py-1.5 text-left text-[11px] text-muted-foreground/45 tabular-nums select-none">
      当前对话已进行 {formatSessionElapsed(currentTurnElapsedMs)}
    </div>
  )
})

/** Markdown whose content updates are throttled while the message is streaming. */
const ThrottledMarkdown = memo(function ThrottledMarkdown(
  props: {
    streaming: boolean
    content: string
    theme: 'light' | 'dark'
    onOpenFile?: (path: string, e?: React.MouseEvent) => void
    fileTree?: FileTreeNode | null
  },
) {
  const { streaming, content, ...rest } = props
  const shown = useThrottledValue(content, 90, streaming)
  return <Markdown content={shown} streaming={streaming} {...rest} />
})

function messageNeedsFileTree(m: ChatMessage): boolean {
  if (m.role === 'user') return true
  const collectText = (msg: ChatMessage): string => {
    const parts: string[] = []
    if (msg.content) parts.push(msg.content)
    for (const b of msg.blocks ?? []) {
      if (b.type === 'text') parts.push(b.content)
      if (b.type === 'control_notice') parts.push(b.text || '')
    }
    return parts.join('\n')
  }
  const text = collectText(m)
  if (text.includes('@')) return true
  return /(?:^|[\s(`])((?:lab|products|input|atoms|solutions|archive)\/[\w./-]+\/?)/m.test(text)
}

function collectMessageToolCalls(m: ChatMessage): ToolCallStatus[] {
  const seen = new Set<string>()
  const tools: ToolCallStatus[] = []
  const addTool = (tool: ToolCallStatus) => {
    if (!tool.tool_call_id || seen.has(tool.tool_call_id)) return
    seen.add(tool.tool_call_id)
    tools.push(tool)
  }

  for (const block of m.blocks || []) {
    if (block.type === 'tool') addTool(block.toolCall)
  }
  for (const tool of m.toolCalls || []) addTool(tool)
  return tools
}

/** 单条消息展示：用户/助手、blocks（thinking/tool/text）、提及可点击、复制/重试操作 */
const MessageItem = memo(({ m, projectId, runId, isDark, activePlan, planCachePrefixByToolCallId, onToggleThinking, onRetry, onCopy, onOpenFile, onRefreshSnapshot, onStartPlan, planConfirmPending, startingPlan, fileTree }: {
  m: ChatMessage
  projectId: string | null
  runId: string | null
  isDark: boolean
  activePlan: Plan | null
  planCachePrefixByToolCallId: PlanCachePrefixByToolCallId
  onToggleThinking: (id: string, idx?: number) => void
  onRetry: () => void
  onCopy: (txt: string) => void
  onOpenFile: (path: string, e?: React.MouseEvent) => void
  onRefreshSnapshot: () => void
  onStartPlan?: () => void
  planConfirmPending?: boolean
  startingPlan?: boolean
  fileTree?: FileTreeNode | null
}) => {
  const renderContent = (content: string) => {
      if (!content) return null
      const tokens = tokenizeMentions(content)
      return tokens.map((token, i) => {
        if (token.type === 'mention') {
          const path = token.path || ''
          return (
            <WorkspacePathChip
              key={i}
              path={path}
              onOpen={onOpenFile}
              fileTree={fileTree}
            />
          )
        }
        return <span key={i}>{token.content}</span>
      })
  }

  const displayContent = m.content

  const renderInterleavedBlocks = () => {
    const blocks = m.blocks || []
    const out: React.ReactNode[] = []
    let i = 0
    // Separate counter for thinking blocks only — stable regardless of tool/text block count changes.
    let thinkingIdx = 0
    while (i < blocks.length) {
      const block = blocks[i]
      if (block.type === 'tool') {
        const tools: ToolCallStatus[] = []
        let j = i
        while (j < blocks.length && blocks[j].type === 'tool') {
          tools.push((blocks[j] as Extract<ChatBlock, { type: 'tool' }>).toolCall)
          j++
        }
        if (tools.length >= 2) {
          out.push(
            <ToolStatusPill
              key={`${m.id}_toolgroup_${i}_${tools.length}`}
              toolCalls={tools}
              defaultOpen={tools.some((t) => t.status === 'running' || t.status === 'approval_required')}
              projectId={projectId ?? undefined}
              runId={runId ?? undefined}
              theme={isDark ? 'dark' : 'light'}
              activePlan={activePlan}
              planCachePrefixByToolCallId={planCachePrefixByToolCallId}
              onOpenFile={onOpenFile}
              onDone={onRefreshSnapshot}
            />,
          )
        } else if (tools.length === 1) {
          out.push(
            <div key={`${m.id}_tool_${i}_${tools[0].tool_call_id}`} className="mb-2">
              <ToolStatusItem
                tool={tools[0]}
                projectId={projectId ?? undefined}
                runId={runId ?? undefined}
                theme={isDark ? 'dark' : 'light'}
                activePlan={activePlan}
                planCacheBefore={planCachePrefixByToolCallId[tools[0].tool_call_id] ?? {}}
                onOpenFile={onOpenFile}
                onDone={onRefreshSnapshot}
              />
            </div>,
          )
        }
        i = j
        continue
      }

      if (block.type === 'thinking') {
        const isLastThinking = i === blocks.length - 1 && m.status === 'streaming'
        // Pass the index within thinking blocks only, not the raw blocks-array position.
        const myThinkingIdx = thinkingIdx
        thinkingIdx++
        out.push(
          <div key={`${m.id}_think_${myThinkingIdx}`} className="mb-1">
            <button
              type="button"
              onClick={() => onToggleThinking(m.id, myThinkingIdx)}
              className="group flex items-center gap-2 px-0 py-1 text-xs font-medium text-muted-foreground/60 transition-all duration-200 hover:text-muted-foreground"
            >
              {isLastThinking ? <ThinkDots /> : <ThinkingIcon size={16} className="opacity-70" />}
              <span>{isLastThinking ? 'Thinking' : block.open ? '思考过程' : '已深度思考'}</span>
              <span className="ml-0.5 opacity-40 transition-transform duration-200 group-hover:opacity-70">
                {block.open ? '▴' : '▾'}
              </span>
            </button>
            {block.open ? (
              <div className="mt-2">
                <div className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-muted-foreground/80">
                  {block.content}
                </div>
              </div>
            ) : null}
          </div>,
        )
        i += 1
        continue
      }

      if (block.type === 'text') {
        if (block.content.trim()) {
          out.push(
            <ThrottledMarkdown
              key={`${m.id}_text_${i}`}
              streaming={m.status === 'streaming'}
              theme={isDark ? 'dark' : 'light'}
              content={block.content}
              onOpenFile={onOpenFile}
              fileTree={fileTree}
            />,
          )
        }
        i += 1
        continue
      }

      if (block.type === 'control_notice') {
        const cn = block as Extract<ChatBlock, { type: 'control_notice' }>
        const noticeText = (cn.text || '').trim()
        const showPlanStart =
          cn.notice_kind === 'plan_confirm' && planConfirmPending && !!onStartPlan
        if (noticeText || showPlanStart) {
          out.push(
            <div
              key={`${m.id}_notice_${i}_${cn.notice_kind || cn.finish_reason || 'notice'}`}
              className="rounded-xl border border-border/50 bg-muted/25 px-4 py-3 text-sm leading-relaxed text-foreground/90"
              data-notice-kind={cn.notice_kind || ''}
              data-finish-reason={cn.finish_reason || ''}
            >
              {noticeText ? (
                <Markdown theme={isDark ? 'dark' : 'light'} content={noticeText} onOpenFile={onOpenFile} fileTree={fileTree} />
              ) : null}
              {showPlanStart ? (
                <div className={`flex justify-end ${noticeText ? 'mt-3' : ''}`}>
                  <PlanStartButton
                    variant="inline"
                    loading={startingPlan}
                    onClick={onStartPlan!}
                  />
                </div>
              ) : null}
            </div>,
          )
        }
        i += 1
        continue
      }

      i += 1
    }
    return out
  }

  return (
    <div className={`${m.role === 'user' ? 'self-end' : 'self-start w-full max-w-3xl'} group relative`}>
      {m.role === 'assistant' && m.blocks && m.blocks.length > 0 ? (
        <div className="flex flex-col gap-4 w-full">
          {renderInterleavedBlocks()}
        </div>
      ) : (
        <>
          {m.role === 'assistant' && typeof m.thinking === 'string' && m.thinking.trim().length > 0 ? (
            <div className="mb-3">
              <button
                type="button"
                onClick={() => onToggleThinking(m.id)}
                className="group flex items-center gap-2 px-0 py-1 text-xs font-medium text-muted-foreground/60 transition-all duration-200 hover:text-muted-foreground"
              >
                {m.status === 'streaming' ? <ThinkDots /> : <ThinkingIcon size={16} className="opacity-70" />}
                <span>{m.status === 'streaming' ? 'Thinking' : m.thinkingOpen ? '思考过程' : '已深度思考'}</span>
                <span className="ml-0.5 opacity-40 transition-transform duration-200 group-hover:opacity-70">{m.thinkingOpen ? '▴' : '▾'}</span>
              </button>
              {m.thinkingOpen ? (
                <div className="mt-3">
                  <div className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-muted-foreground/80">{m.thinking}</div>
                </div>
              ) : null}
            </div>
          ) : null}

          {m.role === 'assistant' && m.toolCalls && m.toolCalls.length > 0 ? (
            m.toolCalls.length >= 2 ? (
              <ToolStatusPill
                toolCalls={m.toolCalls}
                defaultOpen={m.status === 'streaming'}
                projectId={projectId ?? undefined}
                runId={runId ?? undefined}
                theme={isDark ? 'dark' : 'light'}
                activePlan={activePlan}
                planCachePrefixByToolCallId={planCachePrefixByToolCallId}
                onOpenFile={onOpenFile}
                onDone={onRefreshSnapshot}
              />
            ) : (
              <div className="mb-2">
                <ToolStatusItem
                  tool={m.toolCalls[0]}
                  projectId={projectId ?? undefined}
                  runId={runId ?? undefined}
                  theme={isDark ? 'dark' : 'light'}
                  activePlan={activePlan}
                  planCacheBefore={planCachePrefixByToolCallId[m.toolCalls[0].tool_call_id] ?? {}}
                  onOpenFile={onOpenFile}
                  onDone={onRefreshSnapshot}
                />
              </div>
            )
          ) : null}

          {m.role === 'user' ? (
            <div className="ml-auto max-w-[42rem]">
              <div className="rounded-2xl bg-foreground/5 px-5 py-3 text-sm leading-6 text-foreground/90 backdrop-blur-sm">
                {renderContent(displayContent)}
              </div>
              {m.attachments && m.attachments.length > 0 && <AttachmentCard attachments={m.attachments} />}
            </div>
          ) : displayContent ? (
            <ThrottledMarkdown streaming={m.status === 'streaming'} theme={isDark ? 'dark' : 'light'} content={displayContent} onOpenFile={onOpenFile} fileTree={fileTree} />
          ) : null}
        </>
      )}

      {(displayContent.trim() || (m.blocks && m.blocks.some(b => b.type === 'text' && b.content.trim()))) ? (
        <div className={m.role === 'user' ? 'flex justify-end mt-1' : 'flex justify-start mt-1'}>
          <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity duration-200">
            <ActionIcon title="Copy" onClick={() => void onCopy(m.content)}>
              <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
                <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
              </svg>
            </ActionIcon>
            {m.role === 'assistant' ? (
              <ActionIcon
                title="Retry"
                onClick={onRetry}
              >
                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1.05 6.64 2.74L21 8" />
                  <path d="M21 3v5h-5" />
                </svg>
              </ActionIcon>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  )
})

const PIPELINE_PHASE_LABELS: Record<string, string> = {
  phase1_data: '数据理解',
  phase2_deep: '深层分析',
  phase3_fe: '特征工程',
  phase4_model: '模型选型',
  phase5_plan: '实验计划',
  phase6_train: '训练代码',
  phase7_eval: '评估代码',
  phase8_submit: '打包提交',
  phase9_deliver: '产物交付',
}

function formatPipelinePhaseLabel(phase: string): string {
  return PIPELINE_PHASE_LABELS[phase] || phase || '—'
}

export function ChatPage() {
  const navigate = useNavigate()
  const params = useParams()
  const location = useLocation()

  // #region State — 项目/会话、输入、消息、连接与加载
  const [projectId, setProjectId] = useState<string | null>(null)
  const [projectName, setProjectName] = useState('Project')
  /** 项目 agent_type，供 Trace 与按 Agent 裁剪能力 */
  const [projectAgentType, setProjectAgentType] = useState('')
  const [runName, setRunName] = useState(DEFAULT_RUN_NAME)
  const [runId, setRunId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [connected, setConnected] = useState(false)
  const [errorHint, setErrorHint] = useState<string | null>(null)
  const [hydrating, setHydrating] = useState(true)
  const [streamSinceSeq, setStreamSinceSeq] = useState(0)
  const [isTailLocked, setIsTailLocked] = useState(true)
  // Upward infinite scroll: shift=true only on the prepend render so virtua keeps position.
  const [shift, setShift] = useState(false)
  const [queuedMsgs, setQueuedMsgs] = useState<
    Array<{ user_turn_id: string; text: string; kind: 'input' | 'retry'; position: number; enqueued_at: number }>
  >([])
  const [allProfiles, setAllProfiles] = useState<LLMProfile[]>([])
  const [requiredProtocol, setRequiredProtocol] = useState<string>(LEGACY_REQUIRED_PROTOCOL)
  const [currentProfileId, setCurrentProfileId] = useState<string | null>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const [manageProfilesOpen, setManageProfilesOpen] = useState(false)
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false)
  const profileBtnRef = useRef<HTMLButtonElement>(null)
  const profilePanelRef = useRef<HTMLDivElement>(null)

  const { isDark, toggleTheme } = useTheme()
  const { trackClick: trackChatClick } = usePageAnalytics('chat', { projectId, runId })
  const { user, token } = useAuth()
  const projectKey = user?.id ? `atoms:project_id:${user.id}` : 'atoms:project_id'

  const initialMessageRef = useRef<string | null>(null)
  const initialMessageSentRef = useRef(false)
  const clearedNavStateRef = useRef(false)
  const lastSeqRef = useRef(0)
  const sendingRef = useRef(false)
  // Deprecated: old renderer used this mapping; timeline renderer does not.
  // const asstByMessageIdRef = useRef<Record<string, string>>({}) // map backend message_id -> localId

  // Upload + context shelf
  const [tree, setTree] = useState<FileTreeNode | null>(null)
  const [treeLoading, setTreeLoading] = useState(false)
  // Default-collapsed on entering a conversation: the file tree is complex/noisy; keep first
  // impression clean. Auto-expands only when a new plan is created (see plan_created SSE branch).
  const [leftCollapsed, setLeftCollapsed] = useState(true)
  const [planFocusSeq, setPlanFocusSeq] = useState(0)
  // Deprecated: old renderer tracked tool args by id; timeline renderer reads from events payload.
  // const toolArgsByIdRef = useRef<Record<string, { tool_name: string; arguments: any }>>({})

  // 右侧 Inspector Dock：Live Trace + 文件 tab。取代原 FilePreviewModal 浮窗。
  const dock = useRightDock(projectId)
  // 文件树高亮 = 当前激活的文件 tab 路径
  const highlightPath = dock.activePath

  // Golden run status: initialized from DB hydration, updated directly from SSE run_status_changed.
  // This is the single source of truth for the header dot and workState derivation.
  const [runStatus, setRunStatus] = useState<string>('idle')
  const [currentTurnStartedAtMs, setCurrentTurnStartedAtMs] = useState<number | null>(null)
  const traceIdRef = useRef<string | null>(null)
  const sseStartAtRef = useRef<number | null>(null)
  const sseFirstEventReportedRef = useRef(false)
  const sseWasConnectedRef = useRef(false)
  const sseConnectedSessionKeyRef = useRef<string | null>(null)
  /** 同一轮 run 内 run_finish / run_interrupted 只上报一次（后端 stop 可能重复发 SSE） */
  const runTerminalTraceReportedRef = useRef(false)

  // DB-first UI feedback: keep minimal boolean for stop button + header dot.
  // (Footer banner removed; right Inspector Dock is the primary execution signal.)
  const [resumeBanner, setResumeBanner] = useState(false)

  // DB-first snapshot (Source of Truth for island status)
  const runSnapshot = useRunSnapshot(projectId, runId, { skipInitialFetch: true })

  // LLM Interaction Debug Trace
  const [llmInteractions, setLlmInteractions] = useState<LLMInteractionEvent[]>([])
  const [llmInteractionsLoading, setLlmInteractionsLoading] = useState(false)
  const llmInteractionsLoadedRef = useRef(false)

  const eventSourceRef = useRef<EventSource | null>(null)
  const sseDisconnectReportedRef = useRef<WeakSet<EventSource>>(new WeakSet())
  const approvalsRef = useRef<Map<string, any>>(new Map())


  const vListRef = useRef<VListHandle>(null)
  const isTailLockedRef = useRef(true)
  const lastScrollOffsetRef = useRef(0)
  const pendingScrollAfterSendRef = useRef(false)
  const lastScrolledRunRef = useRef<string | null>(null)
  const snapshotRefreshTimerRef = useRef<number | null>(null)
  // Backward-pagination cursors (load older history on scroll-to-top).
  const oldestCreatedAtRef = useRef<string | null>(null)
  const oldestTurnIdRef = useRef<string | null>(null)
  const hasMoreOlderRef = useRef(false)
  const loadingOlderRef = useRef(false)
  const isSelectingTextRef = useRef(false)
  const tryLoadOlderNearTopRef = useRef<() => void>(() => {})
  const mountedRef = useRef(true)
  const INITIAL_TURNS_PAGE_SIZE = 40
  const OLDER_TURNS_PAGE_SIZE = 80
  const LLM_INTERACTIONS_CAP = 500
  const pendingTurnEventsRef = useRef<StreamEnvelope[]>([])
  const turnEventsRafRef = useRef<number | null>(null)
  // #endregion State

  // const [filesPulseKey, setFilesPulseKey] = useState(0)

  const [mentionQuery, setMentionQuery] = useState('')
  const [mentionOpen, setMentionOpen] = useState(false)
  const [mentionCursorPos, setMentionCursorPos] = useState(0)
  const mentionInputRef = useRef(input)
  const mentionQueryRef = useRef(mentionQuery)
  const mentionCursorPosRef = useRef(mentionCursorPos)
  mentionInputRef.current = input
  mentionQueryRef.current = mentionQuery
  mentionCursorPosRef.current = mentionCursorPos
  const [skillPickerOpen, setSkillPickerOpen] = useState(false)
  const [isComposing, setIsComposing] = useState(false)
  const [isBoostMode, setIsBoostMode] = useState(true)
  const [pipelineActive, setPipelineActive] = useState(false)
  const [pipelinePhase, setPipelinePhase] = useState('')
  const [pipelineLayer, setPipelineLayer] = useState(0)
  const [pipelineAwaitingJob, setPipelineAwaitingJob] = useState(false)
  const [pipelineStarting, setPipelineStarting] = useState(false)
  const pipelineActiveRef = useRef(false)
  pipelineActiveRef.current = pipelineActive
  const [autoApprovedIds, setAutoApprovedIds] = useState<Set<string>>(new Set())
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const overlayRef = useRef<HTMLDivElement>(null)
  // IME 组字门禁：ref 无 state batching 延迟，作为 mention/typing 逻辑的同步真源；
  // isComposing state 仅驱动 overlay 视觉（保持现有 className/color 逻辑）。
  const compositionRef = useRef(false)
  const lastUserQueryRef = useRef<string>('')
  /** 最近一次出队的 user turn_id，供同轮 assistant turn_started 插入正确位置 */
  const lastUserTurnIdRef = useRef<string | null>(null)

  // Auto-grow textarea height based on content
  useEffect(() => {
    const el = inputRef.current
    if (el) {
      // Use requestAnimationFrame to avoid blocking the main thread/IME
      requestAnimationFrame(() => {
        el.style.height = 'auto'
        el.style.height = `${el.scrollHeight}px`
        if (overlayRef.current) {
          overlayRef.current.scrollTop = el.scrollTop
        }
      })
    }
  }, [input])

  const memoizedInputTokens = useMemo(() => {
    // If composing, we hide the fancy overlay to allow native IME rendering speed
    if (isComposing) return null
    return renderInputTokens(input, tree)
  }, [input, isComposing, tree])

  const isAssistantStreaming = useMemo(
    () => resumeBanner || messages.some((m) => m.role === 'assistant' && m.status === 'streaming'),
    [messages, resumeBanner],
  )
  const isTurnActive = useMemo(
    () => resumeBanner || isAssistantStreaming || isActiveRunStatus(runStatus),
    [resumeBanner, isAssistantStreaming, runStatus],
  )
  const isAssistantStreamingRef = useRef(false)
  isAssistantStreamingRef.current = isAssistantStreaming

  // Execution log (DB-first hydrate + SSE realtime). Historical closed trace stays lazy.
  const {
    toolEvidences,
    stats: execLogStats,
    hydrateFull,
    applyToolStarted,
    applyToolOutput,
    applyToolStderr,
    applyToolProgress,
    applyToolArgsDelta,
    applyToolResult,
  } = useExecutionLog(projectId, runId, {
    autoHydrate: isTurnActive,
    summaryOnly: dock.collapsed && !isTurnActive,
    maxPages: dock.collapsed ? 1 : 5,
    batchLimit: dock.collapsed ? 200 : 5000,
  })

  const traceFingerprint = useMemo(
    () => traceContentFingerprint(Array.from(toolEvidences.values())),
    [toolEvidences],
  )
  const traceHeartbeat: HeartbeatStatus = execLogStats.count > 0
    ? execLogStats.heartbeatStatus
    : runStatus === 'awaiting_approval'
      ? 'approval'
      : runStatus === 'error' || runStatus === 'interrupted'
        ? 'error'
        : isTurnActive
          ? 'executing'
          : 'idle'
  const traceToolCount = execLogStats.count

  useEffect(() => {
    if (dock.collapsed || isTurnActive || !projectId || !runId) return
    void hydrateFull()
  }, [dock.collapsed, hydrateFull, isTurnActive, projectId, runId])

  const flushPendingTurnEvents = useCallback(() => {
    turnEventsRafRef.current = null
    const pending = pendingTurnEventsRef.current
    if (pending.length === 0) return
    pendingTurnEventsRef.current = []
    setMessages((prev) => applyTurnEvents(prev, pending))
  }, [])

  const enqueueTurnEvent = useCallback(
    (env: StreamEnvelope) => {
      pendingTurnEventsRef.current.push(env)
      if (turnEventsRafRef.current !== null) return
      turnEventsRafRef.current = requestAnimationFrame(flushPendingTurnEvents)
    },
    [flushPendingTurnEvents],
  )

  /** Debounced runSnapshot refresh — coalesce bursty SSE tool lifecycle events. */
  const scheduleSnapshotRefresh = useCallback(
    (immediate = false, force = false) => {
      if (!force && !immediate && isAssistantStreamingRef.current) return
      if (immediate) {
        if (snapshotRefreshTimerRef.current !== null) {
          window.clearTimeout(snapshotRefreshTimerRef.current)
          snapshotRefreshTimerRef.current = null
        }
        void runSnapshot.refresh()
        return
      }
      if (snapshotRefreshTimerRef.current !== null) return
      snapshotRefreshTimerRef.current = window.setTimeout(() => {
        snapshotRefreshTimerRef.current = null
        if (!force && isAssistantStreamingRef.current) return
        void runSnapshot.refresh()
      }, 300)
    },
    [runSnapshot.refresh],
  )

  /** 以 DB 为准：refresh 一次快照后仅再拉 listTurns，避免与 runSnapshot.refresh 重复 listApprovals。 */
  const handleRefreshSnapshot = useCallback(async () => {
    const snap = await runSnapshot.refresh()
    if (!mountedRef.current || !snap || !projectId || !runId) return
    try {
      const turnDtos = await api.listTurns(projectId, runId, false, INITIAL_TURNS_PAGE_SIZE)
      approvalsRef.current.clear()
      for (const app of snap.approvals) {
        if (app.tool_call_id) {
          approvalsRef.current.set(String(app.tool_call_id), app)
        }
      }
      const turnsArr = Array.isArray(turnDtos) ? turnDtos : []
      // Snapshot refresh reloads the latest page → reset backward-pagination cursors.
      oldestCreatedAtRef.current = turnsArr.length ? turnsArr[0].created_at : null
      oldestTurnIdRef.current = turnsArr.length ? turnsArr[0].id : null
      hasMoreOlderRef.current = turnsArr.length >= INITIAL_TURNS_PAGE_SIZE
      let reconstructed = hydrateTurns(turnsArr)
      reconstructed = syncApprovalsIntoMessages(reconstructed, approvalsRef.current)
      setMessages((prev) => mergeStreamingMessages(reconstructed, prev))
    } catch {
      /* ignore */
    }
  }, [INITIAL_TURNS_PAGE_SIZE, projectId, runId, runSnapshot.refresh])

  // Plan state (updated via SSE events)
  const [activePlan, setActivePlan] = useState<Plan | null>(null)
  const [startingPlan, setStartingPlan] = useState(false)
  const lastPlanSigRef = useRef<string>('')
  const pendingPlanPayloadRef = useRef<any>(null)
  const planRafRef = useRef<number | null>(null)

  const planCachePrefixByToolCallId = useMemo(() => {
    const tools: ToolCallStatus[] = []
    for (const msg of messages) {
      tools.push(...collectMessageToolCalls(msg))
    }
    return buildPlanCachePrefixByToolCallId(tools, null)
  }, [messages])

  /** Plan 已结束（完成/取消）后，新一轮用户对话开始时卸载左栏 plan 面板。 */
  const clearPlanIfEnded = useCallback(() => {
    setActivePlan((prev) => {
      if (prev?.status === 'finished' || prev?.status === 'cancelled') return null
      return prev
    })
  }, [])

  // Agent 可能未调用 FinishPlan；run 回到 idle 且步骤全完成时补齐 finished 状态。
  useEffect(() => {
    if (runStatus !== 'idle') return
    setActivePlan((prev) => promotePlanIfAllStepsDone(prev))
  }, [runStatus])

  // 切换 run 时恢复 LangGraph 流水线状态（断点续看进度条）
  useEffect(() => {
    if (!projectId || !runId) {
      setPipelineActive(false)
      setPipelinePhase('')
      setPipelineLayer(0)
      setPipelineAwaitingJob(false)
      return
    }
    let cancelled = false
    void api
      .getPipelineState(projectId, runId)
      .then((res) => {
        if (cancelled) return
        const values = res.values || {}
        const status = String(values.status || '')
        if (status === 'running') {
          setPipelineActive(true)
          setPipelinePhase(String(values.current_phase || ''))
          setPipelineLayer(Number(values.current_layer || 0))
          setPipelineAwaitingJob(Boolean(res.awaiting_job))
        } else {
          setPipelineActive(false)
          setPipelineAwaitingJob(false)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setPipelineActive(false)
          setPipelineAwaitingJob(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [projectId, runId])

  const pendingApprovals = useMemo(() => {
    return toPendingApprovals(runSnapshot.snapshot.approvals)
  }, [runSnapshot.snapshot.approvals])

  // Boost Mode: Auto-approve logic
  const autoApprovingRef = useRef<Set<string>>(new Set())
  useEffect(() => {
    if (!isBoostMode || !projectId || !runId || pendingApprovals.length === 0) return

    pendingApprovals.forEach((a) => {
      if (!autoApprovingRef.current.has(a.approvalId)) {
        autoApprovingRef.current.add(a.approvalId)
        console.log(`[Boost] Auto-approving ${a.approvalId} (${a.toolName})`)
        
        // Add to state to show "Turbo" label
        setAutoApprovedIds(prev => {
          const next = new Set(prev)
          next.add(a.approvalId)
          return next
        })

        api.approveToolCall(projectId, runId, a.approvalId).catch((err) => {
          console.error(`[Boost] Auto-approval failed for ${a.approvalId}:`, err)
          autoApprovingRef.current.delete(a.approvalId)
          setAutoApprovedIds(prev => {
            const next = new Set(prev)
            next.delete(a.approvalId)
            return next
          })
        })
      }
    })
  }, [pendingApprovals, isBoostMode, projectId, runId])

  useOnClickOutside([profileBtnRef, profilePanelRef], () => setProfileOpen(false), profileOpen)

  // 从 URL 解析 projectId，并同步到 localStorage
  useEffect(() => {
    const urlPid = typeof params.projectId === 'string' ? params.projectId : null
    if (!urlPid) {
      navigate('/', { replace: true })
      return
    }
    localStorage.setItem(projectKey, urlPid)
    setProjectId(urlPid)
  }, [navigate, params.projectId, projectKey])

  // 从路由 params.runId 解析当前 run，并从导航 state 带入会话名
  useEffect(() => {
    const rid = typeof params.runId === 'string' ? params.runId : null
    if (!rid) return
    setRunId(rid)
    const st = location.state as ChatNavState | null
    setRunName(st?.runName?.trim() || DEFAULT_RUN_NAME)
    const traceId = resolveTraceIdForCurrentRun(params.projectId, rid, st?.traceId)
    traceIdRef.current = traceId
    setActiveTraceId(traceId)
  }, [params.runId, location.state])

  // 从导航 state 带入项目名（首页、历史会话入口）
  useEffect(() => {
    const st = location.state as ChatNavState | null
    if (st?.projectName?.trim()) setProjectName(st.projectName.trim())
  }, [location.state, runId])

  // 无项目名时从列表补齐
  useEffect(() => {
    if (!projectId) return
    let cancelled = false
    void api.listProjects().then((projects) => {
      if (cancelled) return
      const match = projects.find((p) => p.project_id === projectId)
      if (match?.name?.trim()) setProjectName(match.name.trim())
    }).catch(() => {})
    return () => { cancelled = true }
  }, [projectId])

  // 快照刷新后同步自动生成的会话名
  useEffect(() => {
    const name = runSnapshot.snapshot.runMeta?.name
    if (name?.trim()) setRunName(name.trim())
  }, [runSnapshot.snapshot.runMeta?.name])

  // 占位会话名在 idle 后延迟拉取（后端异步命名）
  useEffect(() => {
    if (!projectId || !runId || !isPlaceholderRunName(runName)) return
    if (runStatus !== 'idle') return
    const timer = window.setTimeout(() => {
      void api.getRun(projectId, runId).then((run) => {
        if (run.name?.trim() && !isPlaceholderRunName(run.name)) {
          setRunName(run.name.trim())
        }
      }).catch(() => {})
    }, 1500)
    return () => window.clearTimeout(timer)
  }, [projectId, runId, runName, runStatus])

  // Reset transient state when switching runs.
  useEffect(() => {
    if (!projectId || !runId) {
      setQueuedMsgs([])
      setRunStatus('idle')
      setCurrentTurnStartedAtMs(null)
      return
    }
    setCurrentTurnStartedAtMs(null)
    setMessages([])
    setLlmInteractions([])
    setLlmInteractionsLoading(false)
    llmInteractionsLoadedRef.current = false
    setActivePlan(null)
    setResumeBanner(false)
    setAutoApprovedIds(new Set())
    autoApprovingRef.current.clear()
    setHydrating(true)
    setStreamSinceSeq(0)
    lastSeqRef.current = 0
    lastUserTurnIdRef.current = null
    lastScrolledRunRef.current = null
    initialMessageSentRef.current = false
    clearedNavStateRef.current = false
    runTerminalTraceReportedRef.current = false
    sseWasConnectedRef.current = false
    sseConnectedSessionKeyRef.current = null
    approvalsRef.current.clear()
    isTailLockedRef.current = true
    setIsTailLocked(true)
    lastScrollOffsetRef.current = 0
    // Fetch queue once on mount/run change to sync initial state.
    let cancelled = false
    api.listRunQueue(projectId, runId)
      .then((res) => { if (!cancelled) setQueuedMsgs(Array.isArray(res.items) ? res.items : []) })
      .catch(() => { if (!cancelled) setQueuedMsgs([]) })
    return () => { cancelled = true }
  }, [projectId, runId])

  // 从 location.state.initialMessage 读取首页传入的预填消息，发完后清空 state（保留项目/会话名）
  useEffect(() => {
    const st = location.state as ChatNavState | null
    const msg = st && typeof st.initialMessage === 'string' ? st.initialMessage : null
    if (msg && msg.trim()) {
      initialMessageRef.current = msg.trim()
      if (
        !clearedNavStateRef.current
        && typeof params.runId === 'string'
        && typeof params.projectId === 'string'
      ) {
        clearedNavStateRef.current = true
        const nextState: ChatNavState = {}
        if (st?.projectName?.trim()) nextState.projectName = st.projectName.trim()
        if (st?.runName?.trim()) nextState.runName = st.runName.trim()
        navigate(buildChatPath(params.projectId, params.runId), { replace: true, state: nextState })
      }
    }
  }, [location.state, navigate, params.projectId, params.runId])

  /** 提交用户文本（乐观气泡 + sendInput），send() 与首页 initialMessage 共用 */
  const submitUserText = useCallback(
    async (msg: string, options?: { confirm_plan?: boolean }) => {
      const text = msg.trim()
      if (!text || !projectId || !runId) return
      if (sendingRef.current) return
      clearPlanIfEnded()
      sendingRef.current = true
      pendingScrollAfterSendRef.current = true
      isTailLockedRef.current = true
      setIsTailLocked(true)
      setCurrentTurnStartedAtMs(Date.now())
      lastUserQueryRef.current = text
      const localMsgId = `local_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
      setMessages((prev) => [...prev, { id: localMsgId, role: 'user', content: text, status: 'done' }])
      const traceId = resolveTraceIdForCurrentRun(projectId, runId, traceIdRef.current)
      traceIdRef.current = traceId
      trackTraceEvent({
        eventType: 'user_input_send',
        title: 'User Input Send',
        traceId,
        projectId,
        runId,
        content: text,
        params: { confirm_plan: !!options?.confirm_plan },
      })
      trackTraceEvent({
        eventType: 'run_start',
        title: 'Run Start',
        traceId,
        projectId,
        runId,
        params: {
          chatEnterSource: (location.state as ChatNavState | null)?.chatEnterSource || 'unknown',
          kickoff: Boolean(initialMessageRef.current),
        },
      })
      runTerminalTraceReportedRef.current = false

      try {
        const res = await api.sendInput(projectId, runId, {
          text,
          confirm_plan: options?.confirm_plan,
        })
        const tid = typeof res.user_turn_id === 'string' ? res.user_turn_id : ''
        if (tid) {
          flushSync(() => {
            setMessages((prev) => prev.map((m) => (m.id === localMsgId ? { ...m, id: tid } : m)))
          })
        }
        try {
          const latest = await api.listRunQueue(projectId, runId)
          setQueuedMsgs(Array.isArray(latest.items) ? latest.items : [])
        } catch {
          // ignore queue refresh failure
        }
      } catch {
        setMessages((prev) => prev.filter((m) => m.id !== localMsgId))
      } finally {
        sendingRef.current = false
      }
    },
    [clearPlanIfEnded, location.state, projectId, runId],
  )

  const planConfirmPending =
    activePlan?.status === 'active' && !activePlan?.confirmed_at

  const startPlanExecution = useCallback(async () => {
    if (!planConfirmPending || startingPlan || sendingRef.current) return
    trackChatClick(ChatClickEvent.START_PLAN)
    setStartingPlan(true)
    try {
      await submitUserText('开始执行', { confirm_plan: true })
    } finally {
      setStartingPlan(false)
    }
  }, [planConfirmPending, startingPlan, submitUserText, trackChatClick])

  // 首页/新建项目带入的首条消息：水合完成后走与 send() 相同的路径
  useEffect(() => {
    if (hydrating || !projectId || !runId) return
    const msg = initialMessageRef.current
    if (!msg || initialMessageSentRef.current) return
    initialMessageSentRef.current = true
    initialMessageRef.current = null
    void submitUserText(msg)
  }, [hydrating, projectId, runId, submitUserText])

  const profiles = useMemo(
    () => filterLLMProfilesByProtocol(allProfiles, requiredProtocol),
    [allProfiles, requiredProtocol],
  )

  // 拉取 LLM 模型列表供下拉切换
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const data = await api.listLLMProfiles()
        if (cancelled) return
        setAllProfiles(data)
      } catch (e) {
        console.error('Failed to fetch LLM profiles:', e)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const handleProfileChange = async (profileId: string) => {
    if (!projectId || !runId) return
    trackChatClick(ChatClickEvent.CHANGE_PROFILE, { profileId })
    setCurrentProfileId(profileId)
    trackTraceEvent({
      eventType: 'model_change',
      title: 'Model Changed',
      traceId: traceIdRef.current || undefined,
      projectId,
      runId,
      model: { profileId, name: profiles.find((x) => x.id === profileId)?.label },
    })
    try {
      await api.patchRun(projectId, runId, { llm_profile_id: profileId })
    } catch (e) {
      console.error('Failed to update run profile:', e)
      setErrorHint('切换模型失败，请重试')
    }
  }

  const currentProfileLabel = useMemo(() => {
    const cur = currentProfileId ? profiles.find((p) => p.id === currentProfileId) : null
    return cur?.label || profiles[0]?.label || 'Model'
  }, [currentProfileId, profiles])

  useTraceContext({
    projectId,
    runId,
    user,
    agent: projectAgentType ? { type: projectAgentType } : undefined,
    model: {
      profileId: currentProfileId,
      name: currentProfileLabel,
    },
  })

  useEffect(() => {
    if (!projectId) {
      setProjectAgentType('')
      return
    }
    let cancelled = false
    api.getProjectConfig(projectId)
      .then((cfg) => {
        if (cancelled) return
        setProjectAgentType(String(cfg.agent_type ?? '').trim())
      })
      .catch(() => {
        if (!cancelled) setProjectAgentType('')
      })
    return () => {
      cancelled = true
    }
  }, [projectId])

  const cursorRef = useRef<string | null>(null)

  // DB 水合：run 元数据、计划、审批快照、消息尾页、LLM 交互；并初始化 lastSeq
  useEffect(() => {
    if (!projectId || !runId) return
    let cancelled = false
    setHydrating(true)
    cursorRef.current = null
    
    ;(async () => {
      try {
        const run = await api.getRun(projectId, runId)
        if (cancelled) return
        if (run.llm_profile_id) setCurrentProfileId(run.llm_profile_id)
        if (run.status) setRunStatus(run.status)
        if (run.name?.trim()) setRunName(run.name.trim())
        const protocol = run.capabilities?.required_protocol
        if (typeof protocol === 'string' && protocol) {
          setRequiredProtocol(protocol)
        }

        // Hydrate active plan
        try {
          const raw = (run as any)?.current_step
          if (typeof raw === 'string' && raw.trim()) {
            const obj = JSON.parse(raw) as any
            if (obj && typeof obj === 'object' && typeof obj.plan_id === 'string' && typeof obj.title === 'string') {
              const status =
                typeof obj.status === 'string' && ['active', 'finished', 'cancelled'].includes(obj.status)
                  ? (obj.status as 'active' | 'finished' | 'cancelled')
                  : 'active'
              const confirmed_at =
                obj.confirmed_at === null || typeof obj.confirmed_at === 'string' ? (obj.confirmed_at as string | null) : null
              const steps = Array.isArray(obj.steps)
                ? obj.steps.map((s: any) => ({
                    step_id: typeof s?.step_id === 'string' ? s.step_id : '',
                    title: typeof s?.title === 'string' ? s.title : '',
                    status:
                      typeof s?.status === 'string' && ['pending', 'running', 'done'].includes(s.status)
                        ? (s.status as 'pending' | 'running' | 'done')
                        : ('pending' as const),
                    description: typeof s?.description === 'string' ? s.description : undefined,
                    done_criteria: typeof s?.done_criteria === 'string' ? s.done_criteria : undefined,
                    artifacts: Array.isArray(s?.artifacts) ? s.artifacts.map((x: any) => String(x)) : undefined,
                  }))
                : []
              const plan: Plan = {
                plan_id: obj.plan_id,
                title: obj.title,
                status,
                steps,
                current_step_index: typeof obj.current_step_index === 'number' ? obj.current_step_index : 0,
                confirmed_at,
                brief: typeof obj.brief === 'string' ? obj.brief : undefined,
                summary: typeof obj.summary === 'string' ? obj.summary : undefined,
              }
              setActivePlan(promotePlanIfAllStepsDone(plan))
            } else {
              setActivePlan(null)
            }
          } else {
            setActivePlan(null)
          }
        } catch {
          setActivePlan(null)
        }

        // Set lastSeq to run.last_event_seq initially to avoid gaps if we only load tail
        const safeSince = typeof run.last_event_seq === 'number' ? run.last_event_seq : 0
        lastSeqRef.current = safeSince
        setStreamSinceSeq(safeSince)
        try {
          window.localStorage.setItem(`atoms:last_seq:${projectId}:${runId}`, String(safeSince))
        } catch { /* ignore */ }

        // Hydrate only the critical chat tail; expensive debug traces load on demand.
        const [turnDtos, approvalsSnapshot] = await Promise.all([
          api.listTurns(projectId, runId, false, INITIAL_TURNS_PAGE_SIZE),
          api.listApprovals(projectId, runId),
        ])
        if (cancelled) return

        if (Array.isArray(approvalsSnapshot)) {
          approvalsRef.current.clear()
          for (const app of approvalsSnapshot) {
            if (app.tool_call_id) {
              approvalsRef.current.set(app.tool_call_id, app)
            }
          }
        }
        runSnapshot.seedSnapshot({
          runMeta: run,
          approvals: Array.isArray(approvalsSnapshot) ? approvalsSnapshot : [],
        })

        // Initial page = latest lightweight tail; older history loaded on scroll-up.
        const turnsArr = Array.isArray(turnDtos) ? turnDtos : []
        oldestCreatedAtRef.current = turnsArr.length ? turnsArr[0].created_at : null
        oldestTurnIdRef.current = turnsArr.length ? turnsArr[0].id : null
        hasMoreOlderRef.current = turnsArr.length >= INITIAL_TURNS_PAGE_SIZE
        let reconstructedMessages = hydrateTurns(turnsArr)
        reconstructedMessages = syncApprovalsIntoMessages(reconstructedMessages, approvalsRef.current)
        startTransition(() => setMessages(reconstructedMessages))

        const status = typeof run.status === 'string' ? run.status : ''
        setCurrentTurnStartedAtMs(
          isActiveRunStatus(status) ? resolveCurrentTurnStartMs(turnsArr) : null,
        )
      } catch (e) {
        if (!cancelled) setErrorHint(e instanceof Error ? e.message : 'hydrate_failed')
      } finally {
        if (!cancelled) setHydrating(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [INITIAL_TURNS_PAGE_SIZE, projectId, runId, runSnapshot.seedSnapshot])

  /** SSE 流地址，含 since_seq 与 token — 等 hydration 完成后再连接，避免重放与 DB 快照竞态 */
  const streamUrl = useMemo(() => {
    if (!projectId || !runId || !token || hydrating) return null
    return `/api/projects/${projectId}/runs/${runId}/stream?since_seq=${streamSinceSeq}&token=${encodeURIComponent(token)}`
  }, [projectId, runId, token, streamSinceSeq, hydrating])

  const treeLoadedRef = useRef(false)

  /** 刷新项目文件树（ContextShelf / Mention 等用）。useCallback 稳定引用，使 ContextShelf memo 可在打字时 bail out。 */
  const refreshTree = useCallback(async (opts?: { silent?: boolean }) => {
    if (!projectId) return
    const silent = opts?.silent ?? treeLoadedRef.current
    if (!silent) setTreeLoading(true)
    try {
      const t = await api.filesTree(projectId, '/', 800)
      setTree(t)
      treeLoadedRef.current = true
    } catch (e) {
      console.error('filesTree failed', e)
    } finally {
      if (!silent) setTreeLoading(false)
    }
  }, [projectId])

  useFeishuSyncOnEnter(projectId, refreshTree)

  /** 防抖刷新文件树；可选 changedPath 仅 bump 该路径的预览 revision。 */
  const refreshTreeTimerRef = useRef<number | null>(null)
  const pendingChangedPathsRef = useRef<Set<string>>(new Set())
  const scheduleRefreshTree = useCallback((changedPath?: string, delayMs = 250) => {
    if (!projectId) return
    if (changedPath) {
      pendingChangedPathsRef.current.add(normalizeDockPath(changedPath))
    }
    if (refreshTreeTimerRef.current !== null) {
      window.clearTimeout(refreshTreeTimerRef.current)
      refreshTreeTimerRef.current = null
    }
    refreshTreeTimerRef.current = window.setTimeout(() => {
      refreshTreeTimerRef.current = null
      const paths = [...pendingChangedPathsRef.current]
      pendingChangedPathsRef.current.clear()
      void refreshTree({ silent: true })
      for (const p of paths) {
        dock.markFileChanged(p)
      }
    }, delayMs)
  }, [projectId, refreshTree, dock.markFileChanged])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      if (refreshTreeTimerRef.current !== null) {
        window.clearTimeout(refreshTreeTimerRef.current)
        refreshTreeTimerRef.current = null
      }
      if (snapshotRefreshTimerRef.current !== null) {
        window.clearTimeout(snapshotRefreshTimerRef.current)
        snapshotRefreshTimerRef.current = null
      }
      if (turnEventsRafRef.current !== null) {
        cancelAnimationFrame(turnEventsRafRef.current)
        turnEventsRafRef.current = null
      }
      pendingTurnEventsRef.current = []
      if (planRafRef.current !== null) {
        cancelAnimationFrame(planRafRef.current)
        planRafRef.current = null
      }
      eventSourceRef.current?.close()
      eventSourceRef.current = null
    }
  }, [])

  // Load tree on mount
  useEffect(() => {
    if (projectId) {
      void refreshTree()
    }
  }, [projectId])

  const openFile = useCallback((path: string) => {
    if (!projectId) return
    dock.openFile(path) // 内部已展开右栏
  }, [projectId, dock.openFile])

  const openSidebarFile = useCallback((path: string) => {
    if (!projectId) return
    if (shouldOpenPreviewInNewTab(path)) {
      if (!openPreviewInNewTab(projectId, path)) {
        message.warning('浏览器拦截了弹窗，请允许本站打开新标签页后重试')
      }
      return
    }
    dock.openFile(path)
  }, [projectId, dock.openFile])

  const closeCurrentSseBeforeCreateRun = useCallback(() => {
    const es = eventSourceRef.current
    if (!es) return

    sseDisconnectReportedRef.current.add(es)
    es.close()
    eventSourceRef.current = null
    setConnected(false)

    const traceId = resolveTraceIdForCurrentRun(projectId ?? undefined, runId ?? undefined, traceIdRef.current)
    trackTraceEvent({
      eventType: 'sse_disconnect',
      title: 'SSE Disconnect Before New Chat',
      traceId,
      projectId: projectId ?? undefined,
      runId: runId ?? undefined,
      sse: {
        disconnectReason: 'session_change',
        lastSeq: lastSeqRef.current,
        readyState: es.readyState,
      },
    })
  }, [projectId, runId])

  // 建立 SSE 连接：onerror 提示、timeline_event 更新消息与侧效
  useEffect(() => {
    if (!streamUrl) return
    let alive = true
    const traceId = resolveTraceIdForCurrentRun(projectId ?? undefined, runId ?? undefined, traceIdRef.current)
    traceIdRef.current = traceId
    const sseSessionKey = projectId && runId ? `${projectId}:${runId}` : null
    if (sseWasConnectedRef.current && sseConnectedSessionKeyRef.current === sseSessionKey) {
      trackTraceEvent({
        eventType: 'sse_reconnect',
        title: 'SSE Reconnect',
        traceId,
        projectId: projectId ?? undefined,
        runId: runId ?? undefined,
      })
    }
    sseStartAtRef.current = performance.now()
    sseFirstEventReportedRef.current = false
    trackTraceEvent({
      eventType: 'sse_connect_start',
      title: 'SSE Connect Start',
      traceId,
      projectId: projectId ?? undefined,
      runId: runId ?? undefined,
      params: { streamUrl },
    })
    const es = new EventSource(streamUrl)
    eventSourceRef.current = es
    let sseOpened = false

    es.onopen = () => {
      if (!alive) return
      sseOpened = true
      setConnected(true)
      setErrorHint(null)
      sseWasConnectedRef.current = true
      sseConnectedSessionKeyRef.current = sseSessionKey
      trackTraceEvent({
        eventType: 'sse_connect_success',
        title: 'SSE Connect Success',
        traceId,
        projectId: projectId ?? undefined,
        runId: runId ?? undefined,
        sse: {
          connectDurationMs: sseStartAtRef.current ? Math.round(performance.now() - sseStartAtRef.current) : undefined,
          readyState: es.readyState,
        },
      })
      scheduleSnapshotRefresh()
    }

    es.onerror = (event) => {
      if (!alive) return
      const readyStateLabel =
        es.readyState === EventSource.CONNECTING
          ? 'CONNECTING'
          : es.readyState === EventSource.OPEN
            ? 'OPEN'
            : es.readyState === EventSource.CLOSED
              ? 'CLOSED'
              : 'UNKNOWN'
      const connectDurationMs = sseStartAtRef.current
        ? Math.round(performance.now() - sseStartAtRef.current)
        : undefined
      console.warn('[trace:sse_connect_error]', {
        projectId: projectId ?? undefined,
        runId: runId ?? undefined,
        traceId,
        streamUrl: sanitizeUrl(streamUrl),
        readyState: es.readyState,
        readyStateLabel,
        lastSeq: lastSeqRef.current,
        connectDurationMs,
        online: navigator.onLine,
        visibilityState: document.visibilityState,
        event: {
          type: event.type,
          isTrusted: event.isTrusted,
          timeStamp: event.timeStamp,
          eventPhase: event.eventPhase,
        },
      }, event)
      setConnected(false)
      setErrorHint('SSE 连接失败：请确认后端服务已启动且同源可访问。')
      trackTraceEvent({
        eventType: 'sse_connect_error',
        title: 'SSE Connect Error',
        traceId,
        projectId: projectId ?? undefined,
        runId: runId ?? undefined,
        sse: { readyState: es.readyState, lastSeq: lastSeqRef.current },
      })
    }

    es.addEventListener('timeline_event', (e) => {
      if (!alive) return
      try {
        const env = JSON.parse((e as MessageEvent).data) as StreamEnvelope
        const seq = typeof env.seq === 'number' ? env.seq : undefined
        if (shouldSkipTimelineSeq(seq, lastSeqRef.current)) return
        if (typeof seq === 'number' && seq > lastSeqRef.current) lastSeqRef.current = seq
        if (typeof seq === 'number' && projectId && runId) {
          try {
            window.localStorage.setItem(`atoms:last_seq:${projectId}:${runId}`, String(seq))
          } catch { /* ignore */ }
        }
        if (!sseFirstEventReportedRef.current) {
          sseFirstEventReportedRef.current = true
          trackTraceEvent({
            eventType: 'sse_first_event',
            title: 'SSE First Event',
            traceId,
            projectId: projectId ?? undefined,
            runId: runId ?? undefined,
            sse: {
              firstEventDurationMs: sseStartAtRef.current ? Math.round(performance.now() - sseStartAtRef.current) : undefined,
              lastSeq: typeof seq === 'number' ? seq : undefined,
            },
          })
        }

        const kind = env.kind
        const data = env.payload

        // 1. Direct State Updates (Side-effects)
        if (kind === 'turn_started' && data?.role === 'user') {
          clearPlanIfEnded()
          const uid = typeof data?.turn_id === 'string' ? data.turn_id.trim() : ''
          if (uid) {
            lastUserTurnIdRef.current = uid
            setQueuedMsgs((prev) => pruneQueuedInputByTurnId(prev, uid))
          }
          const turnStartMs = parseSessionTimestamp(
            typeof data?.created_at === 'string' ? data.created_at : undefined,
          )
          if (turnStartMs !== null) {
            setCurrentTurnStartedAtMs(turnStartMs)
          }
        }
        if (kind === 'run_queue_updated') {
          // Backend pushes the full queue snapshot; replace local state directly.
          const items = Array.isArray(data?.items) ? data.items : []
          setQueuedMsgs(items)
          return
        }
        if (kind === 'run_status_changed') {
          const newStatus = typeof data?.status === 'string' ? data.status : ''
          if (newStatus) {
            if (newStatus === 'idle') {
              if (!runTerminalTraceReportedRef.current) {
                runTerminalTraceReportedRef.current = true
                trackTraceEvent({
                  eventType: 'run_finish',
                  title: 'Run Finish',
                  traceId,
                  projectId: projectId ?? undefined,
                  runId: runId ?? undefined,
                  run: { status: newStatus, finishReason: 'completed' },
                })
              }
            } else if (newStatus === 'interrupted' || newStatus === 'stopped') {
              if (!runTerminalTraceReportedRef.current) {
                runTerminalTraceReportedRef.current = true
                trackTraceEvent({
                  eventType: 'run_interrupted',
                  title: 'Run Interrupted',
                  traceId,
                  projectId: projectId ?? undefined,
                  runId: runId ?? undefined,
                  run: { status: newStatus, finishReason: 'interrupted' },
                })
              }
            }
            setRunStatus(newStatus)
            if (newStatus === 'idle' || newStatus === 'interrupted') {
              setCurrentTurnStartedAtMs(null)
            }
            // Only refresh the full snapshot for approval-relevant transitions.
            if (newStatus === 'awaiting_approval' || newStatus === 'idle') {
              scheduleSnapshotRefresh(true)
            }
            // Belt-and-suspenders: refresh file tree when run finishes (covers missed tool SSE events).
            if (newStatus === 'idle') {
              scheduleRefreshTree()
            }
            // Belt-and-suspenders: if a run_queue_updated SSE was missed, idle still clears stale queue UI.
            if (newStatus === 'idle' && projectId && runId) {
              void api
                .listRunQueue(projectId, runId)
                .then((res) => setQueuedMsgs(Array.isArray(res.items) ? res.items : []))
                .catch(() => {})
            }
            // LangGraph 流水线终态：run 回到 idle 时刷新编排状态，收起进度条
            if (newStatus === 'idle' && pipelineActiveRef.current && projectId && runId) {
              void api
                .getPipelineState(projectId, runId)
                .then((res) => {
                  const st = String(res.values?.status || '')
                  if (st === 'completed' || st === 'terminated' || st === 'failed') {
                    setPipelineActive(false)
                    setPipelineAwaitingJob(false)
                  } else if (st === 'running') {
                    setPipelineAwaitingJob(Boolean(res.awaiting_job))
                  }
                })
                .catch(() => {})
            }
          }
          return
        }
        if (kind === 'pipeline_started') {
          setPipelineActive(true)
          setPipelineAwaitingJob(false)
          return
        }
        if (kind === 'pipeline_phase_started') {
          setPipelineActive(true)
          setPipelinePhase(String(data?.phase || ''))
          if (typeof data?.layer === 'number') setPipelineLayer(data.layer)
          return
        }
        if (kind === 'pipeline_awaiting_job') {
          setPipelineAwaitingJob(true)
          return
        }
        if (kind === 'pipeline_job_submitted' || kind === 'pipeline_resumed') {
          setPipelineAwaitingJob(false)
          return
        }
        if (kind === 'pipeline_decision') {
          if (typeof data?.layer === 'number') setPipelineLayer(data.layer)
          return
        }
        if (kind === 'agent_resume_started') {
          setResumeBanner(true)
          return
        }
        if (kind === 'agent_resume_finished') {
          setResumeBanner(false)
          scheduleSnapshotRefresh(true)
          return
        }
        if (kind === 'plan_created' || kind === 'plan_updated' || kind === 'plan_finished') {
          const planId = typeof data?.plan_id === 'string' ? data.plan_id : ''
          if (kind === 'plan_finished' && planId) {
            if (planRafRef.current !== null) { cancelAnimationFrame(planRafRef.current); planRafRef.current = null; }
            pendingPlanPayloadRef.current = null
            const sig = computePlanSignature(data)
            if (sig) lastPlanSigRef.current = sig
            startTransition(() => {
              setActivePlan((prev) => {
                const prevTitle = prev && prev.plan_id === data?.plan_id ? prev.title : undefined
                return normalizePlan(data, prevTitle)
              })
            })
            return
          }
          if (!planId) return
          const sig = computePlanSignature(data)
          if (!sig || sig === lastPlanSigRef.current) return
          lastPlanSigRef.current = sig
          if (kind === 'plan_created') {
            setLeftCollapsed(false)
            setPlanFocusSeq((n) => n + 1)
            setActivePlan((prev) => {
              const prevTitle = prev && prev.plan_id === data?.plan_id ? prev.title : undefined
              return normalizePlan(data, prevTitle)
            })
            return
          }
          pendingPlanPayloadRef.current = data
          if (planRafRef.current !== null) return
          planRafRef.current = requestAnimationFrame(() => {
            planRafRef.current = null
            const payload = pendingPlanPayloadRef.current
            pendingPlanPayloadRef.current = null
            if (!payload) return
            startTransition(() => {
              setActivePlan((prev) => {
                const prevTitle = prev && prev.plan_id === payload?.plan_id ? prev.title : undefined
                return normalizePlan(payload, prevTitle)
              })
            })
          })
          return
        }
        if (kind === 'llm_interaction') {
          setLlmInteractions((prev) => {
            const next = [...prev, env as unknown as LLMInteractionEvent]
            return next.length > LLM_INTERACTIONS_CAP ? next.slice(-LLM_INTERACTIONS_CAP) : next
          })
          return
        }
        if (kind === 'tool_call_output') {
          const tcId = data?.tool_call_id
          if (!tcId) return
          const channel = data?.channel || 'log'
          const chunk = data?.chunk || ''
          if (channel === 'log') applyToolOutput(tcId, chunk)
          else if (channel === 'stderr') applyToolStderr(tcId, chunk)
          else if (channel === 'progress') applyToolProgress(tcId, data.progress)
          return
        }
        if (kind === 'tool_call_started') {
          const tcId = data?.tool_call_id
          const toolName = typeof data?.tool_name === 'string' ? data.tool_name : 'Tool'
          if (tcId) applyToolStarted(tcId, toolName, undefined)
        }
        if (kind === 'tool_call_args_delta') {
          const tcId = data?.tool_call_id
          const delta = data?.delta
          const toolName = data?.tool_name
          if (tcId && delta) applyToolArgsDelta(tcId, delta, toolName)
        }
        if (kind === 'tool_approval_decided') {
          void handleRefreshSnapshot()
          return
        }

        // 2. Execution log side-effects for tool lifecycle events.
        if (kind === 'part_added' && data?.type === 'tool_call') {
          scheduleSnapshotRefresh()
          setResumeBanner(false)
          applyToolStarted(data.tool_call_id, data.state?.tool_name, data.state?.arguments)
        }
        if (kind === 'part_state_changed' && data?.type === 'tool_call') {
          const state = data?.state || {}
          if (state.status === 'done' || state.status === 'error') {
            applyToolResult(data.tool_call_id, state.result, state.tool_name)
            scheduleSnapshotRefresh()
            const tn = String(state.tool_name || '')
            const changedPath = extractChangedToolPath(tn, state as Record<string, unknown>)
            if (changedPath) {
              scheduleRefreshTree(changedPath)
            } else if (tn === 'Bash') {
              scheduleRefreshTree()
            }
          }
        }
        if (kind === 'turn_started' && data?.role === 'assistant') {
          scheduleSnapshotRefresh()
        }
        if (kind === 'turn_finished') {
          scheduleSnapshotRefresh(true, true)
        }

        // 3. Timeline Message Updates via canonical turn/part events.
        const turnEventKinds = [
          'turn_started', 'part_added', 'part_delta', 'part_state_changed',
          'part_finished', 'turn_finished', 'turn_superseded', 'error_event',
          'tool_call_started', 'tool_call_args_delta', 'tool_call_finished',
        ]
        if (turnEventKinds.includes(kind)) {
          if (kind === 'error_event') {
            trackTraceEvent({
              eventType: 'run_error',
              title: 'Run Error Event',
              traceId,
              projectId: projectId ?? undefined,
              runId: runId ?? undefined,
              error: {
                message: typeof data?.message === 'string' ? data.message : 'run_error',
                source: 'timeline:error_event',
              },
            })
          }
          enqueueTurnEvent(env)
        }
      } catch (err) {
        console.error('SSE event process error:', err)
        trackTraceEvent({
          eventType: 'sse_event_error',
          title: 'SSE Event Parse Error',
          traceId,
          projectId: projectId ?? undefined,
          runId: runId ?? undefined,
          error: { message: err instanceof Error ? err.message : 'sse_event_error', source: 'timeline_event' },
        })
      }
    })

    return () => {
      alive = false
      es.close()
      if (sseOpened && !sseDisconnectReportedRef.current.has(es)) {
        trackTraceEvent({
          eventType: 'sse_disconnect',
          title: 'SSE Disconnect',
          traceId,
          projectId: projectId ?? undefined,
          runId: runId ?? undefined,
          sse: { disconnectReason: 'effect_cleanup', lastSeq: lastSeqRef.current },
        })
      }
      if (eventSourceRef.current === es) eventSourceRef.current = null
      if (planRafRef.current !== null) {
        cancelAnimationFrame(planRafRef.current)
        planRafRef.current = null
      }
      if (turnEventsRafRef.current !== null) {
        cancelAnimationFrame(turnEventsRafRef.current)
        turnEventsRafRef.current = null
      }
      pendingTurnEventsRef.current = []
    }
  }, [
    streamUrl,
    projectId,
    runId,
    clearPlanIfEnded,
    handleRefreshSnapshot,
    scheduleSnapshotRefresh,
    scheduleRefreshTree,
    applyToolStarted,
    applyToolOutput,
    applyToolStderr,
    applyToolProgress,
    applyToolArgsDelta,
    applyToolResult,
    enqueueTurnEvent,
  ])

  useEffect(() => {
    return () => {
      clearActiveTraceId()
    }
  }, [])


  /** 发送用户输入，乐观追加本地用户消息并调用 sendInput API */
  const send = async () => {
    if (isAssistantStreaming) return
    const msg = input.trim()
    if (!msg) return
    trackChatClick(ChatClickEvent.SEND_MESSAGE)
    setInput('')
    await submitUserText(msg)
  }

  const isMac = typeof window !== 'undefined' && /Mac|iPod|iPhone|iPad/.test(navigator.platform)

  /** 协作式停止：请求后端中断生成，不关闭 SSE */
  const stopGeneration = () => {
    if (!projectId || !runId) return
    trackChatClick(ChatClickEvent.STOP_GENERATION)
    // Optimistically clear streaming state so the UI reacts immediately.
    // The backend may not send chat_message_end (e.g. orphan run with no live
    // agent thread), so we must not wait for it.
    setMessages((prev) =>
      prev.map((m) => {
        if (m.status !== 'streaming') return m
        // Also stop any tool calls that are still spinning inside this message.
        const updatedBlocks = m.blocks?.map((b) => {
          if (b.type === 'tool' && b.toolCall.status === 'running') {
            return { ...b, toolCall: { ...b.toolCall, status: 'error' as const } }
          }
          return b
        })
        const updatedToolCalls = m.toolCalls?.map((tc) =>
          tc.status === 'running' ? { ...tc, status: 'error' as const } : tc,
        )
        return {
          ...m,
          status: 'interrupted' as const,
          ...(updatedBlocks ? { blocks: updatedBlocks } : {}),
          ...(updatedToolCalls ? { toolCalls: updatedToolCalls } : {}),
        }
      }),
    )
    trackTraceEvent({
      eventType: 'run_stop',
      title: 'Run Stop By User',
      traceId: traceIdRef.current || undefined,
      projectId,
      runId,
      run: { finishReason: 'manual_stop' },
    })
    void api.stopRun(projectId, runId).catch(() => {})
  }

  const removeQueuedMsg = async (userTurnId: string, queuedText?: string) => {
    if (!projectId || !runId) return
    trackChatClick(ChatClickEvent.REMOVE_QUEUED_MESSAGE, { userTurnId })
    try {
      const res = await api.deleteRunQueueItem(projectId, runId, userTurnId)
      if (res.removed) {
        const t = (queuedText || '').trim()
        setQueuedMsgs((prev) => prev.filter((x) => x.user_turn_id !== userTurnId))
        // Dropped queue items must leave the timeline.
        setMessages((msgs) =>
          msgs.filter((m) => {
            if (m.role !== 'user') return true
            if (m.id === userTurnId) return false
            if (t && typeof m.id === 'string' && m.id.startsWith('local_') && (m.content || '').trim() === t)
              return false
            return true
          }),
        )
      } else {
        const latest = await api.listRunQueue(projectId, runId)
        setQueuedMsgs(Array.isArray(latest.items) ? latest.items : [])
      }
    } catch {
      // ignore
    }
  }

  /** 重试最后一条助手回复：乐观移除末条 assistant，再调 retry API */
  const retryLastAssistant = useCallback(() => {
    if (!projectId || !runId) return
    trackChatClick(ChatClickEvent.RETRY_MESSAGE)
    trackTraceEvent({
      eventType: 'run_retry',
      title: 'Retry Last Assistant',
      traceId: traceIdRef.current || undefined,
      projectId,
      runId,
    })
    setMessages((prev) => {
      let lastIdx = -1
      for (let i = prev.length - 1; i >= 0; i--) {
        if (prev[i].role === 'assistant') {
          lastIdx = i
          break
        }
      }
      if (lastIdx === -1) return prev
      const next = [...prev]
      next.splice(lastIdx, 1)
      return next
    })
    void api.retryRun(projectId, runId).catch(() => {})
  }, [projectId, runId, trackChatClick])

  const pageFade = {
    initial: { opacity: 0 },
    animate: { opacity: 1 },
    exit: { opacity: 0 },
    transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] as const },
  }
  const sharedTransition = { duration: 1.1, ease: [0.22, 1, 0.36, 1] as const }

  /** ContextShelf 操作：addToContext 插入 @ 提及；analyze/extractSchema 等发技能指令 */
  const handleContextAction = useCallback(async (action: string, paths: string[]) => {
    if (!projectId || !runId) return

    if (action === 'addToContext') {
      setInput((prev) => {
        let current = prev
        paths.forEach((p) => {
          const relPath = formatWorkspaceMentionRelPath(p, tree)
          const mention = formatMention(relPath)
          current = current.trim() ? `${current} ${mention} ` : `${mention} `
        })
        return current
      })
      setTimeout(() => inputRef.current?.focus(), 0)
    } else {
      // Treat other actions as skill paths or standard aliases
      let skillPath = action
      if (action === 'analyze') skillPath = 'atoms/skills/data-analysis/SKILL.md'
      else if (action === 'extractSchema') skillPath = 'atoms/skills/schema-extraction/SKILL.md'
      
      const skillMention = formatMention(skillPath)
      const targetRelPaths = paths.map((p) => p.startsWith('/') ? p.slice(1) : p)
      
      const prompt = [
        `【技能指令】应用特定技能：⚡ ${skillMention}`,
        `【核心目标】读取该技能手册并处理以下目标文件：`,
        `1. ${skillPath} (核心 SOP 手册)`,
        ...targetRelPaths.map((p, idx) => `${idx + 2}. ${p}`),
        ``,
        `【执行要求】`,
        `- 你必须首先 ReadFile 读取技能手册以理解其工作流协议，并基于此 CreatePlan。`,
        `- 计划要尽可能细致明确，每步执行过程中将关键中间结论或最终产物落盘到具体文件。`,
        `- 在回复结尾以标准资产形式给出最终结果路径。`
      ].join('\n')

      if (sendingRef.current) return
      sendingRef.current = true

      try {
        await api.sendInput(projectId, runId, { text: prompt })
        try {
          const latest = await api.listRunQueue(projectId, runId)
          setQueuedMsgs(Array.isArray(latest.items) ? latest.items : [])
        } catch {
          // ignore queue refresh failure
        }
      } finally {
        sendingRef.current = false
      }
    }
  }, [projectId, runId, tree])

  // 稳定的侧栏回调，配合 memo 让 ContextShelf / RightDock 在打字时跳过重渲染
  const handleLeftToggle = useCallback(() => {
    setLeftCollapsed((v) => {
      trackChatClick(ChatClickEvent.TOGGLE_LEFT_PANEL, { collapsed: !v })
      return !v
    })
  }, [trackChatClick])
  const handleProjectIdChange = useCallback((nextProjectId: string) => {
    setProjectId(nextProjectId)
    localStorage.setItem(projectKey, nextProjectId)
  }, [projectKey])
  const handleRightCollapse = useCallback(() => {
    trackChatClick(ChatClickEvent.TOGGLE_RIGHT_DOCK, { collapsed: true })
    dock.setCollapsed(true)
  }, [dock.setCollapsed, trackChatClick])
  const handleRightExpand = useCallback(() => {
    trackChatClick(ChatClickEvent.TOGGLE_RIGHT_DOCK, { collapsed: false })
    dock.setCollapsed(false)
  }, [dock.setCollapsed, trackChatClick])

  const handleToggleTheme = () => {
    trackChatClick(ChatClickEvent.TOGGLE_THEME)
    toggleTheme()
  }

  const handleToggleProfileMenu = () => {
    setProfileOpen((v) => {
      trackChatClick(ChatClickEvent.TOGGLE_PROFILE_MENU, { open: !v })
      return !v
    })
  }

  const handleOpenManageProfiles = () => {
    trackChatClick(ChatClickEvent.OPEN_MANAGE_PROFILES)
    setManageProfilesOpen(true)
  }

  const handleOpenMentionPicker = () => {
    trackChatClick(ChatClickEvent.OPEN_MENTION_PICKER)
    const lastChar = input.slice(-1)
    const prefix = (input.length > 0 && lastChar !== ' ' && lastChar !== '\n') ? ' @' : '@'
    const newCursorPos = input.length + prefix.length
    setInput(input + prefix)
    setMentionOpen(true)
    setMentionQuery('')
    setMentionCursorPos(newCursorPos)
    setTimeout(() => inputRef.current?.focus(), 0)
  }

  const handleOpenSkillPicker = () => {
    trackChatClick(ChatClickEvent.OPEN_SKILL_PICKER)
    setSkillPickerOpen(true)
  }

  const handleToggleBoostMode = () => {
    trackChatClick(ChatClickEvent.TOGGLE_BOOST_MODE, { next: !isBoostMode })
    setIsBoostMode(!isBoostMode)
  }

  /** 启动 LangGraph 端到端训练流水线（走 /pipeline/start，非聊天 /input） */
  const startLangGraphPipeline = useCallback(async () => {
    if (!projectId || !runId || pipelineStarting || pipelineActive) return
    const taskDesc =
      input.trim() ||
      '端到端小模型训练：请分析 input/raw/ 下的表格数据，完成特征工程、建模、训练与交付。'
    setPipelineStarting(true)
    try {
      await api.startPipeline(projectId, runId, {
        task_desc: taskDesc,
        auto_confirm: isBoostMode,
      })
      setPipelineActive(true)
      setPipelinePhase('phase1_data')
      setPipelineLayer(1)
      setPipelineAwaitingJob(false)
      setInput('')
      const bannerText = `[LangGraph 流水线] 已启动端到端训练\n${taskDesc}`
      setMessages((prev) => [
        ...prev,
        { id: `local_pipeline_${Date.now()}`, role: 'user', content: bannerText, status: 'done' },
      ])
      setCurrentTurnStartedAtMs(Date.now())
      pendingScrollAfterSendRef.current = true
      isTailLockedRef.current = true
      setIsTailLocked(true)
      message.success('LangGraph 流水线已启动')
    } catch (err) {
      const detail = err instanceof Error ? err.message : '启动失败'
      message.error(`LangGraph 流水线启动失败：${detail}`)
    } finally {
      setPipelineStarting(false)
    }
  }, [input, isBoostMode, pipelineActive, pipelineStarting, projectId, runId])

  const handleOpenFeedback = () => {
    trackChatClick(ChatClickEvent.OPEN_FEEDBACK)
    setFeedbackOpen(true)
  }

  const loadLlmInteractions = useCallback(async (force = false): Promise<LLMInteractionEvent[]> => {
    if (!projectId || !runId) return []
    if (!force && llmInteractionsLoadedRef.current) return llmInteractions
    setLlmInteractionsLoading(true)
    try {
      const interactions = await api.listEvents(projectId, runId, 'llm_interaction', 0, LLM_INTERACTIONS_CAP)
      const capped = Array.isArray(interactions)
        ? (interactions.slice(-LLM_INTERACTIONS_CAP) as LLMInteractionEvent[])
        : []
      llmInteractionsLoadedRef.current = true
      setLlmInteractions(capped)
      return capped
    } finally {
      setLlmInteractionsLoading(false)
    }
  }, [LLM_INTERACTIONS_CAP, llmInteractions, projectId, runId])

  useEffect(() => {
    if (dock.activeTabId !== LLM_DEBUG_TAB_ID || llmInteractionsLoadedRef.current) return
    void loadLlmInteractions()
  }, [dock.activeTabId, loadLlmInteractions])

  const handleDownloadDebugLog = useCallback(async () => {
    const normalizedProjectId = (projectId ?? '').trim()
    const normalizedRunId = (runId ?? '').trim()
    if (!normalizedProjectId || !normalizedRunId) {
      message.warning('当前 run 信息缺失，无法下载日志')
      return
    }
    const loadingKey = 'download-debug-log'
    message.loading({ content: '正在打包调试日志…', key: loadingKey, duration: 0 })
    try {
      const debugInteractions = llmInteractionsLoadedRef.current
        ? llmInteractions
        : await loadLlmInteractions()
      await downloadRunDebugLog({
        projectId: normalizedProjectId,
        runId: normalizedRunId,
        llmInteractions: debugInteractions,
      })
      message.destroy(loadingKey)
      message.success('调试日志已下载')
    } catch (error: unknown) {
      message.destroy(loadingKey)
      const text = error instanceof Error ? error.message : 'unknown_error'
      message.error(`下载日志失败：${text}`)
    }
  }, [loadLlmInteractions, projectId, runId, llmInteractions])

  const handleSubmitFeedback = useCallback(async (content: string, images: File[]) => {
    setFeedbackSubmitting(true)
    try {
      await api.submitFeedback({ content, images, projectId, runId })
      setFeedbackOpen(false)
      message.success('反馈已提交，感谢你的意见！')
    } catch {
      message.error('提交失败，请稍后重试')
    } finally {
      setFeedbackSubmitting(false)
    }
  }, [projectId, runId])

  const handleMentionClose = useCallback(() => setMentionOpen(false), [])
  const handleMentionSelect = useCallback((path: string) => {
    setMentionOpen(false)
    const relPath = formatWorkspaceMentionRelPath(path, tree)
    const mention = formatMention(relPath)
    const inputVal = mentionInputRef.current
    const query = mentionQueryRef.current
    const cursorPos = mentionCursorPosRef.current
    const beforeAt = inputVal.slice(0, cursorPos - query.length - 1)
    const afterCursor = inputVal.slice(cursorPos)
    setInput(beforeAt + mention + ' ' + afterCursor)
    setTimeout(() => {
      inputRef.current?.focus()
      const newPos = beforeAt.length + mention.length + 1
      inputRef.current?.setSelectionRange(newPos, newPos)
    }, 0)
  }, [tree])

  const handleToggleThinking = useCallback((msgId: string, thinkingIdx?: number) => {
    trackChatClick(ChatClickEvent.TOGGLE_THINKING, { messageId: msgId, thinkingIdx })
    setMessages((prev) =>
      prev.map((x) => {
        if (x.id !== msgId) return x
        if (x.blocks) {
          const nextBlocks = [...x.blocks]
          // thinkingIdx is the ordinal among thinking blocks only (not raw blocks-array position).
          // This is stable regardless of how many tool/text blocks exist.
          let count = 0
          const target = typeof thinkingIdx === 'number' ? thinkingIdx : 0
          for (let j = 0; j < nextBlocks.length; j++) {
            const b = nextBlocks[j]
            if (b.type === 'thinking') {
              if (count === target) {
                nextBlocks[j] = { ...b, open: !b.open }
                return { ...x, blocks: nextBlocks }
              }
              count++
            }
          }
          return x
        } else {
          return { ...x, thinkingOpen: !x.thinkingOpen }
        }
      })
    )
  }, [trackChatClick])

  const handleCopy = useCallback(async (t: string) => {
    trackChatClick(ChatClickEvent.COPY_MESSAGE)
    try {
      await navigator.clipboard.writeText(t || '')
    } catch {
      /* ignore */
    }
  }, [trackChatClick])

  // 时间线始终展示乐观用户气泡；队列区仅显示尚未出现在时间线中的待处理项。
  const visibleMessages = messages
  const displayQueuedMsgs = useMemo(
    () => filterQueueItemsNotInTimeline(queuedMsgs, messages),
    [queuedMsgs, messages],
  )

  const streamTailFingerprint = useMemo(
    () => messageStreamFingerprint(visibleMessages),
    [visibleMessages],
  )

  const scrollToBottom = useCallback((smooth = true) => {
    const len = visibleMessages.length
    if (len === 0) return
    const doScroll = () => vListRef.current?.scrollToIndex(len - 1, { align: 'end', smooth })
    doScroll()
    if (!smooth) {
      // VList viewportSize may be 0 on first paint after hydration
      requestAnimationFrame(doScroll)
      window.setTimeout(doScroll, 100)
    }
  }, [visibleMessages.length])

  // 上滑到顶 → 按 before 游标加载更早历史，prepend 时用 shift 保持滚动位置
  const loadOlder = useCallback(async () => {
    if (loadingOlderRef.current || !hasMoreOlderRef.current) return
    if (!projectId || !runId) return
    const cursor = oldestCreatedAtRef.current
    if (!cursor) return
    loadingOlderRef.current = true
    try {
      const older = await api.listTurns(
        projectId, runId, false, OLDER_TURNS_PAGE_SIZE, cursor, oldestTurnIdRef.current ?? undefined,
      )
      const arr = Array.isArray(older) ? older : []
      if (arr.length === 0) {
        hasMoreOlderRef.current = false
        return
      }
      oldestCreatedAtRef.current = arr[0].created_at
      oldestTurnIdRef.current = arr[0].id
      hasMoreOlderRef.current = arr.length >= OLDER_TURNS_PAGE_SIZE
      let olderMsgs = hydrateTurns(arr)
      olderMsgs = syncApprovalsIntoMessages(olderMsgs, approvalsRef.current)
      setShift(true) // next render is a prepend → virtua keeps visual position
      setMessages((prev) => {
        const existing = new Set(prev.map((m) => m.id))
        const deduped = olderMsgs.filter((m) => !existing.has(m.id))
        return deduped.length ? [...deduped, ...prev] : prev
      })
    } catch {
      /* ignore */
    } finally {
      loadingOlderRef.current = false
    }
  }, [OLDER_TURNS_PAGE_SIZE, projectId, runId])

  const tryLoadOlderNearTop = useCallback(() => {
    const vList = vListRef.current
    if (!vList) return
    if (
      shouldLoadOlderHistory({
        scrollOffset: vList.scrollOffset,
        hasMore: hasMoreOlderRef.current,
        loading: loadingOlderRef.current,
        selectingText: isSelectingTextRef.current,
      })
    ) {
      void loadOlder()
    }
  }, [loadOlder])
  tryLoadOlderNearTopRef.current = tryLoadOlderNearTop

  // Track text selection without setState — block prepend while drag-selecting.
  useEffect(() => {
    const syncSelection = () => {
      isSelectingTextRef.current = isActiveTextSelection(document.getSelection())
      if (!isSelectingTextRef.current) {
        tryLoadOlderNearTopRef.current()
      }
    }
    document.addEventListener('selectionchange', syncSelection)
    return () => document.removeEventListener('selectionchange', syncSelection)
  }, [])

  // prepend 渲染完成后复位 shift，避免影响后续底部 append（流式跟随）
  useEffect(() => {
    if (shift) setShift(false)
  }, [shift])

  const handleMessageListScroll = useCallback((offset: number) => {
    const vList = vListRef.current
    if (!vList) return
    const nearEnd = isNearScrollEnd(offset, vList.scrollSize, vList.viewportSize)
    if (nearEnd) {
      if (!isTailLockedRef.current) {
        isTailLockedRef.current = true
        setIsTailLocked(true)
      }
    } else if (offset < lastScrollOffsetRef.current - 5) {
      // 仅用户主动上滑时解锁；底部内容增高但 scrollOffset 不变时不解锁
      if (isTailLockedRef.current) {
        isTailLockedRef.current = false
        setIsTailLocked(false)
      }
    }
    lastScrollOffsetRef.current = offset
    if (
      shouldLoadOlderHistory({
        scrollOffset: offset,
        hasMore: hasMoreOlderRef.current,
        loading: loadingOlderRef.current,
        selectingText: isSelectingTextRef.current,
      })
    ) {
      void loadOlder()
    }
  }, [loadOlder])

  // 进入 session / hydration 完成 → instant 滚到底
  useEffect(() => {
    if (hydrating || !runId || visibleMessages.length === 0) return
    if (lastScrolledRunRef.current === runId) return
    lastScrolledRunRef.current = runId
    isTailLockedRef.current = true
    setIsTailLocked(true)
    requestAnimationFrame(() => scrollToBottom(false))
  }, [hydrating, runId, visibleMessages.length, scrollToBottom])

  // 流式输出：贴底模式下瞬时跟随；不用 smooth 动画，避免工具刷屏时反复重启平滑滚底。
  // IME 组字期间让出主线程。延迟重试仅在仍贴底时执行，避免用户上滑后被拽回。
  useEffect(() => {
    if (!isAssistantStreaming || compositionRef.current) return
    if (!isTailLockedRef.current) return
    const len = visibleMessages.length
    if (len === 0) return
    const followTail = () => {
      if (!isTailLockedRef.current) return
      vListRef.current?.scrollToIndex(len - 1, { align: 'end' })
    }
    followTail()
    const raf = requestAnimationFrame(followTail)
    const delayed = window.setTimeout(followTail, 150)
    return () => {
      cancelAnimationFrame(raf)
      window.clearTimeout(delayed)
    }
  }, [streamTailFingerprint, isAssistantStreaming, visibleMessages.length])

  // 发送消息后滚底
  useEffect(() => {
    if (pendingScrollAfterSendRef.current) {
      pendingScrollAfterSendRef.current = false
      requestAnimationFrame(() => scrollToBottom(true))
    }
  }, [messages.length, scrollToBottom])

  // 贴底 + 流式期间低频检查 scrollSize（Mermaid/KaTeX 异步增高）；避免 60fps rAF 空转拖垮主线程
  useEffect(() => {
    if (!isAssistantStreaming || !isTailLocked) return
    let lastSize = 0
    const id = window.setInterval(() => {
      const v = vListRef.current
      if (!v || !isTailLockedRef.current) return
      const size = v.scrollSize
      if (size > 0 && size !== lastSize) {
        lastSize = size
        const len = visibleMessages.length
        if (len > 0) v.scrollToIndex(len - 1, { align: 'end' })
      }
    }, 250)
    return () => window.clearInterval(id)
  }, [isAssistantStreaming, isTailLocked, visibleMessages.length])

  // 窗口 resize / 异步布局（KaTeX、Mermaid）时保持贴底
  useEffect(() => {
    const onResize = () => {
      if (isTailLockedRef.current) {
        requestAnimationFrame(() => scrollToBottom(false))
      }
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [scrollToBottom])

  return (
    <>
    <FlexibleLayout
      leftPanel={
        <ContextShelf
          tree={tree}
          loading={treeLoading}
          onOpenFile={openSidebarFile}
          highlightPath={highlightPath}
          onAction={handleContextAction}
          activePlan={activePlan}
          planFocusSeq={planFocusSeq}
          onStartPlan={startPlanExecution}
          startingPlan={startingPlan}
          collapsed={leftCollapsed}
          onToggle={handleLeftToggle}
          projectId={projectId}
          projectName={projectName}
          onProjectIdChange={handleProjectIdChange}
          onRefresh={refreshTree}
          onBeforeCreateRun={closeCurrentSseBeforeCreateRun}
        />
      }
      centerPanel={
        <motion.div 
          className="flex h-full flex-col overflow-hidden relative" 
          {...pageFade}
        >
          {/* 顶栏：品牌、连接态、用户、模型下拉、Thinking 开关、主题、Debug */}
          <header
            className="flex flex-shrink-0 items-center justify-between gap-4 px-6 py-4"
          >
        <div className="flex items-center gap-4">
          <motion.div layoutId="atoms-brand" transition={sharedTransition} className="flex items-center">
            <div className="group flex items-center gap-2">
              <RunStatusIndicator runStatus={runStatus} connected={connected} />
              <span className="flex min-w-0 items-baseline gap-2">
                <span
                  className="max-w-[min(28vw,180px)] truncate text-[15px] font-semibold tracking-tight text-foreground"
                  title={projectName}
                >
                  {projectName}
                </span>
                <span className="text-muted-foreground/30" aria-hidden>·</span>
                <span
                  className="max-w-[min(28vw,180px)] truncate text-[12px] font-semibold tracking-[0.06em] text-muted-foreground/60"
                  title={resolveRunDisplayName(runName)}
                >
                  {resolveRunDisplayName(runName)}
                </span>
              </span>
            </div>
          </motion.div>
        </div>
        
        <div className="flex items-center gap-2">
          {projectId && runId ? (
            <button
              type="button"
              title={
                pipelineActive
                  ? 'LangGraph 流水线运行中'
                  : pipelineStarting
                    ? '正在启动…'
                    : '启动 LangGraph 端到端训练（代码编排）'
              }
              disabled={pipelineStarting || pipelineActive || isTurnActive}
              onClick={() => void startLangGraphPipeline()}
              className={`flex h-8 items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-45 ${
                pipelineActive
                  ? 'border-sky-500/50 bg-sky-500/15 text-sky-700 dark:text-sky-300'
                  : 'border-sky-500/35 bg-sky-500/8 text-sky-800 hover:bg-sky-500/15 dark:text-sky-200'
              }`}
            >
              <GitBranch size={14} className={pipelineStarting ? 'animate-pulse' : ''} />
              <span>{pipelineActive ? '编排中' : '端到端训练'}</span>
            </button>
          ) : null}
          {user && (
            <div className="hidden sm:flex items-center gap-2 rounded-md border border-border/50 bg-background/60 px-2 py-1 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">{user.username}</span>
              {user.is_admin && (
                <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">Admin</span>
              )}
            </div>
          )}
          {profiles.length > 0 ? (
            <div className="relative">
              <button
                ref={profileBtnRef}
                type="button"
                onClick={handleToggleProfileMenu}
                className="flex h-8 items-center gap-2 rounded-md border border-border/50 bg-background/50 px-3 text-xs font-medium text-muted-foreground outline-none backdrop-blur-sm transition-all hover:bg-muted/50 focus:border-border"
              >
                <span className="max-w-[140px] truncate">{currentProfileLabel}</span>
                <span className="text-muted-foreground/50">{profileOpen ? '▴' : '▾'}</span>
              </button>

              <AnimatePresence>
                {profileOpen ? (
                  <>
                    <motion.div
                      className="fixed inset-0 z-40 backdrop-blur-[2px]"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                      style={{ 
                        backgroundColor: 'hsl(var(--background) / 0.18)',
                        willChange: 'opacity, backdrop-filter'
                      }}
                    />
                    <motion.div
                      ref={profilePanelRef}
                      initial={{ opacity: 0, y: 6, scale: 0.985 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: 6, scale: 0.985 }}
                      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                      className="absolute right-0 top-full z-50 mt-2 w-48 overflow-hidden rounded-xl border border-border/60 bg-background/85 p-1 shadow-[0_12px_60px_rgba(0,0,0,0.12)] backdrop-blur-xl"
                      style={{ willChange: 'transform, opacity' }}
                    >
                      <div className="px-2 pb-1 text-[11px] font-medium text-muted-foreground/50">Models</div>
                      <div className="flex flex-col gap-0.5 py-1">
                        {profiles.map((p) => {
                          const active = (currentProfileId || profiles[0]?.id) === p.id
                          return (
                            <button
                              key={p.id}
                              type="button"
                              onClick={() => {
                                setProfileOpen(false)
                                void handleProfileChange(p.id)
                              }}
                              className="group flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-xs transition-colors hover:bg-muted/60"
                            >
                              <span className={active ? 'font-medium text-foreground' : 'text-muted-foreground'}>
                                {p.label}
                              </span>
                              {active ? <span className="text-foreground">✓</span> : <span className="opacity-0">✓</span>}
                            </button>
                          )
                        })}
                      </div>
                    </motion.div>
                  </>
                ) : null}
              </AnimatePresence>
            </div>
          ) : (
            <button
              type="button"
              onClick={handleOpenManageProfiles}
              className="flex h-8 items-center gap-1.5 rounded-md border border-border/50 bg-background/50 px-3 text-xs text-muted-foreground hover:bg-muted/50 transition-colors backdrop-blur-sm"
            >
              <span>⚙</span>
              <span>配置模型</span>
            </button>
          )}
          <button
            type="button"
            onClick={handleToggleTheme}
            title={isDark ? 'Light mode' : 'Dark mode'}
            className="flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition-all duration-200 hover:bg-muted/50 hover:text-foreground active:scale-95"
          >
            {isDark ? (
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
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
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
              </svg>
            )}
          </button>
        </div>
      </header>

          {errorHint ? (
            <div className="mx-6 mt-4 rounded-lg border border-border/50 bg-card/50 p-3 text-sm text-muted-foreground">{errorHint}</div>
          ) : null}

          {hydrating ? (
            <div className="mx-6 mt-4 rounded-lg border border-border/50 bg-card/40 p-3 text-sm text-muted-foreground">Loading history…</div>
          ) : null}

          {/* 消息区：虚拟列表、贴底滚动 */}
          <motion.main
            className="relative min-h-0 flex-1 px-6 py-6 flex flex-col"
            onMouseDown={() => { if (!dock.collapsed) dock.setCollapsed(true) }}
            onPointerUp={() => {
              isSelectingTextRef.current = isActiveTextSelection(document.getSelection())
              if (!isSelectingTextRef.current) tryLoadOlderNearTop()
            }}
          >
            <VList
              ref={vListRef}
              className="h-full min-h-0 flex-1"
              shift={shift}
              bufferSize={600}
              onScroll={handleMessageListScroll}
            >
              {visibleMessages.map((m) => {
                const messageFileTree = messageNeedsFileTree(m) ? tree : null
                return (
                  <div key={m.id} className="flex flex-col gap-6 pb-8 last:pb-4">
                    <MessageItem
                      m={m}
                      projectId={projectId}
                      runId={runId}
                      isDark={isDark}
                      activePlan={activePlan}
                      planCachePrefixByToolCallId={planCachePrefixByToolCallId}
                      onToggleThinking={handleToggleThinking}
                      onRetry={retryLastAssistant}
                      onCopy={handleCopy}
                      onOpenFile={openFile}
                      onRefreshSnapshot={handleRefreshSnapshot}
                      onStartPlan={startPlanExecution}
                      planConfirmPending={planConfirmPending}
                      startingPlan={startingPlan}
                      fileTree={messageFileTree}
                    />
                  </div>
                )
              })}
            </VList>
          </motion.main>

          {currentTurnStartedAtMs && isTurnActive && !hydrating ? (
            <SessionElapsedBar startedAtMs={currentTurnStartedAtMs} />
          ) : null}

          {/* 底部：Mention/Skill 浮层、待审批卡片、输入框、发送/停止 */}
          <footer
            className="relative z-[60] w-full flex-shrink-0 px-6 py-4 flex flex-col items-center justify-end"
          >
            <MentionPicker
              open={mentionOpen && !!tree}
              query={mentionQuery}
              tree={tree}
              targetRef={inputRef as React.RefObject<HTMLElement>}
              onSelect={handleMentionSelect}
              onClose={handleMentionClose}
            />

            <SkillPicker
              open={skillPickerOpen}
              tree={tree}
              projectId={projectId}
              onPreview={openFile}
              onClose={() => setSkillPickerOpen(false)}
              onSelect={(path) => {
                setSkillPickerOpen(false)
                const mention = formatMention(path)
                const cursorPos = inputRef.current?.selectionStart || input.length
                const before = input.slice(0, cursorPos)
                const after = input.slice(cursorPos)
                setInput(before + mention + ' ' + after)
                setTimeout(() => {
                  inputRef.current?.focus()
                  const newPos = before.length + mention.length + 1
                  inputRef.current?.setSelectionRange(newPos, newPos)
                }, 0)
              }}
            />

            <div className="flex-1 flex flex-col justify-center w-full max-w-4xl">
              {pipelineActive ? (
                <div className="mb-3 flex items-center gap-2 rounded-xl border border-sky-500/25 bg-sky-500/5 px-3 py-2 text-xs text-muted-foreground backdrop-blur-sm">
                  <GitBranch size={14} className="shrink-0 text-sky-600 dark:text-sky-400" />
                  <span>
                    <span className="font-medium text-sky-700 dark:text-sky-300">LangGraph 编排中</span>
                    {' · '}
                    {formatPipelinePhaseLabel(pipelinePhase)}
                    {pipelineLayer > 0 ? ` · Layer ${pipelineLayer}` : ''}
                    {pipelineAwaitingJob ? ' · 等待 LaunchPad 任务' : ''}
                  </span>
                </div>
              ) : null}
              {displayQueuedMsgs.length > 0 && projectId && runId ? (
                <div className="mb-3 rounded-xl border border-border/50 bg-card/30 p-3 backdrop-blur-sm shadow-lg">
                  <div className="mb-2 text-xs font-medium text-muted-foreground px-1">
                    {displayQueuedMsgs.length} Queued
                  </div>
                  <div className="flex flex-col gap-2">
                    {displayQueuedMsgs.map((q) => (
                      <div key={q.user_turn_id} className="flex items-center gap-2 rounded-lg border border-border/40 bg-background/50 px-2.5 py-2">
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-xs text-foreground/80">{q.text || '(empty)'}</div>
                          <div className="text-[11px] text-muted-foreground">#{q.position} · {q.kind}</div>
                        </div>
                        <button
                          type="button"
                          className="rounded-md border border-border/50 px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted/60"
                          onClick={() => void removeQueuedMsg(q.user_turn_id, q.text)}
                        >
                          删除
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
              {null}
              {pendingApprovals.length > 0 && projectId && runId ? (
                <div className="mb-3 rounded-xl border border-border/50 bg-card/30 p-3 backdrop-blur-sm shadow-lg">
                  <div className="mb-2 text-xs font-medium text-muted-foreground px-1">待处理操作（需要人工确认）</div>
                  <div className="flex flex-col gap-2">
                    {pendingApprovals.map((a) => (
                      <ToolApprovalCard
                        key={a.approvalId}
                        projectId={projectId}
                        runId={runId}
                        approvalId={a.approvalId}
                        toolName={a.toolName}
                        preview={a.preview}
                        status={(a as any).status}
                        isAutoApproved={autoApprovedIds.has(a.approvalId)}
                        theme={isDark ? 'dark' : 'light'}
                        onDone={handleRefreshSnapshot}
                      />
                    ))}
                  </div>
                </div>
              ) : null}

              <motion.div layoutId="atoms-prompt" transition={sharedTransition} className="relative w-full">
                <div className="relative rounded-2xl border border-border/40 bg-background/60 shadow-2xl shadow-foreground/5 backdrop-blur-xl transition-all duration-200 focus-within:border-border/60 focus-within:bg-background focus-within:ring-2 focus-within:ring-primary/5 hover:border-border/50">
            <div className="absolute left-2.5 top-2.5 z-20">
              <button
                type="button"
                title="Select from library"
                onClick={handleOpenMentionPicker}
                className="flex h-9 w-9 items-center justify-center rounded-lg transition-all duration-200 text-muted-foreground/40 hover:bg-muted/50 hover:text-muted-foreground"
              >
                <Paperclip size={18} />
              </button>
            </div>
            <div className="absolute left-14 top-2.5 z-20">
              <button
                type="button"
                title="Skills"
                onClick={handleOpenSkillPicker}
                className={`flex h-9 items-center gap-1.5 px-2.5 rounded-lg transition-all duration-200 ${
                  skillPickerOpen 
                    ? 'bg-purple-500/10 text-purple-600 dark:text-purple-400 shadow-[0_0_12px_rgba(168,85,247,0.15)]' 
                    : 'text-muted-foreground/40 hover:bg-muted/50 hover:text-muted-foreground'
                }`}
              >
                <Sparkles size={16} className={skillPickerOpen ? 'animate-pulse' : ''} />
              </button>
            </div>
            <div className="absolute left-[100px] top-2.5 z-20">
              <button
                type="button"
                title={isBoostMode ? "Boost Mode Active (Auto-approve)" : "Enable Boost Mode"}
                onClick={handleToggleBoostMode}
                className={`flex h-9 w-9 items-center justify-center rounded-lg transition-all duration-300 ${
                  isBoostMode 
                    ? 'bg-emerald-500/15 text-emerald-500 shadow-[0_0_15px_rgba(16,185,129,0.2)]' 
                    : 'text-muted-foreground/30 hover:bg-muted/50 hover:text-muted-foreground'
                }`}
              >
                <div className="relative">
                  <Zap size={18} className={isBoostMode ? 'fill-emerald-500/20' : ''} />
                  {isBoostMode && (
                    <motion.div
                      layoutId="boost-aura"
                      className="absolute inset-[-8px] rounded-xl bg-emerald-500/25 blur-xl pointer-events-none"
                      animate={{ 
                        opacity: [0.15, 0.45, 0.15],
                        scale: [0.85, 1.15, 0.85]
                      }}
                      transition={{ 
                        duration: 4, 
                        repeat: Infinity, 
                        ease: "easeInOut" 
                      }}
                    />
                  )}
                </div>
              </button>
            </div>
            <div className="absolute left-[148px] top-2.5 z-20 sm:hidden">
              <button
                type="button"
                title="启动 LangGraph 端到端训练"
                disabled={pipelineStarting || pipelineActive || isTurnActive}
                onClick={() => void startLangGraphPipeline()}
                className={`flex h-9 items-center gap-1 rounded-lg border px-2 transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-40 ${
                  pipelineActive
                    ? 'border-sky-500/50 bg-sky-500/15 text-sky-600 dark:text-sky-400'
                    : 'border-sky-500/30 bg-sky-500/5 text-sky-700 dark:text-sky-300'
                }`}
              >
                <GitBranch size={14} className={pipelineStarting ? 'animate-pulse' : ''} />
                <span className="text-[11px] font-medium">训练</span>
              </button>
            </div>
            <div className="relative w-full overflow-hidden">
              {/* Overlay for real-time chip rendering */}
              <div 
                ref={overlayRef}
                className={`pointer-events-none absolute inset-0 z-0 whitespace-pre-wrap break-words pl-[192px] sm:pl-[148px] pr-14 pt-3.5 pb-3.5 text-sm overflow-hidden border border-transparent select-none transition-opacity duration-75 ${isComposing ? 'opacity-0' : 'opacity-100'}`}
                style={{ 
                  fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
                  letterSpacing: 'normal',
                  wordSpacing: 'normal',
                  boxSizing: 'border-box',
                  lineHeight: '1.5rem',
                  scrollbarWidth: 'none',
                  msOverflowStyle: 'none'
                }}
                aria-hidden="true"
              >
                <style dangerouslySetInnerHTML={{ __html: `div::-webkit-scrollbar { display: none; }` }} />
                {memoizedInputTokens}
              </div>
              <textarea
                ref={inputRef}
                rows={1}
                spellCheck="false"
                className="block w-full resize-none bg-transparent pl-[192px] sm:pl-[148px] pr-14 pt-3.5 pb-3.5 text-sm caret-foreground outline-none placeholder:text-muted-foreground/30 transition-colors pointer-events-auto relative z-10 border border-transparent overflow-y-auto"
                style={{ 
                  fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
                  letterSpacing: 'normal',
                  wordSpacing: 'normal',
                  minHeight: '52px', 
                  maxHeight: '240px',
                  color: (isComposing || !input) ? 'inherit' : 'transparent',
                  WebkitTextFillColor: (isComposing || !input) ? 'inherit' : 'transparent',
                  boxSizing: 'border-box',
                  lineHeight: '1.5rem',
                  scrollbarWidth: 'none',
                  msOverflowStyle: 'none'
                }}
                value={input}
                onScroll={() => {
                  if (overlayRef.current && inputRef.current) {
                    overlayRef.current.scrollTop = inputRef.current.scrollTop
                  }
                }}
                onChange={(e) => {
                  const val = e.target.value
                  setInput(val)

                  // 同步门禁：nativeEvent.isComposing 与 ref 双保险（避免 state batching 落后于首个组字 input）
                  const composing = (e.nativeEvent as InputEvent).isComposing || compositionRef.current
                  const cursorPos = e.target.selectionStart || 0
                  const sync = syncMentionFromInput(val, cursorPos, composing)
                  // open/query 同步提交；tree 过滤 defer 在 MentionPicker 内部。
                  if (sync.open) {
                    setMentionQuery(sync.query)
                    setMentionCursorPos(sync.cursorPos)
                    setMentionOpen(true)
                  } else {
                    setMentionOpen(false)
                  }
                }}
                onCompositionStart={() => {
                  compositionRef.current = true
                  setIsComposing(true)
                }}
                onCompositionEnd={(e) => {
                  compositionRef.current = false
                  setIsComposing(false)
                  // 组字结束后统一推导 mention（含 B2：无合法 @ 时显式关闭，不再等下一次 onChange 兜底）
                  const sync = syncMentionFromInput(e.currentTarget.value, e.currentTarget.selectionStart || 0, false)
                  if (sync.open) {
                    setMentionQuery(sync.query)
                    setMentionCursorPos(sync.cursorPos)
                    setMentionOpen(true)
                  } else {
                    setMentionOpen(false)
                  }
                }}
                onKeyDown={(e) => {
                  if (mentionOpen && (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Enter' || e.key === 'Escape')) {
                    e.preventDefault()
                    return
                  }

                  // 会话生成中：回车不发送（与发送按钮隐藏、仅显示停止一致）；Shift+Enter 仍可换行
                  if (isAssistantStreaming) {
                    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault()
                    }
                    return
                  }

                  // Allow Cmd/Ctrl + Enter to send even if mention picker is open
                  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                    if (e.repeat) return
                    e.preventDefault()
                    void send()
                    return
                  }

                  // Plain Enter (no Shift/Ctrl/Meta) sends the message.
                  // Shift+Enter inserts a newline. Skip during IME composition (Chinese input).
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    if (e.repeat) return
                    e.preventDefault()
                    void send()
                  }
                }}
                onBlur={() => {
                  // 组字结束后补一次贴底
                  if (isTailLocked && isAssistantStreaming) scrollToBottom(true)
                }}
                onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
                onDrop={(e) => {
                  e.preventDefault()
                  e.stopPropagation()
                  
                  // Handle path drops from sidebar
                  const custom = e.dataTransfer.getData('application/x-atoms-paths')
                  const single = e.dataTransfer.getData('text/plain')

                  const paths: string[] = (() => {
                    if (custom) {
                      try {
                        const arr = JSON.parse(custom)
                        if (Array.isArray(arr)) return arr.filter((x) => typeof x === 'string' && x.startsWith('/'))
                      } catch {
                        // fall through
                      }
                    }
                    return single && single.startsWith('/') ? [single] : []
                  })()

                  if (paths.length > 0 && projectId && runId) {
                    const mentions = paths
                      .map((p) => (p.startsWith('/') ? p.slice(1) : p))
                      .map((rel) => formatMention(rel))
                      .join(' ')
                    setInput((prev) => (prev.trim() ? `${prev} ${mentions} ` : `${mentions} `))
                  }
                }}
                placeholder="Ask anything..."
                disabled={!projectId || !runId}
              />
              <style dangerouslySetInnerHTML={{ __html: `textarea::-webkit-scrollbar { display: none; }` }} />
            </div>
            <div className="absolute right-2.5 top-2.5 z-20">
              <AnimatePresence mode="wait" initial={false}>
                {isAssistantStreaming ? (
                  <motion.button
                    key="stop"
                    type="button"
                    onClick={stopGeneration}
                    initial={{ opacity: 0, scale: 0.8 }}
                    animate={{ opacity: 1, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.8 }}
                    className="flex h-9 w-9 items-center justify-center rounded-lg bg-foreground text-background transition-colors hover:bg-foreground/90 active:scale-95 shadow-sm"
                    title="Stop generation"
                  >
                    <Square size={14} fill="currentColor" strokeWidth={0} />
                  </motion.button>
                ) : input.trim() ? (
                  <div className="flex flex-col items-center gap-1.5">
                    <motion.button
                      key="send"
                      type="button"
                      onClick={() => void send()}
                      initial={{ opacity: 0, scale: 0.8, x: 5 }}
                      animate={{ opacity: 1, scale: 1, x: 0 }}
                      exit={{ opacity: 0, scale: 0.8, x: 5 }}
                      className="flex h-9 w-9 items-center justify-center rounded-lg bg-foreground text-background shadow-xl transition-all duration-200 hover:opacity-90 active:scale-95"
                      title={`Send message (Enter or ${isMac ? '⌘' : 'Ctrl'}+Enter)`}
                    >
                      <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                        <path d="M5 12h14" />
                        <path d="m12 5 7 7-7 7" />
                      </svg>
                    </motion.button>
                    <motion.span 
                      initial={{ opacity: 0, y: -4 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="text-[9px] font-medium text-muted-foreground/30 select-none tracking-tight"
                    >
                      {isMac ? '⌘↵' : 'Ctrl+↵'}
                    </motion.span>
                  </div>
                ) : null}
              </AnimatePresence>
            </div>
            </div>
          </motion.div>
        </div>

        <div className="absolute bottom-full left-6 right-6 mb-2">
        </div>
          </footer>
        </motion.div>
      }
      rightPanel={
        <RightDock
          toolEvidences={toolEvidences}
          traceHeartbeat={traceHeartbeat}
          traceToolCount={traceToolCount}
          traceFingerprint={traceFingerprint}
          projectId={projectId}
          theme={isDark ? 'dark' : 'light'}
          isDark={isDark}
          collapsed={dock.collapsed}
          getFileRevision={dock.getFileRevision}
          fileTabs={dock.fileTabs}
          activeTabId={dock.activeTabId}
          onActivateTab={dock.activateTab}
          onExpand={handleRightExpand}
          onCollapse={handleRightCollapse}
          onOpenFile={openFile}
          onDownloadDebugLog={handleDownloadDebugLog}
          onOpenFeedback={handleOpenFeedback}
          llmInteractions={llmInteractions}
          llmInteractionsLoading={llmInteractionsLoading}
          fileTree={tree}
        />
      }
      leftCollapsed={leftCollapsed}
      rightCollapsed={dock.collapsed}
      onLeftToggle={() => setLeftCollapsed(!leftCollapsed)}
      onRightToggle={() => dock.setCollapsed(!dock.collapsed)}
    />
    <ManageProfilesModal
      open={manageProfilesOpen}
      onClose={() => setManageProfilesOpen(false)}
      onChanged={async () => {
        try {
          const data = await api.listLLMProfiles()
          setAllProfiles(data)
        } catch {}
      }}
    />
    <ProductFeedbackPanel
      open={feedbackOpen}
      submitting={feedbackSubmitting}
      onSubmit={handleSubmitFeedback}
      onClose={() => setFeedbackOpen(false)}
    />
  </>
  )
}
