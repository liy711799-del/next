import { describe, expect, it } from 'vitest'

import { TRACE_LOG_MAX_CHARS, truncateTraceText } from '@/utils/traceLog'

describe('truncateTraceText', () => {
  it('returns short text unchanged', () => {
    expect(truncateTraceText('hello')).toBe('hello')
  })

  it('truncates text longer than TRACE_LOG_MAX_CHARS keeping tail', () => {
    const long = 'x'.repeat(TRACE_LOG_MAX_CHARS + 100)
    const out = truncateTraceText(long)
    expect(out.length).toBeLessThan(long.length)
    expect(out.endsWith('x'.repeat(100))).toBe(true)
    expect(out.startsWith('...(truncated)...')).toBe(true)
  })
})
