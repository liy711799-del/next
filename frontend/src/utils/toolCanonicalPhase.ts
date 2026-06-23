/**
 * 单一 Canonical 阶段：Chat 时间线（ToolCallStatus）与 Live Trace（ToolCallEvidence）
 * 在边界映射一次，避免多处复制 if (status === …)。
 */
import type { ToolCallStatus } from '@/components/ToolStatusItem'

/** 与 CrystalTrace 中 ToolCallEvidence.status 对齐，避免循环依赖 */
type EvidenceStatus = 'running' | 'finished' | 'error' | 'approval'

export type CanonicalToolPhase =
  | 'planned'
  | 'pending_approval'
  | 'running'
  | 'succeeded'
  | 'rejected'
  | 'failed'

export function canonicalPhaseFromChatTool(tool: ToolCallStatus): CanonicalToolPhase {
  switch (tool.status) {
    case 'approval_required':
      return 'pending_approval'
    case 'rejected':
      return 'rejected'
    case 'planned':
      return 'planned'
    case 'error':
      return 'failed'
    case 'done':
      return 'succeeded'
    case 'running':
    default:
      return 'running'
  }
}

export function canonicalPhaseFromEvidence(ev: { status: EvidenceStatus }): CanonicalToolPhase {
  switch (ev.status) {
    case 'approval':
      return 'pending_approval'
    case 'error':
      return 'failed'
    case 'finished':
      return 'succeeded'
    case 'running':
    default:
      return 'running'
  }
}

/** Live Trace 表头/徽章：与 Chat 工具行语义对齐的短标签 */
export function canonicalPhaseTraceBadge(phase: CanonicalToolPhase): string {
  switch (phase) {
    case 'pending_approval':
      return 'WAITING'
    case 'planned':
      return 'PLANNED'
    case 'running':
      return 'RUNNING'
    case 'succeeded':
      return 'FINISHED'
    case 'rejected':
      return 'REJECTED'
    case 'failed':
      return 'ERROR'
  }
}
