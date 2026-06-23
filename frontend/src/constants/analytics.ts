const normalizeBoolean = (value: string | undefined, fallback: boolean): boolean => {
  if (value == null) return fallback
  const v = value.trim().toLowerCase()
  if (v === 'true' || v === '1' || v === 'yes') return true
  if (v === 'false' || v === '0' || v === 'no') return false
  return fallback
}

// 本地 dev 默认关闭；预发/生产构建默认开启（可通过 VITE_*_ENABLED 显式覆盖）
export const ANALYTICS_ENABLED = normalizeBoolean(import.meta.env.VITE_ANALYTICS_ENABLED, !import.meta.env.DEV)
/** 按钮埋点上报：`console` 仅控制台；HTTP URL 或相对路径走 trace-platform `/api/analytics/clicks/batch`。 */
export const ANALYTICS_ENDPOINT = String(
  import.meta.env.VITE_ANALYTICS_ENDPOINT || '/api/analytics/clicks/batch',
)
export const ANALYTICS_CONSOLE = normalizeBoolean(
  import.meta.env.VITE_ANALYTICS_CONSOLE,
  ANALYTICS_ENDPOINT === 'console',
)
export const ANALYTICS_CONSOLE_ON_FAIL = normalizeBoolean(
  import.meta.env.VITE_ANALYTICS_CONSOLE_ON_FAIL,
  true,
)

export const ANALYTICS_BATCH_SIZE = 10
export const ANALYTICS_FLUSH_INTERVAL_MS = 8_000
export const ANALYTICS_MAX_QUEUE_SIZE = 100
export const ANALYTICS_SERVER_BATCH_LIMIT = 50
export const ANALYTICS_QUEUE_STORAGE_KEY = 'atoms:analytics:queue'

export const ANALYTICS_EVENT_MAX_LEN = 120
export const ANALYTICS_PAGE_URL_MAX_LEN = 2_000
export const ANALYTICS_PARAMS_MAX_BYTES = 8_192

/** 与 trace-platform `ALLOWED_ANALYTICS_PARAM_KEYS` 对齐 */
export const ANALYTICS_PARAMS_WHITELIST = [
  'chatEnterSource',
  'profileId',
  'text',
  'memberId',
  'userTurnId',
  'messageId',
  'thinkingIdx',
  'collapsed',
  'open',
  'next',
  'path',
  'pid',
] as const
