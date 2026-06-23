import { memo, useCallback, useEffect, useMemo, useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Plus, Database, Home,
  History, Sparkles,
  X,
} from 'lucide-react'
import { api, type FileTreeNode } from '@/api/client'
import { HistoryPopover } from './HistoryPopover'
import { PlanPanel } from '@/components/PlanPanel'
import type { Plan } from '@/components/PlanStrip'
import { WorkspaceFilesPanel } from '@/components/ContextShelfFlatView'
import { scanFiles } from '@/utils/file-traversal'
import { collectSkillsFromTree } from '@/utils/skillPicker'
import { ChatClickEvent } from '@/constants/analyticsEvents'
import { usePageAnalytics } from '@/hooks/usePageAnalytics'
import { buildChatPath, DEFAULT_RUN_NAME } from '@/utils/chatRoute'
import { resolveTraceIdForCurrentRun } from '@/utils/trace'
import {
  buildWorkspaceView,
  collectTreeFilePaths,
  DEFAULT_LAYER_OPEN,
  extractInputRawSubtree,
  extractInputFeishuSubtree,
  extractProcessTreeRoots,
  extractProductsSubtree,
  extractArchiveTrashSubtree,
  findTreeSubtree,
  isPathInSelection,
  visibleFlatFilePaths,
  type LayerOpenState,
} from '@/utils/workspaceFileView'

function CollapsedPlanRail(props: { plan: Plan | null; onClick: () => void }) {
  const { plan, onClick } = props
  const steps = plan?.steps || []
  const total = steps.length
  const doneCount = steps.filter((s) => s.status === 'done').length
  const hasRunning = steps.some((s) => s.status === 'running')
  // Continuous progress fraction (a running step counts as half — it's mid-flight).
  const progress = total === 0 ? 0 : Math.min(1, (doneCount + (hasRunning ? 0.5 : 0)) / total)
  const ticks = Math.max(0, Math.min(total, 12) - 1)

  return (
    <button
      type="button"
      onClick={onClick}
      className="group/rail mt-4 flex flex-col items-center gap-1.5 w-full px-2 focus:outline-none"
      title={plan ? `Plan: ${plan.title}` : 'No Plan'}
    >
      {/* Glass capsule — outer holds the breathing aura + border; it does NOT clip, so the
          frontier node can bulge over the tube edge without being cut into a crescent. */}
      <div
        className="relative w-[6px] h-[280px] rounded-full border border-emerald-300/10 dark:border-white/10"
        style={{ boxShadow: total === 0 ? 'inset 0 1px 4px rgba(0,0,0,0.35)' : 'inset 0 1px 4px rgba(0,0,0,0.35), 0 0 10px rgba(16,185,129,0.16)' }}
      >
        {/* Clip layer — frosted track that masks ticks / fill / sheen to the capsule shape */}
        <div className="absolute inset-0 rounded-full overflow-hidden bg-black/[0.04] dark:bg-white/[0.02] shadow-[inset_0_1px_4px_rgba(0,0,0,0.35)]">
          {/* Glass rim light */}
          <div className="absolute inset-0 rounded-full border-r border-white/[0.08] pointer-events-none z-30" />

          {/* Faint step ticks — keeps "N steps" legible without hard blocks */}
          {ticks > 0 && (
            <div className="absolute inset-0 flex flex-col z-20 pointer-events-none">
              {Array.from({ length: ticks }).map((_, i) => (
                <div key={i} className="flex-1 border-b border-black/[0.06] dark:border-white/[0.05] last:border-b-0" />
              ))}
            </div>
          )}

          {total === 0 ? (
            // No plan: a single faint static sliver of light instead of a dead bar.
            <div
              className="absolute left-0 right-0 top-1/2 -translate-y-1/2 h-10 bg-gradient-to-b from-transparent via-emerald-300/30 to-transparent opacity-[0.18]"
            />
          ) : (
            // Continuous liquid-crystal fill, top-anchored, height = progress.
            <motion.div
              className="absolute inset-x-0 top-0 overflow-hidden"
              initial={false}
              animate={{ height: `${progress * 100}%` }}
              transition={{ type: 'spring', stiffness: 120, damping: 22 }}
            >
              {/* Aurora gradient body — static fill */}
              <div
                className="absolute inset-0 bg-gradient-to-b from-emerald-300/90 via-emerald-400/80 to-teal-500/70"
                style={{ boxShadow: '0 0 14px rgba(16,185,129,0.35), 0 0 28px rgba(16,185,129,0.12)', opacity: 0.95 }}
              />
              {/* Plasma core — soft white centre line, static */}
              <div
                className="absolute inset-y-0 left-1/2 -translate-x-1/2 w-[2.5px] rounded-full bg-white/90 dark:bg-white blur-[0.7px] opacity-70"
              />
              {/* Active frontier — static tip marking the running step. */}
              {hasRunning && (
                <div
                  className="absolute inset-x-0 bottom-0 h-4 bg-gradient-to-t from-white/85 via-emerald-200/45 to-transparent opacity-80"
                />
              )}
            </motion.div>
          )}
        </div>
      </div>
    </button>
  )
}

export const ContextShelf = memo(function ContextShelf(props: {
  tree: FileTreeNode | null
  loading?: boolean
  onOpenFile: (path: string, e?: React.MouseEvent) => void
  highlightPath?: string | null
  selectedPaths?: string[]
  onSelectedPathsChange?: (paths: string[]) => void
  onAction?: (action: string, paths: string[]) => void
  activePlan?: Plan | null
  planFocusSeq?: number
  onStartPlan?: () => void
  startingPlan?: boolean
  collapsed?: boolean
  onToggle?: () => void
  projectId?: string | null
  projectName?: string
  onProjectIdChange?: (nextProjectId: string) => void
  onRefresh?: () => void
  onBeforeCreateRun?: () => void | Promise<void>
}) {
  const {
    tree,
    loading,
    onOpenFile,
    highlightPath,
    selectedPaths,
    onSelectedPathsChange,
    onAction,
    activePlan = null,
    planFocusSeq = 0,
    onStartPlan,
    startingPlan = false,
    collapsed = false,
    onToggle,
    projectId,
    projectName,
    onProjectIdChange,
    onRefresh,
    onBeforeCreateRun,
  } = props
  const navigate = useNavigate()
  const { trackClick: trackChatClick } = usePageAnalytics('chat', { projectId: projectId ?? null })
  const containerRef = useRef<HTMLDivElement>(null)
  const uploaderRef = useRef<HTMLInputElement>(null)
  const folderUploaderRef = useRef<HTMLInputElement>(null)
  const [showLabels, setShowLabels] = useState(true)
  const isSelectionControlled = Array.isArray(selectedPaths)
  const [localSelected, setLocalSelected] = useState<Set<string>>(
    () => new Set(isSelectionControlled ? selectedPaths : []),
  )
  const [isHistoryOpen, setIsHistoryOpen] = useState(false)
  const historyTriggerRef = useRef<HTMLButtonElement>(null)
  const [viewMode, setViewMode] = useState<'resources' | 'plan'>('resources')
  const lastAutoPlanIdRef = useRef<string | null>(null)
  const LAYER_OPEN_STORAGE_KEY = 'atoms_shelf_layer_open_v1'

  const [layerOpen, setLayerOpenState] = useState<LayerOpenState>(() => {
    try {
      if (typeof window === 'undefined') return { ...DEFAULT_LAYER_OPEN }
      const raw = window.localStorage.getItem(LAYER_OPEN_STORAGE_KEY)
      if (!raw) return { ...DEFAULT_LAYER_OPEN }
      const obj = JSON.parse(raw)
      if (!obj || typeof obj !== 'object') return { ...DEFAULT_LAYER_OPEN }
      return {
        input: typeof obj.input === 'boolean' ? obj.input : true,
        process: typeof obj.process === 'boolean' ? obj.process : true,
        output: typeof obj.output === 'boolean' ? obj.output : true,
        archive: typeof obj.archive === 'boolean' ? obj.archive : false,
      }
    } catch {
      return { ...DEFAULT_LAYER_OPEN }
    }
  })

  const setLayerOpen = (layer: keyof LayerOpenState, open: boolean) => {
    setLayerOpenState((prev) => ({ ...prev, [layer]: open }))
  }

  const workspaceView = useMemo(() => buildWorkspaceView(tree), [tree])
  const inputRawTree = useMemo(() => extractInputRawSubtree(tree), [tree])
  const inputFeishuTree = useMemo(() => extractInputFeishuSubtree(tree), [tree])
  const processTreeRoots = useMemo(() => extractProcessTreeRoots(tree), [tree])
  const productsSubtree = useMemo(() => extractProductsSubtree(tree), [tree])
  const archiveTrashSubtree = useMemo(() => extractArchiveTrashSubtree(tree), [tree])
  const [lastAnchorPath, setLastAnchorPath] = useState<string | null>(null)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [isUploading, setIsUploading] = useState(false)

  const handleUpload = async (files: File[]) => {
    if (!projectId || files.length === 0) return
    setIsUploading(true)
    setUploadProgress(0)
    try {
      await api.uploadFiles(projectId, files, (percent) => {
        setUploadProgress(percent)
      })
      onRefresh?.()
    } catch (err) {
      console.error('Failed to upload files from shelf:', err)
    } finally {
      setTimeout(() => {
        setIsUploading(false)
        setUploadProgress(0)
      }, 600)
    }
  }

  const handleExternalDrop = async (e: React.DragEvent) => {
    // Only handle if it looks like files and NOT our internal drag type
    if (e.dataTransfer.types.includes('Files') && !e.dataTransfer.types.includes('application/x-atoms-paths')) {
      e.preventDefault()
      e.stopPropagation()
      
      try {
        const files = await scanFiles(e.dataTransfer.items)
        if (files.length > 0) {
          void handleUpload(files)
        }
      } catch (err) {
        console.error('Failed to scan dropped files:', err)
      }
    }
  }

  // Responsive labels via ResizeObserver
  useEffect(() => {
    if (!containerRef.current) return
    const obs = new ResizeObserver((entries) => {
      for (const entry of entries) {
        // Use a threshold that matches your aesthetic
        setShowLabels(entry.contentRect.width > 240)
      }
    })
    obs.observe(containerRef.current)
    return () => obs.disconnect()
  }, [])

  useEffect(() => {
    if (!isSelectionControlled) return
    setLocalSelected(new Set(selectedPaths))
  }, [isSelectionControlled, selectedPaths])

  // Persist layer open state across refresh (localStorage).
  useEffect(() => {
    try {
      if (typeof window === 'undefined') return
      window.localStorage.setItem(LAYER_OPEN_STORAGE_KEY, JSON.stringify(layerOpen))
    } catch {
      // ignore
    }
  }, [layerOpen])

  const visibleFilePaths = useMemo(
    () => visibleFlatFilePaths(
      workspaceView,
      layerOpen,
      inputRawTree,
      inputFeishuTree,
      processTreeRoots,
      productsSubtree,
      archiveTrashSubtree,
    ),
    [workspaceView, layerOpen, inputRawTree, inputFeishuTree, processTreeRoots, productsSubtree, archiveTrashSubtree],
  )

  const handleCreateRun = useCallback(async () => {
    if (!projectId) return
    try {
      await onBeforeCreateRun?.()
      const { run_id } = await api.createRun(projectId, DEFAULT_RUN_NAME)
      const traceId = resolveTraceIdForCurrentRun(projectId, run_id)
      trackChatClick(ChatClickEvent.NEW_CHAT, { chatEnterSource: 'context_shelf' })
      navigate(buildChatPath(projectId, run_id), {
        state: {
          projectName: projectName?.trim() || undefined,
          runName: DEFAULT_RUN_NAME,
          traceId,
          chatEnterSource: 'context_shelf',
        },
      })
    } catch (e) {
      console.error('Failed to create run:', e)
    }
  }, [navigate, onBeforeCreateRun, projectId, projectName, trackChatClick])

  const handleToggleSelect = (path: string) => {
    if (!tree) return
    const newSet = new Set(localSelected)
    const node = findTreeSubtree(tree, path)

    if (node?.type === 'dir') {
      if (newSet.has(path)) {
        newSet.delete(path)
      } else {
        newSet.add(path)
        for (const p of Array.from(newSet)) {
          if (p.startsWith(`${path}/`)) newSet.delete(p)
        }
      }
      setLocalSelected(newSet)
      onSelectedPathsChange?.(Array.from(newSet))
      return
    }

    let ancestorFolder: string | null = null
    for (const p of newSet) {
      const dirNode = findTreeSubtree(tree, p)
      if (dirNode?.type === 'dir' && path.startsWith(`${p}/`)) {
        ancestorFolder = p
        break
      }
    }

    if (ancestorFolder) {
      newSet.delete(ancestorFolder)
      const files = collectTreeFilePaths(findTreeSubtree(tree, ancestorFolder))
      for (const f of files) {
        if (f !== path) newSet.add(f)
      }
    } else if (newSet.has(path)) {
      newSet.delete(path)
    } else {
      newSet.add(path)
    }

    setLocalSelected(newSet)
    onSelectedPathsChange?.(Array.from(newSet))
  }

  const isPathSelected = useCallback(
    (path: string) => isPathInSelection(path, localSelected, tree ?? null),
    [localSelected, tree],
  )

  const handlePrimaryClick = (e: React.MouseEvent, path: string) => {
    const node = tree ? findTreeSubtree(tree, path) : null
    const isDir = node?.type === 'dir'

    if (e.metaKey || e.ctrlKey) {
      handleToggleSelect(path)
      setLastAnchorPath(path)
      return
    }

    if (e.shiftKey && lastAnchorPath) {
      const a = visibleFilePaths.indexOf(lastAnchorPath)
      const b = visibleFilePaths.indexOf(path)
      if (a !== -1 && b !== -1) {
        const [lo, hi] = a < b ? [a, b] : [b, a]
        const next = new Set(localSelected)
        for (const p of visibleFilePaths.slice(lo, hi + 1)) next.add(p)
        setLocalSelected(next)
        onSelectedPathsChange?.(Array.from(next))
        return
      }
      if (isDir) {
        handleToggleSelect(path)
        return
      }
    }

    if (isDir) return

    setLastAnchorPath(path)
    trackChatClick(ChatClickEvent.SHELF_OPEN_FILE, { path })
    onOpenFile(path, e)
  }

  // Auto-switch to plan view when an active plan appears/changes.
  useEffect(() => {
    const pid = activePlan?.plan_id || null
    if (!pid) {
      lastAutoPlanIdRef.current = null
      return
    }
    if (activePlan?.status !== 'active') return
    if (lastAutoPlanIdRef.current !== pid) {
      lastAutoPlanIdRef.current = pid
      setViewMode('plan')
    }
  }, [activePlan?.plan_id, activePlan?.status])

  // plan_created: force Plan tab even when plan_id was already hydrated.
  useEffect(() => {
    if (!planFocusSeq) return
    if (activePlan?.status !== 'active') return
    setViewMode('plan')
  }, [planFocusSeq, activePlan?.status])

  // Plan 卸载后回到 Files 视图，避免停留在空的 Plan 面板。
  useEffect(() => {
    if (!activePlan && viewMode === 'plan') {
      setViewMode('resources')
    }
  }, [activePlan, viewMode])

  const selectedArray = Array.from(localSelected)

  const selectionLabel = useMemo(() => {
    const count = selectedArray.length
    if (count === 0) return ''
    const hasFolder = tree != null && selectedArray.some((p) => findTreeSubtree(tree, p)?.type === 'dir')
    if (hasFolder) {
      return `${count} ITEM${count > 1 ? 'S' : ''}`
    }
    return `${count} FILE${count > 1 ? 'S' : ''}`
  }, [selectedArray, tree])

  const skillsList = useMemo(() => collectSkillsFromTree(tree), [tree])

  const resourcesContent = (() => {
    if (loading) return <div className="p-8 flex flex-col items-center gap-2"><div className="w-4 h-4 border-2 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin" /></div>
    if (!tree) return <div className="p-8 text-[10px] text-muted-foreground/40 text-center uppercase tracking-widest">Empty Shelf</div>

    return (
      <WorkspaceFilesPanel
        tree={tree}
        view={workspaceView}
        layerOpen={layerOpen}
        setLayerOpen={setLayerOpen}
        highlightPath={highlightPath}
        selectedPaths={localSelected}
        isPathSelected={isPathSelected}
        onPrimaryClick={handlePrimaryClick}
        onToggleSelect={handleToggleSelect}
        projectId={projectId ?? null}
        onRefresh={onRefresh}
        onUploadInputFiles={() => uploaderRef.current?.click()}
        onUploadInputFolder={() => folderUploaderRef.current?.click()}
        onAction={onAction}
      />
    )
  })()

  const planContent = useMemo(() => {
    if (viewMode !== 'plan') return null
    return (
      <PlanPanel
        plan={activePlan}
        onStartPlan={onStartPlan}
        startingPlan={startingPlan}
        onOpenFile={(path) => onOpenFile(path)}
      />
    )
  }, [activePlan, viewMode, onStartPlan, startingPlan, onOpenFile])

  // Folded state should be compact: never mount heavy content.
  if (collapsed) {
    return (
      <div
        ref={containerRef}
        className="flex h-full flex-col overflow-hidden bg-zinc-950/5 dark:bg-zinc-950/20 backdrop-blur-3xl border-r border-black/5 dark:border-white/5 transition-all duration-500"
      >
        <div
          onClick={onToggle}
          className="group/shelf-header cursor-pointer transition-colors hover:bg-black/5 dark:hover:bg-white/5 py-6"
        >
          <div className="flex flex-col items-center gap-4 text-zinc-500/30 dark:text-zinc-400/20 group-hover/shelf-header:text-foreground/40 transition-colors">
            <Database size={16} />
            <div className="w-4 h-[1px] bg-black/5 dark:bg-white/5" />
          </div>
        </div>

        <div className="flex-1 overflow-hidden">
          {activePlan ? (
            <CollapsedPlanRail
              plan={activePlan}
              onClick={() => {
                onToggle?.()
                setViewMode('plan')
              }}
            />
          ) : null}
        </div>

        {/* Bottom nav (collapsed) */}
        <div className="flex-shrink-0 transition-all duration-300 flex items-center px-0 py-4 min-h-20">
          <div className="flex flex-col items-center justify-end w-full gap-3 pb-2">
            <button
              type="button"
              onClick={() => { void handleCreateRun() }}
              className="flex items-center justify-center w-9 h-9 rounded-xl atoms-glass-button atoms-glass-ring text-emerald-500/80 hover:text-emerald-500"
              title="New Chat"
            >
              <Plus size={18} strokeWidth={2.5} className="opacity-90" />
            </button>

            {projectId && (
              <button
                ref={historyTriggerRef}
                type="button"
                onClick={() => setIsHistoryOpen((prev) => !prev)}
                className={`flex items-center justify-center w-9 h-9 rounded-xl transition-all duration-300 ${
                  isHistoryOpen
                    ? 'bg-black/5 dark:bg-white/10 text-emerald-500'
                    : 'text-zinc-500/40 dark:text-zinc-400/30 hover:text-foreground/60 hover:bg-black/5 dark:hover:bg-white/5'
                }`}
                title="History"
              >
                <History size={18} strokeWidth={2} />
              </button>
            )}

            <button
              type="button"
              onClick={() => navigate('/')}
              className="flex items-center justify-center w-9 h-9 rounded-xl text-zinc-500/40 dark:text-zinc-400/30 hover:text-foreground/60 hover:bg-black/5 dark:hover:bg-white/5 transition-all duration-200"
              title="Home"
            >
              <Home size={18} />
            </button>
          </div>
        </div>

        {projectId && (
          <HistoryPopover
            projectId={projectId}
            projectName={projectName}
            isOpen={isHistoryOpen}
            onClose={() => setIsHistoryOpen(false)}
            triggerRef={historyTriggerRef}
            onProjectIdChange={onProjectIdChange}
            anchorPosition="bottom-left"
          />
        )}
      </div>
    )
  }

  return (
      <div 
        ref={containerRef}
        onDragOver={(e) => {
           if (e.dataTransfer.types.includes('Files') && !e.dataTransfer.types.includes('application/x-atoms-paths')) {
             e.preventDefault()
             e.dataTransfer.dropEffect = 'copy'
           }
        }}
        onDrop={handleExternalDrop}
        className="flex h-full flex-col overflow-hidden bg-white/[0.02] dark:bg-black/[0.04] backdrop-blur-3xl border-r border-white/[0.08] transition-all duration-700"
      >
        {/* Header / Command Row */}
        <div 
          onClick={onToggle}
          className={`group/shelf-header cursor-pointer transition-all duration-700 ${collapsed ? 'py-6' : 'px-4 pt-6 pb-3'}`}
        >
          {!collapsed ? (
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-2.5">
                <div className="relative w-4 h-4 flex items-center justify-center">
                  <Database size={14} className="text-emerald-500/40 group-hover/shelf-header:text-emerald-400/80 transition-all duration-700" />
                </div>
                <h2 className="text-[11px] font-bold tracking-[0.2em] text-foreground/20 group-hover/shelf-header:text-foreground/50 transition-all duration-700 uppercase">
                  Context
                </h2>
              </div>

              {/* View Toggle - Ultra Flat */}
              <div className="relative flex p-0.5 bg-white/[0.02] border border-white/[0.04] rounded-xl overflow-hidden">
                <motion.div 
                  layoutId="shelf-view-slider"
                  className="absolute inset-y-0.5 bg-white/[0.04] rounded-[10px] shadow-sm"
                  style={{ 
                    left: viewMode === 'resources' ? '2px' : '50%',
                    width: 'calc(50% - 2px)'
                  }}
                  transition={{ type: 'spring', bounce: 0, duration: 0.4 }}
                />
                <button
                  onClick={(e) => { e.stopPropagation(); setViewMode('resources'); }}
                  className={`relative z-10 flex-1 py-1 text-[10px] font-bold uppercase tracking-widest transition-all duration-500 ${viewMode === 'resources' ? 'text-foreground/80' : 'text-foreground/30 hover:text-foreground/50'}`}
                >
                  Files
                </button>
                <button
                  disabled={!activePlan}
                  onClick={(e) => { e.stopPropagation(); setViewMode('plan'); }}
                  className={`relative z-10 flex-1 py-1 text-[10px] font-bold uppercase tracking-widest transition-all duration-500 ${viewMode === 'plan' ? 'text-foreground/80' : 'text-foreground/30 hover:text-foreground/50'} disabled:cursor-not-allowed disabled:opacity-30`}
                >
                  Plan
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-4 text-foreground/5 opacity-40 group-hover/shelf-header:opacity-100 transition-all duration-500">
              <Database size={14} />
              <div className="w-4 h-[1px] bg-white/5" />
            </div>
          )}
        </div>

      {/* Scrollable Content with Refined Transitions */}
      <div className="flex-1 overflow-y-auto scrollbar-none hover:scrollbar-thin scrollbar-thumb-white/[0.03] hover:scrollbar-thumb-white/[0.06] scrollbar-track-transparent transition-all duration-700 relative">
        <AnimatePresence>
            {isUploading && (
                <motion.div
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    className="sticky top-0 left-0 right-0 h-[2px] z-50 overflow-hidden bg-emerald-500/10"
                >
                    <motion.div 
                        className="h-full bg-emerald-500 shadow-[0_0_12px_rgba(16,185,129,0.8)]"
                        initial={{ width: 0 }}
                        animate={{ width: `${uploadProgress}%` }}
                        transition={{ ease: "easeOut", duration: 0.15 }}
                    />
                </motion.div>
            )}
        </AnimatePresence>
        {viewMode === 'plan' ? planContent : resourcesContent}
      </div>

      {/* Floating Action Bar - Merged into Bottom Dock */}

      {/* Global Navigation / Action Dock (Morphing Capsule) */}
      <div className={`flex-shrink-0 transition-all duration-700 flex items-center ${
        collapsed ? 'px-0 py-5 min-h-24' : 'px-4 py-6 h-auto min-h-24'
      }`}>
        <motion.div
          layout
          transition={{ type: "spring", bounce: 0.2, duration: 0.6 }}
          className={`
            relative overflow-hidden w-full
            ${!collapsed ? 'bg-white/95 dark:bg-zinc-900/95 backdrop-blur-3xl border border-white/20 dark:border-white/10 shadow-[0_8px_32px_-8px_rgba(0,0,0,0.3)] ring-1 ring-white/5' : ''}
            ${!collapsed && selectedArray.length > 0 ? 'min-h-[88px]' : ''}
          `}
          style={{ borderRadius: 24 }}
        >
          <AnimatePresence mode="wait">
            {!collapsed && selectedArray.length > 0 ? (
              <motion.div
                key="action-content"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="flex flex-col gap-2 p-2.5"
              >
                <div className="flex items-center justify-between px-2 pt-0.5 relative z-10">
                  <div className="flex items-center gap-2">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]" />
                    <span className="text-[9px] font-bold text-muted-foreground uppercase tracking-[0.2em]">
                      {selectionLabel}
                    </span>
                  </div>
                  <button
                    onClick={() => {
                      setLocalSelected(new Set())
                      onSelectedPathsChange?.([])
                    }}
                    className="group/clear flex items-center gap-1.5 text-[9px] font-bold text-muted-foreground/40 hover:text-red-500/80 transition-all duration-500 uppercase tracking-widest"
                  >
                    <X size={10} className="opacity-40 group-hover/clear:opacity-100 group-hover/clear:rotate-90 transition-all" />
                    Clear
                  </button>
                </div>
                
                <div className="relative z-10">
                  <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 px-0.5 scrollbar-none max-w-full">
                    <ActionButton 
                      icon={<Plus size={13} />} 
                      label="引用" 
                      onClick={() => onAction?.('addToContext', selectedArray)} 
                    />
                    <div className="w-px h-3.5 bg-foreground/5 flex-shrink-0 mx-0.5" />
                    {skillsList.map((skill) => (
                      <ActionButton 
                        key={skill.path} 
                        icon={<Sparkles size={13} />} 
                        label={skill.label} 
                        onClick={() => onAction?.(skill.path, selectedArray)} 
                        variant="purple"
                        primary={localSelected.has(skill.path)}
                      />
                    ))}
                  </div>
                </div>
              </motion.div>
            ) : (
              <motion.div
                key="nav-content"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
                className="w-full"
              >
                {collapsed ? (
                  <div className="flex flex-col items-center justify-end w-full gap-5 pb-2">
                    <button
                      type="button"
                      onClick={() => { void handleCreateRun() }}
                      className="flex items-center justify-center w-9 h-9 rounded-xl bg-emerald-500/[0.06] border border-emerald-500/[0.1] text-emerald-400/60 hover:text-emerald-400 hover:bg-emerald-500/[0.12] active:scale-95 transition-all duration-700 shadow-sm shadow-emerald-500/5"
                      title="New Chat"
                    >
                      <Plus size={18} strokeWidth={2} />
                    </button>
                    
                    {projectId && (
                      <button
                        ref={historyTriggerRef}
                        type="button"
                        onClick={() => setIsHistoryOpen((prev) => !prev)}
                        className={`flex items-center justify-center w-9 h-9 rounded-xl transition-all duration-700 ${
                          isHistoryOpen 
                            ? 'bg-white/[0.08] text-emerald-400 shadow-sm' 
                            : 'text-foreground/20 hover:text-foreground/50 hover:bg-white/[0.04]'
                        }`}
                        title="History"
                      >
                        <History size={16} strokeWidth={2} />
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => navigate('/')}
                      className="flex items-center justify-center w-9 h-9 rounded-xl text-foreground/20 hover:text-foreground/50 hover:bg-white/[0.04] transition-all duration-700"
                      title="Home"
                    >
                      <Home size={16} />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-1 p-1">
                    <button
                      type="button"
                      onClick={() => navigate('/')}
                      className="group flex-1 flex items-center justify-center gap-2 h-9 rounded-2xl text-foreground/20 hover:text-foreground/50 hover:bg-white/[0.04] transition-all duration-700"
                      title="Home"
                    >
                      <Home size={14} className="group-hover:scale-110 transition-transform duration-700" />
                      {showLabels && <span className="text-[10px] font-bold tracking-[0.15em] uppercase">Home</span>}
                    </button>

                    <button
                      ref={historyTriggerRef}
                      type="button"
                      onClick={() => setIsHistoryOpen((prev) => !prev)}
                      className={`group flex-1 flex items-center justify-center gap-2 h-9 rounded-2xl transition-all duration-700 ${
                        isHistoryOpen
                          ? 'bg-white/[0.06] text-emerald-400'
                          : 'text-foreground/20 hover:text-foreground/50 hover:bg-white/[0.04]'
                      }`}
                    >
                      <History size={14} className="group-hover:scale-110 transition-transform duration-700" />
                      {showLabels && <span className="text-[10px] font-bold tracking-[0.15em] uppercase">History</span>}
                    </button>

                    <button
                      type="button"
                      onClick={() => { void handleCreateRun() }}
                      className="group flex-[1.1] flex items-center justify-center gap-2 h-9 rounded-2xl bg-emerald-500/[0.06] border border-emerald-500/[0.12] text-emerald-400/50 hover:text-emerald-400 hover:bg-emerald-500/[0.12] transition-all duration-700 shadow-sm"
                    >
                      <Plus size={14} strokeWidth={2} className="group-hover:rotate-90 transition-transform duration-700" />
                      {showLabels && <span className="text-[10px] font-bold tracking-[0.15em] uppercase">New</span>}
                    </button>
                  </div>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      </div>

      {/* History Popover */}
      {projectId && (
        <HistoryPopover
          projectId={projectId}
          projectName={projectName}
          isOpen={isHistoryOpen}
          onClose={() => setIsHistoryOpen(false)}
          triggerRef={historyTriggerRef}
          onProjectIdChange={onProjectIdChange}
          anchorPosition="bottom-left"
        />
      )}

      <input
        ref={uploaderRef}
        type="file"
        className="hidden"
        multiple
        onChange={(e) => {
          const fs = e.target.files ? Array.from(e.target.files) : []
          if (fs.length > 0) {
            void handleUpload(fs)
          }
          e.currentTarget.value = ''
        }}
      />
      <input
        ref={folderUploaderRef}
        type="file"
        className="hidden"
        multiple
        {...({ webkitdirectory: "" } as any)}
        onChange={(e) => {
          const fs = e.target.files ? Array.from(e.target.files) : []
          if (fs.length > 0) {
            void handleUpload(fs)
          }
          e.currentTarget.value = ''
        }}
      />
    </div>
  )
})

function ActionButton({
  icon,
  label,
  onClick,
  primary,
  variant = 'emerald',
}: {
  icon: React.ReactNode
  label: string
  onClick: () => void
  primary?: boolean
  variant?: 'emerald' | 'purple'
}) {
  const baseClasses = "flex items-center gap-1.5 px-3 py-1.5 rounded-xl transition-all active:scale-95 border text-[9px] font-bold tracking-tight uppercase whitespace-nowrap"
  
  const activeClasses = variant === 'purple' 
    ? 'bg-purple-50 dark:bg-purple-500/20 border-purple-200 dark:border-purple-500/30 text-purple-600 dark:text-purple-400'
    : 'bg-emerald-50 dark:bg-emerald-500/20 border-emerald-200 dark:border-emerald-500/30 text-emerald-600 dark:text-emerald-400'

  const inactiveClasses = 'bg-zinc-50 dark:bg-white/5 border-zinc-200 dark:border-white/10 text-muted-foreground hover:bg-zinc-100 dark:hover:bg-white/10 hover:text-foreground'

  return (
    <button
      onClick={onClick}
      className={`${baseClasses} ${primary ? activeClasses : inactiveClasses}`}
    >
      <span className="flex-shrink-0 opacity-80">{icon}</span>
      <span className="truncate max-w-[80px]">{label}</span>
    </button>
  )
}

