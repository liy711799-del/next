import type { ChatMessage } from '@/types/chat'

/** Distance from bottom (px) within which auto-scroll / tail-lock applies. */
export const TAIL_LOCK_THRESHOLD_PX = 150

export function isNearScrollEnd(
  scrollOffset: number,
  scrollSize: number,
  viewportSize: number,
  threshold = TAIL_LOCK_THRESHOLD_PX,
): boolean {
  if (scrollSize <= 0 || viewportSize <= 0) return true
  return scrollSize - scrollOffset - viewportSize < threshold
}

/** Preserve in-flight streaming messages when a DB snapshot refresh replaces the list. */
export function mergeStreamingMessages(reconstructed: ChatMessage[], live: ChatMessage[]): ChatMessage[] {
  const streamingById = new Map(
    live.filter((m) => m.status === 'streaming').map((m) => [m.id, m]),
  )
  if (streamingById.size === 0) return reconstructed

  const merged = reconstructed.map((m) => {
    const streaming = streamingById.get(m.id)
    if (streaming) {
      streamingById.delete(m.id)
      return streaming
    }
    return m
  })

  for (const streaming of streamingById.values()) {
    merged.push(streaming)
  }
  return merged
}

/** Skip SSE timeline events at or before the last processed sequence. */
export function shouldSkipTimelineSeq(seq: number | undefined, lastSeq: number): boolean {
  return typeof seq === 'number' && seq <= lastSeq
}

/** Distance from top (px) within which upward history pagination triggers. */
export const LOAD_OLDER_THRESHOLD_PX = 200

/** True when the user has an active non-collapsed text range selection. */
export function isActiveTextSelection(sel: Pick<Selection, 'isCollapsed' | 'type'> | null): boolean {
  return !!sel && !sel.isCollapsed && sel.type === 'Range'
}

/** Content fingerprint for streaming tail-follow — covers text, tools, and notices. */
export function messageStreamFingerprint(messages: ChatMessage[]): string {
  const last = messages[messages.length - 1]
  if (!last || last.role !== 'assistant') return ''

  let textLen = 0
  let toolSig = ''
  const blocks = last.blocks ?? []
  for (const b of blocks) {
    if (b.type === 'text' || b.type === 'thinking') {
      textLen += b.content.length
    } else if (b.type === 'control_notice') {
      textLen += b.text.length
    } else if (b.type === 'tool') {
      const tc = b.toolCall
      const argsLen =
        typeof tc.arguments === 'string'
          ? tc.arguments.length
          : tc.arguments
            ? JSON.stringify(tc.arguments).length
            : 0
      const resultLen =
        typeof tc.result === 'string'
          ? tc.result.length
          : tc.result
            ? JSON.stringify(tc.result).length
            : 0
      toolSig += `${tc.tool_call_id}:${tc.status}:${argsLen}:${resultLen}|`
    }
  }
  return `${last.id}:${last.status}:${blocks.length}:${textLen}:${toolSig}:${messages.length}`
}

/** Gate for VList upward infinite scroll — skip while selecting text to avoid prepend jumps. */
export function shouldLoadOlderHistory(opts: {
  scrollOffset: number
  hasMore: boolean
  loading: boolean
  selectingText: boolean
  threshold?: number
}): boolean {
  const threshold = opts.threshold ?? LOAD_OLDER_THRESHOLD_PX
  if (opts.loading || !opts.hasMore || opts.selectingText) return false
  return opts.scrollOffset < threshold
}
