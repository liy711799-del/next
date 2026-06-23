import type { TraceEventType } from '@/types/trace'

const normalizeBoolean = (value: string | undefined, fallback: boolean): boolean => {
  if (value == null) return fallback
  const v = value.trim().toLowerCase()
  if (v === 'true' || v === '1' || v === 'yes') return true
  if (v === 'false' || v === '0' || v === 'no') return false
  return fallback
}

const normalizeRate = (value: string | undefined, fallback: number): number => {
  const n = Number(value)
  if (!Number.isFinite(n)) return fallback
  if (n < 0) return 0
  if (n > 1) return 1
  return n
}

// 本地 dev 默认关闭；预发/生产构建默认开启（可通过 VITE_*_ENABLED 显式覆盖）
export const TRACE_ENABLED = normalizeBoolean(import.meta.env.VITE_TRACE_ENABLED, !import.meta.env.DEV)
/** Trace 上报：`console` 仅控制台；相对路径或 HTTP URL 走 trace-platform `/api/trace/events/batch`。 */
export const TRACE_ENDPOINT = String(
  import.meta.env.VITE_TRACE_ENDPOINT || '/api/trace/events/batch',
)
export const TRACE_CONSOLE = normalizeBoolean(import.meta.env.VITE_TRACE_CONSOLE, TRACE_ENDPOINT === 'console')
export const TRACE_CONSOLE_ON_FAIL = normalizeBoolean(import.meta.env.VITE_TRACE_CONSOLE_ON_FAIL, true)
export const TRACE_SAMPLE_RATE = normalizeRate(import.meta.env.VITE_TRACE_SAMPLE_RATE, 1)

export const TRACE_BATCH_SIZE = 10
export const TRACE_FLUSH_INTERVAL_MS = 10_000
export const TRACE_MAX_QUEUE_SIZE = 100
export const TRACE_SERVER_BATCH_LIMIT = 50
/** 未上报 Trace 事件队列（断网 / 刷新后恢复） */
export const TRACE_QUEUE_STORAGE_KEY = 'atoms:trace:queue'

export const HIGH_PRIORITY_EVENTS = new Set<TraceEventType>([
  'run_start',
  'run_stop',
  'run_retry',
  'run_finish',
  'run_error',
  'run_interrupted',
  'sse_connect_start',
  'sse_connect_success',
  'sse_connect_error',
  'sse_disconnect',
  'sse_first_event',
  'sse_event_error',
  'sse_reconnect',
  'network_offline',
  'network_online',
  'api_error',
  'global_error',
  'unhandled_rejection',
])
