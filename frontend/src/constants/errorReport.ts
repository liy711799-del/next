const normalizeBoolean = (value: string | undefined, fallback: boolean): boolean => {
  if (value == null) return fallback
  const v = value.trim().toLowerCase()
  if (v === 'true' || v === '1' || v === 'yes') return true
  if (v === 'false' || v === '0' || v === 'no') return false
  return fallback
}

// 本地 dev 默认关闭；预发/生产构建默认开启（可通过 VITE_*_ENABLED 显式覆盖）
export const ERROR_REPORT_ENABLED = normalizeBoolean(import.meta.env.VITE_ERROR_REPORT_ENABLED, !import.meta.env.DEV)
/** 错误上报：`console` 仅控制台；相对路径或 HTTP URL 走 trace-platform `/api/errors/batch`。 */
export const ERROR_REPORT_ENDPOINT = String(
  import.meta.env.VITE_ERROR_REPORT_ENDPOINT || '/api/errors/batch',
)
export const ERROR_REPORT_CONSOLE = normalizeBoolean(
  import.meta.env.VITE_ERROR_REPORT_CONSOLE,
  ERROR_REPORT_ENDPOINT === 'console',
)
export const ERROR_REPORT_CONSOLE_ON_FAIL = normalizeBoolean(import.meta.env.VITE_ERROR_REPORT_CONSOLE_ON_FAIL, true)

export const ERROR_BATCH_SIZE = 10
export const ERROR_FLUSH_INTERVAL_MS = 8_000
export const ERROR_MAX_QUEUE_SIZE = 100
export const ERROR_SERVER_BATCH_LIMIT = 50
export const ERROR_MAX_RECENT = 20

export const ERROR_PENDING_STORAGE_KEY = 'atoms:error_reports:pending'
export const ERROR_RECENT_STORAGE_KEY = 'atoms:error_reports:recent'

export const ERROR_MESSAGE_MAX_LEN = 4_000
export const ERROR_STACK_MAX_LEN = 8_000
export const ERROR_CONTEXT_MAX_BYTES = 8_192
export const ERROR_PAGE_URL_MAX_LEN = 2_000
export const ERROR_USER_AGENT_MAX_LEN = 500
