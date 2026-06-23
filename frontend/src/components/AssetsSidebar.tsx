import { useEffect, useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

import type { FileTreeNode } from '@/api/client'

// Helper function to collect all file paths under a directory node
function collectFilePaths(node: FileTreeNode): string[] {
  let res: string[] = []
  if (node.type === 'file') {
    res.push(node.path)
  }
  if (node.children) {
    node.children.forEach((c) => {
      res = [...res, ...collectFilePaths(c)]
    })
  }
  return res
}

function NodeRow(props: {
  node: FileTreeNode
  depth: number
  onOpenFile: (path: string) => void
  highlightPath?: string | null
  selectedPaths: Set<string>
  onToggleSelect: (path: string) => void
  onDragStart?: (path: string) => void
}) {
  const { node, depth, onOpenFile, highlightPath, selectedPaths, onToggleSelect, onDragStart } = props
  const isDir = node.type === 'dir'
  const isFile = node.type === 'file'
  const [open, setOpen] = useState(depth < 1)
  
  // Cache file paths for directories to avoid recalculating on every render
  const dirFilePaths = useMemo(() => {
    if (isFile) return null
    return collectFilePaths(node)
  }, [isFile, node])
  
  // For files: check if directly selected
  // For directories: check if all files under it are selected
  const isSelected = isFile 
    ? selectedPaths.has(node.path)
    : (dirFilePaths && dirFilePaths.length > 0 && dirFilePaths.every(p => selectedPaths.has(p))) || false

  useEffect(() => {
    // Auto-open the chain if highlight matches inside this directory
    if (!highlightPath) return
    if (isDir && highlightPath.startsWith(node.path === '/' ? '/' : node.path + '/')) setOpen(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [highlightPath])

  const indent = Math.min(depth, 6) * 12
  const isHighlight = !!highlightPath && isFile && node.path === highlightPath

  return (
    <div>
      <div className="flex items-center gap-1 group/node">
        <div 
          onClick={(e) => {
            e.stopPropagation()
            onToggleSelect(node.path)
          }}
          className={`flex-shrink-0 w-4 h-4 flex items-center justify-center rounded-sm border transition-all cursor-pointer ${
            isSelected 
              ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-600 dark:text-emerald-400 opacity-100' 
              : 'border-black/10 dark:border-white/5 opacity-0 group-hover/node:opacity-100 group-hover/node:border-black/20 dark:group-hover/node:border-white/20'
          }`}
        >
          {isSelected && <div className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />}
        </div>
        <button
          type="button"
          onClick={() => {
            if (isDir) setOpen((v) => !v)
            else onOpenFile(node.path)
          }}
          draggable={isFile}
          onDragStart={(e) => {
            if (isFile && onDragStart) {
              e.dataTransfer.setData('text/plain', node.path)
              onDragStart(node.path)
            }
          }}
          className={[
            'flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs transition-colors',
            isHighlight ? 'bg-emerald-500/10 text-foreground' : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground',
            isSelected ? 'bg-muted/40' : '',
          ].join(' ')}
          style={{ paddingLeft: 10 + indent }}
          title={node.path}
        >
          <span className="w-3 text-muted-foreground/60">{isDir ? (open ? '▾' : '▸') : '·'}</span>
          <span className="min-w-0 flex-1 truncate">{node.name}</span>
        </button>
      </div>

      {isDir && open && node.children && node.children.length > 0 ? (
        <div>
          {node.children.map((c) => (
            <NodeRow
              key={c.path}
              node={c}
              depth={depth + 1}
              onOpenFile={onOpenFile}
              highlightPath={highlightPath}
              selectedPaths={selectedPaths}
              onToggleSelect={onToggleSelect}
              onDragStart={onDragStart}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
}

export function AssetsSidebar(props: {
  open: boolean
  onClose: () => void
  tree: FileTreeNode | null
  loading?: boolean
  onOpenFile: (path: string) => void
  highlightPath?: string | null
  selectedPaths?: string[]
  onSelectedPathsChange?: (paths: string[]) => void
  onAction?: (action: 'analyze' | 'addToContext' | 'extractSchema', paths: string[]) => void
}) {
  const { open, onClose, tree, loading, onOpenFile, highlightPath, selectedPaths = [], onSelectedPathsChange, onAction } = props
  const [localSelected, setLocalSelected] = useState<Set<string>>(new Set(selectedPaths))

  // Sync local selection with prop
  useEffect(() => {
    setLocalSelected(new Set(selectedPaths))
  }, [selectedPaths])

  const handleToggleSelect = (path: string) => {
    if (!tree) return
    const newSet = new Set(localSelected)

    // Helper to find node and collect all its file descendants (skip directories)
    const findAndCollect = (node: FileTreeNode, targetPath: string): string[] | null => {
      if (node.path === targetPath) {
        const collect = (n: FileTreeNode): string[] => {
          let res: string[] = []
          // Only collect file paths, skip directory paths
          if (n.type === 'file') {
            res.push(n.path)
          }
          if (n.children) {
            n.children.forEach((c) => {
              res = [...res, ...collect(c)]
            })
          }
          return res
        }
        return collect(node)
      }
      if (node.children) {
        for (const child of node.children) {
          const res = findAndCollect(child, targetPath)
          if (res) return res
        }
      }
      return null
    }

    const pathsToToggle = findAndCollect(tree, path) || (tree && path === tree.path ? [] : [path])
    // Check if any of the paths to toggle are currently selected
    // For directories, check if all their files are selected
    const isCurrentlySelected = pathsToToggle.length > 0 
      ? pathsToToggle.every(p => newSet.has(p))
      : newSet.has(path)

    pathsToToggle.forEach((p) => {
      if (isCurrentlySelected) {
        newSet.delete(p)
      } else {
        newSet.add(p)
      }
    })

    setLocalSelected(newSet)
    onSelectedPathsChange?.(Array.from(newSet))
  }

  const selectedArray = Array.from(localSelected)

  const content = useMemo(() => {
    if (loading) return <div className="p-6 text-xs text-muted-foreground/50 tracking-wider uppercase">Loading Context...</div>
    if (!tree) return <div className="p-6 text-xs text-muted-foreground/50 tracking-wider uppercase">No Context Sources</div>
    return (
      <div className="p-3 pb-24">
        <NodeRow
          node={tree}
          depth={0}
          onOpenFile={onOpenFile}
          highlightPath={highlightPath}
          selectedPaths={localSelected}
          onToggleSelect={handleToggleSelect}
        />
      </div>
    )
  }, [highlightPath, loading, onOpenFile, tree, localSelected])

  return (
    <AnimatePresence>
      {open ? (
        <>
          {/* Backdrop */}
          <motion.div
            className="fixed inset-0 z-40 bg-background/20 backdrop-blur-[2px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          
          {/* Context Shelf (Left Side) */}
          <motion.aside
            initial={{ opacity: 0, x: -20, scale: 0.98 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: -20, scale: 0.98 }}
            transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
            className="fixed left-4 top-4 bottom-4 z-50 w-[300px] flex flex-col overflow-hidden rounded-3xl border border-black/5 dark:border-white/10 bg-white/80 dark:bg-zinc-900/80 shadow-[0_20px_40px_-12px_rgba(0,0,0,0.1)] dark:shadow-[0_20px_40px_-12px_rgba(0,0,0,0.5)] backdrop-blur-2xl"
          >
            {/* Header */}
            <div className="flex items-center justify-between px-5 pt-5 pb-2">
              <div>
                <div className="text-[13px] font-medium text-foreground/90 tracking-tight">Context Shelf</div>
                <div className="text-[10px] text-muted-foreground/50 font-medium tracking-wider uppercase mt-0.5">Input & Knowledge</div>
              </div>
              <button
                onClick={onClose}
                className="rounded-full p-1.5 text-muted-foreground/50 transition-colors hover:bg-white/10 hover:text-foreground"
              >
                <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M11 3L3 11M3 3l8 8"/></svg>
              </button>
            </div>

            {/* Scrollable Tree */}
            <div className="flex-1 overflow-y-auto overflow-x-hidden scrollbar-thin scrollbar-thumb-white/10 scrollbar-track-transparent">
              {content}
            </div>

            {/* Floating Action Bar (Bottom) */}
            <AnimatePresence>
              {selectedArray.length > 0 && onAction && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 20 }}
                  className="absolute bottom-6 left-4 right-4"
                >
                  <div className="flex flex-col gap-2 rounded-2xl border border-black/10 dark:border-white/10 bg-white/90 dark:bg-zinc-950/90 p-3 shadow-xl dark:shadow-2xl backdrop-blur-md">
                    <div className="flex items-center justify-between px-1">
                      <span className="text-[10px] font-medium text-emerald-600 dark:text-emerald-400">
                        {selectedArray.length} 已选中
                      </span>
                      <button 
                        onClick={() => {
                          setLocalSelected(new Set())
                          onSelectedPathsChange?.([])
                        }}
                        className="text-[10px] text-muted-foreground/50 hover:text-foreground transition-colors"
                      >
                        清空
                      </button>
                    </div>
                    <div className="grid grid-cols-3 gap-1.5">
                      <ActionButton icon="⚡" label="分析" onClick={() => onAction('analyze', selectedArray)} primary />
                      <ActionButton icon="+" label="添加引用" onClick={() => onAction('addToContext', selectedArray)} />
                      <ActionButton icon="⎘" label="提取Schema" onClick={() => onAction('extractSchema', selectedArray)} />
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </motion.aside>
        </>
      ) : null}
    </AnimatePresence>
  )
}

function ActionButton({ icon, label, onClick, primary }: { icon: string, label: string, onClick: () => void, primary?: boolean }) {
  return (
    <button
      onClick={onClick}
      className={`flex flex-col items-center justify-center gap-1 rounded-xl py-2 transition-all active:scale-95 ${
        primary 
          ? 'bg-emerald-500/5 dark:bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10 dark:hover:bg-emerald-500/20' 
          : 'bg-black/5 dark:bg-white/5 text-muted-foreground hover:bg-black/10 dark:hover:bg-white/10 hover:text-foreground'
      }`}
    >
      <span className="text-base">{icon}</span>
      <span className="text-[9px] font-medium tracking-tight">{label}</span>
    </button>
  )
}

