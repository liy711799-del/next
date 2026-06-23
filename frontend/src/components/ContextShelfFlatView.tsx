import { memo, useCallback, useContext, createContext, useEffect, useMemo, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  FileText, ChevronRight, Edit3, Trash2, MoreVertical, Download, Upload, FolderUp, AtSign,
  FileCode, FileJson, Atom, FileImage, FileSpreadsheet, FileType, FileArchive, File,
  Inbox, Beaker, Package, Folder, RotateCcw, RefreshCw,
} from 'lucide-react'
import * as ContextMenu from '@radix-ui/react-context-menu'
import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { api, type FileTreeNode } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { message } from '@/components/message'
import { LabCreateMenu } from '@/components/shelf/LabCreateMenu'
import { ChatClickEvent } from '@/constants/analyticsEvents'
import { usePageAnalytics } from '@/hooks/usePageAnalytics'
import { getFileKind } from '@/utils/fileKind'
import { getWorkspaceFolderDisplayName } from '@/utils/workspaceFolderDisplay'
import {
  LAYER_LABELS,
  WORKSPACE_LAYER_ORDER,
  collectTreeFilePaths,
  countProcessTreeFiles,
  countTreeFiles,
  extractInputRawSubtree,
  extractInputFeishuSubtree,
  INPUT_FEISHU_PATH,
  countInputLayerFiles,
  extractProcessTreeRoots,
  extractProductsSubtree,
  extractArchiveTrashSubtree,
  type FlatFileItem,
  type GroupedWorkspaceView,
  type LayerOpenState,
  type WorkspaceLayerKey,
} from '@/utils/workspaceFileView'

function fileTypeIcon(path: string) {
  const p = path.toLowerCase()
  if (p.endsWith('.md') || p.endsWith('.markdown')) return <FileText size={12} className="text-emerald-400/80" />
  if (p.endsWith('.json') || p.endsWith('.jsonl')) return <FileJson size={12} className="text-amber-400/80" />
  if (['.py', '.js', '.jsx', '.ts', '.tsx', '.sh', '.bash', '.sql', '.yml', '.yaml', '.toml', '.mmd', '.mermaid'].some((e) => p.endsWith(e)))
    return <FileCode size={12} className="text-sky-400/80" />
  if (p.endsWith('.csv') || p.endsWith('.tsv')) return <FileSpreadsheet size={12} className="text-green-400/70" />
  if (['.zip', '.gz', '.tar', '.7z', '.rar'].some((e) => p.endsWith(e))) return <FileArchive size={12} className="text-zinc-400/70" />

  const kind = getFileKind(path)
  switch (kind) {
    case 'image': return <FileImage size={12} className="text-fuchsia-400/80" />
    case 'pdf': return <FileText size={12} className="text-rose-400/80" />
    case 'docx': return <FileType size={12} className="text-blue-400/80" />
    case 'xlsx': return <FileSpreadsheet size={12} className="text-green-400/80" />
    case 'text': return <FileText size={12} className="text-foreground/40" />
    default: return <File size={12} className="text-foreground/30" />
  }
}

const LAYER_ICONS: Record<WorkspaceLayerKey, React.ReactNode> = {
  input: <Inbox size={12} className="text-blue-500" />,
  process: <Beaker size={12} className="text-amber-500" />,
  output: <Package size={12} className="text-emerald-500" />,
  archive: <Trash2 size={12} className="text-red-400/80" />,
}

type ShelfTrackFn = (event: string, params?: Record<string, unknown>) => void
const ShelfAnalyticsContext = createContext<ShelfTrackFn | null>(null)

function useShelfAnalytics(): ShelfTrackFn {
  const track = useContext(ShelfAnalyticsContext)
  return track ?? (() => {})
}

function WorkspaceGroupHeader(props: {
  label: string
  first?: boolean
  large?: boolean
  onRefresh?: () => void
}) {
  const { label, first = false, large = false, onRefresh } = props
  const trackShelf = useShelfAnalytics()
  return (
    <div className={`flex items-center justify-between gap-2 px-2 pb-1 ${first ? 'pt-0' : 'pt-4'}`}>
      <span
        className={`${large ? 'text-[12px]' : 'text-[10px]'} font-semibold tracking-widest text-muted-foreground/45`}
      >
        {label}
      </span>
      {onRefresh ? (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            trackShelf(ChatClickEvent.SHELF_REFRESH)
            onRefresh()
          }}
          className="rounded-md p-1 text-muted-foreground/40 hover:text-foreground/70 hover:bg-white/[0.05] transition-colors"
          title="刷新"
          aria-label="刷新文件树"
        >
          <RefreshCw size={12} />
        </button>
      ) : null}
    </div>
  )
}

const FlatFileRow = memo(function FlatFileRow(props: {
  item: FlatFileItem
  highlightPath?: string | null
  isSelected: boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  readOnly?: boolean
  selectedPaths: Set<string>
  leadingIcon?: React.ReactNode
  onAction?: (action: string, paths: string[]) => void
  archiveMode?: boolean
}) {
  const {
    item, highlightPath, isSelected, onPrimaryClick, onToggleSelect, projectId, onRefresh,
    readOnly, selectedPaths, leadingIcon, onAction, archiveMode = false,
  } = props
  const [isEditing, setIsEditing] = useState(false)
  const [newName, setNewName] = useState(item.displayName)
  const [confirmKind, setConfirmKind] = useState<'delete' | 'restore' | 'permanent' | null>(null)
  const editInputRef = useRef<HTMLInputElement>(null)
  const isHighlight = !!highlightPath && item.path === highlightPath
  const canDrag = !readOnly && !archiveMode && !isEditing
  const trackShelf = useShelfAnalytics()

  const startEditing = useCallback(() => {
    setNewName(item.displayName)
    setIsEditing(true)
  }, [item.displayName])

  useEffect(() => {
    if (isEditing) {
      editInputRef.current?.focus()
      editInputRef.current?.select()
    }
  }, [isEditing])

  useEffect(() => {
    if (!isEditing) setNewName(item.displayName)
  }, [item.displayName, isEditing])

  const handleRename = async () => {
    const baseName = newName.trim().split('/').filter(Boolean).pop() || ''
    if (!projectId || !baseName || baseName === item.displayName) {
      setIsEditing(false)
      setNewName(item.displayName)
      return
    }
    try {
      const parts = item.path.split('/')
      parts.pop()
      const parentPath = parts.join('/')
      await api.moveFile(projectId, item.path, `${parentPath}/${baseName}`)
      trackShelf(ChatClickEvent.SHELF_RENAME_FILE, { path: item.path })
      onRefresh?.()
    } catch (err) {
      console.error('Failed to rename:', err)
    } finally {
      setIsEditing(false)
      setNewName(item.displayName)
    }
  }

  const handleDelete = async () => {
    if (!projectId) return
    trackShelf(ChatClickEvent.SHELF_DELETE_FILE, { path: item.path })
    try {
      await api.deleteFile(projectId, item.path)
      onRefresh?.()
    } catch (err) {
      console.error('Failed to delete:', err)
    }
  }

  const handleRestore = async () => {
    if (!projectId) return
    trackShelf(ChatClickEvent.SHELF_RESTORE_FILE, { path: item.path })
    try {
      await api.restoreArchiveFile(projectId, item.path)
      onRefresh?.()
      message.success(`已还原「${item.displayName}」`)
    } catch (err) {
      console.error('Failed to restore:', err)
      message.error(`还原失败：${item.displayName}`)
    }
  }

  const handlePermanentDelete = async () => {
    if (!projectId) return
    trackShelf(ChatClickEvent.SHELF_PERMANENT_DELETE, { path: item.path })
    try {
      await api.permanentlyDeleteArchiveFile(projectId, item.path)
      onRefresh?.()
      message.success(`已彻底删除「${item.displayName}」`)
    } catch (err) {
      console.error('Failed to permanently delete:', err)
      message.error(`彻底删除失败：${item.displayName}`)
    }
  }

  const handleDownload = async () => {
    if (!projectId) return
    trackShelf(ChatClickEvent.SHELF_DOWNLOAD_FILE, { path: item.path })
    try {
      await api.filesDownload(projectId, item.path)
    } catch (err) {
      console.error('Failed to download:', err)
    }
  }

  const menuItems = archiveMode ? (
    <>
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
        onClick={(e) => { e.stopPropagation(); setConfirmKind('restore') }}
      >
        <RotateCcw size={14} className="opacity-40" />
        还原
      </ContextMenu.Item>
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-red-400/70 outline-none transition-all hover:bg-red-500/10 hover:text-red-400 cursor-pointer"
        onClick={(e) => { e.stopPropagation(); setConfirmKind('permanent') }}
      >
        <Trash2 size={14} className="opacity-40" />
        彻底删除
      </ContextMenu.Item>
    </>
  ) : (
    <>
      {!readOnly && (
        <ContextMenu.Item
          className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
          onClick={(e) => { e.stopPropagation(); startEditing() }}
        >
          <Edit3 size={14} className="opacity-40" />
          Rename
        </ContextMenu.Item>
      )}
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
        onClick={(e) => { e.stopPropagation(); trackShelf(ChatClickEvent.SHELF_ADD_TO_CONTEXT, { path: item.path }); onAction?.('addToContext', [item.path]) }}
      >
        <AtSign size={14} className="opacity-40" />
        引用
      </ContextMenu.Item>
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
        onClick={(e) => { e.stopPropagation(); void handleDownload() }}
      >
        <Download size={14} className="opacity-40" />
        Download
      </ContextMenu.Item>
      {!readOnly && (
        <>
          <ContextMenu.Separator className="my-1 h-px bg-white/5 mx-2" />
          <ContextMenu.Item
            className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-red-400/70 outline-none transition-all hover:bg-red-500/10 hover:text-red-400 cursor-pointer"
            onClick={(e) => { e.stopPropagation(); setConfirmKind('delete') }}
          >
            <Trash2 size={14} className="opacity-40" />
            Move to Archive
          </ContextMenu.Item>
        </>
      )}
    </>
  )

  return (
    <>
      <ContextMenu.Root>
        <ContextMenu.Trigger>
        <div
          className={`
            group relative flex items-center gap-2 px-2 py-1 rounded-xl transition-all duration-500 cursor-pointer hover:translate-x-px
            ${isHighlight ? 'bg-emerald-500/[0.06] text-emerald-400' : 'text-foreground/50 hover:text-foreground hover:bg-white/[0.03]'}
            ${isSelected ? 'bg-white/[0.04]' : ''}
          `}
          draggable={canDrag}
          onDragStart={canDrag ? (e: React.DragEvent<HTMLDivElement>) => {
            if (!e.dataTransfer) return
            const selected = Array.from(selectedPaths).filter((p) => p.startsWith('/'))
            const dragPaths = isSelected && selected.length > 1 ? selected : [item.path]
            e.dataTransfer.setData('text/plain', item.path)
            e.dataTransfer.setData('application/x-atoms-paths', JSON.stringify(dragPaths))
            e.dataTransfer.effectAllowed = 'copyMove'
          } : undefined}
          onClick={(e) => onPrimaryClick(e, item.path)}
          title={item.path}
        >
          <span
            aria-hidden
            className={`absolute -left-2 top-1/2 -translate-y-1/2 h-6 w-[2px] rounded-full transition-opacity duration-500 ${
              isSelected
                ? 'opacity-100 bg-gradient-to-b from-emerald-300/0 via-emerald-300/80 to-emerald-300/0 shadow-[0_0_10px_rgba(52,211,153,0.35)]'
                : 'opacity-0 group-hover:opacity-30 bg-gradient-to-b from-transparent via-white/20 to-transparent'
            }`}
          />
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); onToggleSelect(item.path) }}
            className="absolute -left-2 top-1/2 -translate-y-1/2 w-4 h-6 flex items-center justify-center opacity-40 hover:opacity-100 transition-opacity"
            aria-label="Toggle selection"
          >
            <span
              className={`block w-1 h-1 rounded-full transition-all duration-500 ${
                isSelected
                  ? 'bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.75)] scale-125'
                  : 'bg-foreground/10 group-hover:bg-foreground/30'
              }`}
            />
          </button>
          <div className="flex-shrink-0 flex items-center justify-center w-3.5 h-4 opacity-80">
            {leadingIcon ?? fileTypeIcon(item.path)}
          </div>
          <div className="flex-1 min-w-0 overflow-hidden">
            {isEditing ? (
              <input
                ref={editInputRef}
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                onBlur={() => void handleRename()}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') void handleRename()
                  if (e.key === 'Escape') { setIsEditing(false); setNewName(item.displayName) }
                }}
                onClick={(e) => e.stopPropagation()}
                onMouseDown={(e) => e.stopPropagation()}
                onDragStart={(e) => e.preventDefault()}
                draggable={false}
                className="w-full bg-white/5 border border-emerald-500/30 rounded-md px-1.5 py-0.5 text-[12px] outline-none"
              />
            ) : (
              <div className="flex items-baseline gap-1.5 min-w-0">
                <span className={`truncate text-[12px] tracking-tight font-medium ${isSelected ? 'text-foreground font-semibold' : ''}`}>
                  {item.displayName}
                </span>
                {item.subtitle && (
                  <span className="flex-shrink-0 text-[10px] text-muted-foreground/40 truncate max-w-[40%]">
                    {item.subtitle}
                  </span>
                )}
              </div>
            )}
          </div>
          {!isEditing && (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger asChild>
                <div
                  onClick={(e) => e.stopPropagation()}
                  className="flex-shrink-0 opacity-0 group-hover:opacity-40 transition-opacity p-1 hover:bg-white/[0.05] rounded-full"
                  aria-label="更多操作"
                  role="button"
                  tabIndex={0}
                >
                  <MoreVertical size={12} className="text-foreground/30" />
                </div>
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl"
                  sideOffset={5}
                  align="end"
                >
                  {archiveMode ? (
                    <>
                      <DropdownMenu.Item
                        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                        onClick={(e) => { e.stopPropagation(); setConfirmKind('restore') }}
                      >
                        <RotateCcw size={14} className="opacity-40" />
                        还原
                      </DropdownMenu.Item>
                      <DropdownMenu.Item
                        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-red-400/70 outline-none hover:bg-red-500/10 cursor-pointer"
                        onClick={(e) => { e.stopPropagation(); setConfirmKind('permanent') }}
                      >
                        <Trash2 size={14} className="opacity-40" />
                        彻底删除
                      </DropdownMenu.Item>
                    </>
                  ) : (
                    <>
                  {!readOnly && (
                    <DropdownMenu.Item
                      className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                      onClick={(e) => { e.stopPropagation(); startEditing() }}
                    >
                      <Edit3 size={14} className="opacity-40" />
                      Rename
                    </DropdownMenu.Item>
                  )}
                  <DropdownMenu.Item
                    className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                    onClick={(e) => { e.stopPropagation(); trackShelf(ChatClickEvent.SHELF_ADD_TO_CONTEXT, { path: item.path }); onAction?.('addToContext', [item.path]) }}
                  >
                    <AtSign size={14} className="opacity-40" />
                    引用
                  </DropdownMenu.Item>
                  <DropdownMenu.Item
                    className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                    onClick={(e) => { e.stopPropagation(); void handleDownload() }}
                  >
                    <Download size={14} className="opacity-40" />
                    Download
                  </DropdownMenu.Item>
                  {!readOnly && (
                    <>
                      <DropdownMenu.Separator className="my-1 h-px bg-white/5 mx-2" />
                      <DropdownMenu.Item
                        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-red-400/70 outline-none hover:bg-red-500/10 cursor-pointer"
                        onClick={(e) => { e.stopPropagation(); setConfirmKind('delete') }}
                      >
                        <Trash2 size={14} className="opacity-40" />
                        Move to Archive
                      </DropdownMenu.Item>
                    </>
                  )}
                    </>
                  )}
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          )}
        </div>
        </ContextMenu.Trigger>
        <ContextMenu.Portal>
          <ContextMenu.Content className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl">
            {menuItems}
          </ContextMenu.Content>
        </ContextMenu.Portal>
      </ContextMenu.Root>
      <ConfirmDialog
        open={confirmKind !== null}
        title={
            confirmKind === 'delete'
              ? '移动到回收站'
              : confirmKind === 'restore'
                ? '还原文件'
                : '彻底删除'
          }
          description={
            confirmKind === 'delete'
              ? `确认将 "${item.displayName}" 移动到回收站？`
              : confirmKind === 'restore'
                ? `确认将 "${item.displayName}" 还原到原位置？`
                : `确认彻底删除 "${item.displayName}"？此操作无法撤销。`
          }
          confirmLabel={
            confirmKind === 'delete'
              ? '移动到回收站'
              : confirmKind === 'restore'
                ? '还原'
                : '彻底删除'
          }
          cancelLabel="取消"
          variant={confirmKind === 'restore' ? 'default' : 'danger'}
          onConfirm={() => {
            if (confirmKind === 'delete') void handleDelete()
            else if (confirmKind === 'restore') void handleRestore()
            else void handlePermanentDelete()
          }}
          onCancel={() => setConfirmKind(null)}
      />
    </>
  )
})

const SelectableFolderRow = memo(function SelectableFolderRow(props: {
  node: FileTreeNode
  depth: number
  open: boolean
  onToggleOpen: () => void
  isSelected: boolean
  highlightPath?: string | null
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  folderIconClassName: string
  filePaths: string[]
  suffix?: React.ReactNode
  onAction?: (action: string, paths: string[]) => void
}) {
  const {
    node, depth, open, onToggleOpen, isSelected, highlightPath,
    onPrimaryClick, onToggleSelect, projectId, folderIconClassName, filePaths, suffix, onAction,
  } = props
  const isHighlight = !!highlightPath && highlightPath.startsWith(
    node.path === '/' ? '/' : `${node.path}/`,
  )
  const trackShelf = useShelfAnalytics()

  const handleDownload = async () => {
    if (!projectId || filePaths.length === 0) return
    trackShelf(ChatClickEvent.SHELF_DOWNLOAD_FILE, { path: node.path, fileCount: filePaths.length })
    try {
      for (const p of filePaths) {
        await api.filesDownload(projectId, p)
      }
    } catch (err) {
      console.error('Failed to download folder:', err)
    }
  }

  const handleReference = () => {
    trackShelf(ChatClickEvent.SHELF_ADD_TO_CONTEXT, { path: node.path })
    onAction?.('addToContext', [node.path])
  }

  const menuItems = (
    <>
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
        onClick={(e) => { e.stopPropagation(); handleReference() }}
      >
        <AtSign size={14} className="opacity-40" />
        引用
      </ContextMenu.Item>
      <ContextMenu.Item
        className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
        onClick={(e) => { e.stopPropagation(); void handleDownload() }}
      >
        <Download size={14} className="opacity-40" />
        Download
      </ContextMenu.Item>
    </>
  )

  return (
    <ContextMenu.Root>
      <ContextMenu.Trigger>
        <div
          className={`
            group relative flex items-center gap-1.5 px-2 py-1 rounded-xl transition-all duration-500 cursor-pointer hover:translate-x-px
            ${isHighlight ? 'bg-emerald-500/[0.06] text-emerald-400' : 'text-foreground/50 hover:text-foreground hover:bg-white/[0.03]'}
            ${isSelected ? 'bg-white/[0.04]' : ''}
          `}
          style={{ paddingLeft: 8 + depth * 12 }}
          onClick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey) {
              onPrimaryClick(e, node.path)
              return
            }
            onToggleOpen()
          }}
          title={node.path}
        >
          <span
            aria-hidden
            className={`absolute -left-2 top-1/2 -translate-y-1/2 h-6 w-[2px] rounded-full transition-opacity duration-500 ${
              isSelected
                ? 'opacity-100 bg-gradient-to-b from-emerald-300/0 via-emerald-300/80 to-emerald-300/0 shadow-[0_0_10px_rgba(52,211,153,0.35)]'
                : 'opacity-0 group-hover:opacity-30 bg-gradient-to-b from-transparent via-white/20 to-transparent'
            }`}
          />
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); onToggleSelect(node.path) }}
            className="absolute -left-2 top-1/2 -translate-y-1/2 w-4 h-6 flex items-center justify-center opacity-40 hover:opacity-100 transition-opacity"
            aria-label="Toggle selection"
          >
            <span
              className={`block w-1 h-1 rounded-full transition-all duration-500 ${
                isSelected
                  ? 'bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.75)] scale-125'
                  : 'bg-foreground/10 group-hover:bg-foreground/30'
              }`}
            />
          </button>
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); onToggleOpen() }}
            className="flex-shrink-0 p-0.5"
            aria-label={open ? 'Collapse folder' : 'Expand folder'}
          >
            <div className={`transition-transform duration-300 ${open ? 'rotate-90' : ''}`}>
              <ChevronRight size={12} className="text-muted-foreground/40" />
            </div>
          </button>
          <Folder size={12} className={`flex-shrink-0 ${folderIconClassName}`} />
          <span className={`min-w-0 flex-1 truncate text-[12px] font-medium tracking-tight ${isSelected ? 'text-foreground font-semibold' : ''}`}>
            {getWorkspaceFolderDisplayName(node.path, node.name)}
          </span>
          {suffix}
          <DropdownMenu.Root>
            <DropdownMenu.Trigger asChild>
              <div
                onClick={(e) => e.stopPropagation()}
                className="flex-shrink-0 opacity-0 group-hover:opacity-40 transition-opacity p-1 hover:bg-white/[0.05] rounded-full"
                aria-label="更多操作"
                role="button"
                tabIndex={0}
              >
                <MoreVertical size={12} className="text-foreground/30" />
              </div>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content
                className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl"
                sideOffset={5}
                align="end"
              >
                <DropdownMenu.Item
                  className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                  onClick={(e) => { e.stopPropagation(); handleReference() }}
                >
                  <AtSign size={14} className="opacity-40" />
                  引用
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                  onClick={(e) => { e.stopPropagation(); void handleDownload() }}
                >
                  <Download size={14} className="opacity-40" />
                  Download
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </div>
      </ContextMenu.Trigger>
      <ContextMenu.Portal>
        <ContextMenu.Content className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl">
          {menuItems}
        </ContextMenu.Content>
      </ContextMenu.Portal>
    </ContextMenu.Root>
  )
})

const WorkspaceFolderRow = memo(function WorkspaceFolderRow(props: {
  node: FileTreeNode
  depth: number
  open: boolean
  onToggleOpen: () => void
  projectId: string | null
  onRefresh?: () => void
  readOnly?: boolean
  folderIconClassName: string
  highlightPath?: string | null
}) {
  const {
    node, depth, open, onToggleOpen, projectId, onRefresh,
    readOnly = false, folderIconClassName, highlightPath,
  } = props
  const [isEditing, setIsEditing] = useState(false)
  const [newName, setNewName] = useState(node.name)
  const editInputRef = useRef<HTMLInputElement>(null)
  const isHighlight = !!highlightPath && highlightPath.startsWith(
    node.path === '/' ? '/' : `${node.path}/`,
  )
  const trackShelf = useShelfAnalytics()

  const startEditing = useCallback(() => {
    setNewName(node.name)
    setIsEditing(true)
  }, [node.name])

  useEffect(() => {
    if (isEditing) {
      editInputRef.current?.focus()
      editInputRef.current?.select()
    }
  }, [isEditing])

  useEffect(() => {
    if (!isEditing) setNewName(node.name)
  }, [node.name, isEditing])

  const handleRename = async () => {
    const baseName = newName.trim().split('/').filter(Boolean).pop() || ''
    if (!projectId || !baseName || baseName === node.name) {
      setIsEditing(false)
      setNewName(node.name)
      return
    }
    try {
      const parts = node.path.split('/')
      parts.pop()
      const parentPath = parts.join('/')
      await api.moveFile(projectId, node.path, `${parentPath}/${baseName}`)
      trackShelf(ChatClickEvent.SHELF_RENAME_FILE, { path: node.path })
      onRefresh?.()
    } catch (err) {
      console.error('Failed to rename folder:', err)
    } finally {
      setIsEditing(false)
      setNewName(node.name)
    }
  }

  const renameMenuItem = !readOnly ? (
    <ContextMenu.Item
      className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
      onClick={(e) => { e.stopPropagation(); startEditing() }}
    >
      <Edit3 size={14} className="opacity-40" />
      Rename
    </ContextMenu.Item>
  ) : null

  return (
    <ContextMenu.Root>
      <ContextMenu.Trigger>
        <div
          className={`
            group relative flex items-center gap-2 rounded-xl px-2 py-1 transition-colors cursor-pointer
            ${isHighlight ? 'bg-emerald-500/[0.06] text-emerald-400' : 'text-foreground/50 hover:text-foreground hover:bg-white/[0.03]'}
          `}
          style={{ paddingLeft: 8 + depth * 12 }}
          onClick={() => {
            if (isEditing) return
            onToggleOpen()
          }}
          title={node.path}
        >
          <button
            type="button"
            onClick={(e) => { e.stopPropagation(); onToggleOpen() }}
            className="flex-shrink-0 p-0.5"
            aria-label={open ? 'Collapse folder' : 'Expand folder'}
          >
            <div className={`transition-transform duration-300 ${open ? 'rotate-90' : ''}`}>
              <ChevronRight size={12} className="text-muted-foreground/40" />
            </div>
          </button>
          <Folder size={12} className={`flex-shrink-0 ${folderIconClassName}`} />
          {isEditing ? (
            <input
              ref={editInputRef}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onBlur={() => { void handleRename() }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') { e.preventDefault(); void handleRename() }
                if (e.key === 'Escape') { setIsEditing(false); setNewName(node.name) }
              }}
              onClick={(e) => e.stopPropagation()}
              onMouseDown={(e) => e.stopPropagation()}
              className="min-w-0 flex-1 bg-white/5 border border-emerald-500/30 rounded-md px-1.5 py-0.5 text-[12px] outline-none"
            />
          ) : (
            <span className="min-w-0 flex-1 truncate text-[12px] font-medium tracking-tight">{node.name}</span>
          )}
          {!readOnly && !isEditing ? (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger asChild>
                <div
                  onClick={(e) => e.stopPropagation()}
                  className="flex-shrink-0 opacity-0 group-hover:opacity-40 transition-opacity p-1 hover:bg-white/[0.05] rounded-full"
                >
                  <MoreVertical size={12} className="text-foreground/30" />
                </div>
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl"
                  sideOffset={5}
                  align="end"
                >
                  <DropdownMenu.Item
                    className="flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-foreground/70 outline-none hover:bg-white/5 cursor-pointer"
                    onClick={(e) => { e.stopPropagation(); startEditing() }}
                  >
                    <Edit3 size={14} className="opacity-40" />
                    Rename
                  </DropdownMenu.Item>
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          ) : null}
        </div>
      </ContextMenu.Trigger>
      {!readOnly ? (
        <ContextMenu.Portal>
          <ContextMenu.Content className="z-[100] min-w-[180px] glass-morphism overflow-hidden rounded-2xl border border-white/5 bg-zinc-950/80 p-1.5 shadow-2xl backdrop-blur-3xl">
            {renameMenuItem}
          </ContextMenu.Content>
        </ContextMenu.Portal>
      ) : null}
    </ContextMenu.Root>
  )
})

const WorkspaceFileTreeNode = memo(function WorkspaceFileTreeNode(props: {
  node: FileTreeNode
  depth: number
  fileLayer: WorkspaceLayerKey
  readOnly: boolean
  highlightPath?: string | null
  selectedPaths: Set<string>
  isPathSelected: (path: string) => boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  selectedPathsForDrag: Set<string>
  folderIconClassName?: string
  foldersDefaultExpanded?: boolean
  folderSelectionEnabled?: boolean
  folderActionsEnabled?: boolean
  onAction?: (action: string, paths: string[]) => void
  archiveMode?: boolean
}) {
  const {
    node, depth, fileLayer, readOnly, highlightPath, selectedPaths, isPathSelected,
    onPrimaryClick, onToggleSelect, projectId, onRefresh, selectedPathsForDrag,
    folderIconClassName = 'text-blue-400/70',
    foldersDefaultExpanded = true,
    folderSelectionEnabled = false,
    folderActionsEnabled = false,
    onAction,
    archiveMode = false,
  } = props
  const isDir = node.type === 'dir'
  const [open, setOpen] = useState(() => (foldersDefaultExpanded ? depth < 1 : false))
  const dirFilePaths = useMemo(
    () => (isDir ? collectTreeFilePaths(node) : []),
    [isDir, node],
  )

  useEffect(() => {
    if (!highlightPath || !isDir) return
    const prefix = node.path === '/' ? '/' : `${node.path}/`
    if (highlightPath.startsWith(prefix)) setOpen(true)
  }, [highlightPath, isDir, node.path])

  if (!isDir) {
    const item: FlatFileItem = {
      layer: fileLayer === 'archive' ? 'hidden' : fileLayer,
      displayName: node.name,
      path: node.path,
    }
    return (
      <div style={{ paddingLeft: depth * 12 }}>
        <FlatFileRow
          item={item}
          highlightPath={highlightPath}
          isSelected={isPathSelected(node.path)}
          onPrimaryClick={onPrimaryClick}
          onToggleSelect={onToggleSelect}
          projectId={projectId}
          onRefresh={onRefresh}
          readOnly={readOnly || archiveMode}
          selectedPaths={selectedPathsForDrag}
          onAction={onAction}
          archiveMode={archiveMode}
        />
      </div>
    )
  }

  const children = node.children ?? []

  return (
    <div>
      {folderSelectionEnabled ? (
        <SelectableFolderRow
          node={node}
          depth={depth}
          open={open}
          onToggleOpen={() => setOpen((v) => !v)}
          isSelected={isPathSelected(node.path)}
          highlightPath={highlightPath}
          onPrimaryClick={onPrimaryClick}
          onToggleSelect={onToggleSelect}
          projectId={projectId}
          folderIconClassName={folderIconClassName}
          filePaths={dirFilePaths}
          onAction={onAction}
        />
      ) : folderActionsEnabled ? (
        <WorkspaceFolderRow
          node={node}
          depth={depth}
          open={open}
          onToggleOpen={() => setOpen((v) => !v)}
          projectId={projectId}
          onRefresh={onRefresh}
          readOnly={readOnly}
          folderIconClassName={folderIconClassName}
          highlightPath={highlightPath}
        />
      ) : (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="flex w-full items-center gap-2 rounded-xl px-2 py-1 text-left text-foreground/50 hover:text-foreground hover:bg-white/[0.03] transition-colors"
          style={{ paddingLeft: 8 + depth * 12 }}
          title={node.path}
        >
          <div className={`flex-shrink-0 transition-transform duration-300 ${open ? 'rotate-90' : ''}`}>
            <ChevronRight size={12} className="text-muted-foreground/40" />
          </div>
          <Folder size={12} className={`flex-shrink-0 ${folderIconClassName}`} />
          <span className="min-w-0 flex-1 truncate text-[12px] font-medium tracking-tight">
            {getWorkspaceFolderDisplayName(node.path, node.name)}
          </span>
        </button>
      )}
      {open && children.length > 0 ? (
        <div className="space-y-0.5">
          {children.map((child) => (
            <WorkspaceFileTreeNode
              key={child.path}
              node={child}
              depth={depth + 1}
              fileLayer={fileLayer}
              readOnly={readOnly}
              highlightPath={highlightPath}
              selectedPaths={selectedPaths}
              isPathSelected={isPathSelected}
              onPrimaryClick={onPrimaryClick}
              onToggleSelect={onToggleSelect}
              projectId={projectId}
              onRefresh={onRefresh}
              selectedPathsForDrag={selectedPathsForDrag}
              folderIconClassName={folderIconClassName}
              foldersDefaultExpanded={foldersDefaultExpanded}
              folderSelectionEnabled={folderSelectionEnabled}
              folderActionsEnabled={folderActionsEnabled}
              onAction={onAction}
              archiveMode={archiveMode}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
})

const WorkspaceFileTreeView = memo(function WorkspaceFileTreeView(props: {
  nodes: FileTreeNode[]
  fileLayer: WorkspaceLayerKey
  readOnly: boolean
  emptyMessage: string
  highlightPath?: string | null
  selectedPaths: Set<string>
  isPathSelected: (path: string) => boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  folderIconClassName?: string
  foldersDefaultExpanded?: boolean
  folderSelectionEnabled?: boolean
  folderActionsEnabled?: boolean
  onAction?: (action: string, paths: string[]) => void
  archiveMode?: boolean
}) {
  const {
    nodes, fileLayer, readOnly, emptyMessage, highlightPath, selectedPaths, isPathSelected,
    onPrimaryClick, onToggleSelect, projectId, onRefresh, folderIconClassName,
    foldersDefaultExpanded = true,
    folderSelectionEnabled = false,
    folderActionsEnabled = false,
    onAction,
    archiveMode = false,
  } = props

  if (nodes.length === 0) {
    if (!emptyMessage) return null
    return (
      <div className="px-2 py-2 text-[10px] text-muted-foreground/30 uppercase tracking-widest">
        {emptyMessage}
      </div>
    )
  }

  return (
    <div className="space-y-0.5">
      {nodes.map((node) => (
        <WorkspaceFileTreeNode
          key={node.path}
          node={node}
          depth={0}
          fileLayer={fileLayer}
          readOnly={readOnly}
          highlightPath={highlightPath}
          selectedPaths={selectedPaths}
          isPathSelected={isPathSelected}
          onPrimaryClick={onPrimaryClick}
          onToggleSelect={onToggleSelect}
          projectId={projectId}
          onRefresh={onRefresh}
          selectedPathsForDrag={selectedPaths}
          folderIconClassName={folderIconClassName}
          foldersDefaultExpanded={foldersDefaultExpanded}
          folderSelectionEnabled={folderSelectionEnabled}
          folderActionsEnabled={folderActionsEnabled}
          onAction={onAction}
          archiveMode={archiveMode}
        />
      ))}
    </div>
  )
})

const InputFeishuGroup = memo(function InputFeishuGroup(props: {
  feishuTree: FileTreeNode | null
  highlightPath?: string | null
  selectedPaths: Set<string>
  isPathSelected: (path: string) => boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  onAction?: (action: string, paths: string[]) => void
}) {
  const {
    feishuTree, highlightPath, selectedPaths, isPathSelected,
    onPrimaryClick, onToggleSelect, projectId, onRefresh, onAction,
  } = props
  const [open, setOpen] = useState(true)
  const folderNode = useMemo((): FileTreeNode => ({
    path: feishuTree?.path ?? INPUT_FEISHU_PATH,
    name: '飞书文档',
    type: 'dir',
    children: feishuTree?.children ?? [],
  }), [feishuTree])
  const dirFilePaths = useMemo(() => collectTreeFilePaths(folderNode), [folderNode])
  const itemCount = countTreeFiles(feishuTree)

  if (itemCount === 0) return null

  return (
    <div>
      <SelectableFolderRow
        node={folderNode}
        depth={0}
        open={open}
        onToggleOpen={() => setOpen((v) => !v)}
        isSelected={isPathSelected(folderNode.path)}
        highlightPath={highlightPath}
        onPrimaryClick={onPrimaryClick}
        onToggleSelect={onToggleSelect}
        projectId={projectId}
        folderIconClassName="text-sky-400/70"
        filePaths={dirFilePaths}
        onAction={onAction}
        suffix={
          <span className="ml-auto text-[10px] text-muted-foreground/30 tabular-nums">{itemCount}</span>
        }
      />
      {open && (folderNode.children?.length ?? 0) > 0 ? (
        <div className="space-y-0.5 pl-3">
          <WorkspaceFileTreeView
            nodes={folderNode.children ?? []}
            fileLayer="input"
            readOnly
            emptyMessage="暂无飞书文档"
            highlightPath={highlightPath}
            selectedPaths={selectedPaths}
            isPathSelected={isPathSelected}
            onPrimaryClick={onPrimaryClick}
            onToggleSelect={onToggleSelect}
            projectId={projectId}
            onRefresh={onRefresh}
            folderIconClassName="text-sky-400/70"
            foldersDefaultExpanded={false}
            onAction={onAction}
          />
        </div>
      ) : null}
    </div>
  )
})

const WorkspaceLayerSection = memo(function WorkspaceLayerSection(props: {
  layer: WorkspaceLayerKey
  inputRawTree?: FileTreeNode | null
  inputFeishuTree?: FileTreeNode | null
  processTreeRoots?: FileTreeNode[]
  productsSubtree?: FileTreeNode | null
  archiveTrashSubtree?: FileTreeNode | null
  isOpen: boolean
  onToggle: () => void
  highlightPath?: string | null
  selectedPaths: Set<string>
  isPathSelected: (path: string) => boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  readOnly?: boolean
  onUploadFiles?: () => void
  onUploadFolder?: () => void
  onAction?: (action: string, paths: string[]) => void
}) {
  const {
    layer, inputRawTree, inputFeishuTree, processTreeRoots, productsSubtree, archiveTrashSubtree,
    isOpen, onToggle, highlightPath, selectedPaths,
    isPathSelected,
    onPrimaryClick, onToggleSelect, projectId, onRefresh, readOnly,
    onUploadFiles, onUploadFolder, onAction,
  } = props
  const trackShelf = useShelfAnalytics()
  const labels = LAYER_LABELS[layer]
  const itemCount = layer === 'input'
    ? countInputLayerFiles(inputRawTree ?? null, inputFeishuTree ?? null)
    : layer === 'process'
      ? countProcessTreeFiles(processTreeRoots ?? [])
      : layer === 'output'
        ? countTreeFiles(productsSubtree ?? null)
        : layer === 'archive'
          ? countTreeFiles(archiveTrashSubtree ?? null)
          : 0
  const inputRawEmptyMessage = layer === 'input'
    && countInputLayerFiles(inputRawTree ?? null, inputFeishuTree ?? null) === 0
    ? '上传文件至项目资料'
    : ''

  return (
    <div className="mb-2">
      <div className="group/layer flex w-full items-center gap-1 rounded-lg hover:bg-white/[0.03] transition-colors">
        <button
          type="button"
          onClick={onToggle}
          className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left"
        >
          <div className={`transition-transform duration-300 ${isOpen ? 'rotate-90' : ''}`}>
            <ChevronRight size={12} className="text-muted-foreground/40" />
          </div>
          <div className="flex-shrink-0">{LAYER_ICONS[layer]}</div>
          <span className="text-[11px] font-bold tracking-wide text-foreground/80">{labels.zh}</span>
          {layer !== 'input' ? (
            <span className="ml-auto text-[10px] text-muted-foreground/30 tabular-nums">{itemCount}</span>
          ) : null}
        </button>
        {layer === 'input' && (
          <div className="flex shrink-0 items-center gap-0.5 pr-1">
            <div className="flex items-center gap-0.5 opacity-40 group-hover/layer:opacity-100 transition-opacity">
              <LabCreateMenu
                projectId={projectId}
                onRefresh={onRefresh}
                buttonClassName="rounded-md p-1"
              />
              {(onUploadFiles || onUploadFolder) ? (
                <DropdownMenu.Root>
                  <DropdownMenu.Trigger asChild>
                    <button
                      type="button"
                      className="rounded-md p-1 hover:bg-white/[0.05] outline-none focus:outline-none"
                      onClick={(e) => e.stopPropagation()}
                      title="上传"
                      aria-label="上传"
                    >
                      <Upload size={12} />
                    </button>
                  </DropdownMenu.Trigger>
                  <DropdownMenu.Portal>
                    <DropdownMenu.Content
                      className="z-[100] min-w-[140px] glass-morphism overflow-hidden rounded-xl border border-white/5 bg-zinc-950/80 p-1 shadow-2xl backdrop-blur-3xl"
                      sideOffset={5}
                      align="end"
                      onCloseAutoFocus={(e) => e.preventDefault()}
                    >
                      {onUploadFiles ? (
                        <DropdownMenu.Item
                          className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
                          onClick={(e) => {
                            e.stopPropagation()
                            trackShelf(ChatClickEvent.SHELF_UPLOAD_FILES)
                            onUploadFiles()
                          }}
                        >
                          <FileText size={13} className="opacity-50" />
                          Upload Files
                        </DropdownMenu.Item>
                      ) : null}
                      {onUploadFolder ? (
                        <DropdownMenu.Item
                          className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
                          onClick={(e) => {
                            e.stopPropagation()
                            trackShelf(ChatClickEvent.SHELF_UPLOAD_FOLDER)
                            onUploadFolder()
                          }}
                        >
                          <FolderUp size={13} className="opacity-50" />
                          Upload Folder
                        </DropdownMenu.Item>
                      ) : null}
                    </DropdownMenu.Content>
                  </DropdownMenu.Portal>
                </DropdownMenu.Root>
              ) : null}
            </div>
            <span className="text-[10px] text-muted-foreground/30 tabular-nums">{itemCount}</span>
          </div>
        )}
      </div>
      <AnimatePresence initial={false}>
        {isOpen ? (
          <motion.div
            key="layer-body"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <div className="ml-2 pl-2 mt-0.5 space-y-0.5">
              {layer === 'input' ? (
                <>
                  <InputFeishuGroup
                    feishuTree={inputFeishuTree ?? null}
                    highlightPath={highlightPath}
                    selectedPaths={selectedPaths}
                    isPathSelected={isPathSelected}
                    onPrimaryClick={onPrimaryClick}
                    onToggleSelect={onToggleSelect}
                    projectId={projectId}
                    onRefresh={onRefresh}
                    onAction={onAction}
                  />
                  <WorkspaceFileTreeView
                    nodes={inputRawTree?.children ?? []}
                    fileLayer="input"
                    readOnly={readOnly ?? false}
                    emptyMessage={inputRawEmptyMessage}
                    highlightPath={highlightPath}
                    selectedPaths={selectedPaths}
                    isPathSelected={isPathSelected}
                    onPrimaryClick={onPrimaryClick}
                    onToggleSelect={onToggleSelect}
                    projectId={projectId}
                    onRefresh={onRefresh}
                    folderSelectionEnabled
                    onAction={onAction}
                  />
                </>
              ) : layer === 'process' ? (
                <WorkspaceFileTreeView
                  nodes={processTreeRoots ?? []}
                  fileLayer="process"
                  readOnly={readOnly ?? false}
                  emptyMessage="暂无文件"
                  highlightPath={highlightPath}
                  selectedPaths={selectedPaths}
                  isPathSelected={isPathSelected}
                  onPrimaryClick={onPrimaryClick}
                  onToggleSelect={onToggleSelect}
                  projectId={projectId}
                  onRefresh={onRefresh}
                  folderIconClassName="text-amber-400/70"
                  foldersDefaultExpanded={false}
                  onAction={onAction}
                />
              ) : layer === 'archive' ? (
                <WorkspaceFileTreeView
                  nodes={archiveTrashSubtree?.children ?? []}
                  fileLayer="archive"
                  readOnly
                  archiveMode
                  emptyMessage="回收站为空"
                  highlightPath={highlightPath}
                  selectedPaths={selectedPaths}
                  isPathSelected={isPathSelected}
                  onPrimaryClick={onPrimaryClick}
                  onToggleSelect={onToggleSelect}
                  projectId={projectId}
                  onRefresh={onRefresh}
                  folderIconClassName="text-red-400/50"
                  foldersDefaultExpanded={false}
                  onAction={onAction}
                />
              ) : (
                <WorkspaceFileTreeView
                  nodes={productsSubtree?.children ?? []}
                  fileLayer="output"
                  readOnly={readOnly ?? false}
                  emptyMessage="暂无文件"
                  highlightPath={highlightPath}
                  selectedPaths={selectedPaths}
                  isPathSelected={isPathSelected}
                  onPrimaryClick={onPrimaryClick}
                  onToggleSelect={onToggleSelect}
                  projectId={projectId}
                  onRefresh={onRefresh}
                  folderIconClassName="text-emerald-400/70"
                  foldersDefaultExpanded={false}
                  onAction={onAction}
                />
              )}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  )
})

export const WorkspaceFilesPanel = memo(function WorkspaceFilesPanel(props: {
  tree: FileTreeNode | null
  view: GroupedWorkspaceView
  layerOpen: LayerOpenState
  setLayerOpen: (layer: keyof LayerOpenState, open: boolean) => void
  highlightPath?: string | null
  selectedPaths: Set<string>
  isPathSelected: (path: string) => boolean
  onPrimaryClick: (e: React.MouseEvent, path: string) => void
  onToggleSelect: (path: string) => void
  projectId: string | null
  onRefresh?: () => void
  onUploadInputFiles?: () => void
  onUploadInputFolder?: () => void
  onAction?: (action: string, paths: string[]) => void
}) {
  const {
    tree, view, layerOpen, setLayerOpen, highlightPath, selectedPaths, isPathSelected,
    onPrimaryClick, onToggleSelect, projectId, onRefresh,
    onUploadInputFiles, onUploadInputFolder, onAction,
  } = props
  const inputRawTree = useMemo(() => extractInputRawSubtree(tree), [tree])
  const inputFeishuTree = useMemo(() => extractInputFeishuSubtree(tree), [tree])
  const processTreeRoots = useMemo(() => extractProcessTreeRoots(tree), [tree])
  const productsSubtree = useMemo(() => extractProductsSubtree(tree), [tree])
  const archiveTrashSubtree = useMemo(() => extractArchiveTrashSubtree(tree), [tree])
  const { trackClick: trackShelfClick } = usePageAnalytics('chat', { projectId })

  return (
    <ShelfAnalyticsContext.Provider value={trackShelfClick}>
    <div className="px-3 py-4 space-y-1">
      <WorkspaceGroupHeader label="项目文件" first large onRefresh={onRefresh} />
      {WORKSPACE_LAYER_ORDER.map((layer) => (
        <WorkspaceLayerSection
          key={layer}
          layer={layer}
          inputRawTree={layer === 'input' ? inputRawTree : undefined}
          inputFeishuTree={layer === 'input' ? inputFeishuTree : undefined}
          processTreeRoots={layer === 'process' ? processTreeRoots : undefined}
          productsSubtree={layer === 'output' ? productsSubtree : undefined}
          archiveTrashSubtree={layer === 'archive' ? archiveTrashSubtree : undefined}
          isOpen={layerOpen[layer]}
          onToggle={() => setLayerOpen(layer, !layerOpen[layer])}
          highlightPath={highlightPath}
          selectedPaths={selectedPaths}
          isPathSelected={isPathSelected}
          onPrimaryClick={onPrimaryClick}
          onToggleSelect={onToggleSelect}
          projectId={projectId}
          onRefresh={onRefresh}
          readOnly={layer === 'input'}
          onUploadFiles={layer === 'input' ? onUploadInputFiles : undefined}
          onUploadFolder={layer === 'input' ? onUploadInputFolder : undefined}
          onAction={onAction}
        />
      ))}

      {view.atomsMd && (
        <>
          <WorkspaceGroupHeader label="高级内容" />
          <FlatFileRow
            item={view.atomsMd}
            highlightPath={highlightPath}
            isSelected={isPathSelected(view.atomsMd.path)}
            onPrimaryClick={onPrimaryClick}
            onToggleSelect={onToggleSelect}
            projectId={projectId}
            onRefresh={onRefresh}
            selectedPaths={selectedPaths}
            leadingIcon={<Atom size={12} className="text-purple-500/80" />}
            onAction={onAction}
          />
        </>
      )}
    </div>
    </ShelfAnalyticsContext.Provider>
  )
})
