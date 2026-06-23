import { describe, expect, it, vi, beforeEach } from 'vitest'
import { renderHook, waitFor } from '@testing-library/react'

import { api } from '@/api/client'
import { message } from '@/components/message'
import { useFeishuSyncOnEnter } from '@/hooks/useFeishuSyncOnEnter'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    api: {
      ...actual.api,
      getFeishuStatus: vi.fn(),
      triggerFeishuSync: vi.fn(),
    },
  }
})

vi.mock('@/components/message', () => ({
  message: {
    loading: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    destroy: vi.fn(),
  },
}))

describe('useFeishuSyncOnEnter', () => {
  const refreshTree = vi.fn()

  beforeEach(() => {
    refreshTree.mockReset()
    vi.mocked(api.getFeishuStatus).mockReset()
    vi.mocked(api.triggerFeishuSync).mockReset()
    vi.mocked(message.loading).mockReset()
    vi.mocked(message.success).mockReset()
    vi.mocked(message.error).mockReset()
    vi.mocked(message.destroy).mockReset()
  })

  it('有飞书链接时触发 status + 增量 sync，有 diff 时刷新文件树并提示成功', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({
      global_sync_status: 'idle',
      links: [{ link_id: 'lk1', url: 'https://x.feishu.cn/wiki/a', title: 'W', sync_status: 'idle', file_items: [] }],
    })
    vi.mocked(api.triggerFeishuSync).mockResolvedValue({
      triggered: ['lk1'],
      has_diff: true,
      changed_files: ['c.docx'],
      new_files: ['c.docx'],
      updated_files: [],
      failed_links: [],
    })

    renderHook(() => useFeishuSyncOnEnter('101', refreshTree))

    await waitFor(() => {
      expect(api.getFeishuStatus).toHaveBeenCalledWith('101')
      expect(api.triggerFeishuSync).toHaveBeenCalledWith('101', undefined, false)
      expect(refreshTree).toHaveBeenCalledWith({ silent: true })
    })

    expect(message.loading).toHaveBeenCalled()
    expect(message.success).toHaveBeenCalled()
    expect(message.error).not.toHaveBeenCalled()
  })

  it('无飞书链接时不触发 sync，也不弹任何提示', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({
      global_sync_status: 'idle',
      links: [],
    })

    renderHook(() => useFeishuSyncOnEnter('101', refreshTree))

    await waitFor(() => {
      expect(api.getFeishuStatus).toHaveBeenCalledWith('101')
    })
    expect(api.triggerFeishuSync).not.toHaveBeenCalled()
    expect(refreshTree).not.toHaveBeenCalled()
    expect(message.loading).not.toHaveBeenCalled()
    expect(message.success).not.toHaveBeenCalled()
  })
})
