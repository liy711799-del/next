/** Live Trace 单条 log/stderr 最大保留字符数（与 streamingArgs 一致）。 */
export const TRACE_LOG_MAX_CHARS = 32768

export function truncateTraceText(text: string): string {
  if (text.length <= TRACE_LOG_MAX_CHARS) return text
  return `...(truncated)...\n${text.slice(-TRACE_LOG_MAX_CHARS)}`
}
