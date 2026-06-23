import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * 右侧 Inspector Dock 的 tab 状态机。
 * Live Trace 是隐式的固定首 tab（id=TRACE_TAB_ID，不可关），文件作为可关 tab。
 * 纯函数（addOrFocusTab / removeTab）便于单测；hook 只是薄封装 + 路径规范化。
 */

export const TRACE_TAB_ID = 'trace'
export const LLM_DEBUG_TAB_ID = 'llm-debug'

export interface FileTab {
  id: string
  path: string
  title: string
}

export interface DockState {
  fileTabs: FileTab[]
  activeTabId: string
}

export type FileRevisionMap = Record<string, number>

/** '/a/b/c.py' → 'c.py'；空路径回退原值。 */
export function basename(path: string): string {
  const trimmed = path.replace(/\/+$/, '')
  const idx = trimmed.lastIndexOf('/')
  return idx >= 0 ? trimmed.slice(idx + 1) || trimmed : trimmed
}

export function normalizeDockPath(path: string): string {
  return path.startsWith('/') ? path : `/${path}`
}

function tabIdForPath(path: string): string {
  return `file:${path}`
}

/** 纯函数：仅对指定路径自增 revision，便于单测。 */
export function bumpFileRevision(revisions: FileRevisionMap, rawPath: string): FileRevisionMap {
  const path = normalizeDockPath(rawPath)
  return { ...revisions, [path]: (revisions[path] ?? 0) + 1 }
}

/** 打开/聚焦预览文件：仅保留当前一个文件 tab（不累积历史列表）。 */
export function addOrFocusTab(_state: DockState, rawPath: string): DockState {
  const path = normalizeDockPath(rawPath)
  const tab: FileTab = { id: tabIdForPath(path), path, title: basename(path) }
  return { fileTabs: [tab], activeTabId: tab.id }
}

/** 关闭一个文件 tab：若关的是当前激活，激活相邻 tab，无文件 tab 时回落到 Trace。 */
export function removeTab(state: DockState, id: string): DockState {
  const idx = state.fileTabs.findIndex((t) => t.id === id)
  if (idx === -1) return state
  const fileTabs = state.fileTabs.filter((t) => t.id !== id)

  if (state.activeTabId !== id) {
    return { fileTabs, activeTabId: state.activeTabId }
  }
  // 关掉的是激活 tab：优先激活原位置的后一个，否则前一个，否则 Trace
  const next = fileTabs[idx] ?? fileTabs[idx - 1]
  return { fileTabs, activeTabId: next ? next.id : TRACE_TAB_ID }
}

interface PersistedDock {
  collapsed: boolean
  fileTabs: FileTab[]
  activeTabId: string
}

const STORAGE_PREFIX = 'atoms.dock.'

function storageKey(projectId: string | null): string | null {
  return projectId ? `${STORAGE_PREFIX}${projectId}` : null
}

function loadPersisted(projectId: string | null): PersistedDock | null {
  const key = storageKey(projectId)
  if (!key) return null
  try {
    const raw = sessionStorage.getItem(key)
    if (!raw) return null
    const p = JSON.parse(raw) as PersistedDock
    if (!Array.isArray(p.fileTabs)) return null
    const activeFile = p.fileTabs.find((t) => t.id === p.activeTabId)
      ?? p.fileTabs[p.fileTabs.length - 1]
    const fileTabs = activeFile ? [activeFile] : []
    const activeTabId = activeFile
      ? activeFile.id
      : (p.activeTabId === LLM_DEBUG_TAB_ID ? LLM_DEBUG_TAB_ID : TRACE_TAB_ID)
    return { collapsed: p.collapsed, fileTabs, activeTabId }
  } catch {
    return null
  }
}

/**
 * 右侧 Dock 状态 hook。按项目持久化到 sessionStorage（仅跨刷新；关标签页即清），
 * 恢复展开/收起与当前预览文件（单文件，不保留历史 tab 列表）。Trace 内容仍由 execution_log 水合。
 */
export function useRightDock(projectId: string | null) {
  const initial = loadPersisted(projectId)
  const [state, setState] = useState<DockState>(
    initial ? { fileTabs: initial.fileTabs, activeTabId: initial.activeTabId } : { fileTabs: [], activeTabId: TRACE_TAB_ID },
  )
  const [collapsed, setCollapsed] = useState<boolean>(initial ? initial.collapsed : true)
  // 按路径失效：Agent 写文件后仅 bump 对应 path，避免无关预览重载。
  const [fileRevisionByPath, setFileRevisionByPath] = useState<FileRevisionMap>({})
  const fileRevisionByPathRef = useRef<FileRevisionMap>(fileRevisionByPath)
  fileRevisionByPathRef.current = fileRevisionByPath

  // 切换项目时从 sessionStorage 重新水合（首个 projectId 已在 lazy init 处理）
  const hydratedFor = useRef<string | null>(initial !== null || !projectId ? projectId : null)
  useEffect(() => {
    if (!projectId || hydratedFor.current === projectId) return
    hydratedFor.current = projectId
    const p = loadPersisted(projectId)
    setState(p ? { fileTabs: p.fileTabs, activeTabId: p.activeTabId } : { fileTabs: [], activeTabId: TRACE_TAB_ID })
    setCollapsed(p ? p.collapsed : true)
    setFileRevisionByPath({})
  }, [projectId])

  // 持久化（仅在已水合的当前项目下写入）
  useEffect(() => {
    const key = storageKey(projectId)
    if (!key || hydratedFor.current !== projectId) return
    try {
      sessionStorage.setItem(key, JSON.stringify({ collapsed, fileTabs: state.fileTabs, activeTabId: state.activeTabId }))
    } catch { /* storage full / unavailable — 忽略 */ }
  }, [projectId, collapsed, state])

  const openFile = useCallback((path: string) => {
    setState((s) => addOrFocusTab(s, path))
    setCollapsed(false)
  }, [])

  const closeTab = useCallback((id: string) => {
    setState((s) => removeTab(s, id))
  }, [])

  const activateTab = useCallback((id: string) => {
    setState((s) => (s.activeTabId === id ? s : { ...s, activeTabId: id }))
  }, [])

  /** Agent 写/改指定路径后调用，仅该 path 的 FileViewer 会重取。 */
  const markFileChanged = useCallback((rawPath: string) => {
    setFileRevisionByPath((prev) => bumpFileRevision(prev, rawPath))
  }, [])

  const getFileRevision = useCallback((rawPath: string | null | undefined): number => {
    if (!rawPath) return 0
    const path = normalizeDockPath(rawPath)
    return fileRevisionByPathRef.current[path] ?? 0
  }, [])

  return {
    collapsed,
    setCollapsed,
    fileTabs: state.fileTabs,
    activeTabId: state.activeTabId,
    activePath: state.fileTabs.find((t) => t.id === state.activeTabId)?.path ?? null,
    fileRevisionByPath,
    getFileRevision,
    openFile,
    closeTab,
    activateTab,
    markFileChanged,
  }
}
