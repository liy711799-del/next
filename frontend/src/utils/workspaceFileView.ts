import type { FileTreeNode } from '@/api/client'
import { normalizeWorkspacePath } from '@/utils/workspacePath'

export type WorkspaceLayer = 'input' | 'process' | 'output' | 'atoms_md' | 'hidden'

export type FlatFileItem = {
  layer: WorkspaceLayer
  displayName: string
  subtitle?: string
  path: string
}

export type WorkspaceLayerKey = 'input' | 'process' | 'output' | 'archive'

export const WORKSPACE_LAYER_ORDER: WorkspaceLayerKey[] = ['input', 'process', 'output', 'archive']

export const LAYER_LABELS: Record<WorkspaceLayerKey, { zh: string; en: string }> = {
  input: { zh: '项目资料', en: 'Input' },
  process: { zh: '分析过程', en: 'Process' },
  output: { zh: '输出成果', en: 'Output' },
  archive: { zh: '回收站', en: 'Recycle Bin' },
}

export type GroupedWorkspaceView = {
  input: FlatFileItem[]
  process: FlatFileItem[]
  output: FlatFileItem[]
  atomsMd: FlatFileItem | null
}

function normalizeRel(path: string): string {
  return path.replace(/^\//, '').toLowerCase()
}

/** System-seeded workspace files: kept on disk, hidden from UI. Paths are workspace-relative, lowercase. */
export const SYSTEM_MANAGED_WORKSPACE_PATHS = new Set([
  'lab/scripts/matplotlib_cjk.py',
])

export function isSystemManagedWorkspacePath(path: string): boolean {
  return SYSTEM_MANAGED_WORKSPACE_PATHS.has(normalizeRel(path))
}

/** Classify a workspace-relative file path into a UI layer. */
export function classifyPath(path: string): WorkspaceLayer {
  const rel = normalizeRel(path)

  if (isSystemManagedWorkspacePath(path)) return 'hidden'
  if (rel === 'atoms.md') return 'atoms_md'
  if (rel.startsWith('archive/') || rel === 'archive') return 'hidden'
  if (rel.startsWith('atoms/') || rel === 'atoms') return 'hidden'
  if (rel.startsWith('input/') || rel === 'input') return 'input'
  if (rel.startsWith('products/') || rel === 'products') return 'output'
  if (rel.startsWith('lab/') || rel === 'lab') return 'process'
  if (rel.startsWith('solutions/') || rel === 'solutions') return 'process'

  // Root-level files and any other non-hidden paths (e.g. user-created folders) → Process
  return 'process'
}

/** Parent path relative to workspace root, for duplicate basename disambiguation. */
export function parentSubtitle(path: string): string {
  const rel = path.replace(/^\//, '')
  const parts = rel.split('/')
  if (parts.length <= 1) return ''
  parts.pop()
  return parts.join('/')
}

function layerSortKey(layer: WorkspaceLayer): number {
  switch (layer) {
    case 'atoms_md':
      return -1
    case 'input':
      return 0
    case 'process':
      return 1
    case 'output':
      return 2
    default:
      return 99
  }
}

export function flattenWorkspaceTree(tree: FileTreeNode | null): FlatFileItem[] {
  if (!tree) return []

  const rawItems: FlatFileItem[] = []

  const walk = (node: FileTreeNode) => {
    if (node.type === 'file') {
      const layer = classifyPath(node.path)
      if (layer === 'hidden') return
      rawItems.push({
        layer,
        displayName: node.name,
        path: node.path,
      })
      return
    }
    for (const c of node.children || []) walk(c)
  }

  walk(tree)

  const groups = new Map<string, FlatFileItem[]>()
  for (const item of rawItems) {
    const key = `${item.layer}\0${item.displayName.toLowerCase()}`
    const arr = groups.get(key) ?? []
    arr.push(item)
    groups.set(key, arr)
  }

  const result: FlatFileItem[] = []
  for (const items of groups.values()) {
    if (items.length === 1) {
      result.push(items[0]!)
    } else {
      for (const item of items) {
        result.push({
          ...item,
          subtitle: parentSubtitle(item.path),
        })
      }
    }
  }

  result.sort((a, b) => {
    const layerCmp = layerSortKey(a.layer) - layerSortKey(b.layer)
    if (layerCmp !== 0) return layerCmp
    const nameCmp = a.displayName.localeCompare(b.displayName)
    if (nameCmp !== 0) return nameCmp
    return a.path.localeCompare(b.path)
  })

  return result
}

export function groupByLayer(items: FlatFileItem[]): GroupedWorkspaceView {
  const input: FlatFileItem[] = []
  const process: FlatFileItem[] = []
  const output: FlatFileItem[] = []
  let atomsMd: FlatFileItem | null = null

  for (const item of items) {
    switch (item.layer) {
      case 'atoms_md':
        atomsMd = item
        break
      case 'input':
        input.push(item)
        break
      case 'process':
        process.push(item)
        break
      case 'output':
        output.push(item)
        break
      default:
        break
    }
  }

  return { input, process, output, atomsMd }
}

export function buildWorkspaceView(tree: FileTreeNode | null): GroupedWorkspaceView {
  return groupByLayer(flattenWorkspaceTree(tree))
}

export type LayerOpenState = Record<WorkspaceLayerKey, boolean>

export const DEFAULT_LAYER_OPEN: LayerOpenState = {
  input: true,
  process: true,
  output: true,
  archive: false,
}

export const INPUT_PATH = '/input'
export const INPUT_RAW_PATH = '/input/raw'
export const INPUT_FEISHU_PATH = '/input/feishu'

function normalizeTreePath(path: string): string {
  if (!path || path === '/') return '/'
  return `/${path.replace(/^\/+/, '').replace(/\/+$/, '')}`
}

export type MentionNodeKind = 'dir' | 'file' | 'unknown'

/** True when path denotes a workspace directory (trailing slash or tree node type). */
export function isWorkspaceDirectoryPath(path: string, tree: FileTreeNode | null): boolean {
  if (!path) return false
  if (path.endsWith('/') && path !== '/') return true
  const normalized = normalizeWorkspacePath(path)
  if (!normalized || !tree) return false
  const node = findTreeSubtree(tree, normalized)
  return node?.type === 'dir'
}

/** Resolve whether an @-mention path refers to a workspace file or directory. */
export function resolveMentionNodeKind(path: string, tree: FileTreeNode | null): MentionNodeKind {
  if (path.endsWith('/') && path !== '/') return 'dir'
  const normalized = normalizeWorkspacePath(path)
  if (!normalized) return 'unknown'
  if (!tree) return 'unknown'
  const node = findTreeSubtree(tree, normalized)
  if (!node) return 'unknown'
  return node.type === 'dir' ? 'dir' : 'file'
}

/** Locate a directory subtree by workspace-relative path (e.g. `/input/raw`). */
export function findTreeSubtree(tree: FileTreeNode | null, targetPath: string): FileTreeNode | null {
  if (!tree) return null
  const target = normalizeTreePath(targetPath)
  if (normalizeTreePath(tree.path) === target) return tree
  for (const child of tree.children ?? []) {
    const found = findTreeSubtree(child, targetPath)
    if (found) return found
  }
  return null
}

/** DFS file paths under a tree node (directories only; order matches UI walk). */
/** Whether `path` is selected directly or via a selected ancestor directory. */
export function isPathInSelection(
  path: string,
  selected: Set<string>,
  tree: FileTreeNode | null,
): boolean {
  if (selected.has(path)) return true
  if (!tree) return false
  for (const p of selected) {
    const node = findTreeSubtree(tree, p)
    if (node?.type !== 'dir') continue
    const prefix = p === '/' ? '/' : `${p}/`
    if (path.startsWith(prefix)) return true
  }
  return false
}

export function collectTreeFilePaths(node: FileTreeNode | null): string[] {
  if (!node) return []
  const paths: string[] = []
  const walk = (n: FileTreeNode) => {
    if (n.type === 'file') {
      if (!isSystemManagedWorkspacePath(n.path)) paths.push(n.path)
      return
    }
    for (const c of n.children ?? []) walk(c)
  }
  walk(node)
  return paths
}

export function countTreeFiles(node: FileTreeNode | null): number {
  return collectTreeFilePaths(node).length
}

/** Strip system-managed files from a tree node (dirs kept until pruneEmptyDirs). */
function filterSystemManagedNodes(node: FileTreeNode): FileTreeNode | null {
  if (node.type === 'file') {
    return isSystemManagedWorkspacePath(node.path) ? null : node
  }
  const children = (node.children ?? [])
    .map(filterSystemManagedNodes)
    .filter((c): c is FileTreeNode => c !== null)
  return { ...node, children }
}

/** Remove directory nodes that contain no files in their subtree. */
export function pruneEmptyDirs(node: FileTreeNode): FileTreeNode | null {
  if (node.type === 'file') return node
  const children = (node.children ?? [])
    .map(pruneEmptyDirs)
    .filter((c): c is FileTreeNode => c !== null)
  if (children.length === 0) return null
  return { ...node, children }
}

/** Pruned `/input` subtree; UI shows its children (raw/, feishu/, etc.). */
export function extractInputSubtree(tree: FileTreeNode | null): FileTreeNode | null {
  const sub = findTreeSubtree(tree, INPUT_PATH)
  return sub ? pruneEmptyDirs(sub) : null
}

export function extractInputRawSubtree(tree: FileTreeNode | null): FileTreeNode | null {
  const sub = findTreeSubtree(tree, INPUT_RAW_PATH)
  return sub ? pruneEmptyDirs(sub) : null
}

/** Pruned `/input/feishu` subtree; UI shows under fixed label「飞书文档」. */
export function extractInputFeishuSubtree(tree: FileTreeNode | null): FileTreeNode | null {
  const sub = findTreeSubtree(tree, INPUT_FEISHU_PATH)
  return sub ? pruneEmptyDirs(sub) : null
}

export function countInputLayerFiles(
  rawTree: FileTreeNode | null,
  feishuTree: FileTreeNode | null,
): number {
  return countTreeFiles(rawTree) + countTreeFiles(feishuTree)
}

export const PRODUCTS_PATH = '/products'
export const ARCHIVE_TRASH_PATH = '/archive/trash'

/** Pruned `/products` subtree; UI shows its children (products folder hidden). */
export function extractProductsSubtree(tree: FileTreeNode | null): FileTreeNode | null {
  const sub = findTreeSubtree(tree, PRODUCTS_PATH)
  return sub ? pruneEmptyDirs(sub) : null
}

/** Pruned `/archive/trash` subtree; UI shows deleted files (trash folder hidden). */
export function extractArchiveTrashSubtree(tree: FileTreeNode | null): FileTreeNode | null {
  const sub = findTreeSubtree(tree, ARCHIVE_TRASH_PATH)
  return sub ? pruneEmptyDirs(sub) : null
}

const PROCESS_MOUNT_PATHS = ['/lab', '/solutions'] as const

const SKIP_PROCESS_ROOT_NAMES = new Set([
  'archive',
  'atoms',
  'input',
  'products',
  'lab',
  'solutions',
])

function isSkippedProcessRootChild(path: string): boolean {
  const rel = normalizeRel(path)
  if (rel === 'atoms.md') return true
  const top = rel.split('/')[0] ?? ''
  return SKIP_PROCESS_ROOT_NAMES.has(top)
}

/** Top-level process nodes: children of lab/solutions (mount dirs hidden) plus other root paths. */
export function extractProcessTreeRoots(tree: FileTreeNode | null): FileTreeNode[] {
  if (!tree) return []
  const roots: FileTreeNode[] = []

  for (const mount of PROCESS_MOUNT_PATHS) {
    const sub = findTreeSubtree(tree, mount)
    const filtered = sub ? filterSystemManagedNodes(sub) : null
    const pruned = filtered ? pruneEmptyDirs(filtered) : null
    if (pruned?.children) {
      roots.push(...pruned.children)
    }
  }

  for (const child of tree.children ?? []) {
    if (isSkippedProcessRootChild(child.path)) continue
    const filtered = filterSystemManagedNodes(child)
    const pruned = filtered ? pruneEmptyDirs(filtered) : null
    if (pruned) roots.push(pruned)
  }

  return roots
}

export function countProcessTreeFiles(roots: FileTreeNode[]): number {
  return roots.reduce((sum, root) => sum + countTreeFiles(root), 0)
}

/** Ordered visible file paths for shift-select range (respects layer open state; ATOMS.md always included). */
export function visibleFlatFilePaths(
  view: GroupedWorkspaceView,
  layerOpen: LayerOpenState,
  inputRawTree?: FileTreeNode | null,
  inputFeishuTree?: FileTreeNode | null,
  processTreeRoots?: FileTreeNode[],
  productsSubtree?: FileTreeNode | null,
  archiveTrashSubtree?: FileTreeNode | null,
): string[] {
  const paths: string[] = []
  for (const layer of WORKSPACE_LAYER_ORDER) {
    if (!layerOpen[layer]) continue
    if (layer === 'input') {
      if (inputFeishuTree) paths.push(...collectTreeFilePaths(inputFeishuTree))
      if (inputRawTree) paths.push(...collectTreeFilePaths(inputRawTree))
      continue
    }
    if (layer === 'process' && processTreeRoots) {
      for (const root of processTreeRoots) {
        paths.push(...collectTreeFilePaths(root))
      }
      continue
    }
    if (layer === 'output' && productsSubtree) {
      paths.push(...collectTreeFilePaths(productsSubtree))
      continue
    }
    if (layer === 'archive' && archiveTrashSubtree) {
      paths.push(...collectTreeFilePaths(archiveTrashSubtree))
      continue
    }
    if (layer === 'process' || layer === 'output') {
      for (const item of view[layer]) {
        paths.push(item.path)
      }
    }
  }
  if (view.atomsMd) {
    paths.push(view.atomsMd.path)
  }
  return paths
}
