import { memo, useMemo } from 'react'
import { ChevronRight, File, Folder } from 'lucide-react'

import type { FileTreeNode } from '@/api/client'
import { findTreeSubtree, isWorkspaceDirectoryPath } from '@/utils/workspaceFileView'
import { normalizeWorkspacePath } from '@/utils/workspacePath'

export const FolderPreview = memo(function FolderPreview(props: {
  path: string
  tree: FileTreeNode | null
  onOpenPath?: (path: string) => void
}) {
  const { path, tree, onOpenPath } = props

  const node = useMemo(() => {
    if (!tree) return null
    const normalized = normalizeWorkspacePath(path)
    if (!normalized) return null
    return findTreeSubtree(tree, normalized)
  }, [path, tree])

  const children = useMemo(() => {
    if (!node || node.type !== 'dir') return []
    return [...(node.children ?? [])].sort((a, b) => {
      if (a.type !== b.type) return a.type === 'dir' ? -1 : 1
      return a.name.localeCompare(b.name)
    })
  }, [node])

  if (!isWorkspaceDirectoryPath(path, tree)) {
    return (
      <div className="flex min-h-[40vh] flex-col items-center justify-center gap-3 p-12 text-center">
        <Folder size={36} className="text-muted-foreground/35" />
        <p className="text-sm text-muted-foreground/70">无法识别该路径为文件夹</p>
      </div>
    )
  }

  if (!tree) {
    return (
      <div className="flex min-h-[40vh] flex-col items-center justify-center gap-3 p-12 text-center">
        <Folder size={36} className="text-muted-foreground/35" />
        <p className="text-sm text-muted-foreground/70">文件树加载中，请稍候…</p>
      </div>
    )
  }

  if (!node || node.type !== 'dir') {
    return (
      <div className="flex min-h-[40vh] flex-col items-center justify-center gap-3 p-12 text-center">
        <Folder size={36} className="text-muted-foreground/35" />
        <p className="text-sm text-muted-foreground/70">未找到该文件夹，可能已被移动或删除</p>
      </div>
    )
  }

  if (children.length === 0) {
    return (
      <div className="flex min-h-[40vh] flex-col items-center justify-center gap-3 p-12 text-center">
        <Folder size={36} className="text-muted-foreground/35" />
        <p className="text-sm text-muted-foreground/70">此文件夹为空</p>
      </div>
    )
  }

  return (
    <div className="p-4">
      <div className="mb-3 text-[10px] font-bold uppercase tracking-wider text-muted-foreground/50">
        {children.length} 项
      </div>
      <ul className="divide-y divide-border/30 rounded-xl border border-border/40 overflow-hidden">
        {children.map((child) => {
          const isDir = child.type === 'dir'
          const Icon = isDir ? Folder : File
          const childPath = isDir && !child.path.endsWith('/') ? `${child.path}/` : child.path
          return (
            <li key={child.path}>
              <button
                type="button"
                onClick={() => onOpenPath?.(childPath)}
                disabled={!onOpenPath}
                className="flex w-full items-center gap-3 px-4 py-2.5 text-left transition-colors hover:bg-muted/30 disabled:cursor-default disabled:hover:bg-transparent"
              >
                <Icon size={15} className={isDir ? 'shrink-0 text-blue-400/70' : 'shrink-0 text-muted-foreground/50'} />
                <span className="min-w-0 flex-1 truncate text-[13px] text-foreground/80">{child.name}</span>
                {isDir ? (
                  <ChevronRight size={14} className="shrink-0 text-muted-foreground/40" />
                ) : null}
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
})
