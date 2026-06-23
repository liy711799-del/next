import { memo, useEffect, useMemo, useState } from 'react'
import { ChevronDown } from 'lucide-react'

import type { Plan, PlanStep } from '@/components/PlanStrip'
import { Markdown } from '@/components/markdown/Markdown'
import { PlanStartButton } from '@/components/PlanStartButton'
import { WorkspacePathChip } from '@/components/WorkspacePathChip'
import { useTheme } from '@/context/ThemeContext'
import { aggregatePlanArtifacts } from '@/utils/planToolDisplay'
import { resolvePlanBrief } from '@/utils/planBrief'

function StepMetaRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2">
      <span className="text-[10px] font-bold text-foreground/40 uppercase tracking-[0.18em] shrink-0">{label}</span>
      <div className="text-[12px] text-foreground/75 leading-5">{value}</div>
    </div>
  )
}

function StepStatusDot({ status }: { status: PlanStep['status'] }) {
  const cls =
    status === 'done'
      ? 'bg-emerald-500/70'
      : status === 'running'
        ? 'bg-blue-500/70'
        : 'bg-muted-foreground/25'
  return <span className={`h-2 w-2 rounded-full shrink-0 ${cls}`} />
}

function CollapseChevron({ open }: { open: boolean }) {
  return (
    <span
      aria-hidden
      className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md text-foreground/50 transition-colors hover:bg-black/5 hover:text-foreground/70 dark:hover:bg-white/5"
    >
      <ChevronDown size={14} className={`transition-transform duration-200 ${open ? 'rotate-180' : ''}`} />
    </span>
  )
}

export const PlanPanel = memo(function PlanPanel(props: {
  plan: Plan | null
  onStartPlan?: () => void
  startingPlan?: boolean
  onOpenFile?: (path: string) => void
}) {
  const { plan, onStartPlan, startingPlan = false, onOpenFile } = props
  const [openStepId, setOpenStepId] = useState<string | null>(null)
  // Brief stays open while awaiting confirmation (user must read it before 开始执行),
  // and auto-collapses once the plan is confirmed/executing so step progress is visible.
  // User can still toggle it manually afterwards (the effect only re-fires on confirm flips).
  const confirmed = !!plan?.confirmed_at
  const isFinished = plan?.status === 'finished'
  const [briefOpen, setBriefOpen] = useState(!confirmed)
  const [summaryOpen, setSummaryOpen] = useState(false)
  useEffect(() => {
    setBriefOpen(!confirmed)
  }, [confirmed])
  useEffect(() => {
    if (isFinished) setSummaryOpen(false)
  }, [plan?.plan_id, isFinished])
  const { theme } = useTheme()
  const markdownTheme = theme === 'dark' ? 'dark' : 'light'

  const stats = useMemo(() => {
    if (!plan) return { total: 0, done: 0 }
    const total = plan.steps.length
    const done =
      plan.status === 'finished'
        ? total
        : plan.steps.filter((s) => s.status === 'done').length
    return { total, done }
  }, [plan])

  const briefText = useMemo(() => (plan ? resolvePlanBrief(plan) : null), [plan])
  const generatedFiles = useMemo(() => aggregatePlanArtifacts(plan), [plan])

  if (!plan) {
    return <div className="p-8 text-[10px] text-muted-foreground/40 text-center uppercase tracking-widest">No Plan</div>
  }

  const showStartButton = plan.status === 'active' && !plan.confirmed_at && !!onStartPlan
  const summaryText = plan.summary?.trim() || ''
  const statusLabel =
    plan.status === 'finished' ? '已完成' : plan.status === 'cancelled' ? '已取消' : '执行中'

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Header */}
      <div className="px-5 pt-7 pb-4 bg-white/[0.01]">
        <div className="mt-1.5 text-[14px] font-bold text-foreground/90 tracking-tight truncate">{plan.title}</div>
        <div className="mt-1 flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="text-[11px] font-medium text-emerald-500/70">{stats.done}/{stats.total} Steps</span>
            <span className="text-[10px] text-foreground/20">•</span>
            <span className={`text-[11px] font-medium ${isFinished ? 'text-emerald-500/80' : 'text-muted-foreground/40'}`}>
              {statusLabel}
            </span>
          </div>
          {showStartButton ? (
            <PlanStartButton
              variant="compact"
              loading={startingPlan}
              title="也可在输入框输入修改意见"
              onClick={onStartPlan!}
            />
          ) : null}
        </div>
      </div>

      {isFinished ? (
        <div className="px-3 pb-3">
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/[0.06] overflow-hidden">
            <button
              type="button"
              onClick={() => setSummaryOpen((prev) => !prev)}
              className="w-full px-3 py-2.5 flex items-center justify-between gap-2 text-left hover:bg-emerald-500/[0.04] transition-colors"
            >
              <div className="min-w-0 flex-1">
                <div className="text-[12px] font-semibold text-emerald-600/90 dark:text-emerald-400/90">
                  计划已完成
                </div>
                {!summaryOpen ? (
                  <div className="mt-0.5 truncate text-[11px] text-foreground/50">
                    {summaryText || '全部步骤已执行完毕，点击展开查看总结'}
                  </div>
                ) : null}
              </div>
              <CollapseChevron open={summaryOpen} />
            </button>
            {summaryOpen ? (
              <div className="border-t border-emerald-500/10 px-3 py-2.5 max-h-[32vh] overflow-y-auto scrollbar-none hover:scrollbar-thin scrollbar-thumb-black/5 dark:scrollbar-thumb-white/10 scrollbar-track-transparent">
                {summaryText ? (
                  <div className="text-[12px] leading-relaxed text-foreground/70 whitespace-pre-wrap">
                    <Markdown theme={markdownTheme} content={summaryText} />
                  </div>
                ) : (
                  <div className="text-[11px] leading-relaxed text-foreground/50">
                    全部步骤已执行完毕，可继续对话或查看产出文件。
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {isFinished ? (
        <div className="flex-1 overflow-y-auto scrollbar-none hover:scrollbar-thin scrollbar-thumb-black/5 dark:scrollbar-thumb-white/10 scrollbar-track-transparent">
          <div className="px-3 py-4">
            <div className="overflow-hidden rounded-xl border border-black/5 bg-black/[0.02] dark:border-white/5 dark:bg-white/[0.04]">
              <div className="border-b border-black/5 px-3 py-2.5 dark:border-white/5">
                <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-foreground/30">
                  生成文件
                </span>
              </div>
              {generatedFiles.length === 0 ? (
                <div className="px-3 py-4 text-center text-[11px] text-muted-foreground/40">
                  暂无产出文件
                </div>
              ) : (
                <ul className="flex flex-col gap-1 px-3 py-2">
                  {generatedFiles.map((path) => (
                    <li key={path}>
                      {onOpenFile ? (
                        <WorkspacePathChip
                          path={path}
                          onOpen={(p) => onOpenFile(p)}
                          variant="compact"
                        />
                      ) : (
                        <span className="truncate font-mono text-[11px] text-foreground/75">{path}</span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      ) : null}

      {!isFinished && briefText ? (
        <div className="px-3 pb-3">
          <div className="rounded-xl border border-black/5 dark:border-white/5 bg-black/[0.02] dark:bg-white/[0.04] overflow-hidden">
            <button
              type="button"
              onClick={() => setBriefOpen((prev) => !prev)}
              className="w-full px-3 py-2.5 flex items-center justify-between gap-2 text-left hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
            >
              <span className="text-[10px] font-bold text-foreground/30 uppercase tracking-[0.2em]">
                计划说明
              </span>
              <CollapseChevron open={briefOpen} />
            </button>
            {briefOpen ? (
              <div className="px-3 pb-3 max-h-[40vh] overflow-y-auto scrollbar-none hover:scrollbar-thin scrollbar-thumb-black/5 dark:scrollbar-thumb-white/10 scrollbar-track-transparent text-[12px] leading-relaxed text-foreground/75">
                <Markdown theme={markdownTheme} content={briefText} />
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {!isFinished ? (
      <div className="flex-1 overflow-y-auto scrollbar-none hover:scrollbar-thin scrollbar-thumb-black/5 dark:scrollbar-thumb-white/10 scrollbar-track-transparent">
        <div className="px-3 py-4 space-y-1">
          <div className="px-2 pb-2 text-[10px] font-bold text-foreground/30 uppercase tracking-[0.2em]">
            {isFinished ? '执行步骤' : '执行路线'}
          </div>
          {plan.steps.length === 0 ? (
            <div className="px-2 py-4 text-[11px] text-muted-foreground/40 text-center">暂无步骤记录</div>
          ) : null}
          {plan.steps.map((s, idx) => {
            const isOpen = openStepId === s.step_id
            const isCurrent = !isFinished && idx === plan.current_step_index
            const displayStatus: PlanStep['status'] = isFinished ? 'done' : s.status
            return (
              <div
                key={s.step_id}
                className="rounded-xl border border-black/5 dark:border-white/5 bg-black/[0.02] dark:bg-white/[0.04] overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => setOpenStepId((prev) => (prev === s.step_id ? null : s.step_id))}
                  className={`w-full px-3 py-2.5 flex items-center gap-2 text-left hover:bg-black/5 dark:hover:bg-white/5 transition-colors ${
                    isCurrent ? 'bg-emerald-500/[0.06] dark:bg-emerald-500/[0.08]' : ''
                  }`}
                >
                  <StepStatusDot status={displayStatus} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline gap-2 min-w-0">
                      <span className="text-[10px] font-bold text-muted-foreground/50 shrink-0">{idx + 1}</span>
                      <span className="text-[12px] font-medium text-foreground/80 truncate">{s.title}</span>
                    </div>
                    {s.status === 'running' ? (
                      <div className="mt-0.5 text-[10px] text-blue-500/70 uppercase tracking-wider font-bold">running</div>
                    ) : null}
                  </div>
                  <CollapseChevron open={isOpen} />
                </button>

                {isOpen ? (
                  <div className="px-3 pb-3 pt-2 space-y-3">
                    {s.description ? <StepMetaRow label="Desc" value={<span className="whitespace-pre-wrap">{s.description}</span>} /> : null}
                    {s.done_criteria ? <StepMetaRow label="Done" value={<span className="whitespace-pre-wrap">{s.done_criteria}</span>} /> : null}
                    {Array.isArray(s.artifacts) && s.artifacts.length > 0 ? (
                      <StepMetaRow
                        label="Out"
                        value={
                          <div className="flex flex-wrap gap-1.5">
                            {s.artifacts.map((a) => (
                              <span
                                key={a}
                                className="text-[11px] px-2 py-0.5 rounded-full bg-black/5 dark:bg-white/10 text-foreground/70 border border-black/5 dark:border-white/10"
                              >
                                {a}
                              </span>
                            ))}
                          </div>
                        }
                      />
                    ) : null}
                  </div>
                ) : null}
              </div>
            )
          })}
        </div>
      </div>
      ) : null}
    </div>
  )
})
