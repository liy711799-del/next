import type { ApprovalSnapshotItem } from '@/hooks/useRunSnapshot'

export type PendingApproval = {
  approvalId: string
  toolName?: string
  preview?: any
  status?: string
}

/**
 * Convert DB-first approval snapshot items into the UI/Boost-friendly pending list.
 * New toolcall pipeline source of truth: /approvals.
 */
export function toPendingApprovals(approvals: ApprovalSnapshotItem[] | null | undefined): PendingApproval[] {
  const items = Array.isArray(approvals) ? approvals : []
  const byId = new Map<string, PendingApproval>()
  for (const a of items) {
    if (String((a as any)?.status || '') !== 'pending') continue
    const approvalId = String((a as any)?.id || '')
    if (!approvalId) continue
    byId.set(approvalId, {
      approvalId,
      toolName: (a as any)?.tool_name,
      preview: (a as any)?.preview,
      status: (a as any)?.status,
    })
  }
  return Array.from(byId.values())
}

