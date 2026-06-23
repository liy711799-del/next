/** 将毫秒时长格式化为中文会话时长（如 3分28秒、1小时5分）。 */
export function formatSessionElapsed(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(totalSec / 3600)
  const m = Math.floor((totalSec % 3600) / 60)
  const s = totalSec % 60
  if (h > 0) return `${h}小时${m}分`
  if (m > 0) return `${m}分${s.toString().padStart(2, '0')}秒`
  return `${s}秒`
}

export function parseSessionTimestamp(iso: string | null | undefined): number | null {
  if (!iso) return null
  const normalized = iso.includes('T') ? iso : iso.replace(' ', 'T')
  const ms = Date.parse(normalized)
  return Number.isFinite(ms) ? ms : null
}

const ACTIVE_RUN_STATUSES = new Set(['running', 'queued', 'awaiting_approval'])

/** run 是否处于「当前对话」进行中（生成 / 排队 / 待审批）。 */
export function isActiveRunStatus(status: string): boolean {
  return ACTIVE_RUN_STATUSES.has(status)
}

/** 取时间线中最新一条 user turn 的 created_at，作为当前轮对话起点。 */
export function resolveCurrentTurnStartMs(
  turns: ReadonlyArray<{ role?: string; created_at?: string }>,
): number | null {
  for (let i = turns.length - 1; i >= 0; i--) {
    const t = turns[i]
    if (t.role === 'user' && t.created_at) {
      const ms = parseSessionTimestamp(t.created_at)
      if (ms !== null) return ms
    }
  }
  return null
}
