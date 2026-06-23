import { ANALYTICS_MAX_QUEUE_SIZE, ANALYTICS_QUEUE_STORAGE_KEY } from '@/constants/analytics'
import type { AnalyticsClickItem } from '@/types/analytics'

function isAnalyticsClickItem(value: unknown): value is AnalyticsClickItem {
  if (!value || typeof value !== 'object') return false
  const row = value as Record<string, unknown>
  return (
    typeof row.clickId === 'string'
    && typeof row.page === 'string'
    && typeof row.event === 'string'
    && typeof row.triggerPageUrl === 'string'
    && typeof row.triggerTime === 'string'
  )
}

export function loadAnalyticsQueueFromStorage(): AnalyticsClickItem[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(ANALYTICS_QUEUE_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(isAnalyticsClickItem).slice(-ANALYTICS_MAX_QUEUE_SIZE)
  } catch {
    return []
  }
}

export function saveAnalyticsQueueToStorage(clicks: AnalyticsClickItem[]): void {
  if (typeof window === 'undefined') return
  try {
    if (clicks.length === 0) {
      window.localStorage.removeItem(ANALYTICS_QUEUE_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(
      ANALYTICS_QUEUE_STORAGE_KEY,
      JSON.stringify(clicks.slice(-ANALYTICS_MAX_QUEUE_SIZE)),
    )
  } catch {
    // 隐私模式或配额满时忽略
  }
}

export function clearAnalyticsQueueStorage(): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(ANALYTICS_QUEUE_STORAGE_KEY)
  } catch {
    // ignore
  }
}
