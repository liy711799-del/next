import { TRACE_BATCH_SIZE, TRACE_CONSOLE, TRACE_CONSOLE_ON_FAIL, TRACE_ENDPOINT, TRACE_FLUSH_INTERVAL_MS, TRACE_MAX_QUEUE_SIZE, TRACE_SERVER_BATCH_LIMIT } from '@/constants/trace'
import type { TraceBatchRequest, TraceEvent } from '@/types/trace'
import { loadTraceQueueFromStorage, saveTraceQueueToStorage } from '@/utils/traceQueueStorage'

const SDK_INFO: TraceBatchRequest['sdk'] = {
  name: 'atoms-frontend-trace',
  version: '0.1.0',
}

let queue: TraceEvent[] = typeof window !== 'undefined' ? loadTraceQueueFromStorage() : []
let flushTimer: number | null = null
let flushing = false
let backoffMs = 0

function persistQueue(): void {
  saveTraceQueueToStorage(queue)
}

function trimQueue(): void {
  if (queue.length > TRACE_MAX_QUEUE_SIZE) {
    queue = queue.slice(queue.length - TRACE_MAX_QUEUE_SIZE)
  }
}

function scheduleFlush(): void {
  if (flushTimer !== null) return
  flushTimer = window.setTimeout(() => {
    flushTimer = null
    void flushTraceQueue()
  }, TRACE_FLUSH_INTERVAL_MS)
}

function chunkEvents(events: TraceEvent[], limit: number): TraceEvent[][] {
  const chunks: TraceEvent[][] = []
  for (let i = 0; i < events.length; i += limit) {
    chunks.push(events.slice(i, i + limit))
  }
  return chunks
}

async function postBatch(events: TraceEvent[]): Promise<void> {
  if (events.length === 0) return
  const payload: TraceBatchRequest = {
    events,
    sentAt: new Date().toISOString(),
    sdk: SDK_INFO,
  }
  if (TRACE_ENDPOINT === 'console' || TRACE_CONSOLE) {
    console.info('[trace:console]', payload)
    return
  }
  const body = JSON.stringify(payload)
  const keepalive = body.length < 60_000
  const res = await fetch(TRACE_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
    keepalive,
  })
  if (!res.ok) {
    throw new Error(`trace_http_${res.status}`)
  }
}

export function enqueueTraceEvent(event: TraceEvent): void {
  queue.push(event)
  trimQueue()
  persistQueue()
  if (queue.length >= TRACE_BATCH_SIZE) {
    void flushTraceQueue()
    return
  }
  scheduleFlush()
}

export async function flushTraceQueue(): Promise<void> {
  if (flushing) return
  if (queue.length === 0) return
  flushing = true
  const snapshot = queue
  queue = []
  persistQueue()
  try {
    const chunks = chunkEvents(snapshot, TRACE_SERVER_BATCH_LIMIT)
    for (const chunk of chunks) {
      await postBatch(chunk)
    }
    backoffMs = 0
  } catch (error) {
    queue = [...snapshot, ...queue]
    trimQueue()
    persistQueue()
    backoffMs = backoffMs === 0 ? 3_000 : Math.min(60_000, backoffMs * 2)
    if (TRACE_CONSOLE_ON_FAIL) {
      console.warn('[trace:flush_failed]', error)
    }
    window.setTimeout(() => {
      void flushTraceQueue()
    }, backoffMs)
  } finally {
    flushing = false
  }
}

export function flushTraceQueueOnPagehide(): void {
  if (queue.length === 0) return
  if (TRACE_ENDPOINT === 'console' || TRACE_CONSOLE) {
    console.info('[trace:console:pagehide]', queue)
    queue = []
    persistQueue()
    return
  }
  try {
    const payload: TraceBatchRequest = {
      events: queue.slice(0, TRACE_SERVER_BATCH_LIMIT),
      sentAt: new Date().toISOString(),
      sdk: SDK_INFO,
    }
    const body = JSON.stringify(payload)
    const ok = navigator.sendBeacon(TRACE_ENDPOINT, new Blob([body], { type: 'application/json' }))
    if (ok) {
      queue = queue.slice(TRACE_SERVER_BATCH_LIMIT)
    }
    persistQueue()
  } catch {
    persistQueue()
  }
}

/** 启动时若 localStorage 有积压事件，尝试继续上报 */
export function resumePersistedTraceQueue(): void {
  if (queue.length === 0) return
  void flushTraceQueue()
}

/** 仅供单测重置队列与持久化 */
export function resetTraceQueueForTest(): void {
  queue = []
  backoffMs = 0
  flushing = false
  if (flushTimer !== null) {
    window.clearTimeout(flushTimer)
    flushTimer = null
  }
  persistQueue()
}
