export interface PlanStep {
  step_id: string
  title: string
  status: 'pending' | 'running' | 'done'
  description?: string
  done_criteria?: string
  artifacts?: string[]
}

export interface Plan {
  plan_id: string
  title: string
  status: 'active' | 'finished' | 'cancelled'
  steps: PlanStep[]
  current_step_index: number
  confirmed_at?: string | null
  brief?: string
  summary?: string
}

interface PlanStripProps {
  plan: Plan | null
  collapsed?: boolean
}

export function PlanStrip({ plan, collapsed = false }: PlanStripProps) {
  if (!plan) return null

  const { title, steps, current_step_index, status } = plan
  const total = steps.length
  const idx = Math.max(0, Math.min(current_step_index, total - 1))
  const currentStep = steps[idx]
  const doneCount = steps.filter(s => s.status === 'done').length

  // Capsule mode: show minimal info
  if (collapsed) {
    return (
      <div className="px-4 py-2 border-b border-white/5 bg-white/5">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[10px] font-bold text-foreground/40 uppercase tracking-[0.18em] shrink-0">Plan</span>
          <span className="text-xs font-medium text-foreground/80 truncate">{title}</span>
          <span className="text-[11px] text-muted-foreground/60 shrink-0 ml-auto">{doneCount}/{total}</span>
        </div>
      </div>
    )
  }

  // Expanded mode: show full plan strip
  return (
    <div className="px-5 py-2 border-b border-white/5 bg-white/5">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[10px] font-bold text-foreground/40 uppercase tracking-[0.18em] shrink-0">Plan</span>
          <span className="text-xs font-medium text-foreground/80 truncate">{title}</span>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <span className="text-[11px] text-muted-foreground/60">{doneCount}/{total}</span>
          {status === 'finished' && (
            <span className="text-[11px] text-emerald-500/80 font-medium">Finished</span>
          )}
          {status === 'active' && currentStep && (
            <span className="text-[11px] text-foreground/60 capitalize">{currentStep.status}</span>
          )}
        </div>
      </div>
      {currentStep && (
        <div className="mt-1 text-[11px] text-muted-foreground/70 truncate">
          {currentStep.title}
        </div>
      )}
      {/* Progress bar */}
      {total > 0 && (
        <div className="mt-2 flex-1 h-1 bg-white/10 rounded-full overflow-hidden">
          <div
            className="h-full bg-emerald-500/60 transition-all duration-300"
            style={{ width: `${Math.round((doneCount / total) * 100)}%` }}
          />
        </div>
      )}
    </div>
  )
}
