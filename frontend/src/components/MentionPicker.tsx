import { useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState, memo } from 'react'
import { createPortal } from 'react-dom'
import { motion, AnimatePresence } from 'framer-motion'
import type { FileTreeNode } from '@/api/client'
import { classifyPath } from '@/utils/workspaceFileView'
import { FileText, Folder } from 'lucide-react'

function flattenTree(node: FileTreeNode, prefix = ''): Array<{ path: string; name: string; type: 'file' | 'dir' }> {
  const items: Array<{ path: string; name: string; type: 'file' | 'dir' }> = []
  
  const walk = (n: FileTreeNode, p = '') => {
    // Optimization: Skip heavy directories early
    if (n.name.startsWith('.') || n.name === 'node_modules') return

    if (n.type === 'file') {
      items.push({ path: n.path, name: n.name, type: 'file' })
    }
    if (n.children) {
      for (const child of n.children) {
        walk(child, p + n.name + '/')
      }
    }
  }
  
  walk(node, prefix)
  return items
}

export const MentionPicker = memo(function MentionPicker(props: {
  open: boolean
  query: string
  tree: FileTreeNode | null
  targetRef?: React.RefObject<HTMLElement>
  onSelect: (path: string) => void
  onClose: () => void
}) {
  const { open, query, tree, targetRef, onSelect, onClose } = props
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [coords, setCoords] = useState({ top: 0, left: 0, width: 0 })
  const [isAnimating, setIsAnimating] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)

  // Position calculation
  useLayoutEffect(() => {
    if (open && targetRef?.current) {
      const rect = targetRef.current.getBoundingClientRect()
      setCoords({
        top: rect.top,
        left: rect.left,
        width: rect.width
      })
    }
  }, [open, targetRef])

  // Memoize the expensive tree flattening
  const flattenedTree = useMemo(() => {
    if (!tree) return []
    return flattenTree(tree)
  }, [tree])

  // Defer filter only inside this component (parent passes sync query; memo keeps re-renders low)
  const deferredQuery = useDeferredValue(query)

  const candidates = useMemo(() => {
    if (!open || flattenedTree.length === 0) return []

    const q = deferredQuery.toLowerCase()
    return flattenedTree
      .filter((item) => {
        if (classifyPath(item.path) === 'hidden') return false
        return item.name.toLowerCase().includes(q) || item.path.toLowerCase().includes(q)
      })
      .slice(0, 10)
  }, [flattenedTree, deferredQuery, open])

  // Reset selected index when query or candidates change
  useEffect(() => {
    setSelectedIndex(0)
  }, [query, candidates.length])

  // Keyboard navigation — open 即监听；Esc 始终可关
  useEffect(() => {
    if (!open) return

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
        return
      }
      if (candidates.length === 0) return

      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSelectedIndex((idx) => Math.min(idx + 1, candidates.length - 1))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSelectedIndex((idx) => Math.max(idx - 1, 0))
      } else if (e.key === 'Enter') {
        e.preventDefault()
        if (candidates[selectedIndex]) {
          onSelect(candidates[selectedIndex].path)
        }
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, selectedIndex, candidates, onSelect, onClose])

  // Scroll selected item into view
  useEffect(() => {
    if (listRef.current && selectedIndex >= 0) {
      const item = listRef.current.children[selectedIndex] as HTMLElement
      if (item) {
        item.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      }
    }
  }, [selectedIndex])

  const content = (
    <AnimatePresence onExitComplete={() => setIsAnimating(false)}>
      {open && (
        <div className="fixed inset-0 z-[100] pointer-events-none">
          {/* Backdrop - transparent but captures clicks to close */}
          <div 
            className="absolute inset-0 pointer-events-auto" 
            onClick={onClose}
          />
          
          {/* Picker Container */}
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.98 }}
            onAnimationStart={() => setIsAnimating(true)}
            onAnimationComplete={() => setIsAnimating(false)}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            style={{
              position: 'fixed',
              left: coords.left,
              bottom: window.innerHeight - coords.top + 12, // 12px gap
              width: Math.max(400, coords.width),
              maxWidth: '90vw',
              willChange: 'transform, opacity',
            }}
            className={`pointer-events-auto overflow-hidden rounded-2xl border border-black/[0.08] dark:border-white/10 bg-white dark:bg-zinc-900 shadow-[0_20px_70px_rgba(0,0,0,0.15)] dark:shadow-[0_30px_90px_rgba(0,0,0,0.5)] ${
              isAnimating ? '' : 'backdrop-blur-2xl bg-white/90 dark:bg-zinc-900/90'
            }`}
          >
            <div className="px-4 py-3 border-b border-black/[0.05] dark:border-white/[0.05] bg-black/[0.02] dark:bg-white/[0.02] flex items-center justify-between">
              <div className="text-[10px] text-muted-foreground/60 font-bold uppercase tracking-[0.15em] flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.4)]" />
                引用文件
              </div>
              <div className="text-[9px] text-muted-foreground/30 font-medium tracking-tighter bg-black/[0.03] dark:bg-white/[0.05] px-1.5 py-0.5 rounded-md">
                {candidates.length} sources
              </div>
            </div>
            
            <div ref={listRef} className="max-h-[320px] overflow-y-auto p-1.5 space-y-0.5 scrollbar-none overscroll-contain">
              {candidates.length === 0 ? (
                <div className="py-8 text-center text-[11px] text-muted-foreground/40 font-medium">
                  未找到匹配文件
                </div>
              ) : (
                candidates.map((item, idx) => (
                  <button
                    key={item.path}
                    type="button"
                    onClick={() => onSelect(item.path)}
                    className={`group w-full rounded-xl px-2.5 py-2 text-left transition-all duration-200 outline-none ${
                      idx === selectedIndex
                        ? 'bg-emerald-500/10 dark:bg-emerald-500/20'
                        : 'hover:bg-black/[0.03] dark:hover:bg-white/[0.05]'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`flex-shrink-0 w-8 h-8 flex items-center justify-center rounded-xl transition-all duration-300 ${
                        idx === selectedIndex 
                          ? 'bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 scale-110 shadow-[0_0_15px_rgba(16,185,129,0.3)]' 
                          : 'bg-black/[0.03] dark:bg-white/5 text-muted-foreground/40 group-hover:bg-black/[0.05] dark:group-hover:bg-white/10 group-hover:text-muted-foreground/60'
                      }`}>
                        {item.type === 'file' ? <FileText size={15} /> : <Folder size={15} />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className={`truncate text-[13px] font-semibold tracking-tight transition-colors ${
                          idx === selectedIndex ? 'text-emerald-700 dark:text-emerald-300' : 'text-foreground/90'
                        }`}>
                          {item.name}
                        </div>
                        <div className={`truncate text-[10px] font-mono mt-0.5 transition-colors ${
                          idx === selectedIndex ? 'text-emerald-600/60 dark:text-emerald-400/50' : 'text-muted-foreground/40'
                        }`}>
                          {item.path}
                        </div>
                      </div>
                      {idx === selectedIndex && (
                        <div className="text-[10px] font-bold text-emerald-500/40 pr-2">↵</div>
                      )}
                    </div>
                  </button>
                )
              ))}
            </div>
            
            <div className="px-4 py-2.5 border-t border-black/[0.05] dark:border-white/[0.05] bg-black/[0.01] dark:bg-white/[0.01]">
               <div className="text-[9px] text-muted-foreground/40 font-medium flex items-center gap-3">
                 <span className="flex items-center gap-1"><span className="bg-black/5 dark:bg-white/10 px-1 rounded text-foreground/50">↑↓</span> 选择</span>
                 <span className="flex items-center gap-1"><span className="bg-black/5 dark:bg-white/10 px-1 rounded text-foreground/50">↵</span> 插入</span>
                 <span className="flex items-center gap-1"><span className="bg-black/5 dark:bg-white/10 px-1 rounded text-foreground/50">esc</span> 关闭</span>
               </div>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )

  return createPortal(content, document.body)
})
