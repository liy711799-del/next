export interface PipelineProgressInput {
  label: string
  description?: string
  layer?: number
  awaitingJob?: boolean
}

export function formatPipelineProgress(input: PipelineProgressInput): string {
  const parts = [input.label || '—']
  if (input.description?.trim()) parts.push(input.description.trim())
  if (typeof input.layer === 'number' && input.layer > 0) parts.push(`Layer ${input.layer}`)
  if (input.awaitingJob) parts.push('等待 LaunchPad 任务')
  return parts.join(' · ')
}

const PIPELINE_INTERNAL_EVENT_KINDS = new Set([
  'plan_created',
  'plan_updated',
  'plan_finished',
])

export function shouldSuppressPipelineEvent(kind: string, pipelineActive: boolean): boolean {
  return pipelineActive && PIPELINE_INTERNAL_EVENT_KINDS.has(kind)
}
