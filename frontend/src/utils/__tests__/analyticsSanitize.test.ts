import { describe, expect, it } from 'vitest'

import { sanitizeAnalyticsClickFields, sanitizeAnalyticsParams } from '@/utils/analyticsSanitize'

describe('analyticsSanitize', () => {
  it('keeps only whitelisted param keys', () => {
    expect(
      sanitizeAnalyticsParams({
        path: '/lab/a.md',
        password: 'secret',
        chatEnterSource: 'context_shelf',
      }),
    ).toEqual({
      path: '/lab/a.md',
      chatEnterSource: 'context_shelf',
    })
  })

  it('truncates long event names and urls', () => {
    const longEvent = 'x'.repeat(300)
    const longUrl = 'y'.repeat(2500)
    const result = sanitizeAnalyticsClickFields({
      event: longEvent,
      triggerPageUrl: longUrl,
    })
    expect(result.event).toHaveLength(120)
    expect(result.triggerPageUrl).toHaveLength(2000)
  })
})
