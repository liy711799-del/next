import type { FileTreeNode } from '@/api/client'
import { isWorkspaceDirectoryPath, resolveMentionNodeKind } from '@/utils/workspaceFileView'
import { isWorkspacePath, normalizeWorkspacePath, sanitizePathFragment } from '@/utils/workspacePath'

/** Characters that terminate an @mention path (aligned with ChatPage tokenize). */
export const MENTION_STOP_CHARS = new Set([
  ' ', '\n', '\t', '\r', ',', '，', '。', '!', '?', '！', '？', ':', ';', '：', '；',
  '[', ']', '(', ')', '（', '）', '{', '}', '<', '>', '「', '」', '`', '"', "'",
  '*', '~',
])

export type MentionToken = { type: 'text' | 'mention'; content: string; path?: string }

/** Scan @mention at index `i` (must point to '@'). Returns path and end index, or null. */
export function scanMentionAt(text: string, i: number): { path: string; end: number } | null {
  if (text[i] !== '@') return null

  if (text[i + 1] === '「') {
    let j = i + 2
    while (j < text.length) {
      if (text[j] === '」') {
        const path = sanitizePathFragment(text.slice(i + 2, j))
        if (!path) return null
        return { path, end: j + 1 }
      }
      j++
    }
    return null
  }

  let j = i + 1
  while (j < text.length && !MENTION_STOP_CHARS.has(text[j])) j++
  if (j <= i + 1) return null
  const path = sanitizePathFragment(text.slice(i + 1, j))
  if (!path) return null
  return { path, end: j }
}

/** Split text into plain text and @mention tokens. */
export function tokenizeMentions(text: string): MentionToken[] {
  if (!text) return []
  const tokens: MentionToken[] = []
  let i = 0
  while (i < text.length) {
    if (text[i] === '@') {
      const hit = scanMentionAt(text, i)
      if (hit) {
        tokens.push({
          type: 'mention',
          content: text.slice(i, hit.end),
          path: hit.path,
        })
        i = hit.end
        continue
      }
      tokens.push({ type: 'text', content: '@' })
      i += 1
      continue
    }

    const nextAt = text.indexOf('@', i)
    if (nextAt === -1) {
      tokens.push({ type: 'text', content: text.slice(i) })
      break
    }
    tokens.push({ type: 'text', content: text.slice(i, nextAt) })
    i = nextAt
  }
  return tokens
}

type MdSegment = { text: string; protected: boolean }

/** Split markdown into code-protected vs transformable segments. */
function splitMarkdownProtected(md: string): MdSegment[] {
  const segments: MdSegment[] = []
  let i = 0
  while (i < md.length) {
    if (md.startsWith('```', i)) {
      const end = md.indexOf('```', i + 3)
      const fenceEnd = end === -1 ? md.length : end + 3
      segments.push({ text: md.slice(i, fenceEnd), protected: true })
      i = fenceEnd
      continue
    }
    if (md[i] === '`') {
      let j = i + 1
      while (j < md.length && md[j] !== '`') j++
      const inlineEnd = j < md.length ? j + 1 : md.length
      segments.push({ text: md.slice(i, inlineEnd), protected: true })
      i = inlineEnd
      continue
    }
    let next = md.length
    const fenceAt = md.indexOf('```', i)
    const inlineAt = md.indexOf('`', i)
    if (fenceAt !== -1) next = Math.min(next, fenceAt)
    if (inlineAt !== -1) next = Math.min(next, inlineAt)
    segments.push({ text: md.slice(i, next), protected: false })
    i = next
  }
  return segments
}

function escapeMarkdownLinkText(label: string): string {
  return label.replace(/\\/g, '\\\\').replace(/\[/g, '\\[').replace(/\]/g, '\\]')
}

const IMAGE_LINK_RE = /!\[([^\]]*)\]\(([^)]+)\)/g

/** Normalize report-relative diagram paths to workspace-rooted paths when recognizable. */
function normalizeImageHref(href: string): string {
  const trimmed = href.trim()
  const fromDiagrams = trimmed.replace(/^\.\.\/diagrams\//, 'lab/diagrams/')
  if (fromDiagrams !== trimmed && normalizeWorkspacePath(fromDiagrams)) return fromDiagrams
  return trimmed
}

/** Demote markdown images to links so Chat renders chips instead of inline <img>. */
function demoteImageLinksInText(text: string): string {
  return text.replace(IMAGE_LINK_RE, (_match, alt: string, href: string) => {
    const normalizedHref = normalizeImageHref(href)
    return `[${escapeMarkdownLinkText(alt)}](${normalizedHref})`
  })
}

/** Convert workspace @mentions in non-code regions to markdown links for react-markdown. */
function transformMentionsInText(text: string): string {
  const demoted = demoteImageLinksInText(text)
  const tokens = tokenizeMentions(demoted)
  return tokens
    .map((token) => {
      if (token.type === 'text') return token.content
      const normalized = normalizeWorkspacePath(token.path || '')
      if (!normalized) return token.content
      const basename = normalized.split('/').pop() || normalized
      const href = normalized.replace(/^\//, '')
      return `[${escapeMarkdownLinkText(basename)}](${href})`
    })
    .join('')
}

/**
 * Preprocess assistant markdown: turn @workspace/path into clickable markdown links.
 * Skips fenced and inline code blocks.
 */
export function preprocessWorkspaceMentions(md: string): string {
  if (!md) return md
  return splitMarkdownProtected(md)
    .map((seg) => (seg.protected ? seg.text : transformMentionsInText(seg.text)))
    .join('')
}

/** True when mention path resolves to a known workspace location. */
export function isWorkspaceMention(path: string): boolean {
  return isWorkspacePath(path)
}

export { extractSkillName } from '@/utils/skillPicker'

const MENTION_SKILL_CHIP =
  'bg-purple-500/20 text-purple-600 dark:text-purple-400 ring-purple-500/30'
const MENTION_FOLDER_CHIP =
  'bg-blue-500/15 text-blue-600 dark:text-blue-400 ring-blue-500/25'
const MENTION_FILE_CHIP =
  'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 ring-emerald-500/25'

/** Workspace-relative path for @mention; directories use trailing slash for folder chip styling. */
export function formatWorkspaceMentionRelPath(path: string, tree: FileTreeNode | null): string {
  let relPath = path.startsWith('/') ? path.slice(1) : path
  if (isWorkspaceDirectoryPath(path, tree) && relPath && !relPath.endsWith('/')) {
    relPath = `${relPath}/`
  }
  return relPath
}

/** Input overlay chip classes: skills purple, folders blue, files green. */
export function mentionInputChipClass(path: string, tree: FileTreeNode | null): string {
  const base = 'rounded-[4px] py-[1px] ring-1 ring-inset'
  const rel = path.replace(/^\//, '')
  if (rel.startsWith('atoms/skills/')) return `${base} ${MENTION_SKILL_CHIP}`
  if (resolveMentionNodeKind(path, tree) === 'dir') return `${base} ${MENTION_FOLDER_CHIP}`
  return `${base} ${MENTION_FILE_CHIP}`
}
