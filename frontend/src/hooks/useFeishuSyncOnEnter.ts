import { useEffect } from 'react'

import { api } from '@/api/client'
import { message } from '@/components/message'
import { syncFeishuIfNeeded } from '@/utils/feishuSync'

const SYNC_MESSAGE_KEY = 'feishu-sync-on-enter'

type RefreshTreeFn = (opts?: { silent?: boolean }) => void | Promise<void>

/**
 * 进入对话页时后台 diff 检测并增量同步飞书链接（不阻塞页面水合）。
 * 反馈统一走全局 message 通道（syncing→loading、成功→success、失败→error），
 * 不在页面内渲染独立横条；依赖 localStorage 解析出的 projectId。
 */
export function useFeishuSyncOnEnter(
  projectId: string | null,
  refreshTree: RefreshTreeFn,
): void {
  useEffect(() => {
    const pid = projectId?.trim() ?? ''
    if (!pid) return

    let cancelled = false

    ;(async () => {
      try {
        const status = await api.getFeishuStatus(pid)
        if (cancelled || status.links.length === 0) return

        message.loading({ content: '正在同步飞书文档…', key: SYNC_MESSAGE_KEY, duration: 0 })
        const outcome = await syncFeishuIfNeeded(pid, status)
        message.destroy(SYNC_MESSAGE_KEY)
        if (cancelled) return

        if (outcome.kind === 'skipped') return
        if (outcome.kind === 'failed') {
          message.error(outcome.error)
          return
        }
        if (outcome.changed) {
          if (outcome.hint) message.success(outcome.hint)
          void refreshTree({ silent: true })
        }
      } catch {
        message.destroy(SYNC_MESSAGE_KEY)
        if (!cancelled) {
          message.error('飞书文档同步失败，请稍后重试')
        }
      }
    })()

    return () => {
      cancelled = true
      message.destroy(SYNC_MESSAGE_KEY)
    }
  }, [projectId, refreshTree])
}
