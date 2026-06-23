import { afterEach, describe, expect, it } from 'vitest'

import { TRACE_QUEUE_STORAGE_KEY } from '@/constants/trace'
import type { TraceEvent } from '@/types/trace'
import {
  clearTraceQueueStorage,
  loadTraceQueueFromStorage,
  saveTraceQueueToStorage,
} from '@/utils/traceQueueStorage'

const sampleEvent = (): TraceEvent => ({
  eventId: 'event_test_1',
  traceId: 'trace_test_1',
  eventType: 'user_click',
  title: 'Test',
  triggerPageUrl: 'http://localhost/',
  triggerTime: new Date().toISOString(),
})

afterEach(() => {
  clearTraceQueueStorage()
})

describe('traceQueueStorage', () => {
  it('returns empty array when storage is missing', () => {
    expect(loadTraceQueueFromStorage()).toEqual([])
  })

  it('round-trips valid events', () => {
    const events = [sampleEvent()]
    saveTraceQueueToStorage(events)
    expect(loadTraceQueueFromStorage()).toEqual(events)
    expect(window.localStorage.getItem(TRACE_QUEUE_STORAGE_KEY)).not.toBeNull()
  })

  it('removes storage key when queue is empty', () => {
    saveTraceQueueToStorage([sampleEvent()])
    saveTraceQueueToStorage([])
    expect(window.localStorage.getItem(TRACE_QUEUE_STORAGE_KEY)).toBeNull()
  })

  it('filters invalid rows from corrupted storage', () => {
    window.localStorage.setItem(TRACE_QUEUE_STORAGE_KEY, JSON.stringify([{ foo: 1 }, sampleEvent()]))
    const loaded = loadTraceQueueFromStorage()
    expect(loaded).toHaveLength(1)
    expect(loaded[0]?.eventId).toBe('event_test_1')
  })
})
