import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/constants/analytics', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/constants/analytics')>()
  return {
    ...actual,
    ANALYTICS_ENDPOINT: 'http://test/api/analytics/clicks/batch',
    ANALYTICS_CONSOLE: false,
    ANALYTICS_ENABLED: true,
  }
})

import {
  bindAnalyticsContext,
  enqueueAnalyticsClick,
  flushAnalyticsQueue,
  getPendingAnalyticsClicks,
  resetAnalyticsQueueForTest,
} from '@/utils/analyticsQueue'
import { clearAnalyticsQueueStorage } from '@/utils/analyticsQueueStorage'

const originalFetch = globalThis.fetch

beforeEach(() => {
  resetAnalyticsQueueForTest()
  clearAnalyticsQueueStorage()
  bindAnalyticsContext({ userId: 'u1' })
})

afterEach(() => {
  globalThis.fetch = originalFetch
  resetAnalyticsQueueForTest()
  clearAnalyticsQueueStorage()
  vi.restoreAllMocks()
})

describe('analyticsQueue', () => {
  it('normalizes click payload with clickId and whitelisted params', () => {
    enqueueAnalyticsClick({
      page: 'chat',
      event: 'chat.send_message',
      projectId: 'p1',
      runId: 'r1',
      triggerPageUrl: '/chat/p1/r1',
      triggerTime: '2026-06-15T10:00:00.000Z',
      params: {
        text: 'hello',
        token: 'should-drop',
      },
    })

    const pending = getPendingAnalyticsClicks()
    expect(pending).toHaveLength(1)
    expect(pending[0]).toMatchObject({
      page: 'chat',
      event: 'chat.send_message',
      projectId: 'p1',
      runId: 'r1',
      triggerPageUrl: '/chat/p1/r1',
      triggerTime: '2026-06-15T10:00:00.000Z',
      params: { text: 'hello' },
    })
    expect(pending[0]?.clickId).toMatch(/^clk_/)
  })

  it('posts batch to analytics API with x-user-id header', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ accepted: 1, dropped: 0, errors: [] }),
    })
    globalThis.fetch = fetchMock as typeof fetch

    enqueueAnalyticsClick({
      page: 'home',
      event: 'home.send_input',
      triggerPageUrl: '/',
      triggerTime: '2026-06-15T10:00:00.000Z',
      params: { chatEnterSource: 'home_input' },
    })

    await flushAnalyticsQueue()

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toBe('http://test/api/analytics/clicks/batch')
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({
      'Content-Type': 'application/json',
      'x-user-id': 'u1',
    })

    const body = JSON.parse(String(init.body)) as {
      clicks: Array<{ clickId: string; event: string }>
      sentAt: string
      sdk: { name: string; version: string }
    }
    expect(body.clicks).toHaveLength(1)
    expect(body.clicks[0]?.event).toBe('home.send_input')
    expect(body.sdk).toEqual({ name: 'next-legacy-frontend', version: '1.0.0' })
    expect(body.sentAt).toMatch(/^\d{4}-\d{2}-\d{2}T/)
    expect(getPendingAnalyticsClicks()).toHaveLength(0)
  })

  it('retries failed batches with backoff', async () => {
    vi.useFakeTimers()
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new Error('network'))
      .mockResolvedValue({
        ok: true,
        json: async () => ({ accepted: 1, dropped: 0, errors: [] }),
      })
    globalThis.fetch = fetchMock as typeof fetch

    enqueueAnalyticsClick({
      page: 'chat',
      event: 'chat.toggle_theme',
      triggerPageUrl: '/chat/p1/r1',
      triggerTime: '2026-06-15T10:00:00.000Z',
    })

    await flushAnalyticsQueue()
    expect(getPendingAnalyticsClicks()).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(3_000)
    await flushAnalyticsQueue()

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(getPendingAnalyticsClicks()).toHaveLength(0)
    vi.useRealTimers()
  })
})
