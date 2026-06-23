import { HIGH_PRIORITY_EVENTS, TRACE_ENABLED, TRACE_SAMPLE_RATE } from '@/constants/trace'
import type { TraceEvent, TraceEventType, TraceRunContext } from '@/types/trace'
import { enqueueTraceEvent, flushTraceQueue, flushTraceQueueOnPagehide, resumePersistedTraceQueue } from '@/utils/traceQueue'
import { createEventId, createTraceId } from '@/utils/traceId'
import { resolveTraceIdForRun } from '@/utils/traceSession'
import { sanitizeContent, sanitizeUnknownObject, sanitizeUrl } from '@/utils/traceSanitize'

let activeTraceId = createTraceId()
let currentRunContext: TraceRunContext = {}
let traceInitialized = false

export type TraceInput = Omit<TraceEvent, 'eventId' | 'triggerPageUrl' | 'triggerTime' | 'traceId'> & {
  traceId?: string
}

function shouldSample(eventType: TraceEventType): boolean {
  if (eventType !== 'user_click') return true
  return Math.random() <= TRACE_SAMPLE_RATE
}

function resolvePageUrl(): string {
  return sanitizeUrl(window.location.href)
}

export function bindTraceRunContext(partial: TraceRunContext): void {
  currentRunContext = {
    ...currentRunContext,
    ...partial,
    user: partial.user ? { ...currentRunContext.user, ...partial.user } : currentRunContext.user,
    agent: partial.agent ? { ...currentRunContext.agent, ...partial.agent } : currentRunContext.agent,
    model: partial.model ? { ...currentRunContext.model, ...partial.model } : currentRunContext.model,
  }
}

export function clearTraceRunContext(): void {
  currentRunContext = {}
}

export function setActiveTraceId(traceId: string): void {
  activeTraceId = traceId
}

export function clearActiveTraceId(): void {
  activeTraceId = createTraceId()
}

export function resolveTraceIdForCurrentRun(projectId?: string, runId?: string, preferred?: string | null): string {
  if (projectId && runId) {
    const id = resolveTraceIdForRun(projectId, runId, preferred)
    activeTraceId = id
    return id
  }
  if (preferred) activeTraceId = preferred
  return activeTraceId
}

export function trackTraceEvent(input: TraceInput): void {
  if (!TRACE_ENABLED) return
  if (!shouldSample(input.eventType)) return
  const projectId = input.projectId ?? currentRunContext.projectId
  const runId = input.runId ?? currentRunContext.runId
  const traceId = input.traceId || resolveTraceIdForCurrentRun(projectId, runId)
  const event: TraceEvent = {
    ...input,
    eventId: createEventId(),
    traceId,
    triggerPageUrl: resolvePageUrl(),
    triggerTime: new Date().toISOString(),
    projectId,
    runId,
    user: input.user ?? currentRunContext.user,
    agent: input.agent ?? currentRunContext.agent,
    model: input.model ?? currentRunContext.model,
    content: sanitizeContent(input.content),
    params: sanitizeUnknownObject(input.params),
    network: input.network
      ? {
          ...input.network,
          url: input.network.url ? sanitizeUrl(input.network.url) : undefined,
        }
      : undefined,
  }
  enqueueTraceEvent(event)
  if (HIGH_PRIORITY_EVENTS.has(event.eventType)) {
    void flushTraceQueue()
  }
}

export function initTraceSdk(): void {
  if (traceInitialized) return
  traceInitialized = true
  resumePersistedTraceQueue()
  window.addEventListener('pagehide', () => {
    flushTraceQueueOnPagehide()
  })
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushTraceQueueOnPagehide()
    }
  })
  window.addEventListener('offline', () => {
    trackTraceEvent({
      eventType: 'network_offline',
      title: 'Network Offline',
      params: { online: navigator.onLine },
    })
    flushTraceQueueOnPagehide()
  })
  window.addEventListener('online', () => {
    trackTraceEvent({
      eventType: 'network_online',
      title: 'Network Online',
      params: { online: navigator.onLine },
    })
    void flushTraceQueue()
  })
}
