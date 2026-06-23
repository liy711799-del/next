import { describe, expect, it } from 'vitest'

import {
  formatSessionElapsed,
  isActiveRunStatus,
  resolveCurrentTurnStartMs,
} from '@/utils/formatSessionElapsed'

describe('formatSessionElapsed', () => {
  it('formats seconds only', () => {
    expect(formatSessionElapsed(12_000)).toBe('12秒')
  })

  it('formats minutes and seconds', () => {
    expect(formatSessionElapsed(208_000)).toBe('3分28秒')
  })

  it('formats hours and minutes', () => {
    expect(formatSessionElapsed(3_900_000)).toBe('1小时5分')
  })
})

describe('isActiveRunStatus', () => {
  it('treats running-like statuses as active', () => {
    expect(isActiveRunStatus('running')).toBe(true)
    expect(isActiveRunStatus('queued')).toBe(true)
    expect(isActiveRunStatus('awaiting_approval')).toBe(true)
    expect(isActiveRunStatus('idle')).toBe(false)
  })
})

describe('resolveCurrentTurnStartMs', () => {
  it('uses the latest user turn created_at', () => {
    const ms = resolveCurrentTurnStartMs([
      { role: 'user', created_at: '2026-06-09T08:00:00' },
      { role: 'assistant', created_at: '2026-06-09T08:01:00' },
      { role: 'user', created_at: '2026-06-09T08:19:00' },
      { role: 'assistant', created_at: '2026-06-09T08:20:00' },
    ])
    expect(ms).toBe(Date.parse('2026-06-09T08:19:00'))
  })

  it('returns null when no user turn exists', () => {
    expect(resolveCurrentTurnStartMs([{ role: 'assistant', created_at: '2026-06-09T08:01:00' }])).toBeNull()
  })
})
