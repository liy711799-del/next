import { memo } from 'react'
import { ChevronsRight, Terminal } from 'lucide-react'

import {
  CrystalTraceSidePanel,
  CrystalHeartbeat,
  type HeartbeatStatus,
  type ToolCallEvidence,
} from '@/components/CrystalTrace'
import { LLMDebugPanel, type LLMInteractionEvent } from '@/components/LLMDebugDrawer'
import { FileViewer } from '@/components/preview/FileViewer'
import type { FileTreeNode } from '@/api/client'
import { DownloadDebugLogButton, FeedbackButton } from '@/components/dock/RightDockIconRail'
import { LLM_DEBUG_TAB_ID, TRACE_TAB_ID, type FileTab } from '@/hooks/useRightDock'

interface RightDockProps {
  toolEvidences: Map<string, ToolCallEvidence>
  traceHeartbeat: HeartbeatStatus
  traceToolCount: number
  /** 流式 log 增高时变化，供 Trace tab 精确更新 */
  traceFingerprint: string
  projectId: string | null
  theme: 'light' | 'dark'
  isDark: boolean
  collapsed: boolean
  fileTabs: FileTab[]
  activeTabId: string
  getFileRevision: (path: string) => number
  onActivateTab: (id: string) => void
  onExpand: () => void
  onCollapse: () => void
  onOpenFile: (path: string) => void
  onSaved?: (path: string) => void
  onDownloadDebugLog?: () => void
  onOpenFeedback?: () => void
  llmInteractions: LLMInteractionEvent[]
  llmInteractionsLoading?: boolean
  fileTree?: FileTreeNode | null
}

function dockPropsEqual(prev: RightDockProps, next: RightDockProps): boolean {
  if (
    prev.projectId !== next.projectId
    || prev.theme !== next.theme
    || prev.isDark !== next.isDark
    || prev.collapsed !== next.collapsed
    || prev.activeTabId !== next.activeTabId
    || prev.fileTabs !== next.fileTabs
    || prev.getFileRevision !== next.getFileRevision
    || prev.onActivateTab !== next.onActivateTab
    || prev.onExpand !== next.onExpand
    || prev.onCollapse !== next.onCollapse
    || prev.onOpenFile !== next.onOpenFile
    || prev.onSaved !== next.onSaved
    || prev.onDownloadDebugLog !== next.onDownloadDebugLog
    || prev.onOpenFeedback !== next.onOpenFeedback
    || prev.llmInteractions !== next.llmInteractions
    || prev.llmInteractionsLoading !== next.llmInteractionsLoading
    || prev.fileTree !== next.fileTree
  ) {
    return false
  }

  if (prev.traceHeartbeat !== next.traceHeartbeat || prev.traceToolCount !== next.traceToolCount) {
    return false
  }

  if (prev.activeTabId === TRACE_TAB_ID) {
    return prev.traceFingerprint === next.traceFingerprint
  }

  if (prev.activeTabId === LLM_DEBUG_TAB_ID) {
    return (
      prev.llmInteractions.length === next.llmInteractions.length
      && prev.llmInteractionsLoading === next.llmInteractionsLoading
    )
  }

  const prevFile = prev.fileTabs.find((t) => t.id === prev.activeTabId)
  const nextFile = next.fileTabs.find((t) => t.id === next.activeTabId)
  if (prevFile?.path !== nextFile?.path) return false
  if (prevFile && prev.getFileRevision(prevFile.path) !== next.getFileRevision(nextFile!.path)) {
    return false
  }

  return true
}

/**
 * 右侧 Inspector Dock —— 统一停靠区（半透明，透出全局背景）。
 * 唯一一处 chrome：dock header 承载「最新执行心跳 + 标题 + 收起」。
 * Live Trace 是固定首 tab；文件预览不展示历史 tab 列表，仅保留当前文件。
 * 折叠态显示竖向书脊栏；点击页面中间（dock 之外）自动收起。
 */
export const RightDock = memo(function RightDock(props: RightDockProps) {
  const {
    toolEvidences, traceHeartbeat, traceToolCount, projectId, theme, isDark, collapsed,
    fileTabs, activeTabId, getFileRevision, onActivateTab, onExpand, onCollapse, onOpenFile, onSaved,
    onDownloadDebugLog,
    onOpenFeedback,
    llmInteractions,
    llmInteractionsLoading = false,
    fileTree = null,
  } = props

  const shell = 'bg-zinc-950/5 dark:bg-zinc-950/20 backdrop-blur-3xl'

  if (collapsed) {
    return (
      <div className={`flex flex-col items-center h-full py-3 gap-2 ${shell}`}>
        <button
          title="Live Trace"
          onClick={() => { onActivateTab(TRACE_TAB_ID); onExpand() }}
          className={`relative flex items-center justify-center w-9 h-9 rounded-xl transition-all ${
            activeTabId === TRACE_TAB_ID
              ? 'bg-emerald-500/15 ring-1 ring-emerald-400/30'
              : isDark ? 'hover:bg-white/[0.05]' : 'hover:bg-black/[0.05]'
          }`}
        >
          <CrystalHeartbeat status={traceHeartbeat} size={9} />
        </button>
        <button
          title="LLM Debug"
          onClick={() => { onActivateTab(LLM_DEBUG_TAB_ID); onExpand() }}
          className={`flex items-center justify-center w-9 h-9 rounded-xl transition-all text-indigo-400 ${
            activeTabId === LLM_DEBUG_TAB_ID
              ? 'bg-indigo-500/15 ring-1 ring-indigo-400/30'
              : isDark ? 'hover:bg-white/[0.05]' : 'hover:bg-black/[0.05]'
          }`}
        >
          <Terminal size={15} />
        </button>
        {onDownloadDebugLog || onOpenFeedback ? (
          <div className="mt-auto flex flex-col items-center gap-2 pt-2">
            {onDownloadDebugLog ? (
              <DownloadDebugLogButton onClick={onDownloadDebugLog} className="h-9 w-9 rounded-xl" />
            ) : null}
            {onOpenFeedback ? (
              <FeedbackButton onClick={onOpenFeedback} className="h-9 w-9 rounded-xl" />
            ) : null}
          </div>
        ) : null}
      </div>
    )
  }

  const activeFile = fileTabs.find((t) => t.id === activeTabId)

  return (
    <div className={`flex h-full flex-col ${shell}`}>
      <div className="shrink-0 flex items-center justify-between gap-2 pl-4 pr-2 py-2">
        <span className={`text-[9px] font-bold uppercase tracking-[0.2em] ${isDark ? 'text-foreground/35' : 'text-foreground/50'}`}>Inspector</span>
        <button
          onClick={onCollapse}
          title="收起面板"
          className="shrink-0 p-1.5 rounded-lg text-muted-foreground/50 hover:text-foreground hover:bg-white/10 transition-colors"
        >
          <ChevronsRight size={16} />
        </button>
      </div>

      <div className={`shrink-0 flex flex-col px-1.5 pb-1.5 gap-0.5 max-h-[38vh] overflow-y-auto custom-scrollbar border-b ${isDark ? 'border-white/5' : 'border-black/5'}`}>
        <button
          onClick={() => onActivateTab(TRACE_TAB_ID)}
          className={`group/tab relative flex items-center gap-2 pl-3 pr-2 py-1.5 rounded-lg cursor-pointer transition-all text-left ${
            activeTabId === TRACE_TAB_ID
              ? 'bg-emerald-500/[0.08] text-foreground'
              : isDark ? 'text-foreground/45 hover:bg-white/[0.03] hover:text-foreground/80' : 'text-foreground/55 hover:bg-black/[0.03]'
          }`}
        >
          <span className={`absolute left-0 top-1/2 -translate-y-1/2 h-4 w-[2px] rounded-full transition-opacity ${activeTabId === TRACE_TAB_ID ? 'opacity-100 bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]' : 'opacity-0'}`} />
          <CrystalHeartbeat status={traceHeartbeat} size={7} />
          <span className="truncate text-[11px] font-semibold tracking-tight flex-1">Live Trace</span>
          <span className={`shrink-0 text-[10px] font-mono ${isDark ? 'text-foreground/30' : 'text-foreground/40'}`}>{traceToolCount}</span>
        </button>

        <button
          type="button"
          onClick={() => onActivateTab(LLM_DEBUG_TAB_ID)}
          className={`group/tab relative flex items-center gap-2 pl-3 pr-2 py-1.5 rounded-lg cursor-pointer transition-all text-left ${
            activeTabId === LLM_DEBUG_TAB_ID
              ? 'bg-indigo-500/[0.08] text-foreground'
              : isDark ? 'text-foreground/45 hover:bg-white/[0.03] hover:text-foreground/80' : 'text-foreground/55 hover:bg-black/[0.03]'
          }`}
        >
          <span className={`absolute left-0 top-1/2 -translate-y-1/2 h-4 w-[2px] rounded-full transition-opacity ${
            activeTabId === LLM_DEBUG_TAB_ID ? 'opacity-100 bg-indigo-400 shadow-[0_0_8px_rgba(99,102,241,0.5)]' : 'opacity-0'
          }`} />
          <Terminal size={13} className="shrink-0 text-indigo-400" />
          <span className="truncate text-[11px] font-semibold tracking-tight flex-1">LLM Debug</span>
          <span className={`shrink-0 text-[10px] font-mono ${isDark ? 'text-foreground/30' : 'text-foreground/40'}`}>
            {llmInteractions.length}
          </span>
        </button>
      </div>

      <div className="flex-1 min-h-0 overflow-hidden">
        {activeTabId === TRACE_TAB_ID ? (
          <CrystalTraceSidePanel toolEvidences={toolEvidences} isDark={isDark} onOpenFile={onOpenFile} />
        ) : activeTabId === LLM_DEBUG_TAB_ID ? (
          <LLMDebugPanel interactions={llmInteractions} loading={llmInteractionsLoading} variant="embedded" />
        ) : activeFile ? (
          <FileViewer
            projectId={projectId}
            path={activeFile.path}
            theme={theme}
            reloadToken={getFileRevision(activeFile.path)}
            onSaved={() => onSaved?.(activeFile.path)}
            fileTree={fileTree}
            onOpenPath={onOpenFile}
          />
        ) : (
          <CrystalTraceSidePanel toolEvidences={toolEvidences} isDark={isDark} onOpenFile={onOpenFile} />
        )}
      </div>
    </div>
  )
}, dockPropsEqual)
