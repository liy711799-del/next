import {
  ERROR_MAX_QUEUE_SIZE,
  ERROR_MAX_RECENT,
  ERROR_PENDING_STORAGE_KEY,
  ERROR_RECENT_STORAGE_KEY,
} from '@/constants/errorReport'
import type { ErrorReportItem } from '@/types/errorReport'

function isErrorReportItem(value: unknown): value is ErrorReportItem {
  if (!value || typeof value !== 'object') return false
  const row = value as Record<string, unknown>
  return (
    typeof row.errorId === 'string'
    && typeof row.message === 'string'
    && typeof row.occurredAt === 'string'
  )
}

export function loadPendingErrorsFromStorage(): ErrorReportItem[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(ERROR_PENDING_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(isErrorReportItem).slice(-ERROR_MAX_QUEUE_SIZE)
  } catch {
    return []
  }
}

export function savePendingErrorsToStorage(errors: ErrorReportItem[]): void {
  if (typeof window === 'undefined') return
  try {
    if (errors.length === 0) {
      window.localStorage.removeItem(ERROR_PENDING_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(
      ERROR_PENDING_STORAGE_KEY,
      JSON.stringify(errors.slice(-ERROR_MAX_QUEUE_SIZE)),
    )
  } catch {
    // 隐私模式或配额满时忽略
  }
}

export function loadRecentErrorsFromStorage(): ErrorReportItem[] {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(ERROR_RECENT_STORAGE_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter(isErrorReportItem).slice(-ERROR_MAX_RECENT)
  } catch {
    return []
  }
}

export function saveRecentErrorsToStorage(errors: ErrorReportItem[]): void {
  if (typeof window === 'undefined') return
  try {
    if (errors.length === 0) {
      window.localStorage.removeItem(ERROR_RECENT_STORAGE_KEY)
      return
    }
    window.localStorage.setItem(
      ERROR_RECENT_STORAGE_KEY,
      JSON.stringify(errors.slice(-ERROR_MAX_RECENT)),
    )
  } catch {
    // ignore
  }
}

export function clearErrorReporterStorage(): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(ERROR_PENDING_STORAGE_KEY)
    window.localStorage.removeItem(ERROR_RECENT_STORAGE_KEY)
  } catch {
    // ignore
  }
}
