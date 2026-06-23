import { memo, useMemo } from 'react'

import type { FileTreeNode } from '@/api/client'
import { getFileKind } from '@/utils/fileKind'
import { formatSkillDisplayLabel } from '@/utils/skillPicker'
import { resolveMentionNodeKind } from '@/utils/workspaceFileView'
import { extractSkillName } from '@/utils/workspaceMentions'
import { normalizeWorkspacePath } from '@/utils/workspacePath'

type ChipVariant = 'default' | 'compact'

type Props = {
  path: string
  onOpen: (path: string, e?: React.MouseEvent) => void
  children?: React.ReactNode
  variant?: ChipVariant
  fileTree?: FileTreeNode | null
}

type Tone = 'skill' | 'folder' | 'file'

function toneForPath(normalized: string, mentionKind: ReturnType<typeof resolveMentionNodeKind>): Tone {
  const rel = normalized.replace(/^\//, '')
  if (rel.startsWith('atoms/skills/')) return 'skill'
  if (mentionKind === 'dir') return 'folder'
  return 'file'
}

function badgeLabel(normalized: string, mentionKind: ReturnType<typeof resolveMentionNodeKind>): string {
  const rel = normalized.replace(/^\//, '')
  if (rel.startsWith('atoms/skills/')) return 'SKILL'
  if (mentionKind === 'dir') return 'DIR'

  const kind = getFileKind(normalized)
  const lower = normalized.toLowerCase()
  if (kind === 'image') {
    const ext = lower.slice(lower.lastIndexOf('.'))
    if (ext === '.jpg' || ext === '.jpeg') return 'JPG'
    if (ext === '.webp') return 'WEBP'
    if (ext === '.gif') return 'GIF'
    return 'PNG'
  }
  if (kind === 'pdf') return 'PDF'
  if (kind === 'docx') return 'Word'
  if (kind === 'xlsx') return 'Excel'
  if (kind === 'text' && (lower.endsWith('.md') || lower.endsWith('.markdown'))) return '报告'
  return 'FILE'
}

const TONE_STYLES: Record<Tone, { chip: string; badge: string }> = {
  skill: {
    chip: 'bg-purple-500/10 text-purple-600 dark:text-purple-400 hover:bg-purple-500/20 border-purple-500/20',
    badge: 'bg-purple-500/20 opacity-70',
  },
  folder: {
    chip: 'bg-blue-500/10 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 border-blue-500/20',
    badge: 'bg-blue-500/20 opacity-70',
  },
  file: {
    chip: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/20 border-emerald-500/20',
    badge: 'bg-emerald-500/20 opacity-70',
  },
}

function displayLabel(normalized: string, children: React.ReactNode): string {
  const childText =
    typeof children === 'string'
      ? children.trim()
      : Array.isArray(children)
        ? children.map((c) => (typeof c === 'string' ? c : '')).join('').trim()
        : ''

  if (childText) return childText

  const rel = normalized.replace(/^\//, '')
  if (rel.startsWith('atoms/skills/')) {
    const skill = extractSkillName(normalized)
    if (skill) return formatSkillDisplayLabel(skill)
  }
  return rel.split('/').pop() || rel
}

export const WorkspacePathChip = memo(function WorkspacePathChip(props: Props) {
  const { path, onOpen, children, variant = 'default', fileTree = null } = props

  const normalized = useMemo(() => normalizeWorkspacePath(path), [path])
  const mentionKind = useMemo(
    () => (normalized ? resolveMentionNodeKind(normalized, fileTree) : 'unknown' as const),
    [normalized, fileTree],
  )
  const tone = useMemo(
    () => (normalized ? toneForPath(normalized, mentionKind) : 'file'),
    [normalized, mentionKind],
  )
  const badge = useMemo(
    () => (normalized ? badgeLabel(normalized, mentionKind) : 'FILE'),
    [normalized, mentionKind],
  )
  const label = useMemo(() => (normalized ? displayLabel(normalized, children) : ''), [normalized, children])
  const styles = TONE_STYLES[tone]
  const rel = normalized?.replace(/^\//, '') ?? ''

  const compact = variant === 'compact'

  if (!normalized) return null

  return (
    <button
      type="button"
      onMouseDown={(e) => e.stopPropagation()}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        onOpen(normalized, e)
      }}
      className={[
        'not-prose inline-flex items-center gap-1.5 mx-0.5 px-1.5 py-0.5 rounded-md',
        'transition-all duration-150 font-mono border align-baseline cursor-pointer',
        'no-underline hover:scale-[1.02]',
        compact ? 'text-[11px] max-w-none' : 'text-[12px] max-w-[240px]',
        styles.chip,
      ].join(' ')}
      title={tone === 'folder' ? `打开文件夹 · ${rel}` : `点击预览 · ${rel}`}
      aria-label={tone === 'folder' ? `打开文件夹：${rel}` : `打开预览：${rel}`}
    >
      <span
        className={[
          'flex-shrink-0 px-1 py-0.5 rounded-[4px] text-[9px] font-bold tracking-tighter leading-none',
          styles.badge,
        ].join(' ')}
      >
        {badge}
      </span>
      <span className={compact ? 'leading-none' : 'truncate max-w-[240px] leading-none'}>{label}</span>
    </button>
  )
})
