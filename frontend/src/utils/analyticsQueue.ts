import {
  ANALYTICS_BATCH_SIZE,
  ANALYTICS_CONSOLE,
  ANALYTICS_CONSOLE_ON_FAIL,
  ANALYTICS_ENABLED,
  ANALYTICS_ENDPOINT,
  ANALYTICS_FLUSH_INTERVAL_MS,
  ANALYTICS_MAX_QUEUE_SIZE,
  ANALYTICS_SERVER_BATCH_LIMIT,
} from '@/constants/analytics'
import type {
  AnalyticsClickBatchRequest,
  AnalyticsClickBatchResponse,
  AnalyticsClickEvent,
  AnalyticsClickItem,
} from '@/types/analytics'
import {
  sanitizeAnalyticsClickFields,
  sanitizeAnalyticsParams,
} from '@/utils/analyticsSanitize'
import {
  loadAnalyticsQueueFromStorage,
  saveAnalyticsQueueToStorage,
} from '@/utils/analyticsQueueStorage'

const SDK_INFO: NonNullable<AnalyticsClickBatchRequest['sdk']> = {
  name: 'next-legacy-frontend',
  version: '1.0.0',
}

type AnalyticsRuntimeContext = {
  userId?: string
}

let queue: AnalyticsClickItem[] = typeof window !== 'undefined' ? loadAnalyticsQueueFromStorage() : []
let flushTimer: number | null = null
let flushing = false
let backoffMs = 0
let runtimeContext: AnalyticsRuntimeContext = {}

export function createClickId(): string {
  return `clk_${Date.now()}_${crypto.randomUUID()}`
}

export function bindAnalyticsContext(partial: AnalyticsRuntimeContext): void {
  runtimeContext = { ...runtimeContext, ...partial }
}

function persistQueue(): void {
  saveAnalyticsQueueToStorage(queue)
}

function trimQueue(): void {
  if (queue.length > ANALYTICS_MAX_QUEUE_SIZE) {
    queue = queue.slice(queue.length - ANALYTICS_MAX_QUEUE_SIZE)
  }
}

function scheduleFlush(): void {
  if (flushTimer !== null) return
  flushTimer = window.setTimeout(() => {
    flushTimer = null
    void flushAnalyticsQueue()
  }, ANALYTICS_FLUSH_INTERVAL_MS)
}

function chunkClicks(clicks: AnalyticsClickItem[], limit: number): AnalyticsClickItem[][] {
  const chunks: AnalyticsClickItem[][] = []
  for (let i = 0; i < clicks.length; i += limit) {
    chunks.push(clicks.slice(i, i + limit))
  }
  return chunks
}

function buildHeaders(): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (runtimeContext.userId) headers['x-user-id'] = runtimeContext.userId
  return headers
}

function normalizeClickItem(event: AnalyticsClickEvent): AnalyticsClickItem {
  const { event: safeEvent, triggerPageUrl } = sanitizeAnalyticsClickFields({
    event: event.event,
    triggerPageUrl: event.triggerPageUrl,
  })
  const params = sanitizeAnalyticsParams(event.params)
  const item: AnalyticsClickItem = {
    clickId: createClickId(),
    page: event.page,
    event: safeEvent,
    triggerPageUrl,
    triggerTime: event.triggerTime,
  }
  if (event.projectId) item.projectId = event.projectId
  if (event.runId) item.runId = event.runId
  if (params) item.params = params
  return item
}

async function postBatch(clicks: AnalyticsClickItem[]): Promise<AnalyticsClickBatchResponse> {
  if (clicks.length === 0) {
    return { accepted: 0, dropped: 0, errors: [] }
  }
  const payload: AnalyticsClickBatchRequest = {
    clicks,
    sentAt: new Date().toISOString(),
    sdk: SDK_INFO,
  }
  if (ANALYTICS_ENDPOINT === 'console' || ANALYTICS_CONSOLE) {
    console.info('[analytics:console]', payload)
    return { accepted: clicks.length, dropped: 0, errors: [] }
  }
  const body = JSON.stringify(payload)
  const keepalive = body.length < 60_000
  const res = await fetch(ANALYTICS_ENDPOINT, {
    method: 'POST',
    headers: buildHeaders(),
    body,
    keepalive,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    const err = new Error(`analytics_http_${res.status}:${text || ANALYTICS_ENDPOINT}`)
    ;(err as Error & { status?: number }).status = res.status
    throw err
  }
  return (await res.json()) as AnalyticsClickBatchResponse
}

function partitionBatchResult(
  batch: AnalyticsClickItem[],
  response: AnalyticsClickBatchResponse,
): { handled: AnalyticsClickItem[]; invalid: AnalyticsClickItem[] } {
  const invalidIds = new Set(response.errors.map((row) => row.clickId))
  const invalid = batch.filter((item) => invalidIds.has(item.clickId))
  const handledCount = response.accepted + response.dropped
  if (handledCount <= 0 && invalid.length === 0) {
    return { handled: [], invalid: [] }
  }
  if (invalid.length > 0) {
    const handled = batch.filter((item) => !invalidIds.has(item.clickId))
    return { handled, invalid }
  }
  return { handled: batch.slice(0, handledCount), invalid: [] }
}

export function enqueueAnalyticsClick(event: AnalyticsClickEvent): void {
  if (!ANALYTICS_ENABLED) return
  try {
    queue.push(normalizeClickItem(event))
    trimQueue()
    persistQueue()
    if (queue.length >= ANALYTICS_BATCH_SIZE) {
      void flushAnalyticsQueue()
      return
    }
    scheduleFlush()
  } catch {
    // 收集器自身不得抛错
  }
}

export async function flushAnalyticsQueue(): Promise<void> {
  if (!ANALYTICS_ENABLED) return
  if (flushing) return
  if (queue.length === 0) return
  flushing = true
  const snapshot = queue
  queue = []
  persistQueue()

  try {
    const chunks = chunkClicks(snapshot, ANALYTICS_SERVER_BATCH_LIMIT)
    const retryItems: AnalyticsClickItem[] = []

    for (const chunk of chunks) {
      try {
        const response = await postBatch(chunk)
        const { invalid } = partitionBatchResult(chunk, response)
        if (invalid.length > 0 && ANALYTICS_CONSOLE_ON_FAIL) {
          console.warn('[analytics:invalid_items]', invalid)
        }
      } catch (error) {
        const status = (error as Error & { status?: number }).status
        if (status === 400) {
          if (ANALYTICS_CONSOLE_ON_FAIL) {
            console.warn('[analytics:batch_rejected]', error)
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
      if (ANALYTICS_CONSOLE_ON_FAIL) {
        console.warn('[analytics:flush_retry]', { count: retryItems.length, backoffMs })
      }
      window.setTimeout(() => {
        void flushAnalyticsQueue()
      }, backoffMs)
    } else {
      backoffMs = 0
    }
  } finally {
    flushing = false
  }
}

export function flushAnalyticsQueueOnPagehide(): void {
  if (!ANALYTICS_ENABLED || queue.length === 0) return
  if (ANALYTICS_ENDPOINT === 'console' || ANALYTICS_CONSOLE) {
    console.info('[analytics:console:pagehide]', queue)
    queue = []
    persistQueue()
    return
  }
  try {
    const payload: AnalyticsClickBatchRequest = {
      clicks: queue.slice(0, ANALYTICS_SERVER_BATCH_LIMIT),
      sentAt: new Date().toISOString(),
      sdk: SDK_INFO,
    }
    const body = JSON.stringify(payload)
    const ok = navigator.sendBeacon(ANALYTICS_ENDPOINT, new Blob([body], { type: 'application/json' }))
    if (ok) {
      queue = queue.slice(ANALYTICS_SERVER_BATCH_LIMIT)
    }
    persistQueue()
  } catch {
    persistQueue()
  }
}

export function resumePersistedAnalyticsQueue(): void {
  if (queue.length === 0) return
  void flushAnalyticsQueue()
}

export function getPendingAnalyticsClicks(): AnalyticsClickItem[] {
  return [...queue]
}

/** 仅供单测重置队列与持久化 */
export function resetAnalyticsQueueForTest(): void {
  queue = []
  backoffMs = 0
  flushing = false
  runtimeContext = {}
  if (flushTimer !== null) {
    window.clearTimeout(flushTimer)
    flushTimer = null
  }
  persistQueue()
}
