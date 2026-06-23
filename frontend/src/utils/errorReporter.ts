import {
  ERROR_BATCH_SIZE,
  ERROR_CONTEXT_MAX_BYTES,
  ERROR_FLUSH_INTERVAL_MS,
  ERROR_MAX_QUEUE_SIZE,
  ERROR_MAX_RECENT,
  ERROR_MESSAGE_MAX_LEN,
  ERROR_PAGE_URL_MAX_LEN,
  ERROR_REPORT_CONSOLE,
  ERROR_REPORT_CONSOLE_ON_FAIL,
  ERROR_REPORT_ENABLED,
  ERROR_REPORT_ENDPOINT,
  ERROR_SERVER_BATCH_LIMIT,
  ERROR_STACK_MAX_LEN,
  ERROR_USER_AGENT_MAX_LEN,
} from '@/constants/errorReport'
import type {
  ErrorBatchRequest,
  ErrorBatchResponse,
  ErrorReportItem,
  ErrorReportLevel,
  ErrorReportSource,
} from '@/types/errorReport'
import {
  loadPendingErrorsFromStorage,
  loadRecentErrorsFromStorage,
  savePendingErrorsToStorage,
  saveRecentErrorsToStorage,
} from '@/utils/errorReporterStorage'
import { sanitizeError, sanitizeUnknownObject, sanitizeUrl } from '@/utils/traceSanitize'

const SDK_INFO: NonNullable<ErrorBatchRequest['sdk']> = {
  name: 'atoms-frontend',
  version: '0.1.0',
}

type ErrorReportRuntimeContext = {
  userId?: string
  tenantId?: string
  projectId?: string
}

export type ReportErrorInput = {
  error?: unknown
  message?: string
  name?: string
  stack?: string
  source?: ErrorReportSource
  level?: ErrorReportLevel
  pageUrl?: string
  projectId?: string
  context?: Record<string, unknown>
  errorId?: string
  occurredAt?: string
}

let queue: ErrorReportItem[] = typeof window !== 'undefined' ? loadPendingErrorsFromStorage() : []
let recent: ErrorReportItem[] = typeof window !== 'undefined' ? loadRecentErrorsFromStorage() : []
let flushTimer: number | null = null
let flushing = false
let backoffMs = 0
let initialized = false
let runtimeContext: ErrorReportRuntimeContext = {}

function truncateText(value: string, limit: number): string {
  if (value.length <= limit) return value
  return `${value.slice(0, limit)}…`
}

function safeStringify(input: unknown): string {
  try {
    return JSON.stringify(input)
  } catch {
    return '[unserializable]'
  }
}

function formatOccurredAt(date = new Date()): string {
  return date.toISOString()
}

export function createErrorId(): string {
  return `err_${Date.now()}_${crypto.randomUUID()}`
}

export function bindErrorReportContext(partial: ErrorReportRuntimeContext): void {
  runtimeContext = { ...runtimeContext, ...partial }
}

export function clearErrorReportContext(): void {
  runtimeContext = {}
}

function persistQueue(): void {
  savePendingErrorsToStorage(queue)
}

function persistRecent(): void {
  saveRecentErrorsToStorage(recent)
}

function trimQueue(): void {
  if (queue.length > ERROR_MAX_QUEUE_SIZE) {
    queue = queue.slice(queue.length - ERROR_MAX_QUEUE_SIZE)
  }
}

function pushRecent(items: ErrorReportItem[]): void {
  if (items.length === 0) return
  recent = [...recent, ...items].slice(-ERROR_MAX_RECENT)
  persistRecent()
}

function sanitizeContext(context: Record<string, unknown> | undefined): Record<string, unknown> | undefined {
  const sanitized = sanitizeUnknownObject(context)
  if (!sanitized) return undefined
  let json = safeStringify(sanitized)
  if (json.length > ERROR_CONTEXT_MAX_BYTES) {
    return { truncated: true, preview: json.slice(0, ERROR_CONTEXT_MAX_BYTES) }
  }
  return sanitized
}

function resolvePageUrl(input?: string): string | undefined {
  if (typeof window === 'undefined') return input
  const raw = input || `${window.location.pathname}${window.location.search}`
  return truncateText(sanitizeUrl(raw.startsWith('http') ? raw : `${window.location.origin}${raw}`), ERROR_PAGE_URL_MAX_LEN)
}

function resolveApiPath(url: string): string {
  try {
    return new URL(url, typeof window !== 'undefined' ? window.location.origin : 'http://localhost').pathname
  } catch {
    return url
  }
}

/** 从 `http_404:...` 等标准 API 错误文案中解析 HTTP 状态码。 */
export function parseHttpStatusFromError(error: unknown): number | undefined {
  const message = error instanceof Error ? error.message : String(error ?? '')
  const match = /^http_(\d{3})(?::|$)/.exec(message)
  if (!match) return undefined
  const code = Number(match[1])
  return Number.isFinite(code) ? code : undefined
}

function isObservabilityReportEndpoint(url: string): boolean {
  return (
    url.includes('/api/errors/batch')
    || url.includes('/api/trace/events/batch')
    || url.includes('/api/analytics/clicks/batch')
  )
}

function isBenignGlobalErrorMessage(message: string): boolean {
  return message.includes('ResizeObserver loop')
}

function normalizeErrorItem(input: ReportErrorInput): ErrorReportItem {
  const safe = input.error ? sanitizeError(input.error) : {}
  const message = truncateText(
    input.message || safe.message || 'Unknown error',
    ERROR_MESSAGE_MAX_LEN,
  )
  const stack = truncateText(input.stack || safe.stack || '', ERROR_STACK_MAX_LEN) || undefined
  const name = input.name || safe.name || undefined

  return {
    errorId: input.errorId || createErrorId(),
    message,
    occurredAt: input.occurredAt || formatOccurredAt(),
    name,
    stack,
    source: input.source || 'unknown',
    level: input.level || 'error',
    pageUrl: resolvePageUrl(input.pageUrl),
    userAgent: typeof navigator !== 'undefined'
      ? truncateText(navigator.userAgent, ERROR_USER_AGENT_MAX_LEN)
      : undefined,
    userId: runtimeContext.userId,
    tenantId: runtimeContext.tenantId,
    projectId: input.projectId || runtimeContext.projectId,
    environment: import.meta.env.MODE,
    context: sanitizeContext(input.context),
  }
}

function scheduleFlush(): void {
  if (flushTimer !== null) return
  flushTimer = window.setTimeout(() => {
    flushTimer = null
    void flushErrors()
  }, ERROR_FLUSH_INTERVAL_MS)
}

function chunkErrors(errors: ErrorReportItem[], limit: number): ErrorReportItem[][] {
  const chunks: ErrorReportItem[][] = []
  for (let i = 0; i < errors.length; i += limit) {
    chunks.push(errors.slice(i, i + limit))
  }
  return chunks
}

function buildHeaders(): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (runtimeContext.userId) headers['x-user-id'] = runtimeContext.userId
  if (runtimeContext.tenantId) headers['x-tenant-id'] = runtimeContext.tenantId
  return headers
}

async function postBatch(errors: ErrorReportItem[]): Promise<ErrorBatchResponse> {
  if (errors.length === 0) {
    return { accepted: 0, dropped: 0, errors: [] }
  }
  const payload: ErrorBatchRequest = {
    errors,
    sentAt: formatOccurredAt(),
    sdk: SDK_INFO,
  }
  if (ERROR_REPORT_ENDPOINT === 'console' || ERROR_REPORT_CONSOLE) {
    console.info('[error-report:console]', payload)
    return { accepted: errors.length, dropped: 0, errors: [] }
  }
  const body = JSON.stringify(payload)
  const keepalive = body.length < 60_000
  const res = await fetch(ERROR_REPORT_ENDPOINT, {
    method: 'POST',
    headers: buildHeaders(),
    body,
    keepalive,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    const err = new Error(`error_report_http_${res.status}:${text || ERROR_REPORT_ENDPOINT}`)
    ;(err as Error & { status?: number }).status = res.status
    throw err
  }
  return (await res.json()) as ErrorBatchResponse
}

function partitionBatchResult(
  batch: ErrorReportItem[],
  response: ErrorBatchResponse,
): { handled: ErrorReportItem[]; invalid: ErrorReportItem[] } {
  const invalidIds = new Set(response.errors.map((row) => row.errorId))
  const invalid = batch.filter((item) => invalidIds.has(item.errorId))
  const handledCount = response.accepted + response.dropped
  if (handledCount <= 0 && invalid.length === 0) {
    return { handled: [], invalid: [] }
  }
  if (invalid.length > 0) {
    const handled = batch.filter((item) => !invalidIds.has(item.errorId))
    return { handled, invalid }
  }
  return { handled: batch.slice(0, handledCount), invalid: [] }
}

export function reportError(input: ReportErrorInput): void {
  if (!ERROR_REPORT_ENABLED) return
  try {
    const item = normalizeErrorItem(input)
    queue.push(item)
    trimQueue()
    persistQueue()
    if (queue.length >= ERROR_BATCH_SIZE) {
      void flushErrors()
      return
    }
    scheduleFlush()
  } catch {
    // 收集器自身不得抛错
  }
}

export function reportRenderError(error: unknown, context?: Record<string, unknown>): void {
  const safe = sanitizeError(error)
  reportError({
    error,
    source: 'render',
    level: 'fatal',
    name: safe.name,
    message: safe.message,
    stack: safe.stack,
    context,
  })
}

export function reportApiError(params: {
  url: string
  method: string
  status?: number
  error: unknown
  projectId?: string
  source?: string
}): void {
  if (isObservabilityReportEndpoint(params.url)) return
  const safe = sanitizeError(params.error)
  const status = params.status ?? parseHttpStatusFromError(params.error)
  reportError({
    error: params.error,
    source: 'api',
    level: 'error',
    message: safe.message || `API ${params.method} failed`,
    name: safe.name,
    stack: safe.stack,
    projectId: params.projectId,
    context: sanitizeContext({
      method: params.method,
      url: resolveApiPath(params.url),
      status,
      source: params.source || 'api/client.ts',
    }),
  })
}

export async function flushErrors(): Promise<void> {
  if (!ERROR_REPORT_ENABLED) return
  if (flushing) return
  if (queue.length === 0) return
  flushing = true
  const snapshot = queue
  queue = []
  persistQueue()

  try {
    const chunks = chunkErrors(snapshot, ERROR_SERVER_BATCH_LIMIT)
    const retryItems: ErrorReportItem[] = []

    for (const chunk of chunks) {
      try {
        const response = await postBatch(chunk)
        const { handled, invalid } = partitionBatchResult(chunk, response)
        pushRecent(handled)
        if (invalid.length > 0 && ERROR_REPORT_CONSOLE_ON_FAIL) {
          console.warn('[error-report:invalid_items]', invalid)
        }
      } catch (error) {
        const status = (error as Error & { status?: number }).status
        if (status === 400) {
          if (ERROR_REPORT_CONSOLE_ON_FAIL) {
            console.warn('[error-report:batch_rejected]', error)
          }
          continue
        }
        retryItems.push(...chunk)
      }
    }

    if (retryItems.length > 0) {
      queue = [...retryItems, ...queue]
      trimQueue()
      persistQueue()
      backoffMs = backoffMs === 0 ? 3_000 : Math.min(60_000, backoffMs * 2)
      if (ERROR_REPORT_CONSOLE_ON_FAIL) {
        console.warn('[error-report:flush_retry]', { count: retryItems.length, backoffMs })
      }
      window.setTimeout(() => {
        void flushErrors()
      }, backoffMs)
    } else {
      backoffMs = 0
    }
  } finally {
    flushing = false
  }
}

export function flushErrorsOnPagehide(): void {
  if (!ERROR_REPORT_ENABLED || queue.length === 0) return
  if (ERROR_REPORT_ENDPOINT === 'console' || ERROR_REPORT_CONSOLE) {
    console.info('[error-report:console:pagehide]', queue)
    pushRecent(queue)
    queue = []
    persistQueue()
    return
  }
  try {
    const payload: ErrorBatchRequest = {
      errors: queue.slice(0, ERROR_SERVER_BATCH_LIMIT),
      sentAt: formatOccurredAt(),
      sdk: SDK_INFO,
    }
    const body = JSON.stringify(payload)
    const ok = navigator.sendBeacon(
      ERROR_REPORT_ENDPOINT,
      new Blob([body], { type: 'application/json' }),
    )
    if (ok) {
      pushRecent(payload.errors)
      queue = queue.slice(ERROR_SERVER_BATCH_LIMIT)
    }
    persistQueue()
  } catch {
    persistQueue()
  }
}

export function resumePersistedErrorQueue(): void {
  if (queue.length === 0) return
  void flushErrors()
}

export function getPendingErrorReports(): ErrorReportItem[] {
  return [...queue]
}

export function getRecentErrorReports(): ErrorReportItem[] {
  return [...recent]
}

export function getErrorReportDiagnostics(): {
  pending_count: number
  recent: ErrorReportItem[]
} {
  return {
    pending_count: queue.length,
    recent: getRecentErrorReports(),
  }
}

export function initErrorReporter(): void {
  if (initialized || typeof window === 'undefined') return
  initialized = true
  resumePersistedErrorQueue()

  window.addEventListener('error', (event) => {
    const message = typeof event.message === 'string' ? event.message : String(event.error || '')
    if (isBenignGlobalErrorMessage(message)) return
    const safe = sanitizeError(event.error || event.message)
    reportError({
      error: event.error || event.message,
      source: 'global',
      level: 'error',
      message: safe.message,
      name: safe.name,
      stack: safe.stack,
      context: {
        filename: event.filename,
        lineno: event.lineno,
        colno: event.colno,
      },
    })
  })

  window.addEventListener('pagehide', () => {
    flushErrorsOnPagehide()
  })
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushErrorsOnPagehide()
    }
  })
  window.addEventListener('online', () => {
    void flushErrors()
  })
}

/** 仅供单测重置 */
export function resetErrorReporterForTest(): void {
  queue = []
  recent = []
  backoffMs = 0
  flushing = false
  initialized = false
  runtimeContext = {}
  if (flushTimer !== null) {
    window.clearTimeout(flushTimer)
    flushTimer = null
  }
  persistQueue()
  persistRecent()
}
