import type { Plan, PlanStep } from '@/components/PlanStrip'

type AnyRecord = Record<string, any>

function toStringSafe(v: any): string {
  return typeof v === 'string' ? v : v === null || v === undefined ? '' : String(v)
}

function toIntSafe(v: any): number {
  return typeof v === 'number' && Number.isFinite(v) ? (v | 0) : 0
}

function fnv1a32(seed: number, s: string): number {
  // FNV-1a 32-bit
  let h = seed >>> 0
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return h >>> 0
}

function mix(h: number, n: number): number {
  // A small avalanching mix (based on Murmur-ish finalizer)
  let x = (h ^ n) >>> 0
  x = Math.imul(x ^ (x >>> 16), 0x85ebca6b)
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35)
  return (x ^ (x >>> 16)) >>> 0
}

export function computePlanSignature(payload: any): string {
  const p = (payload && typeof payload === 'object') ? (payload as AnyRecord) : ({} as AnyRecord)
  const planId = toStringSafe(p.plan_id)
  if (!planId) return ''

  let h = 0x811c9dc5 // FNV offset basis

  h = fnv1a32(h, planId)
  h = fnv1a32(h, toStringSafe(p.status))
  h = mix(h, toIntSafe(p.current_step_index))
  h = fnv1a32(h, toStringSafe(p.confirmed_at))
  h = fnv1a32(h, toStringSafe(p.title))
  h = fnv1a32(h, toStringSafe(p.brief))
  h = fnv1a32(h, toStringSafe(p.summary))

  const steps = Array.isArray(p.steps) ? (p.steps as any[]) : []
  h = mix(h, steps.length | 0)
  for (let i = 0; i < steps.length; i++) {
    const s = steps[i] && typeof steps[i] === 'object' ? (steps[i] as AnyRecord) : ({} as AnyRecord)
    h = fnv1a32(h, toStringSafe(s.step_id))
    h = fnv1a32(h, toStringSafe(s.status))
    h = fnv1a32(h, toStringSafe(s.title))
    h = fnv1a32(h, toStringSafe(s.description))
    h = fnv1a32(h, toStringSafe(s.done_criteria))
    const artifacts = Array.isArray(s.artifacts) ? (s.artifacts as any[]) : []
    h = mix(h, artifacts.length | 0)
    for (let j = 0; j < artifacts.length; j++) h = fnv1a32(h, toStringSafe(artifacts[j]))
  }

  return `${planId}:${h.toString(16)}`
}

function normalizePlanStep(raw: any): PlanStep {
  const s = (raw && typeof raw === 'object') ? (raw as AnyRecord) : ({} as AnyRecord)
  const statusRaw = toStringSafe(s.status)
  const status: PlanStep['status'] =
    statusRaw === 'running' ? 'running' : statusRaw === 'done' ? 'done' : 'pending'

  return {
    step_id: toStringSafe(s.step_id),
    title: toStringSafe(s.title),
    status,
    description: typeof s.description === 'string' ? s.description : undefined,
    done_criteria: typeof s.done_criteria === 'string' ? s.done_criteria : undefined,
    artifacts: Array.isArray(s.artifacts) ? s.artifacts.map((x: any) => String(x)) : undefined,
  }
}

export function normalizePlan(payload: any, prevTitle?: string): Plan | null {
  const p = (payload && typeof payload === 'object') ? (payload as AnyRecord) : ({} as AnyRecord)
  const plan_id = toStringSafe(p.plan_id)
  if (!plan_id) return null

  const title = toStringSafe(p.title) || (prevTitle || 'Plan')

  const statusRaw = toStringSafe(p.status)
  const status: Plan['status'] =
    statusRaw === 'finished' ? 'finished' : statusRaw === 'cancelled' ? 'cancelled' : 'active'

  const confirmed_at =
    p.confirmed_at === null || typeof p.confirmed_at === 'string' ? (p.confirmed_at as string | null) : null

  const steps = Array.isArray(p.steps) ? (p.steps as any[]).map(normalizePlanStep) : []
  const current_step_index = typeof p.current_step_index === 'number' ? p.current_step_index : 0
  const brief = typeof p.brief === 'string' ? p.brief : undefined
  const summary = typeof p.summary === 'string' ? p.summary : undefined

  const plan: Plan = { plan_id, title, status, steps, current_step_index, confirmed_at, brief, summary }
  return promotePlanIfAllStepsDone(plan)
}

/** 全部步骤已 done 但后端尚未 FinishPlan 时，前端同步为 finished。 */
export function promotePlanIfAllStepsDone(plan: Plan | null): Plan | null {
  if (!plan || plan.status !== 'active') return plan
  if (plan.steps.length === 0) return plan
  if (!plan.steps.every((s) => s.status === 'done')) return plan
  return { ...plan, status: 'finished' }
}

