import { useState, useEffect, useMemo } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Archive, BookOpen, Brain, Check, ChevronDown, ChevronRight, Circle, Loader2, X } from 'lucide-react'
import type { Plan, PlanStep } from '@/components/PlanStrip'
import { canonicalPhaseFromChatTool } from '@/utils/toolCanonicalPhase'
import {
  type CheckPlanSnapshot,
  type FinishPlanResultView,
  type PlanCacheById,
  planStepsForDisplay,
  resolveCheckPlanSnapshot,
  resolveFinishPlanResult,
  resolveHighlightStepId,
  resolveUpdatePlanView,
} from '@/utils/planToolDisplay'
import { Markdown } from '@/components/markdown/Markdown'
import { ToolApprovalCard } from './ToolApprovalCard'

/** 审批拒绝后，与主对话区引导风格一致的正式提示（不落 control_notice，仅挂载于工具卡片）。 */
const REJECTION_USER_HINT_ZH =
  '该操作未执行，未对工作区产生变更。请在输入框内说明修改意见、可接受的替代方案或下一步安排，以便继续。'

const parseCreatePlanSteps = (args: unknown): PlanStep[] => {
  if (!args || typeof args !== 'object') return []
  const steps = (args as Record<string, unknown>).steps
  if (!Array.isArray(steps)) return []
  return steps
    .map((step, index): PlanStep | null => {
      if (!step || typeof step !== 'object') return null
      const s = step as Record<string, unknown>
      const title = typeof s.title === 'string' ? s.title.trim() : ''
      const description = typeof s.description === 'string' ? s.description.trim() : ''
      if (!title && !description) return null
      return {
        step_id: typeof s.step_id === 'string' ? s.step_id : `create-step-${index}`,
        title,
        description: description || undefined,
        status: 'pending' as const,
      }
    })
    .filter((step): step is PlanStep => step !== null)
}

const StepStatusDot = ({ status }: { status: PlanStep['status'] }) => {
  const cls =
    status === 'done'
      ? 'bg-emerald-500/70'
      : status === 'running'
        ? 'bg-blue-500/70'
        : 'bg-muted-foreground/25'

  return <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${cls}`} />
}

const PlanStepsList = ({
  steps,
  highlightStepId,
  currentStepIndex,
}: {
  steps: PlanStep[]
  highlightStepId?: string
  currentStepIndex?: number
}) => {
  const total = steps.length
  const doneCount = steps.filter((step) => step.status === 'done').length

  return (
    <div className="flex flex-col">
      <div className="mb-2 flex items-center justify-end gap-2 px-1">
        <span className="text-[10px] font-medium tabular-nums text-muted-foreground/55">共{total}步</span>
        <span className="text-[10px] font-medium tabular-nums text-muted-foreground/55">
          已完成{doneCount}/{total}
        </span>
      </div>
      <div className="max-h-[300px] overflow-y-auto pr-0.5">
        <ol className="flex flex-col gap-2.5">
          {steps.map((step, index) => {
            const isHighlighted = !!highlightStepId && step.step_id === highlightStepId
            const isCurrent = step.status === 'running' || index === currentStepIndex
            return (
              <li
                key={step.step_id || `${index}-${step.title}`}
                className={[
                  'flex gap-3 rounded-lg border px-3 py-2.5 transition-colors',
                  isHighlighted
                    ? 'border-blue-500/25 bg-blue-500/[0.07] dark:bg-blue-400/[0.08]'
                    : isCurrent
                      ? 'border-blue-500/15 bg-blue-500/[0.04] dark:bg-blue-400/[0.05]'
                      : 'border-black/[0.05] bg-black/[0.02] dark:border-white/[0.06] dark:bg-white/[0.02]',
                ].join(' ')}
              >
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-foreground/[0.06] text-[10px] font-semibold tabular-nums text-foreground/50">
                  {index + 1}
                </span>
                <StepStatusDot status={step.status} />
                <div className="min-w-0 flex-1">
                  {step.title ? (
                    <div className="text-[12px] font-medium leading-5 text-foreground/90">{step.title}</div>
                  ) : null}
                  {step.description ? (
                    <div className={`text-[11px] leading-relaxed text-foreground/60 ${step.title ? 'mt-1' : ''}`}>
                      {step.description}
                    </div>
                  ) : null}
                </div>
              </li>
            )
          })}
        </ol>
      </div>
    </div>
  )
}

const FinishPlanResultCard = ({
  view,
  theme,
}: {
  view: FinishPlanResultView
  theme: 'light' | 'dark'
}) => {
  return (
    <div className="overflow-hidden rounded-xl border border-black/[0.05] bg-black/[0.02] dark:border-white/[0.06] dark:bg-white/[0.02]">
      <div className="border-b border-black/5 px-3 py-2.5 dark:border-white/5">
        <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-foreground/30">
          完成总结
        </span>
      </div>
      <div className="max-h-[32vh] overflow-y-auto px-3 py-3 scrollbar-none hover:scrollbar-thin scrollbar-thumb-black/5 dark:scrollbar-thumb-white/10 scrollbar-track-transparent">
        {view.summary ? (
          <div className="text-[12px] leading-relaxed text-foreground/75">
            <Markdown theme={theme} content={view.summary} />
          </div>
        ) : (
          <div className="text-[11px] text-muted-foreground/40">暂无总结</div>
        )}
      </div>
    </div>
  )
}

const CheckPlanSnapshotCard = ({ snapshot }: { snapshot: CheckPlanSnapshot }) => {
  const statusLabel =
    snapshot.status === 'finished' ? '已完成' : snapshot.status === 'cancelled' ? '已取消' : '执行中'
  const statusClass =
    snapshot.status === 'finished'
      ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
      : snapshot.status === 'cancelled'
        ? 'bg-red-500/10 text-red-600 dark:text-red-400'
        : 'bg-blue-500/10 text-blue-600 dark:text-blue-400'
  const currentDisplay = snapshot.steps_total > 0
    ? Math.min(snapshot.current_step_index + 1, snapshot.steps_total)
    : 0

  return (
    <div className="rounded-xl border border-black/[0.05] bg-black/[0.02] p-3 dark:border-white/[0.06] dark:bg-white/[0.02]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[10px] font-bold uppercase tracking-[0.18em] text-muted-foreground/40">
            当前计划
          </div>
          <div className="mt-1 text-[13px] font-semibold leading-5 text-foreground/90">
            {snapshot.title}
          </div>
        </div>
        <span className={`shrink-0 rounded-md px-2 py-1 text-[10px] font-bold ${statusClass}`}>
          {statusLabel}
        </span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground/60">
        <span className="rounded-md bg-black/[0.03] px-2 py-1 tabular-nums dark:bg-white/[0.04]">
          第 {currentDisplay}/{snapshot.steps_total} 步
        </span>
        <span className="rounded-md bg-black/[0.03] px-2 py-1 dark:bg-white/[0.04]">
          {snapshot.confirmed_at ? '已确认' : '待确认'}
        </span>
      </div>

      {snapshot.steps.length > 0 ? (
        <div className="mt-3 max-h-[300px] overflow-y-auto pr-0.5">
          <ol className="flex flex-col gap-2">
            {snapshot.steps.map((step, index) => {
              const isCurrent = snapshot.status === 'active' && index === snapshot.current_step_index
              return (
                <li
                  key={step.step_id || `${index}-${step.title}`}
                  className={[
                    'flex gap-3 rounded-lg border px-3 py-2.5 transition-colors',
                    isCurrent
                      ? 'border-blue-500/15 bg-blue-500/[0.05] dark:bg-blue-400/[0.06]'
                      : 'border-black/[0.05] bg-black/[0.015] dark:border-white/[0.05] dark:bg-white/[0.015]',
                  ].join(' ')}
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-foreground/[0.06] text-[10px] font-semibold tabular-nums text-foreground/50">
                    {index + 1}
                  </span>
                  <div className="min-w-0 flex-1 text-[12px] font-medium leading-5 text-foreground/85">
                    {step.title || step.step_id}
                  </div>
                  {isCurrent ? (
                    <span className="shrink-0 rounded bg-blue-500/10 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-blue-600/80 dark:text-blue-400/80">
                      当前
                    </span>
                  ) : null}
                </li>
              )
            })}
          </ol>
        </div>
      ) : null}
    </div>
  )
}

export type ToolCallStatus = {
  tool_call_id: string
  tool_name: string
  arguments?: any
  result?: any
  status: 'planned' | 'running' | 'done' | 'error' | 'approval_required' | 'rejected'
  approval_id?: string
  error?: string
  preview?: any
}

export function ToolStatusItem(props: {
  tool: ToolCallStatus
  projectId?: string
  runId?: string
  theme?: 'light' | 'dark'
  activePlan?: Plan | null
  planCacheBefore?: PlanCacheById
  onOpenFile?: (path: string) => void
  onDone?: () => void
}) {
  const { tool, projectId, runId, theme = 'light', activePlan = null, planCacheBefore = {}, onDone } = props

  const phase = canonicalPhaseFromChatTool(tool)
  const isApproval = phase === 'pending_approval'
  const isRejected = phase === 'rejected'
  const isDone = phase === 'succeeded'
  const hasApproval = !!tool.approval_id

  const [expanded, setExpanded] = useState(isApproval || isRejected)

  // Auto-expand when awaiting approval; collapse when finished
  useEffect(() => {
    if (tool.status === 'approval_required') {
      setExpanded(true)
    } else if (tool.status === 'done' || tool.status === 'error') {
      setExpanded(false)
    }
  }, [tool.status])

  const isRunning = phase === 'running'
  const isError = phase === 'failed'
  const isPlanned = phase === 'planned'

  const isUseSkill = tool.tool_name === 'UseSkill'
  const isUseMemory = tool.tool_name === 'UseMemory'
  const isWriteMemory = tool.tool_name === 'WriteMemory'
  const skillNameArg = isUseSkill ? (tool.arguments?.name || '') : ''
  const skillResourceArg = isUseSkill ? (tool.arguments?.resource || '') : ''
  const memoryPathArg = isUseMemory ? (tool.arguments?.path || '') : ''
  const memorySkillArg = isUseMemory ? (tool.arguments?.skill || '') : ''
  const memoryTitleArg = isWriteMemory ? (tool.arguments?.title || '') : ''
  const memoryTargetArg = isWriteMemory ? (tool.arguments?.target || '') : ''

  // Extract path from arguments for display
  const pathArg = tool.arguments?.path || tool.arguments?.pattern || ''
  const displayPath = typeof pathArg === 'string' ? pathArg : ''
  const skillSubLabel =
    isUseSkill && typeof skillResourceArg === 'string' && skillResourceArg
      ? skillResourceArg
      : ''
  const memorySubLabel = isUseMemory
    ? (typeof memoryPathArg === 'string' && memoryPathArg
        ? memoryPathArg
        : typeof memorySkillArg === 'string' && memorySkillArg
          ? memorySkillArg
          : '')
    : isWriteMemory
      ? (typeof memoryTargetArg === 'string' && memoryTargetArg ? memoryTargetArg : '')
      : ''

  // For approval cards, we need the preview from result if available
  // Fallback to reconstructing from arguments if preview is missing
  const preview = useMemo(() => {
    const rawPreview = tool.preview || (tool.result as any)?.preview
    if (rawPreview) return rawPreview

    // Fallback: Reconstruct preview from arguments if possible
    const tn = tool.tool_name
    const args = tool.arguments || {}
    if (tn === 'Bash' && typeof args.command === 'string') {
      return { command_preview: args.command, cwd: args.cwd }
    }
    if (tn === 'WriteFile' && typeof args.content === 'string') {
      return { content_preview: args.content, path: args.path, content_bytes: args.content.length }
    }
    if (tn === 'SearchReplace' && typeof args.diff === 'string') {
      return { diff_preview: args.diff, path: args.path }
    }
    return null
  }, [tool.preview, tool.result, tool.tool_name, tool.arguments])

  // Determine if we should show the approval card view
  // We show it if it's currently requiring approval, rejected, 
  // or if it was an approved tool that is now 'done'.
  const showApprovalView = isApproval || isRejected || (isDone && hasApproval)

  const isCreatePlan = tool.tool_name === 'CreatePlan'
  const isUpdatePlan = tool.tool_name === 'UpdatePlan'
  const isCheckPlan = tool.tool_name === 'CheckPlan'
  const isFinishPlan = tool.tool_name === 'FinishPlan'
  const createPlanSteps = useMemo(
    () => (isCreatePlan ? parseCreatePlanSteps(tool.arguments) : []),
    [isCreatePlan, tool.arguments],
  )
  const updatePlanView = useMemo(
    () => (isUpdatePlan ? resolveUpdatePlanView(tool, activePlan, planCacheBefore) : null),
    [isUpdatePlan, tool, activePlan, planCacheBefore],
  )
  const updatePlanSteps = useMemo(
    () => (updatePlanView ? planStepsForDisplay(updatePlanView) : []),
    [updatePlanView],
  )
  const highlightStepId = useMemo(
    () => (updatePlanView ? resolveHighlightStepId(tool.arguments, updatePlanView) : ''),
    [tool.arguments, updatePlanView],
  )
  const checkPlanSnapshot = useMemo(
    () => (isCheckPlan ? resolveCheckPlanSnapshot(tool.result) : null),
    [isCheckPlan, tool.result],
  )
  const finishPlanResult = useMemo(
    () => (isFinishPlan ? resolveFinishPlanResult(tool.result) : null),
    [isFinishPlan, tool.result],
  )

  return (
    <motion.div
      initial={{ opacity: 0, x: -4 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0 }}
      className="w-full group/item"
    >
      <div className="flex w-full items-center mb-1">
        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          className="flex w-fit items-center gap-2.5 rounded-lg px-2 py-1.5 text-[11px] transition-all duration-200 hover:bg-black/5 dark:hover:bg-white/5 outline-none"
        >
          <div className="flex-shrink-0 transition-transform group-hover/item:scale-110">
            {isUseSkill && !isError && !isRejected ? (
              isRunning ? (
                <Loader2 size={13} className="animate-spin text-violet-500/80" />
              ) : isPlanned ? (
                <BookOpen size={13} className="text-violet-500/70" />
              ) : (
                <BookOpen size={13} className="text-violet-600/90" />
              )
            ) : isUseMemory && !isError && !isRejected ? (
              isRunning ? (
                <Loader2 size={13} className="animate-spin text-sky-500/80" />
              ) : isPlanned ? (
                <Brain size={13} className="text-sky-500/70" />
              ) : (
                <Brain size={13} className="text-sky-600/90" />
              )
            ) : isWriteMemory && !isError && !isRejected ? (
              isRunning ? (
                <Loader2 size={13} className="animate-spin text-amber-500/80" />
              ) : isPlanned ? (
                <Archive size={13} className="text-amber-500/70" />
              ) : (
                <Archive size={13} className="text-amber-600/90" />
              )
            ) : isRunning ? (
              <Loader2 size={13} className="animate-spin text-muted-foreground/60" />
            ) : isPlanned ? (
              <Circle size={13} className="text-muted-foreground/35" />
            ) : isError ? (
              <X size={13} className="text-red-500/80" />
            ) : isRejected ? (
              <X size={13} className="text-red-500/80" />
            ) : (
              <Check size={13} className={`${hasApproval ? 'text-emerald-600' : 'text-emerald-500/70'}`} />
            )}
          </div>
          <div className="min-w-0 flex items-center gap-2">
            {isUseSkill ? (
              <span className="font-semibold text-violet-700/90 dark:text-violet-300/90 tracking-tight bg-violet-500/10 px-1.5 py-0.5 rounded">
                技能：{typeof skillNameArg === 'string' && skillNameArg ? skillNameArg : '…'}
              </span>
            ) : isUseMemory ? (
              <span className="font-semibold text-sky-700/90 dark:text-sky-300/90 tracking-tight bg-sky-500/10 px-1.5 py-0.5 rounded">
                读取记忆{memorySubLabel ? `：${memorySubLabel}` : ''}
              </span>
            ) : isWriteMemory ? (
              <span className="font-semibold text-amber-700/90 dark:text-amber-300/90 tracking-tight bg-amber-500/10 px-1.5 py-0.5 rounded">
                沉淀记忆{typeof memoryTitleArg === 'string' && memoryTitleArg ? `：${memoryTitleArg}` : ''}
              </span>
            ) : (
              <span className="font-semibold text-foreground/80 tracking-tight">{tool.tool_name}</span>
            )}
            {isUseSkill && skillSubLabel ? (
              <span className="text-violet-600/50 dark:text-violet-300/40 font-mono text-[10px] truncate max-w-[200px] bg-violet-500/5 px-1.5 rounded">
                {skillSubLabel}
              </span>
            ) : displayPath ? (
              <span className="text-muted-foreground/40 font-mono text-[10px] truncate max-w-[200px] bg-black/[0.03] dark:bg-white/[0.03] px-1.5 rounded">
                {displayPath}
              </span>
            ) : null}
            {isApproval ? (
              <span className="text-amber-600/80 font-bold uppercase text-[9px] tracking-wider bg-amber-500/10 px-1.5 py-0.5 rounded animate-pulse">
                Waiting for approval
              </span>
            ) : null}
            {isRejected ? (
              <span className="text-red-600/80 font-bold uppercase text-[9px] tracking-wider bg-red-500/10 px-1.5 py-0.5 rounded">
                Rejected
              </span>
            ) : null}
            {isDone && hasApproval ? (
              <span className="text-emerald-600/80 font-bold uppercase text-[9px] tracking-wider bg-emerald-500/10 px-1.5 py-0.5 rounded">
                Approved & Executed
              </span>
            ) : null}
          </div>
          {tool.status !== 'running' && (
            <div className="flex-shrink-0 text-muted-foreground/20 group-hover/item:text-muted-foreground/50 transition-colors">
              {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
            </div>
          )}
        </button>
      </div>

      <AnimatePresence>
        {expanded && tool.status !== 'running' && (
          <motion.div
            initial={{ height: 0, opacity: 0, y: -4 }}
            animate={{ height: 'auto', opacity: 1, y: 0 }}
            exit={{ height: 0, opacity: 0, y: -4 }}
            transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] as const }}
            className="overflow-hidden mb-4"
          >
            <div className="mx-2">
              {showApprovalView ? (
                <>
                  {projectId && runId && tool.approval_id ? (
                    <ToolApprovalCard
                      projectId={projectId}
                      runId={runId}
                      approvalId={tool.approval_id}
                      toolName={tool.tool_name}
                      preview={preview}
                      status={isApproval ? 'pending' : isRejected ? 'rejected' : 'executed'}
                      theme={theme}
                      onDone={onDone}
                      isInline
                    />
                  ) : (
                    <div className={`font-mono text-[11px] p-3 rounded-lg border italic ${
                      isApproval 
                        ? 'text-amber-700/80 bg-amber-500/5 border-amber-500/10' 
                        : 'text-red-700/80 bg-red-500/5 border-red-500/10'
                    }`}>
                      {isApproval ? 'Waiting for approval in UI…' : 'Rejected by user'}
                    </div>
                  )}
                  {isRejected ? (
                    <div
                      className="mt-3 rounded-lg border border-border/60 bg-muted/20 px-3 py-2.5 text-[12px] leading-relaxed text-foreground/85"
                      role="note"
                    >
                      {REJECTION_USER_HINT_ZH}
                    </div>
                  ) : null}
                </>
              ) : (
                <div className="rounded-xl border border-black/[0.05] dark:border-white/[0.05] bg-black/[0.01] dark:bg-white/[0.01] p-3 shadow-inner">
                  {isError ? (
                    <div className="font-mono text-[11px] text-red-500/80 bg-red-500/5 p-3 rounded-lg border border-red-500/10">
                      <div className="uppercase text-[9px] font-bold tracking-widest mb-2 opacity-50">Error Log</div>
                      {tool.error || 'Unknown error'}
                    </div>
                  ) : isCreatePlan && createPlanSteps.length > 0 ? (
                    <PlanStepsList steps={createPlanSteps} />
                  ) : isUpdatePlan && updatePlanSteps.length > 0 && updatePlanView ? (
                    <PlanStepsList
                      steps={updatePlanSteps}
                      highlightStepId={highlightStepId}
                      currentStepIndex={updatePlanView.current_step_index}
                    />
                  ) : isCheckPlan && checkPlanSnapshot ? (
                    <CheckPlanSnapshotCard snapshot={checkPlanSnapshot} />
                  ) : isFinishPlan && finishPlanResult ? (
                    <FinishPlanResultCard view={finishPlanResult} theme={theme} />
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {tool.arguments && (
                        <div className="flex flex-col">
                          <div className="mb-2 text-[9px] font-bold text-muted-foreground/40 uppercase tracking-widest px-1">Arguments</div>
                          <pre className="flex-1 overflow-auto rounded-lg bg-black/[0.03] dark:bg-white/[0.03] border border-black/[0.05] dark:border-white/[0.05] p-3 text-[10px] font-mono leading-relaxed text-foreground/70">
                            {JSON.stringify(tool.arguments, null, 2)}
                          </pre>
                        </div>
                      )}
                      {tool.result && (
                        <div className="flex flex-col">
                          <div className="mb-2 text-[9px] font-bold text-muted-foreground/40 uppercase tracking-widest px-1">Result</div>
                          <pre className="flex-1 overflow-auto rounded-lg bg-black/[0.03] dark:bg-white/[0.03] border border-black/[0.05] dark:border-white/[0.05] p-3 text-[10px] font-mono leading-relaxed text-foreground/70">
                            {typeof tool.result === 'string' ? tool.result : JSON.stringify(tool.result, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}
