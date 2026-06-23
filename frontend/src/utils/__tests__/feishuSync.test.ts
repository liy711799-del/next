import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FeishuLink } from '@/types/project'
import {
  aggregateFeishuSyncState,
  applyClientTimeout,
  enrichFeishuLinkUi,
  feishuErrorMessage,
  formatFeishuSyncHint,
  isFeishuUrl,
  resolveSyncStartedAt,
  syncedFileCount,
  syncFeishuIfNeeded,
  totalFileCount,
  validateFeishuUrlForAdd,
  type FeishuLinkUi,
} from '@/utils/feishuSync'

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

import { api } from '@/api/client'

function link(overrides: Partial<FeishuLink> = {}): FeishuLink {
  return {
    link_id: 'lk1',
    url: 'https://x.feishu.cn/wiki/a',
    title: 'W',
    sync_status: 'idle',
    ...overrides,
  }
}

describe('isFeishuUrl', () => {
  it('识别 feishu.cn 与 larksuite.com', () => {
    expect(isFeishuUrl('https://x.feishu.cn/wiki/a')).toBe(true)
    expect(isFeishuUrl('https://x.larksuite.com/docx/b')).toBe(true)
    expect(isFeishuUrl('https://example.com/foo')).toBe(false)
  })
})

describe('validateFeishuUrlForAdd', () => {
  it('空输入提示粘贴链接', () => {
    expect(validateFeishuUrlForAdd('   ', [])).toBe('请粘贴飞书文档链接')
  })

  it('非飞书链接提示格式错误', () => {
    expect(validateFeishuUrlForAdd('https://example.com/x', [])).toContain('有效的飞书文档链接')
  })

  it('重复链接提示已存在', () => {
    const url = 'https://x.feishu.cn/wiki/a'
    expect(validateFeishuUrlForAdd(url, [url])).toBe('该链接已在列表中')
  })

  it('合法且不重复返回 null', () => {
    expect(validateFeishuUrlForAdd('https://x.feishu.cn/wiki/a', [])).toBeNull()
  })
})

describe('syncedFileCount / totalFileCount', () => {
  it('优先使用 file_items 统计 synced 数', () => {
    const l = link({
      files_count: 99,
      file_items: [
        { token: 't1', name: 'a', type: 'docx', status: 'synced' },
        { token: 't2', name: 'b', type: 'docx', status: 'pending' },
      ],
    })
    expect(syncedFileCount(l)).toBe(1)
    expect(totalFileCount(l)).toBe(2)
  })

  it('无 file_items 时回退 files_count / estimated_files', () => {
    const l = link({ files_count: 3, estimated_files: 5 })
    expect(syncedFileCount(l)).toBe(3)
    expect(totalFileCount(l)).toBe(5)
  })
})

describe('resolveSyncStartedAt', () => {
  it('本地起点优先于服务端', () => {
    expect(resolveSyncStartedAt(link({ sync_started_at: '2026-06-10T00:00:00Z' }), 123)).toBe(123)
  })

  it('无本地起点时解析服务端时间', () => {
    const iso = '2026-06-10T00:00:00Z'
    expect(resolveSyncStartedAt(link({ sync_started_at: iso }))).toBe(Date.parse(iso))
  })

  it('服务端时间缺失或非法返回 undefined', () => {
    expect(resolveSyncStartedAt(link())).toBeUndefined()
    expect(resolveSyncStartedAt(link({ sync_started_at: 'not-a-date' }))).toBeUndefined()
  })
})

describe('enrichFeishuLinkUi', () => {
  it('非 syncing 不计算倒计时', () => {
    const ui = enrichFeishuLinkUi(link({ sync_status: 'idle' }), 1000, 5000)
    expect(ui.timeoutRemaining).toBeUndefined()
    expect(ui.estimateRemaining).toBeUndefined()
  })

  it('syncing 时按起点计算剩余秒数', () => {
    const started = 10_000
    const now = started + 4_000 // 已过 4s
    const ui = enrichFeishuLinkUi(
      link({ sync_status: 'syncing', estimated_seconds: 10, timeout_seconds: 20 }),
      started,
      now,
    )
    expect(ui.estimateRemaining).toBe(6)
    expect(ui.timeoutRemaining).toBe(16)
  })
})

describe('applyClientTimeout', () => {
  it('超时后将 syncing 置为 failed', () => {
    const started = 1_000
    const now = started + 30_000 // 已过 30s，超过 timeout 20s
    const links: FeishuLinkUi[] = [
      { ...link({ sync_status: 'syncing', timeout_seconds: 20 }), syncStartedAt: started },
    ]
    const [out] = applyClientTimeout(links, now)
    expect(out.sync_status).toBe('failed')
    expect(out.timeoutRemaining).toBe(0)
    expect(out.last_error).toContain('超时')
  })

  it('未超时保持 syncing 并给出剩余秒数', () => {
    const started = 1_000
    const links: FeishuLinkUi[] = [
      { ...link({ sync_status: 'syncing', estimated_seconds: 10, timeout_seconds: 20 }), syncStartedAt: started },
    ]
    const [out] = applyClientTimeout(links, started + 5_000)
    expect(out.sync_status).toBe('syncing')
    expect(out.timeoutRemaining).toBe(15)
    expect(out.estimateRemaining).toBe(5)
  })
})

describe('aggregateFeishuSyncState', () => {
  it('汇总 syncing / failed / 已同步文件数', () => {
    const links: FeishuLinkUi[] = [
      link({ link_id: 'a', sync_status: 'syncing' }),
      link({ link_id: 'b', sync_status: 'failed' }),
      link({
        link_id: 'c',
        sync_status: 'idle',
        file_items: [{ token: 't', name: 'n', type: 'docx', status: 'synced' }],
      }),
    ]
    const s = aggregateFeishuSyncState(links)
    expect(s.hasSyncing).toBe(true)
    expect(s.hasFailed).toBe(true)
    expect(s.allSettled).toBe(false)
    expect(s.feishuFileCount).toBe(1)
    expect(s.linkCount).toBe(3)
  })
})

describe('formatFeishuSyncHint', () => {
  it('区分新增与更新计数', () => {
    expect(formatFeishuSyncHint({ changed_files: ['a', 'b'], new_files: ['a'], updated_files: ['b'] }))
      .toBe('已同步新增 1 个、更新 1 个飞书文档到本项目。')
  })

  it('无明细时按 changed_files 总数', () => {
    expect(formatFeishuSyncHint({ changed_files: ['a', 'b', 'c'] })).toBe('已同步 3 个飞书文档到本项目。')
  })

  it('无变更返回空串', () => {
    expect(formatFeishuSyncHint({ changed_files: [] })).toBe('')
  })
})

describe('feishuErrorMessage', () => {
  it('403 / permission_denied 给出授权指引', () => {
    expect(feishuErrorMessage('permission_denied')).toContain('无访问权限')
    expect(feishuErrorMessage('HTTP 403')).toContain('无访问权限')
  })

  it('token 不可用提示重新登录', () => {
    expect(feishuErrorMessage('feishu_token_unavailable')).toContain('重新登录')
  })

  it('超时类提示重试', () => {
    expect(feishuErrorMessage('export_timeout')).toContain('超时')
    expect(feishuErrorMessage('request timed out')).toContain('超时')
  })

  it('非法链接提示格式不支持', () => {
    expect(feishuErrorMessage('unsupported_feishu_url')).toBe('不支持的飞书链接格式')
  })

  it('空错误与未知错误有兜底文案', () => {
    expect(feishuErrorMessage(null)).toBe('同步失败')
    expect(feishuErrorMessage('weird_unknown_code')).toBe('同步失败，请重试')
  })
})

describe('syncFeishuIfNeeded', () => {
  beforeEach(() => {
    vi.mocked(api.getFeishuStatus).mockReset()
    vi.mocked(api.triggerFeishuSync).mockReset()
  })

  it('无链接时跳过且不触发 sync', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({ global_sync_status: 'idle', links: [] })
    const r = await syncFeishuIfNeeded('p1')
    expect(r).toEqual({ kind: 'skipped' })
    expect(api.triggerFeishuSync).not.toHaveBeenCalled()
  })

  it('有 diff 时返回 success + 提示文案', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({
      global_sync_status: 'idle',
      links: [link()],
    })
    vi.mocked(api.triggerFeishuSync).mockResolvedValue({
      triggered: ['lk1'],
      has_diff: true,
      changed_files: ['c.docx'],
      new_files: ['c.docx'],
      updated_files: [],
    })
    const r = await syncFeishuIfNeeded('p1')
    expect(r.kind).toBe('success')
    if (r.kind === 'success') {
      expect(r.changed).toBe(true)
      expect(r.hint).toContain('新增 1 个')
    }
  })

  it('无 diff 时返回 success 且 changed=false', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({ global_sync_status: 'idle', links: [link()] })
    vi.mocked(api.triggerFeishuSync).mockResolvedValue({
      triggered: ['lk1'],
      has_diff: false,
      changed_files: [],
    })
    const r = await syncFeishuIfNeeded('p1')
    expect(r).toEqual({ kind: 'success', hint: '', changed: false })
  })

  it('存在失败链接时返回 failed + 友好文案', async () => {
    vi.mocked(api.getFeishuStatus).mockResolvedValue({ global_sync_status: 'idle', links: [link()] })
    vi.mocked(api.triggerFeishuSync).mockResolvedValue({
      triggered: [],
      has_diff: false,
      changed_files: [],
      failed_links: [{ link_id: 'lk1', error: 'permission_denied' }],
    })
    const r = await syncFeishuIfNeeded('p1')
    expect(r.kind).toBe('failed')
    if (r.kind === 'failed') expect(r.error).toContain('无访问权限')
  })

  it('复用传入的 initialStatus，不再请求 status', async () => {
    vi.mocked(api.triggerFeishuSync).mockResolvedValue({
      triggered: ['lk1'],
      has_diff: false,
      changed_files: [],
    })
    await syncFeishuIfNeeded('p1', { global_sync_status: 'idle', links: [link()] })
    expect(api.getFeishuStatus).not.toHaveBeenCalled()
  })
})
