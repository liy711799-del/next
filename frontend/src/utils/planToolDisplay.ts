import type { Plan, PlanStep } from '@/components/PlanStrip'
import { normalizePlan } from '@/utils/planSignature'

type ToolLike = {
  tool_call_id?: unknown
  tool_name?: unknown
  arguments?: unknown
  result?: unknown
}

export type PlanCacheById = Record<string, Plan>

export type PlanCachePrefixByToolCallId = Record<string, PlanCacheById>

export type CheckPlanSnapshotStep = {
  step_id: string
  title: string
}

export type CheckPlanSnapshot = {
  plan_id: string
  title: string
  status: 'active' | 'finished' | 'cancelled'
  current_step_index: number
  steps_total: number
  confirmed_at: string | null
  steps: CheckPlanSnapshotStep[]
}

export type FinishPlanResultView = {
  summary: string
}

const asRecord = (value: unknown): Record<string, unknown> | null => {
  return value && typeof value === 'object' ? value as Record<string, unknown> : null
}

const stringValue = (value: unknown): string => {
  return typeof value === 'string' ? value.trim() : ''
}

const numberValue = (value: unknown): number | null => {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

const normalizePlanStatus = (value: unknown): CheckPlanSnapshot['status'] => {
  const status = stringValue(value)
  if (status === 'finished') return 'finished'
  if (status === 'cancelled') return 'cancelled'
  return 'active'
}

const planFromResult = (result: unknown): Plan | null => {
  const resultRecord = asRecord(result)
  if (!resultRecord) return null
  return normalizePlan(resultRecord.plan) || null
}

const resolveToolPlanId = (tool: ToolLike): string => {
  const result = asRecord(tool.result)
  const args = asRecord(tool.arguments)
  return stringValue(result?.plan_id) || stringValue(args?.plan_id)
}

const planMatchesTool = (toolPlanId: string, plan: Plan): boolean => {
  return !toolPlanId || toolPlanId === plan.plan_id
}

const planFromCreatePlanTool = (tool: ToolLike): Plan | null => {
  if (tool.tool_name !== 'CreatePlan') return null

  const result = asRecord(tool.result)
  const args = asRecord(tool.arguments)
  if (!args) return null

  const resultPlan = planFromResult(tool.result)
  if (resultPlan) return resultPlan

  const planId = stringValue(result?.plan_id) || stringValue(args.plan_id)
  if (!planId) return null

  const rawSteps = Array.isArray(args.steps) ? args.steps : []
  const steps = rawSteps
    .map((raw, index): PlanStep | null => {
      const step = asRecord(raw)
      if (!step) return null
      const title = stringValue(step.title)
      const description = stringValue(step.description)
      const doneCriteria = stringValue(step.done_criteria)
      const rawStatus = stringValue(step.status)
      const status: PlanStep['status'] =
        rawStatus === 'done' || rawStatus === 'running' ? rawStatus : 'pending'
      if (!title && !description && !doneCriteria) return null

      const artifacts = Array.isArray(step.artifacts)
        ? step.artifacts.map((item) => String(item).trim()).filter(Boolean)
        : undefined

      return {
        step_id: stringValue(step.step_id) || `create-step-${index}`,
        title: title || `Step ${index + 1}`,
        status,
        description: description || undefined,
        done_criteria: doneCriteria || undefined,
        artifacts,
      }
    })
    .filter((step): step is PlanStep => step !== null)

  if (steps.length === 0) return null

  const firstOpenStepIndex = steps.findIndex((step) => step.status !== 'done')
  const currentStepIndex = firstOpenStepIndex >= 0 ? firstOpenStepIndex : Math.max(0, steps.length - 1)

  return {
    plan_id: planId,
    title: stringValue(args.title) || 'Plan',
    brief: stringValue(args.brief) || undefined,
    status: 'active',
    confirmed_at: null,
    summary: undefined,
    steps,
    current_step_index: currentStepIndex,
  }
}

const isPlaceholderStepId = (stepId: string): boolean => {
  return !stepId || stepId.startsWith('create-step-')
}

/** CreatePlan 工具参数无服务端 step_id；用参考 plan（如 activePlan）按序/标题补齐，供 UpdatePlan 按 step_id 对照。 */
const mergeStepIdsFromReference = (plan: Plan, reference: Plan | null): Plan => {
  if (!reference || reference.plan_id !== plan.plan_id) return plan

  const steps = plan.steps.map((step, index): PlanStep => {
    if (step.step_id && !isPlaceholderStepId(step.step_id)) {
      return step
    }

    const refById = reference.steps.find((ref) => ref.step_id === step.step_id)
    if (refById?.step_id && !isPlaceholderStepId(refById.step_id)) {
      return { ...step, step_id: refById.step_id }
    }

    const refByIndex =
      reference.steps.length === plan.steps.length ? reference.steps[index] : undefined
    if (refByIndex?.step_id && !isPlaceholderStepId(refByIndex.step_id)) {
      return { ...step, step_id: refByIndex.step_id }
    }

    const refByTitle = step.title
      ? reference.steps.find((ref) => ref.title === step.title)
      : undefined
    if (refByTitle?.step_id && !isPlaceholderStepId(refByTitle.step_id)) {
      return { ...step, step_id: refByTitle.step_id }
    }

    return step
  })

  return { ...plan, steps }
}

const resolveStepIndex = (args: Record<string, unknown>, plan: Plan): number | null => {
  const explicitStepId = stringValue(args.step_id)
  if (explicitStepId) {
    const index = plan.steps.findIndex((step) => step.step_id === explicitStepId)
    if (index >= 0) return index
  }

  const explicitIndex = numberValue(args.current_step_index)
  if (explicitIndex !== null && plan.steps.length > 0) {
    return Math.max(0, Math.min(explicitIndex, plan.steps.length - 1))
  }

  if (explicitStepId) return null

  if (plan.steps.length === 0) return 0
  return Math.max(0, Math.min(plan.current_step_index, plan.steps.length - 1))
}

/** UpdatePlan 携带服务端 step_id，但前缀缓存可能仍是 CreatePlan 占位 id。 */
const reconcileUnknownStepId = (plan: Plan, args: Record<string, unknown>): Plan => {
  const sid = stringValue(args.step_id)
  if (!sid || plan.steps.some((step) => step.step_id === sid)) {
    return plan
  }

  const idx = resolveStepIndex({ ...args, step_id: '' }, plan) ?? 0
  const patchIndex = Math.max(0, Math.min(idx, plan.steps.length - 1))
  const steps = plan.steps.map((step, index) =>
    index === patchIndex ? { ...step, step_id: sid } : step,
  )
  return { ...plan, steps }
}

const applyStatusesByStepId = (
  steps: PlanStep[],
  stepId: string,
  status: 'running' | 'done',
): PlanStep[] | null => {
  const targetIndex = steps.findIndex((step) => step.step_id === stepId)
  if (targetIndex < 0) return null

  return steps.map((step, index) => {
    let stepStatus: PlanStep['status'] = 'pending'
    if (status === 'running') {
      if (index < targetIndex) stepStatus = 'done'
      else if (index === targetIndex) stepStatus = 'running'
    } else {
      if (index <= targetIndex) stepStatus = 'done'
    }
    return { ...step, status: stepStatus }
  })
}

const updatePlanSnapshotFromArgs = (args: unknown, activePlan: Plan | null): Plan | null => {
  const record = asRecord(args)
  if (!record || !activePlan) return null

  const normalized = normalizePlan(activePlan) || activePlan
  const toolPlanId = stringValue(record.plan_id)
  if (!planMatchesTool(toolPlanId, normalized)) return null

  const explicitStepId = stringValue(record.step_id)
  const status = stringValue(record.status)
  const isAdvance = record.advance === true
  const targetIndex = resolveStepIndex(record, normalized)

  let steps: PlanStep[]

  if (status === 'running' && explicitStepId) {
    const byId = applyStatusesByStepId(normalized.steps, explicitStepId, 'running')
    if (byId) {
      steps = byId
    } else if (targetIndex !== null) {
      steps = normalized.steps.map((step, index): PlanStep => ({
        ...step,
        status: index < targetIndex ? 'done' : index === targetIndex ? 'running' : 'pending',
      }))
    } else {
      steps = normalized.steps.map((step): PlanStep => ({
        ...step,
        status: step.step_id === explicitStepId ? 'running' : 'pending',
      }))
    }
  } else if (status === 'done' && explicitStepId) {
    const byId = applyStatusesByStepId(normalized.steps, explicitStepId, 'done')
    steps = byId ?? normalized.steps.map((step) => ({ ...step, status: 'pending' as const }))
  } else if (targetIndex === null) {
    steps = normalized.steps.map((step) => ({ ...step }))
  } else {
    steps = normalized.steps.map((step, index): PlanStep => {
      let stepStatus: PlanStep['status'] = 'pending'

      if (isAdvance) {
        if (index <= targetIndex) {
          stepStatus = 'done'
        } else if (index === targetIndex + 1) {
          stepStatus = 'running'
        }
      } else if (status === 'running') {
        if (index < targetIndex) {
          stepStatus = 'done'
        } else if (index === targetIndex) {
          stepStatus = 'running'
        }
      } else if (status === 'done') {
        if (index <= targetIndex) {
          stepStatus = 'done'
        }
      } else if (status === 'pending') {
        if (index < targetIndex) {
          stepStatus = 'done'
        }
      } else {
        stepStatus = step.status
      }

      return { ...step, status: stepStatus }
    })
  }

  const nextRunningIndex = steps.findIndex((step) => step.status === 'running')
  const nextPendingIndex = steps.findIndex((step) => step.status !== 'done')
  const currentStepIndex =
    nextRunningIndex >= 0
      ? nextRunningIndex
      : nextPendingIndex >= 0
        ? nextPendingIndex
        : Math.max(0, steps.length - 1)

  return {
    ...normalized,
    status: 'active',
    steps,
    current_step_index: currentStepIndex,
  }
}

export const planStepsForDisplay = (plan: Plan): PlanStep[] => {
  const normalized = normalizePlan(plan) || plan
  if (normalized.status !== 'finished') return normalized.steps
  return normalized.steps.map((step) => ({ ...step, status: 'done' }))
}

export const resolveUpdatePlanView = (
  tool: ToolLike,
  activePlan: Plan | null,
  planCacheById: PlanCacheById = {},
): Plan | null => {
  const toolPlanId = resolveToolPlanId(tool)

  const resultPlan = planFromResult(tool.result)
  if (resultPlan && planMatchesTool(toolPlanId, resultPlan)) {
    return resultPlan
  }

  const cachedPlan = toolPlanId ? planCacheById[toolPlanId] : undefined
  const referencePlan =
    activePlan && planMatchesTool(toolPlanId, activePlan) ? activePlan : null
  const basePlan = cachedPlan ?? referencePlan
  let baseWithStepIds =
    basePlan && referencePlan ? mergeStepIdsFromReference(basePlan, referencePlan) : basePlan

  const argsRecord = asRecord(tool.arguments)
  if (baseWithStepIds && argsRecord) {
    baseWithStepIds = reconcileUnknownStepId(baseWithStepIds, argsRecord)
  }

  const snapshot = updatePlanSnapshotFromArgs(tool.arguments, baseWithStepIds)
  if (snapshot && planMatchesTool(toolPlanId, snapshot)) {
    return snapshot
  }

  return null
}

export const reducePlanCacheWithTool = (
  cache: PlanCacheById,
  tool: ToolLike,
  activePlan: Plan | null = null,
): PlanCacheById => {
  const toolName = typeof tool.tool_name === 'string' ? tool.tool_name : ''
  if (toolName === 'CreatePlan') {
    let plan = planFromCreatePlanTool(tool)
    if (!plan) return cache
    if (activePlan && activePlan.plan_id === plan.plan_id) {
      plan = mergeStepIdsFromReference(plan, activePlan)
    }
    return { ...cache, [plan.plan_id]: plan }
  }

  if (toolName === 'UpdatePlan') {
    const plan = resolveUpdatePlanView(tool, activePlan, cache)
    if (!plan) return cache
    return { ...cache, [plan.plan_id]: plan }
  }

  if (toolName === 'FinishPlan') {
    const planId = resolveToolPlanId(tool)
    const existing = planId ? cache[planId] : null
    if (!existing) return cache
    return {
      ...cache,
      [existing.plan_id]: {
        ...existing,
        status: 'finished',
        steps: existing.steps.map((step) => ({ ...step, status: 'done' })),
        current_step_index: Math.max(0, existing.steps.length - 1),
      },
    }
  }

  return cache
}

/** 每条工具调用发生前的 plan 缓存（用于 UpdatePlan 历史态展示）。 */
export const buildPlanCachePrefixByToolCallId = (
  tools: ToolLike[],
  activePlan: Plan | null = null,
): PlanCachePrefixByToolCallId => {
  const prefixes: PlanCachePrefixByToolCallId = {}
  let cache: PlanCacheById = {}

  for (const tool of tools) {
    const toolCallId = stringValue(tool.tool_call_id)
    if (toolCallId) {
      prefixes[toolCallId] = cache
    }
    cache = reducePlanCacheWithTool(cache, tool, activePlan)
  }

  return prefixes
}

export const aggregatePlanArtifacts = (plan: Plan | null): string[] => {
  if (!plan) return []
  const seen = new Set<string>()
  const out: string[] = []
  for (const step of plan.steps) {
    const arts = step.artifacts
    if (!Array.isArray(arts)) continue
    for (const raw of arts) {
      const path = String(raw).trim()
      if (!path || seen.has(path)) continue
      seen.add(path)
      out.push(path)
    }
  }
  return out
}

export const resolveFinishPlanResult = (result: unknown): FinishPlanResultView | null => {
  const resultRecord = asRecord(result)
  if (!resultRecord || resultRecord.ok === false) return null

  return { summary: stringValue(resultRecord.summary) }
}

export const resolveCheckPlanSnapshot = (result: unknown): CheckPlanSnapshot | null => {
  const resultRecord = asRecord(result)
  const planRecord = asRecord(resultRecord?.plan)
  if (!planRecord) return null

  const planId = stringValue(planRecord.plan_id)
  const title = stringValue(planRecord.title)
  const manifest = Array.isArray(planRecord.steps_manifest) ? planRecord.steps_manifest : []
  const steps = manifest
    .map((raw): CheckPlanSnapshotStep | null => {
      const step = asRecord(raw)
      if (!step) return null
      const stepId = stringValue(step.step_id)
      const stepTitle = stringValue(step.title)
      if (!stepId && !stepTitle) return null
      return { step_id: stepId, title: stepTitle }
    })
    .filter((step): step is CheckPlanSnapshotStep => step !== null)

  const stepsTotal = numberValue(planRecord.steps_total) ?? steps.length
  if (!planId && !title && steps.length === 0) return null

  return {
    plan_id: planId,
    title: title || 'Plan',
    status: normalizePlanStatus(planRecord.status),
    current_step_index: Math.max(0, numberValue(planRecord.current_step_index) ?? 0),
    steps_total: stepsTotal,
    confirmed_at: typeof planRecord.confirmed_at === 'string' ? planRecord.confirmed_at : null,
    steps,
  }
}

export const resolveHighlightStepId = (args: unknown, plan: Plan | null): string => {
  const record = asRecord(args)
  if (!record || !plan) return ''
  if (record.confirm === true) return ''

  const explicitStepId = stringValue(record.step_id)
  if (explicitStepId) return explicitStepId

  if (record.advance === true) {
    const requestedIndex = numberValue(record.current_step_index)
    const index = requestedIndex ?? plan.current_step_index
    return plan.steps[Math.max(0, Math.min(index, plan.steps.length - 1))]?.step_id || ''
  }

  return ''
}
