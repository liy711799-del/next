import { describe, expect, it } from 'vitest'

import {
  filterQueueItemsNotInTimeline,
  pruneQueuedInputByTurnId,
  type QueuedInputItem,
} from '@/utils/runQueueSync'

const item = (overrides: Partial<QueuedInputItem> = {}): QueuedInputItem => ({
  user_turn_id: 'turn_1',
  text: '你好',
  kind: 'input',
  position: 1,
  enqueued_at: 1,
  ...overrides,
})

describe('pruneQueuedInputByTurnId', () => {
  it('removes matching input queue item', () => {
    const items = [item(), item({ user_turn_id: 'turn_2', position: 2 })]
    expect(pruneQueuedInputByTurnId(items, 'turn_1')).toEqual([item({ user_turn_id: 'turn_2', position: 2 })])
  })
})

describe('filterQueueItemsNotInTimeline', () => {
  it('hides queued input when timeline already shows the same turn id', () => {
    const items = [item()]
    const messages = [{ id: 'turn_1', role: 'user', content: '你好' }]
    expect(filterQueueItemsNotInTimeline(items, messages)).toEqual([])
  })

  it('hides queued input when timeline shows optimistic bubble with same text', () => {
    const items = [item()]
    const messages = [{ id: 'local_abc', role: 'user', content: '你好' }]
    expect(filterQueueItemsNotInTimeline(items, messages)).toEqual([])
  })

  it('keeps queued input when timeline has no matching user bubble', () => {
    const items = [item()]
    const messages = [{ id: 'turn_2', role: 'assistant', content: 'reply' }]
    expect(filterQueueItemsNotInTimeline(items, messages)).toEqual(items)
  })

  it('keeps retry queue items even when anchor turn exists in timeline', () => {
    const items = [item({ kind: 'retry' })]
    const messages = [{ id: 'turn_1', role: 'user', content: '你好' }]
    expect(filterQueueItemsNotInTimeline(items, messages)).toEqual(items)
  })
})
