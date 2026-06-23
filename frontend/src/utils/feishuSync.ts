import type { FeishuLink, FeishuSyncStatus } from '@/types/project'

import { api } from '@/api/client'

const POLL_INTERVAL_MS = 800

export { POLL_INTERVAL_MS }

/** 将 status 接口的链接与本地倒计时状态合并 */
export type FeishuLinkUi = FeishuLink & {
  /** 前端判超时用：链接开始同步的时间戳 */
  syncStartedAt?: number
  /** 超时剩余秒数（timeout_seconds 倒计时，归零视为失败） */
  timeoutRemaining?: number
  /** 预计同步剩余秒数（estimated_seconds 倒计时，用于 UI 展示） */
  estimateRemaining?: number
}

/** 已同步文件数（优先 file_items，回退 files_count） */
export function syncedFileCount(link: FeishuLink): number {
  if (link.file_items?.length) {
    return link.file_items.filter((f) => f.status === 'synced').length
  }
  return link.files_count ?? 0
}

/** 总文件数（优先 file_items 长度，回退 estimated_files） */
export function totalFileCount(link: FeishuLink): number {
  if (link.file_items?.length) return link.file_items.length
  return link.estimated_files ?? 0
}

export function resolveSyncStartedAt(link: FeishuLink, localStartedAt?: number): number | undefined {
  if (localStartedAt !== undefined) return localStartedAt
  const fromServer = link.sync_started_at?.trim()
  if (!fromServer) return undefined
  const parsed = Date.parse(fromServer)
  return Number.isNaN(parsed) ? undefined : parsed
}

export function enrichFeishuLinkUi(link: FeishuLink, syncStartedAt: number | undefined, now = Date.now()): FeishuLinkUi {
  const effectiveStartedAt = resolveSyncStartedAt(link, syncStartedAt)
  const timeoutSec = link.timeout_seconds ?? (link.estimated_seconds ?? 0) * 2
  const estimateSec = link.estimated_seconds ?? 0
  if (link.sync_status !== 'syncing' || effectiveStartedAt === undefined) {
    return { ...link, syncStartedAt: effectiveStartedAt, timeoutRemaining: undefined, estimateRemaining: undefined }
  }
  const elapsed = Math.floor((now - effectiveStartedAt) / 1000)
  return {
    ...link,
    syncStartedAt: effectiveStartedAt,
    timeoutRemaining: timeoutSec > 0 ? Math.max(0, timeoutSec - elapsed) : undefined,
    estimateRemaining: estimateSec > 0 ? Math.max(0, estimateSec - elapsed) : undefined,
  }
}

export function linkFromAddResponse(resp: FeishuLink): FeishuLinkUi {
  return enrichFeishuLinkUi(
    {
      ...resp,
      files_count: syncedFileCount(resp),
    },
    Date.now(),
  )
}

export function isFeishuUrl(url: string): boolean {
  return /feishu\.cn|larksuite\.com/i.test(url.trim())
}

/** 校验待添加的飞书链接；通过返回 null，否则返回对用户展示的错误文案 */
export function validateFeishuUrlForAdd(url: string, existingUrls: string[]): string | null {
  const trimmed = url.trim()
  if (!trimmed) return '请粘贴飞书文档链接'
  if (!isFeishuUrl(trimmed)) return '请输入有效的飞书文档链接（feishu.cn 或 larksuite.com）'
  if (existingUrls.includes(trimmed)) return '该链接已在列表中'
  return null
}

function resolveSyncStartedMap(
  syncStartedRef?: Map<string, number> | { current: Map<string, number> },
): Map<string, number> | undefined {
  if (!syncStartedRef) return undefined
  return syncStartedRef instanceof Map ? syncStartedRef : syncStartedRef.current
}

/** 拉取 status 并合并本地倒计时 / 超时状态 */
export async function fetchEnrichedFeishuLinks(
  projectId: string,
  syncStartedRef?: Map<string, number> | { current: Map<string, number> },
  options?: { trackNewSyncingLinks?: boolean },
): Promise<FeishuLinkUi[]> {
  const status = await api.getFeishuStatus(projectId)
  const startedAtByLink = resolveSyncStartedMap(syncStartedRef)
  const now = Date.now()
  const links: FeishuLinkUi[] = status.links.map((link) => {
    let localStarted = startedAtByLink?.get(link.link_id)
    // 仅在本会话主动触发同步时记录起点；被动打开弹窗不应把「现在」当作 sync 开始时间。
    if (
      options?.trackNewSyncingLinks
      && startedAtByLink
      && link.sync_status === 'syncing'
      && localStarted === undefined
      && resolveSyncStartedAt(link) === undefined
    ) {
      startedAtByLink.set(link.link_id, now)
      localStarted = now
    }
    return enrichFeishuLinkUi(link, localStarted, now)
  })
  return applyClientTimeout(links, now)
}

export type SyncFeishuIfNeededResult =
  | { kind: 'skipped' }
  | { kind: 'success'; hint: string; changed: boolean }
  | { kind: 'failed'; error: string }

/** 进入对话页时：有链接则触发增量 sync，返回 UI 层需要的提示结果 */
export async function syncFeishuIfNeeded(
  projectId: string,
  initialStatus?: Awaited<ReturnType<typeof api.getFeishuStatus>>,
): Promise<SyncFeishuIfNeededResult> {
  const status = initialStatus ?? await api.getFeishuStatus(projectId)
  if (status.links.length === 0) return { kind: 'skipped' }

  const result = await api.triggerFeishuSync(projectId, undefined, false)
  const failedLinks = result.failed_links ?? []
  if (result.has_diff && result.changed_files.length > 0) {
    const hint = formatFeishuSyncHint(result)
    return { kind: 'success', hint, changed: true }
  }
  if (failedLinks.length > 0) {
    return {
      kind: 'failed',
      error: feishuErrorMessage(failedLinks[0]?.error) || '飞书文档同步失败，请稍后重试',
    }
  }
  return { kind: 'success', hint: '', changed: false }
}

/** 重试单条飞书链接同步（ProjectFeishuDocImport / 创建向导共用） */
export async function retryFeishuLink(
  projectId: string,
  linkId: string,
  syncStartedRef: Map<string, number>,
): Promise<void> {
  await api.triggerFeishuSync(projectId, linkId, true)
  syncStartedRef.set(linkId, Date.now())
}

/** 根据服务端状态 + 本地超时规则刷新 UI 状态 */
export function applyClientTimeout(links: FeishuLinkUi[], now = Date.now()): FeishuLinkUi[] {
  return links.map((link) => {
    if (link.sync_status !== 'syncing') return link
    const started = link.syncStartedAt
    const timeoutSec = link.timeout_seconds ?? (link.estimated_seconds ?? 0) * 2
    if (!started || timeoutSec <= 0) return link
    const elapsed = Math.floor((now - started) / 1000)
    const timeoutRemaining = Math.max(0, timeoutSec - elapsed)
    const estimateSec = link.estimated_seconds ?? 0
    const estimateRemaining = estimateSec > 0 ? Math.max(0, estimateSec - elapsed) : undefined
    if (timeoutRemaining <= 0) {
      return {
        ...link,
        sync_status: 'failed' as FeishuSyncStatus,
        last_error: link.last_error || '同步超时，请重试或移除该链接',
        timeoutRemaining: 0,
        estimateRemaining: 0,
      }
    }
    return { ...link, timeoutRemaining, estimateRemaining }
  })
}

export function aggregateFeishuSyncState(links: FeishuLinkUi[]) {
  const hasSyncing = links.some((l) => l.sync_status === 'syncing')
  const hasFailed = links.some((l) => l.sync_status === 'failed')
  const allSettled = links.length === 0 || links.every((l) => l.sync_status === 'idle' || l.sync_status === 'failed')
  const feishuFileCount = links.reduce((sum, l) => sum + syncedFileCount(l), 0)
  return { hasSyncing, hasFailed, allSettled, feishuFileCount, linkCount: links.length }
}

/** 进入对话页后台同步完成后的提示文案（新增 / 更新拆分计数） */
export function formatFeishuSyncHint(result: {
  changed_files: string[]
  new_files?: string[]
  updated_files?: string[]
}): string {
  const newCount = result.new_files?.length ?? 0
  const updatedCount = result.updated_files?.length ?? 0
  if (newCount === 0 && updatedCount === 0) {
    const total = result.changed_files.length
    return total > 0 ? `已同步 ${total} 个飞书文档到本项目。` : ''
  }
  const parts: string[] = []
  if (newCount > 0) parts.push(`新增 ${newCount} 个`)
  if (updatedCount > 0) parts.push(`更新 ${updatedCount} 个`)
  return `已同步${parts.join('、')}飞书文档到本项目。`
}

/** 将后端错误码/原始错误字符串转为对用户友好的中文提示 */
export function feishuErrorMessage(error: string | null | undefined): string {
  if (!error) return '同步失败'
  const lower = error.toLowerCase()
  if (lower.includes('permission_denied') || lower.includes('permission denied') || lower.includes('403'))
    return [
      '无访问权限。',
      '请在飞书中把应用「IAM 权限管理服务」添加为可访问者：',
      '· 单篇文档：··· 更多 → 添加文档应用',
      '· 知识库：设置 → 成员管理',
      '· 文件夹：分享 → 添加协作者',
      '完成后请重新添加或点击重试。',
    ].join('\n')
  if (lower.includes('feishu_token_unavailable') || lower.includes('internal_server_error'))
    return '飞书授权暂不可用，请重新登录后再试'
  if (lower.includes('feishu_export_timeout') || lower.includes('export_timeout'))
    return '文档导出超时，请稍后重试'
  if (lower.includes('timeout') || lower.includes('timed out'))
    return '同步超时，请重试或移除该链接'
  if (lower.includes('unsupported_feishu_url') || lower.includes('invalid_feishu_url'))
    return '不支持的飞书链接格式'
  if (lower.includes('feishu_get_wiki_node_failed') || lower.includes('feishu_list_wiki_failed'))
    return '无法读取文档信息，请检查链接是否有效'
  if (lower.includes('feishu_download_failed') || lower.includes('feishu_export_download_failed'))
    return '文件下载失败，请重试'
  return '同步失败，请重试'
}

/** 轮询直到全部 idle（无 syncing）；若存在 failed 则 reject */
export async function pollFeishuUntilIdle(
  projectId: string,
  options?: { onUpdate?: (links: FeishuLinkUi[]) => void; signal?: AbortSignal },
): Promise<{ links: FeishuLinkUi[]; feishuFileCount: number; linkCount: number }> {
  const startedAtByLink = new Map<string, number>()

  for (;;) {
    if (options?.signal?.aborted) {
      throw new Error('aborted')
    }
    const links = await fetchEnrichedFeishuLinks(projectId, startedAtByLink, { trackNewSyncingLinks: true })
    options?.onUpdate?.(links)
    const { hasSyncing, hasFailed, feishuFileCount, linkCount } = aggregateFeishuSyncState(links)
    if (!hasSyncing) {
      if (hasFailed) {
        throw new Error('feishu_sync_failed')
      }
      return { links, feishuFileCount, linkCount }
    }
    await new Promise<void>((resolve, reject) => {
      const t = setTimeout(resolve, POLL_INTERVAL_MS)
      const onAbort = () => {
        clearTimeout(t)
        reject(new Error('aborted'))
      }
      options?.signal?.addEventListener('abort', onAbort, { once: true })
    })
  }
}
