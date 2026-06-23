import { TRACE_MAX_QUEUE_SIZE, TRACE_QUEUE_STORAGE_KEY } from '@/constants/trace'
import type { TraceEvent } from '@/types/trace'

function isTraceEvent(value: unknown): value is TraceEvent {
  if (!value || typeof value !== 'object') return false
  const row = value as Record<string, unknown>
  return (
    typeof row.eventId === 'string'
    && typeof row.eventType === 'string'
    && typeof row.traceId === 'string'
    && typeof row.title === 'string'
  )
}

export function loadTraceQueueFromStorage(): TraceEvent[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(TRACE_QUEUE_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(isTraceEvent).slice(-TRACE_MAX_QUEUE_SIZE)
  } catch {
    return []
  }
}

export function saveTraceQueueToStorage(events: TraceEvent[]): void {
  if (typeof window === 'undefined') return
  try {
    if (events.length === 0) {
      window.localStorage.removeItem(TRACE_QUEUE_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(
      TRACE_QUEUE_STORAGE_KEY,
      JSON.stringify(events.slice(-TRACE_MAX_QUEUE_SIZE)),
    )
  } catch {
    // 隐私模式或配额满时忽略，内存队列仍可用
  }
}

export function clearTraceQueueStorage(): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(TRACE_QUEUE_STORAGE_KEY)
  } catch {
    // ignore
  }
}
