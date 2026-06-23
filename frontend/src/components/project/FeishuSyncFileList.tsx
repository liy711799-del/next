import { Check, FileText, Loader2, X } from 'lucide-react'

import type { FeishuFileItem } from '@/types/project'
import { feishuErrorMessage, syncedFileCount, totalFileCount, type FeishuLinkUi } from '@/utils/feishuSync'

function FileStatusIcon({ status }: { status: FeishuFileItem['status'] }) {
  if (status === 'synced') {
    return <Check size={11} className="shrink-0 text-emerald-500/80" />
  }
  if (status === 'syncing') {
    return <Loader2 size={11} className="shrink-0 animate-spin text-blue-500/80" />
  }
  return <FileText size={11} className="shrink-0 text-muted-foreground/40" />
}

export interface FeishuSyncFileListProps {
  link: FeishuLinkUi
  /** 是否展示链接标题行（默认 true） */
  showLinkHeader?: boolean
  /** 是否展开每个子文件明细（默认 true）；false 时仅保留汇总信息 */
  showFiles?: boolean
  className?: string
}

export function FeishuSyncFileList({
  link,
  showLinkHeader = true,
  showFiles = true,
  className = '',
}: FeishuSyncFileListProps) {
  const items = link.file_items ?? []
  const est = totalFileCount(link)
  const count = syncedFileCount(link)
  const progress = est > 0 ? Math.min(count / est, 1) : link.sync_status === 'idle' ? 1 : 0
  const syncingHint =
    typeof link.estimateRemaining === 'number'
      ? ` · 预计还需 ${link.estimateRemaining}s`
      : count > 0 && est > 0 && count >= est
        ? ' · 正在收尾…'
        : ' · 后台同步中…'

  return (
    <div className={className}>
      {showLinkHeader ? (
        <div className="flex items-start gap-2">
          {link.sync_status === 'idle' ? (
            <Check size={13} className="mt-0.5 text-emerald-500/80" />
          ) : link.sync_status === 'syncing' ? (
            <Loader2 size={13} className="mt-0.5 animate-spin text-blue-500/80" />
          ) : (
            <X size={13} className="mt-0.5 text-red-500/80" />
          )}
          <div className="min-w-0 flex-1">
            <div className="truncate font-medium">{link.title || link.url}</div>
            <div className="truncate text-[10px] text-muted-foreground/55" title={link.url}>
              {link.url}
            </div>
          </div>
        </div>
      ) : null}

      {showFiles && items.length > 0 ? (
        <ul className={`space-y-1 ${showLinkHeader ? 'mt-2 border-t border-border/30 pt-2' : ''}`}>
          {items.map((file) => (
            <li key={file.token} className="flex items-center gap-2 pl-0.5">
              <FileStatusIcon status={file.status} />
              <span
                className={`min-w-0 flex-1 truncate text-[10px] ${
                  file.status === 'synced'
                    ? 'text-foreground/75'
                    : file.status === 'syncing'
                      ? 'text-foreground/90'
                      : 'text-muted-foreground/55'
                }`}
                title={file.name}
              >
                {file.name}
              </span>
            </li>
          ))}
        </ul>
      ) : showFiles && est > 0 && link.sync_status === 'syncing' ? (
        <div className="mt-2 text-[10px] text-muted-foreground/55">正在扫描文件列表…</div>
      ) : null}

      {link.sync_status === 'syncing' ? (
        <>
          <div className="mt-1.5 text-[10px] text-muted-foreground/65">
            {count}/{est || '…'} 个文件
            {syncingHint}
            {est > 0 && link.estimated_seconds && typeof link.estimateRemaining === 'number'
              ? ` · 预估总耗时 ${link.estimated_seconds}s`
              : null}
          </div>
          <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-muted/60">
            <div
              className="h-full bg-blue-500/80 transition-all duration-300"
              style={{ width: `${progress * 100}%` }}
            />
          </div>
        </>
      ) : link.sync_status === 'idle' ? (
        <div className="mt-1 text-[10px] text-emerald-600/80">已完成 · {count} 个文件</div>
      ) : link.sync_status === 'failed' ? (
        <div className="mt-1 truncate text-[10px] text-red-500/80" title={link.last_error ?? ''}>
          {feishuErrorMessage(link.last_error)}
        </div>
      ) : null}
    </div>
  )
}
