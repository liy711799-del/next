import { describe, expect, it } from 'vitest'

import { formatPipelineProgress, shouldSuppressPipelineEvent } from '@/utils/pipelinePhase'

describe('formatPipelineProgress', () => {
  it('includes phase function, layer, and waiting state', () => {
    expect(formatPipelineProgress({
      label: '深层分析',
      description: '分析特征关系、数据泄漏、分布漂移并定义可复现基线',
      layer: 2,
      awaitingJob: true,
    })).toBe(
      '深层分析 · 分析特征关系、数据泄漏、分布漂移并定义可复现基线 · Layer 2 · 等待 LaunchPad 任务',
    )
  })

  it('suppresses internal plan events while preserving pipeline progress', () => {
    expect(shouldSuppressPipelineEvent('plan_created', true)).toBe(true)
    expect(shouldSuppressPipelineEvent('plan_updated', true)).toBe(true)
    expect(shouldSuppressPipelineEvent('plan_finished', true)).toBe(true)
    expect(shouldSuppressPipelineEvent('pipeline_phase_started', true)).toBe(false)
    expect(shouldSuppressPipelineEvent('plan_created', false)).toBe(false)
  })
})
