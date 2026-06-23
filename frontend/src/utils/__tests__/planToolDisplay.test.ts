import { describe, expect, it } from 'vitest'

import type { Plan } from '@/components/PlanStrip'
import {
  aggregatePlanArtifacts,
  buildPlanCachePrefixByToolCallId,
  planStepsForDisplay,
  reducePlanCacheWithTool,
  resolveCheckPlanSnapshot,
  resolveFinishPlanResult,
  resolveHighlightStepId,
  resolveUpdatePlanView,
} from '@/utils/planToolDisplay'

const makePlan = (overrides: Partial<Plan> = {}): Plan => ({
  plan_id: 'plan-1',
  title: 'Test plan',
  status: 'active',
  current_step_index: 1,
  confirmed_at: '2026-06-12T08:00:00Z',
  steps: [
    { step_id: 'step-1', title: 'One', status: 'done' },
    { step_id: 'step-2', title: 'Two', status: 'running' },
    { step_id: 'step-3', title: 'Three', status: 'pending' },
  ],
  ...overrides,
})

describe('resolveUpdatePlanView', () => {
  it('derives the historical running step from UpdatePlan arguments', () => {
    const activePlan = makePlan({
      current_step_index: 2,
      steps: [
        { step_id: 'step-1', title: 'One', status: 'done' },
        { step_id: 'step-2', title: 'Two', status: 'done' },
        { step_id: 'step-3', title: 'Three', status: 'running' },
        { step_id: 'step-4', title: 'Four', status: 'pending' },
      ],
    })
    const tool = {
      arguments: { plan_id: 'plan-1', step_id: 'step-1', status: 'running' },
      result: { ok: true, plan_id: 'plan-1' },
    }

    const view = resolveUpdatePlanView(tool, activePlan)

    expect(view?.current_step_index).toBe(0)
    expect(view?.steps.map((step) => step.status)).toEqual(['running', 'pending', 'pending', 'pending'])
  })

  it('returns null when the tool plan_id does not match activePlan', () => {
    const activePlan = makePlan()
    const tool = {
      arguments: { plan_id: 'other-plan', step_id: 'step-1', status: 'running' },
      result: { ok: true, plan_id: 'other-plan' },
    }

    expect(resolveUpdatePlanView(tool, activePlan)).toBeNull()
  })

  it('infers previous steps as done when a later step is running', () => {
    const activePlan = makePlan()
    const tool = {
      arguments: { plan_id: 'plan-1', step_id: 'step-3', status: 'running' },
      result: { ok: true, plan_id: 'plan-1' },
    }

    expect(resolveUpdatePlanView(tool, activePlan)?.steps.map((step) => step.status)).toEqual([
      'done',
      'done',
      'running',
    ])
  })

  it('prefers a result snapshot when it is available', () => {
    const activePlan = makePlan()
    const resultPlan = makePlan({ current_step_index: 2 })
    const tool = {
      arguments: { plan_id: 'plan-1', step_id: 'step-1', status: 'running' },
      result: {
        ok: true,
        plan_id: 'plan-1',
        plan: resultPlan,
      },
    }

    expect(resolveUpdatePlanView(tool, activePlan)).toMatchObject({
      current_step_index: 2,
      steps: resultPlan.steps,
    })
  })

  it('marks running by matching arguments.step_id to server-generated step ids', () => {
    const createTool = {
      tool_call_id: 'tc-create',
      tool_name: 'CreatePlan',
      arguments: {
        title: 'Test plan',
        brief: 'brief',
        steps: [
          { title: 'Collect data' },
          { title: 'Write report' },
        ],
      },
      result: { ok: true, plan_id: 'plan-created' },
    }
    const firstUpdateTool = {
      tool_call_id: 'tc-update-1',
      tool_name: 'UpdatePlan',
      arguments: { plan_id: 'plan-created', step_id: 'step_server_aaa', status: 'running' },
      result: { ok: true, plan_id: 'plan-created' },
    }
    const prefixes = buildPlanCachePrefixByToolCallId([createTool, firstUpdateTool])

    const view = resolveUpdatePlanView(firstUpdateTool, null, prefixes['tc-update-1'])

    expect(view?.steps.map((step) => `${step.step_id}:${step.status}`)).toEqual([
      'step_server_aaa:running',
      'create-step-1:pending',
    ])
  })

  it('uses prefix cache instead of finished activePlan for historical UpdatePlan', () => {
    const createTool = {
      tool_call_id: 'tc-create',
      tool_name: 'CreatePlan',
      arguments: {
        title: 'Test plan',
        steps: [
          { step_id: 'step-1', title: 'One' },
          { step_id: 'step-2', title: 'Two' },
          { step_id: 'step-3', title: 'Three' },
        ],
      },
      result: { ok: true, plan_id: 'plan-1' },
    }
    const firstUpdateTool = {
      tool_call_id: 'tc-update-1',
      tool_name: 'UpdatePlan',
      arguments: { plan_id: 'plan-1', step_id: 'step-1', status: 'running' },
      result: { ok: true, plan_id: 'plan-1' },
    }
    const prefixes = buildPlanCachePrefixByToolCallId([createTool, firstUpdateTool])
    const finishedActivePlan = makePlan({
      status: 'finished',
      current_step_index: 2,
      steps: [
        { step_id: 'step-1', title: 'One', status: 'done' },
        { step_id: 'step-2', title: 'Two', status: 'done' },
        { step_id: 'step-3', title: 'Three', status: 'done' },
      ],
    })

    const view = resolveUpdatePlanView(firstUpdateTool, finishedActivePlan, prefixes['tc-update-1'])

    expect(view?.steps.map((step) => step.status)).toEqual(['running', 'pending', 'pending'])
  })

  it('uses cached plan content when activePlan is no longer available', () => {
    const cachedPlan = makePlan({
      current_step_index: 2,
      steps: [
        { step_id: 'step-1', title: 'One', status: 'done' },
        { step_id: 'step-2', title: 'Two', status: 'done' },
        { step_id: 'step-3', title: 'Three', status: 'running' },
        { step_id: 'step-4', title: 'Four', status: 'pending' },
      ],
    })
    const tool = {
      arguments: { plan_id: 'plan-1', step_id: 'step-1', status: 'running' },
      result: { ok: true, plan_id: 'plan-1' },
    }

    const view = resolveUpdatePlanView(tool, null, { 'plan-1': cachedPlan })

    expect(view?.steps.map((step) => `${step.title}:${step.status}`)).toEqual([
      'One:running',
      'Two:pending',
      'Three:pending',
      'Four:pending',
    ])
  })
})

describe('reducePlanCacheWithTool', () => {
  it('builds a plan skeleton from CreatePlan tool arguments', () => {
    const cache = reducePlanCacheWithTool({}, {
      tool_name: 'CreatePlan',
      arguments: {
        title: 'Created plan',
        brief: 'brief',
        steps: [
          { title: 'Collect data', description: 'Read source files' },
          { title: 'Write report', done_criteria: 'report exists' },
        ],
      },
      result: { ok: true, plan_id: 'plan-created' },
    })

    expect(cache['plan-created']).toMatchObject({
      plan_id: 'plan-created',
      title: 'Created plan',
      steps: [
        { step_id: 'create-step-0', title: 'Collect data', status: 'pending' },
        { step_id: 'create-step-1', title: 'Write report', status: 'pending' },
      ],
    })
  })

  it('keeps a usable plan after FinishPlan', () => {
    const cache = reducePlanCacheWithTool({ 'plan-1': makePlan() }, {
      tool_name: 'FinishPlan',
      arguments: { plan_id: 'plan-1' },
      result: { ok: true, plan_id: 'plan-1' },
    })

    expect(cache['plan-1'].status).toBe('finished')
    expect(cache['plan-1'].steps.every((step) => step.status === 'done')).toBe(true)
  })
})

describe('resolveHighlightStepId', () => {
  it('uses explicit step_id from arguments', () => {
    expect(resolveHighlightStepId({ step_id: 'step-3' }, makePlan())).toBe('step-3')
  })

  it('does not highlight confirmation-only updates', () => {
    expect(resolveHighlightStepId({ confirm: true, step_id: 'step-2' }, makePlan())).toBe('')
  })

  it('uses the current step for advance updates', () => {
    expect(resolveHighlightStepId({ advance: true }, makePlan())).toBe('step-2')
  })
})

describe('aggregatePlanArtifacts', () => {
  it('dedupes artifact paths across steps', () => {
    const plan = makePlan({
      steps: [
        { step_id: 'step-1', title: 'One', status: 'done', artifacts: ['lab/a.csv', 'lab/b.csv'] },
        { step_id: 'step-2', title: 'Two', status: 'done', artifacts: ['lab/a.csv', 'products/out.md'] },
      ],
    })

    expect(aggregatePlanArtifacts(plan)).toEqual(['lab/a.csv', 'lab/b.csv', 'products/out.md'])
  })
})

describe('resolveFinishPlanResult', () => {
  it('extracts summary from FinishPlan result', () => {
    const view = resolveFinishPlanResult({
      ok: true,
      plan_id: 'plan-finish',
      summary: '任务已完成，产出报告与数据文件。',
      artifacts: ['lab/a.csv', 'lab/b.md'],
    })

    expect(view).toEqual({
      summary: '任务已完成，产出报告与数据文件。',
    })
  })

  it('returns empty summary when missing', () => {
    expect(resolveFinishPlanResult({ ok: true, plan_id: 'plan-finish' })).toEqual({
      summary: '',
    })
  })
})

describe('resolveCheckPlanSnapshot', () => {
  it('extracts display fields from CheckPlan result', () => {
    const snapshot = resolveCheckPlanSnapshot({
      ok: true,
      tool_name: 'CheckPlan',
      plan: {
        plan_id: 'plan-check',
        title: '检查计划',
        status: 'active',
        current_step_index: 1,
        steps_total: 2,
        confirmed_at: '2026-06-12T08:58:01Z',
        steps_manifest: [
          { step_id: 'step-a', title: '第一步' },
          { step_id: 'step-b', title: '第二步' },
        ],
      },
    })

    expect(snapshot).toMatchObject({
      plan_id: 'plan-check',
      title: '检查计划',
      status: 'active',
      current_step_index: 1,
      steps_total: 2,
      confirmed_at: '2026-06-12T08:58:01Z',
      steps: [
        { step_id: 'step-a', title: '第一步' },
        { step_id: 'step-b', title: '第二步' },
      ],
    })
  })
})

describe('planStepsForDisplay', () => {
  it('marks all steps done when the plan is finished', () => {
    const steps = planStepsForDisplay(makePlan({ status: 'finished' }))

    expect(steps.every((step) => step.status === 'done')).toBe(true)
  })
})
