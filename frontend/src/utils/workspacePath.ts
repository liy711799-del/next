/** Workspace-relative path prefixes (must match backend write allowlist semantics). */
export const WORKSPACE_PREFIXES = [
  'lab/',
  'products/',
  'input/',
  'atoms/',
  'solutions/',
  'archive/',
  'ATOMS.md',
] as const

const EXTERNAL_SCHEME_RE = /^(https?:|mailto:|#|javascript:)/i

/** Strip markdown adornment and stray punctuation from a path fragment. */
export function sanitizePathFragment(raw: string): string {
  return raw
    .trim()
    .replace(/^[/\\]+/, '')
    .replace(/^@+/, '')
    .replace(/^[*`~]+/, '')
    .replace(/[*`~]+$/, '')
    .replace(/[.,;:!?，。；：！？)）\]]+$/, '')
    .trim()
}

/**
 * Normalize a href/path to a workspace-rooted absolute path (`/lab/...`), or null if not a workspace path.
 */
export function normalizeWorkspacePath(href: string): string | null {
  const cleaned = sanitizePathFragment(href || '')
  if (!cleaned) return null
  if (EXTERNAL_SCHEME_RE.test(cleaned)) return null

  if (cleaned === 'ATOMS.md') return '/ATOMS.md'

  const matchesPrefix = WORKSPACE_PREFIXES.some((prefix) => {
    if (prefix === 'ATOMS.md') return false
    return cleaned.startsWith(prefix) || cleaned === prefix.slice(0, -1)
  })
  if (!matchesPrefix) return null

  return `/${cleaned}`
}

export function isWorkspacePath(href: string): boolean {
  return normalizeWorkspacePath(href) !== null
}

function joinRelativePath(baseDir: string, rel: string): string {
  const parts = baseDir.replace(/^\/+/, '').split('/').filter(Boolean)
  for (const seg of rel.replace(/^\/+/, '').split('/')) {
    if (seg === '..') {
      if (parts.length) parts.pop()
    } else if (seg !== '.') {
      parts.push(seg)
    }
  }
  return parts.join('/')
}

/** Report convention: products/reports/*.md often references ../diagrams/*.png under lab/diagrams/. */
function normalizeDiagramHref(href: string): string {
  return href.replace(/^\.\.\/diagrams\//, 'lab/diagrams/')
}

/**
 * Resolve a markdown image src to a workspace-relative path for files/raw API, or null.
 * Handles absolute workspace paths, ../diagrams/ aliases, and paths relative to the hosting .md file.
 */
export function resolveWorkspaceImagePath(src: string, mdPath?: string | null): string | null {
  const trimmed = (src || '').trim()
  if (!trimmed || EXTERNAL_SCHEME_RE.test(trimmed) || /^data:/i.test(trimmed)) return null

  const candidates = [trimmed, normalizeDiagramHref(trimmed)]
  if (mdPath) {
    const baseDir = mdPath.replace(/^\/+/, '').replace(/\/[^/]*$/, '')
    candidates.push(joinRelativePath(baseDir, trimmed), joinRelativePath(baseDir, normalizeDiagramHref(trimmed)))
  }

  for (const candidate of candidates) {
    const ws = normalizeWorkspacePath(candidate)
    if (ws) return ws.replace(/^\//, '')
  }
  return null
}
