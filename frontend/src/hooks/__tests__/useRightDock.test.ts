import { describe, expect, it } from 'vitest'

import {
  bumpFileRevision,
  normalizeDockPath,
  addOrFocusTab,
  TRACE_TAB_ID,
} from '@/hooks/useRightDock'

describe('useRightDock pure helpers', () => {
  it('normalizeDockPath adds leading slash', () => {
    expect(normalizeDockPath('lab/foo.md')).toBe('/lab/foo.md')
    expect(normalizeDockPath('/lab/foo.md')).toBe('/lab/foo.md')
  })

  it('bumpFileRevision only increments the target path', () => {
    const next = bumpFileRevision({ '/a.md': 1 }, 'b.md')
    expect(next['/a.md']).toBe(1)
    expect(next['/b.md']).toBe(1)
  })

  it('bumpFileRevision normalizes path before bumping', () => {
    const next = bumpFileRevision({}, 'products/guide.md')
    expect(next['/products/guide.md']).toBe(1)
  })

  it('addOrFocusTab replaces with a single file tab', () => {
    const state = {
      fileTabs: [{ id: 'file:/old.md', path: '/old.md', title: 'old.md' }],
      activeTabId: TRACE_TAB_ID,
    }
    const next = addOrFocusTab(state, '/new.md')
    expect(next.activeTabId).toBe('file:/new.md')
    expect(next.fileTabs).toEqual([{ id: 'file:/new.md', path: '/new.md', title: 'new.md' }])
  })

  it('addOrFocusTab focuses existing path tab', () => {
    const state = {
      fileTabs: [{ id: 'file:/x.md', path: '/x.md', title: 'x.md' }],
      activeTabId: TRACE_TAB_ID,
    }
    const next = addOrFocusTab(state, '/x.md')
    expect(next.activeTabId).toBe('file:/x.md')
    expect(next.fileTabs).toHaveLength(1)
  })
})
