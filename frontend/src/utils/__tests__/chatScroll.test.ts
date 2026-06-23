import { describe, expect, it } from 'vitest'

import type { ChatMessage } from '@/types/chat'
import { isNearScrollEnd, messageStreamFingerprint } from '@/utils/chatScroll'

describe('isNearScrollEnd', () => {
  it('returns true when within threshold of bottom', () => {
    expect(isNearScrollEnd(850, 1000, 200, 150)).toBe(true)
  })

  it('returns false when far from bottom', () => {
    expect(isNearScrollEnd(0, 1000, 200, 150)).toBe(false)
  })
})

describe('messageStreamFingerprint', () => {
  it('changes when tool result grows', () => {
    const mk = (result: string): ChatMessage => ({
      id: 'a1',
      role: 'assistant',
      content: '',
      status: 'streaming',
      blocks: [
        {
          type: 'tool',
          toolCall: {
            tool_call_id: 'tc1',
            tool_name: 'ReadFile',
            status: 'running',
            result,
          },
        },
      ],
    })
    expect(messageStreamFingerprint([mk('short')])).not.toBe(
      messageStreamFingerprint([mk('much longer output from tool')]),
    )
  })

  it('changes when trailing text block grows', () => {
    const mk = (text: string): ChatMessage => ({
      id: 'a1',
      role: 'assistant',
      content: text,
      status: 'streaming',
      blocks: [{ type: 'text', content: text }],
    })
    expect(messageStreamFingerprint([mk('hi')])).not.toBe(messageStreamFingerprint([mk('hello')]))
  })
})
