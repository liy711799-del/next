import { ANALYTICS_ENABLED } from '@/constants/analytics'
import type { AnalyticsClickEvent, AnalyticsClickPayload } from '@/types/analytics'
import {
  enqueueAnalyticsClick,
  flushAnalyticsQueue,
  flushAnalyticsQueueOnPagehide,
  resumePersistedAnalyticsQueue,
} from '@/utils/analyticsQueue'

type AnalyticsListener = (event: AnalyticsClickEvent) => void
const listeners = new Set<AnalyticsListener>()

let analyticsInitialized = false

/** 注册埋点监听器（测试或自定义扩展） */
export function onAnalyticsClick(listener: AnalyticsListener): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function emit(event: AnalyticsClickEvent): void {
  for (const listener of listeners) {
    listener(event)
  }
}

/** 上报按钮点击埋点（与 trace 无关） */
export function trackClick(input: AnalyticsClickPayload): void {
  if (!ANALYTICS_ENABLED) return
  const event: AnalyticsClickEvent = {
    ...input,
    triggerPageUrl: window.location.pathname,
    triggerTime: new Date().toISOString(),
  }
  if (import.meta.env.DEV) {
    console.debug('[analytics:click]', event)
  }
  emit(event)
  enqueueAnalyticsClick(event)
}

export function initAnalytics(): void {
  if (analyticsInitialized) return
  analyticsInitialized = true
  resumePersistedAnalyticsQueue()
  window.addEventListener('pagehide', () => {
    flushAnalyticsQueueOnPagehide()
  })
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      flushAnalyticsQueueOnPagehide()
    }
  })
  window.addEventListener('online', () => {
    void flushAnalyticsQueue()
  })
}

export { bindAnalyticsContext } from '@/utils/analyticsQueue'
