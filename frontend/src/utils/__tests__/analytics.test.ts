import { describe, expect, it, vi } from 'vitest'

vi.mock('@/constants/analytics', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/constants/analytics')>()
  return { ...actual, ANALYTICS_ENABLED: true }
})

import { onAnalyticsClick, trackClick } from '@/utils/analytics'

describe('trackClick', () => {
  it('notifies registered listeners with page context', () => {
    const listener = vi.fn()
    const unsubscribe = onAnalyticsClick(listener)

    trackClick({
      page: 'home',
      event: 'home.send_input',
      projectId: 'p1',
      params: { chatEnterSource: 'home_input' },
    })

    expect(listener).toHaveBeenCalledTimes(1)
    expect(listener.mock.calls[0][0]).toMatchObject({
      page: 'home',
      event: 'home.send_input',
      projectId: 'p1',
      params: { chatEnterSource: 'home_input' },
      triggerPageUrl: expect.any(String),
      triggerTime: expect.any(String),
    })

    unsubscribe()
  })
})
