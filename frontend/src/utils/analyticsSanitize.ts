import {
  ANALYTICS_EVENT_MAX_LEN,
  ANALYTICS_PAGE_URL_MAX_LEN,
  ANALYTICS_PARAMS_MAX_BYTES,
  ANALYTICS_PARAMS_WHITELIST,
} from '@/constants/analytics'

const ALLOWED_PARAM_KEYS = new Set<string>(ANALYTICS_PARAMS_WHITELIST)

function truncateText(value: string, limit: number): string {
  if (value.length <= limit) return value
  return value.slice(0, limit)
}

function safeStringify(input: unknown): string {
  try {
    return JSON.stringify(input)
  } catch {
    return '[unserializable]'
  }
}

export function sanitizeAnalyticsParams(
  params: Record<string, unknown> | undefined,
): Record<string, unknown> | undefined {
  if (!params) return undefined
  const filtered: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(params)) {
    if (!ALLOWED_PARAM_KEYS.has(key)) continue
    if (value === undefined) continue
    filtered[key] = value
  }
  if (Object.keys(filtered).length === 0) return undefined
  if (safeStringify(filtered).length > ANALYTICS_PARAMS_MAX_BYTES) return undefined
  return filtered
}

export function sanitizeAnalyticsClickFields(input: {
  event: string
  triggerPageUrl: string
}): { event: string; triggerPageUrl: string } {
  return {
    event: truncateText(input.event, ANALYTICS_EVENT_MAX_LEN),
    triggerPageUrl: truncateText(input.triggerPageUrl, ANALYTICS_PAGE_URL_MAX_LEN),
  }
}
