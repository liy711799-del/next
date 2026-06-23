const SENSITIVE_KEYS = ['token', 'secret', 'password', 'authorization', 'api_key', 'apikey']

const MAX_TEXT_LEN = 800

function safeStringify(input: unknown): string {
  try {
    return JSON.stringify(input)
  } catch {
    return '[unserializable]'
  }
}

function truncateText(value: string, limit = MAX_TEXT_LEN): string {
  if (value.length <= limit) return value
  return `${value.slice(0, limit)}…`
}

export function sanitizeUrl(input: string): string {
  try {
    const url = new URL(input, window.location.origin)
    for (const k of [...url.searchParams.keys()]) {
      const lower = k.toLowerCase()
      if (SENSITIVE_KEYS.some((key) => lower.includes(key))) {
        url.searchParams.set(k, '[redacted]')
      }
    }
    return url.toString()
  } catch {
    return input
  }
}

export function sanitizeUnknownObject(input: Record<string, unknown> | undefined): Record<string, unknown> | undefined {
  if (!input) return undefined
  const out: Record<string, unknown> = {}
  for (const [key, val] of Object.entries(input)) {
    const lower = key.toLowerCase()
    if (SENSITIVE_KEYS.some((s) => lower.includes(s))) {
      out[key] = '[redacted]'
      continue
    }
    if (typeof val === 'string') {
      out[key] = truncateText(val, 300)
      continue
    }
    if (val && typeof val === 'object') {
      out[key] = truncateText(safeStringify(val), 500)
      continue
    }
    out[key] = val as unknown
  }
  return out
}

export function sanitizeError(error: unknown): { name?: string; message?: string; stack?: string } {
  if (error instanceof Error) {
    return {
      name: error.name,
      message: truncateText(error.message || ''),
      stack: error.stack ? truncateText(error.stack, 1_200) : undefined,
    }
  }
  const text = typeof error === 'string' ? error : safeStringify(error)
  return { message: truncateText(text) }
}

export function sanitizeContent(content: string | undefined): string | undefined {
  if (!content) return undefined
  return truncateText(content, 500)
}
