import type { Plan } from '@/components/PlanStrip'

/** Resolve display text for plan brief; fallback for legacy plans without brief. */
export function resolvePlanBrief(plan: Plan): string | null {
  const brief = (plan.brief || '').trim()
  if (brief) return brief

  const title = (plan.title || '').trim()
  const steps = plan.steps || []
  if (!title && steps.length === 0) return null

  const lines: string[] = []
  if (title) {
    lines.push(`「${title}」共 ${steps.length} 步`)
  } else if (steps.length > 0) {
    lines.push(`共 ${steps.length} 步`)
  }

  const preview = steps.slice(0, 3).map((s) => `- ${(s.title || '').trim()}`).filter((l) => l.length > 2)
  if (preview.length > 0) {
    lines.push(...preview)
  }

  const out = lines.join('\n').trim()
  return out || null
}
