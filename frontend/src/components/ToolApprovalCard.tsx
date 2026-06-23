import { useState } from 'react'
import { api } from '@/api/client'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark, oneLight } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { Zap } from 'lucide-react'

function DiffView({ preview, theme }: { preview: any; theme: 'light' | 'dark' }) {
  const raw = typeof preview?.diff_preview === 'string' ? preview.diff_preview : JSON.stringify(preview, null, 2)
  const lines = raw.replace(/\r\n/g, '\n').split('\n')

  return (
    <div className="mt-2 overflow-hidden rounded-md border border-border/50 bg-muted/5">
      <div className="flex items-center justify-between border-b border-border/50 bg-muted/20 px-2 py-1.5 text-[11px] font-medium text-muted-foreground">
        <div className="flex items-center gap-2">
          <span className="rounded bg-blue-500/10 px-1.5 py-0.5 text-blue-600 dark:text-blue-400">
            Unified Diff
          </span>
          {typeof preview?.path === 'string' && (
            <span className="truncate opacity-80">{preview.path}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {typeof preview?.hunks === 'number' && (
            <span className="opacity-70">{preview.hunks} hunks</span>
          )}
          {typeof preview?.add === 'number' && (
            <span className="text-emerald-600 dark:text-emerald-400">+{preview.add}</span>
          )}
          {typeof preview?.del === 'number' && (
            <span className="text-red-600 dark:text-red-400">-{preview.del}</span>
          )}
        </div>
      </div>
      <div className="max-h-[300px] overflow-auto py-1 font-mono text-[11px] leading-relaxed">
        {lines.map((l: string, i: number) => {
          let cls = 'text-foreground/70'
          let bg = ''
          let prefix = ''

          const isAddition = l.startsWith('+') && !l.startsWith('+++')
          const isDeletion = l.startsWith('-') && !l.startsWith('---')
          const isHunkHeader = l.startsWith('@@')
          const isFileHeader = l.startsWith('+++') || l.startsWith('---')

          if (isAddition) {
            cls = theme === 'dark' ? 'text-emerald-300' : 'text-emerald-700'
            bg = theme === 'dark' ? 'bg-emerald-500/15' : 'bg-emerald-50'
            prefix = '+'
          } else if (isDeletion) {
            cls = theme === 'dark' ? 'text-red-300' : 'text-red-700'
            bg = theme === 'dark' ? 'bg-red-500/15' : 'bg-red-50'
            prefix = '-'
          } else if (isHunkHeader) {
            cls = 'text-blue-600 dark:text-blue-400'
            bg = 'bg-blue-500/10'
            prefix = ' '
          } else if (isFileHeader) {
            cls = 'text-muted-foreground/60 font-bold'
            bg = 'bg-muted/10'
            prefix = ' '
          } else {
            prefix = ' '
          }

          const content = (isAddition || isDeletion) ? l.slice(1) : l

          return (
            <div key={i} className={`flex min-w-full px-2 ${bg} ${cls}`}>
              <span className="w-4 shrink-0 select-none opacity-50">{prefix}</span>
              <span className="whitespace-pre">{content || ' '}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function PreviewPanel(props: { toolName?: string; preview?: any; theme: 'light' | 'dark' }) {
  const { toolName, preview, theme } = props
  if (!preview) return null

  const tn = toolName || preview?.tool_name || 'Tool'

  // SearchReplace: show diff view
  if (tn === 'SearchReplace') {
    return <DiffView preview={preview} theme={theme} />
  }

  // WriteFile: show content preview with syntax highlighting
  if (tn === 'WriteFile') {
    const content = typeof preview?.content_preview === 'string' ? preview.content_preview : JSON.stringify(preview, null, 2)
    const path = preview?.path as string | undefined
    const lang = path ? path.split('.').pop()?.toLowerCase() || 'text' : 'text'
    
    return (
      <div className="mt-2 overflow-hidden rounded-md border border-border/50 bg-muted/5">
        <div className="flex items-center justify-between border-b border-border/50 bg-muted/20 px-2 py-1.5 text-[11px] font-medium text-muted-foreground">
          <span>{path || 'New File'}</span>
          {typeof preview?.content_bytes === 'number' && (
            <span className="opacity-70">{preview.content_bytes} bytes</span>
          )}
        </div>
        <div className="max-h-[300px] overflow-auto">
          <SyntaxHighlighter
            language={lang}
            style={theme === 'dark' ? oneDark : oneLight}
            customStyle={{
              margin: 0,
              background: 'transparent',
              padding: '8px',
              fontSize: '11px',
              lineHeight: '1.5',
            }}
          >
            {content}
          </SyntaxHighlighter>
        </div>
      </div>
    )
  }

  // Trash tools: path + action preview
  if (tn === 'DeleteFile' || tn === 'RestoreFile' || tn === 'PermanentDeleteFile') {
    const action = String(preview?.action || '')
    const actionLabel =
      action === 'soft_delete'
        ? 'Soft delete → archive/trash'
        : action === 'restore'
          ? 'Restore from trash'
          : action === 'permanent_delete'
            ? 'Permanent delete'
            : tn
    const path = preview?.path as string | undefined
    const restoredPath = preview?.restored_path as string | undefined
    return (
      <div className="mt-2 overflow-hidden rounded-md border border-border/50 bg-muted/5">
        <div className="flex items-center justify-between border-b border-border/50 bg-muted/20 px-2 py-1.5 text-[11px] font-medium text-muted-foreground">
          <div className="flex items-center gap-2">
            <span
              className={
                tn === 'PermanentDeleteFile'
                  ? 'rounded bg-red-500/10 px-1.5 py-0.5 text-red-600 dark:text-red-400'
                  : 'rounded bg-amber-500/10 px-1.5 py-0.5 text-amber-600 dark:text-amber-400'
              }
            >
              {actionLabel}
            </span>
            {path && <span className="truncate opacity-80">{path}</span>}
          </div>
        </div>
        {restoredPath && (
          <div className="px-2 py-1.5 text-[11px] text-muted-foreground">
            Restore to: <span className="font-mono text-foreground/80">{restoredPath}</span>
          </div>
        )}
      </div>
    )
  }

  // Bash: show command preview
  if (tn === 'Bash') {
    const command = typeof preview?.command_preview === 'string' ? preview.command_preview : JSON.stringify(preview, null, 2)
    return (
      <div className="mt-2 overflow-hidden rounded-md border border-border/50 bg-muted/5">
        <div className="flex items-center justify-between border-b border-border/50 bg-muted/20 px-2 py-1.5 text-[11px] font-medium text-muted-foreground">
          <div className="flex items-center gap-2">
            <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-amber-600 dark:text-amber-400">
              Bash Command
            </span>
            {preview?.cwd && <span className="opacity-70">cwd: {preview.cwd}</span>}
          </div>
          {preview?.timeout_s && <span className="opacity-70">{preview.timeout_s}s timeout</span>}
        </div>
        <div className="max-h-[200px] overflow-auto">
          <SyntaxHighlighter
            language="bash"
            style={theme === 'dark' ? oneDark : oneLight}
            customStyle={{
              margin: 0,
              background: 'transparent',
              padding: '8px',
              fontSize: '11px',
              lineHeight: '1.5',
            }}
          >
            {command}
          </SyntaxHighlighter>
        </div>
      </div>
    )
  }

  return (
    <pre className="mt-2 max-h-48 overflow-auto rounded bg-muted/25 p-2 text-[11px] font-mono text-foreground/70">
      {typeof preview === 'string' ? preview : JSON.stringify(preview, null, 2)}
    </pre>
  )
}

export function ToolApprovalCard(props: {
  projectId: string
  runId: string
  approvalId: string
  toolName?: string
  preview?: any
  status?: string
  theme: 'light' | 'dark'
  onDone?: () => void
  isInline?: boolean
  isAutoApproved?: boolean
}) {
  const { projectId, runId, approvalId, toolName, preview, status, theme, onDone, isInline, isAutoApproved } = props
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const isApproved = status === 'approved' || status === 'executed'
  const isRejected = status === 'rejected'
  const decided = isApproved || isRejected

  // Color logic based on status
  let borderColor = theme === 'dark' ? 'border-amber-500/20' : 'border-amber-200/60'
  let bgColor = theme === 'dark' ? 'bg-amber-500/5' : 'bg-amber-50/50'
  let textColor = theme === 'dark' ? 'text-amber-400/80' : 'text-amber-800/80'
  let footerBorder = theme === 'dark' ? 'border-amber-500/20' : 'border-amber-200/40'
  let footerBg = theme === 'dark' ? 'bg-amber-500/10' : 'bg-amber-100/30'
  let statusLabel = '需要人工审批'

  if (isApproved) {
    borderColor = theme === 'dark' ? 'border-emerald-500/30' : 'border-emerald-200'
    bgColor = theme === 'dark' ? 'bg-emerald-500/10' : 'bg-emerald-50/50'
    textColor = theme === 'dark' ? 'text-emerald-400' : 'text-emerald-700'
    footerBorder = theme === 'dark' ? 'border-emerald-500/20' : 'border-emerald-200/40'
    footerBg = theme === 'dark' ? 'bg-emerald-500/5' : 'bg-emerald-50/30'
    statusLabel = '操作已批准'
  } else if (isRejected) {
    borderColor = theme === 'dark' ? 'border-red-500/30' : 'border-red-200'
    bgColor = theme === 'dark' ? 'bg-red-500/10' : 'bg-red-50/50'
    textColor = theme === 'dark' ? 'text-red-400' : 'text-red-700'
    footerBorder = theme === 'dark' ? 'border-red-500/20' : 'border-red-200/40'
    footerBg = theme === 'dark' ? 'bg-red-500/5' : 'bg-red-50/30'
    statusLabel = '操作已拒绝'
  }

  return (
    <div className={`${isInline ? '' : 'mt-3'} flex flex-col rounded-lg border ${borderColor} ${bgColor} text-sm transition-colors duration-300`}>
      {/* 头部信息区域 */}
      <div className="flex items-center justify-between gap-3 p-3 pb-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <div className={`text-xs font-bold uppercase tracking-wider ${textColor}`}>{statusLabel}</div>
            {isAutoApproved && (
              <div className="flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[10px] font-bold text-emerald-500 ring-1 ring-inset ring-emerald-500/20">
                <Zap size={10} className="fill-emerald-500/20" />
                TURBO
              </div>
            )}
          </div>
          <div className="mt-1 truncate text-[13px] text-foreground/80 font-medium">
            {toolName || 'Tool'} · {preview?.path ? String(preview.path) : approvalId}
          </div>
        </div>
      </div>

      {/* 内容区域 - 可滚动 */}
      <div className="flex-1 overflow-y-auto px-3 pb-2 max-h-[40vh]">
        <PreviewPanel toolName={toolName} preview={preview} theme={theme} />
        {err ? <div className="mt-2 text-[11px] text-red-500/80">{err}</div> : null}
      </div>

      {/* 按钮区域 - 仅在未决定时显示 */}
      {!decided && (
        <div className={`flex items-center justify-end gap-2 border-t ${footerBorder} ${footerBg} p-3 pt-2`}>
          <button
            type="button"
            disabled={!!busy}
            className="rounded-md bg-amber-600 hover:bg-amber-700 px-3 py-1.5 text-xs font-medium text-white shadow-sm transition-colors disabled:opacity-50"
            onClick={async () => {
              setErr(null)
              setBusy('approve')
              try {
                await api.approveToolCall(projectId, runId, approvalId)
                onDone?.()
              } catch (e: any) {
                const msg = e?.message ? String(e.message) : 'approve_failed'
                setErr(msg)
              } finally {
                setBusy(null)
              }
            }}
          >
            {busy === 'approve' ? '批准中…' : '批准'}
          </button>
          <button
            type="button"
            disabled={!!busy}
            className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 ${
              theme === 'dark'
                ? 'border-amber-500/30 text-amber-400 hover:bg-amber-900/40'
                : 'border-amber-200 bg-white text-amber-700 hover:bg-amber-50 shadow-sm'
            }`}
            onClick={async () => {
              setErr(null)
              setBusy('reject')
              try {
                await api.rejectToolCall(projectId, runId, approvalId)
                onDone?.()
              } catch (e: any) {
                const msg = e?.message ? String(e.message) : 'reject_failed'
                setErr(msg)
              } finally {
                setBusy(null)
              }
            }}
          >
            {busy === 'reject' ? '拒绝中…' : '拒绝'}
          </button>
        </div>
      )}
    </div>
  )
}

