export type QueuedInputItem = {
  user_turn_id: string
  text: string
  kind: 'input' | 'retry'
  position: number
  enqueued_at: number
}

type TimelineUserMessage = {
  id: string
  role: string
  content?: string
}

/** Remove a dequeued user turn from the pending input queue snapshot. */
export function pruneQueuedInputByTurnId(items: QueuedInputItem[], turnId: string): QueuedInputItem[] {
  if (!turnId) return items
  return items.filter((q) => q.user_turn_id !== turnId)
}

/** Hide queue rows that already have a matching user bubble in the timeline. */
export function filterQueueItemsNotInTimeline(
  items: QueuedInputItem[],
  messages: TimelineUserMessage[],
): QueuedInputItem[] {
  return items.filter((q) => {
    if (q.kind !== 'input') return true
    const text = (q.text || '').trim()
    return !messages.some(
      (m) =>
        m.role === 'user' &&
        (m.id === q.user_turn_id || (text !== '' && (m.content || '').trim() === text)),
    )
  })
}
