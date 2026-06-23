import { describe, expect, it } from 'vitest'

import { shouldOpenPreviewInNewTab } from '@/utils/fileKind'
import { buildPreviewUrl, parsePreviewSearchParams } from '@/utils/previewUrl'

describe('previewUrl', () => {
  it('round-trips standard workspace paths', () => {
    const url = buildPreviewUrl('proj_1', '/lab/report.md')
    const params = parsePreviewSearchParams(new URLSearchParams(url.split('?')[1]))
    expect(params).toEqual({ projectId: 'proj_1', path: '/lab/report.md' })
  })

  it('preserves root-level paths that skip normalizeWorkspacePath', () => {
    const url = buildPreviewUrl('proj_1', '/notes.txt')
    const params = parsePreviewSearchParams(new URLSearchParams(url.split('?')[1]))
    expect(params).toEqual({ projectId: 'proj_1', path: '/notes.txt' })
  })
})

describe('shouldOpenPreviewInNewTab', () => {
  it('returns true for document preview types', () => {
    expect(shouldOpenPreviewInNewTab('/input/report.pdf')).toBe(true)
    expect(shouldOpenPreviewInNewTab('/input/slides.pptx')).toBe(true)
    expect(shouldOpenPreviewInNewTab('/input/deck.PPT')).toBe(true)
    expect(shouldOpenPreviewInNewTab('/input/spec.docx')).toBe(true)
    expect(shouldOpenPreviewInNewTab('/input/data.xlsx')).toBe(true)
  })

  it('returns false for text and other dock-friendly types', () => {
    expect(shouldOpenPreviewInNewTab('/lab/report.md')).toBe(false)
    expect(shouldOpenPreviewInNewTab('/lab/script.py')).toBe(false)
    expect(shouldOpenPreviewInNewTab('/lab/diagram.png')).toBe(false)
  })
})
