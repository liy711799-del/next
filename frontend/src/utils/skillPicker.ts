import type { FileTreeNode } from '@/api/client'

/** Legacy workspace skill directory names → canonical kebab-case display id. */
const LEGACY_SKILL_DIR_ALIASES: Record<string, string> = {
  analyze: 'data-analysis',
  guide_generation: 'guide-generation',
  modeling: 'industrial-modeling',
  schema: 'schema-extraction',
  trigger_workflow: 'register-workflow',
  Continuous_Manufacturing_Data_Analysis: 'manufacturing-data-qa-analysis',
  Continuous_Manufacturing_Process_Extraction: 'process-understanding-extraction',
  enterprise_industry_presearch: 'enterprise-industry-presearch',
  industrial_process_presearch: 'industrial-process-presearch',
}

/** Canonical top-level skill id → concise Chinese display name. */
export const SKILL_ZH_LABELS: Record<string, string> = {
  training: '小模型训练',
  'industrial-process-presearch': '工艺流程预研',
  'enterprise-industry-presearch': '企业行业预研',
  'research-playbook': '研究编排',
  'scientific-brainstorming': '科研发散',
  'scientific-critical-thinking': '证据审查',
  'literature-review': '文献综述',
  'paper-lookup': '论文检索',
  'citation-management': '引用管理',
  'hypothesis-generation': '假设形成',
  'exploratory-data-analysis': '数据初探',
  'statistical-analysis': '统计验证',
  'what-if-oracle': '情景推演',
  diagnosis: '系统诊断',
  'data-analysis': '工业数据分析',
  'manufacturing-data-qa-analysis': '连续制造数据',
  'process-understanding-extraction': '连续制造工艺',
  'guide-generation': '建模指南',
  'industrial-modeling': '全要素建模',
  'schema-extraction': 'Schema 抽取',
  'register-workflow': 'Workflow 注册',
  'developing-launchpad-workflow-package': 'LaunchPad 工作流包',
  'chart-diagram-qa': '图表视觉验收',
}

const TRAINING_ENTRY_SUBDIR = 'auto-ml-orchestrator'

export type SkillEntry = {
  /** Relative path to SKILL.md, e.g. atoms/skills/data-analysis/SKILL.md */
  path: string
  /** Canonical kebab-case id (top-level directory) */
  name: string
  /** UI label: 中文名（english-id） */
  label: string
  /** Top-level directory under atoms/skills/ */
  dir: string
}

/** First path segment after atoms/skills/ (e.g. training/01-…/SKILL.md → training). */
export function topLevelSkillIdFromPath(skillPath: string): string | null {
  const p = (skillPath || '').replace(/^\//, '')
  const parts = p.split('/').filter(Boolean)
  const skillsIdx = parts.indexOf('skills')
  if (skillsIdx === -1 || parts.length < skillsIdx + 2) return null
  return parts[skillsIdx + 1] ?? null
}

/** Parent directory name of a skill SKILL.md path. */
export function skillDirFromSkillMdPath(skillMdPath: string): string | null {
  const p = (skillMdPath || '').replace(/^\//, '')
  const parts = p.split('/').filter(Boolean)
  const skillsIdx = parts.indexOf('skills')
  if (skillsIdx === -1 || parts.length < skillsIdx + 2) return null
  if (parts[parts.length - 1] !== 'SKILL.md') return null
  return parts[parts.length - 2] ?? null
}

/** Map a skill directory (or SKILL.md path) to canonical kebab-case display name. */
export function canonicalSkillDisplayName(dirOrPath: string): string {
  let dir = dirOrPath
  if (dirOrPath.includes('/')) {
    const topLevel = topLevelSkillIdFromPath(dirOrPath)
    if (topLevel) {
      dir = topLevel
    } else {
      const extracted = skillDirFromSkillMdPath(dirOrPath)
      if (extracted) dir = extracted
    }
  }
  if (LEGACY_SKILL_DIR_ALIASES[dir]) return LEGACY_SKILL_DIR_ALIASES[dir]
  if (dir.includes('_')) return dir.replace(/_/g, '-')
  return dir
}

/** Picker-only: Chinese display name without english id suffix. */
export function formatSkillZhLabel(canonicalId: string): string {
  return SKILL_ZH_LABELS[canonicalId] ?? canonicalId
}

/** Format UI label as 中文名（english-id）; falls back to english id. */
export function formatSkillDisplayLabel(canonicalId: string): string {
  const zh = SKILL_ZH_LABELS[canonicalId]
  return zh ? `${formatSkillZhLabel(canonicalId)}（${canonicalId}）` : canonicalId
}

const SUMMARY_MAX_LEN = 36

function collapseWhitespace(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

function truncateSummary(text: string, maxLen = SUMMARY_MAX_LEN): string {
  const cleaned = collapseWhitespace(text)
  if (cleaned.length <= maxLen) return cleaned
  return `${cleaned.slice(0, maxLen)}…`
}

/** Parse YAML frontmatter from SKILL.md header text; returns description if present. */
export function parseSkillFrontmatter(text: string): { description: string } {
  if (!text.startsWith('---')) return { description: '' }
  const end = text.indexOf('\n---', 3)
  if (end === -1) return { description: '' }
  const block = text.slice(3, end)

  // Multiline: description: | followed by indented lines
  const pipeMatch = block.match(/^description:\s*\|\s*\n((?:[ \t]+.+\n?)+)/m)
  if (pipeMatch) {
    const lines = pipeMatch[1]
      .split('\n')
      .map((line) => line.replace(/^[ \t]+/, ''))
      .filter((line) => line.length > 0)
    return { description: lines.join(' ') }
  }

  // Single-line: description: ...
  const inlineMatch = block.match(/^description:\s*(.+)$/m)
  if (inlineMatch) {
    return { description: collapseWhitespace(inlineMatch[1].replace(/^['"]|['"]$/g, '')) }
  }

  return { description: '' }
}

/**
 * Extract a one-line picker summary from SKILL.md description (三段式规范).
 * 1. With 【…】 tag: text after 】 before 适用：
 * 2. Without tag: first sentence before 。
 * 3. Fallback: truncate to 36 chars
 */
export function extractSkillPickerSummary(description: string): string {
  const raw = collapseWhitespace(description)
  if (!raw) return ''

  const bracketMatch = raw.match(/【[^】]+】(.+)/)
  if (bracketMatch) {
    const afterTag = bracketMatch[1]
    const beforeScope = afterTag.split(/适用[：:]/)[0] ?? afterTag
    const cleaned = collapseWhitespace(beforeScope.replace(/[。.]+$/, ''))
    if (cleaned) return truncateSummary(cleaned)
  }

  const firstSentence = raw.split(/[。.]/)[0]?.trim()
  if (firstSentence) return truncateSummary(firstSentence)

  return truncateSummary(raw)
}

/** Canonical top-level skill id for a path (SKILL.md or any path under atoms/skills/). */
export function extractSkillName(path: string): string | null {
  const topLevel = topLevelSkillIdFromPath(path)
  if (topLevel) return canonicalSkillDisplayName(topLevel)
  return null
}

function preferSkillEntry(candidate: SkillEntry, incumbent: SkillEntry): SkillEntry {
  // Prefer top-level SKILL.md (atoms/skills/{name}/SKILL.md).
  const candidateIsTopLevel = candidate.path === `atoms/skills/${candidate.dir}/SKILL.md`
  const incumbentIsTopLevel = incumbent.path === `atoms/skills/${incumbent.dir}/SKILL.md`
  if (candidateIsTopLevel && !incumbentIsTopLevel) return candidate
  if (incumbentIsTopLevel && !candidateIsTopLevel) return incumbent

  // Prefer directory that already matches canonical kebab-case id (post-migration layout).
  if (candidate.dir === candidate.name && incumbent.dir !== incumbent.name) return candidate
  if (incumbent.dir === incumbent.name && candidate.dir !== candidate.name) return incumbent

  // training: prefer orchestrator entry point.
  if (candidate.name === 'training') {
    if (candidate.path.includes(`/${TRAINING_ENTRY_SUBDIR}/`)) return candidate
    if (incumbent.path.includes(`/${TRAINING_ENTRY_SUBDIR}/`)) return incumbent
  }

  return candidate.path.length < incumbent.path.length ? candidate : incumbent
}

function makeSkillEntry(relPath: string, topLevelId: string): SkillEntry {
  const name = canonicalSkillDisplayName(topLevelId)
  return {
    path: relPath,
    dir: topLevelId,
    name,
    label: formatSkillDisplayLabel(name),
  }
}

/**
 * Collect skills from workspace file tree: one UI row per top-level atoms/skills/ directory.
 * Nested training/* sub-skills collapse into a single "training" row.
 * Only files named SKILL.md under atoms/skills/ qualify (not arbitrary .md files).
 */
export function collectSkillsFromTree(tree: FileTreeNode | null): SkillEntry[] {
  if (!tree) return []

  const byCanonicalName = new Map<string, SkillEntry>()

  const walk = (node: FileTreeNode) => {
    const pathStr = node.path || ''
    if (
      node.type === 'file' &&
      pathStr.includes('atoms/skills/') &&
      pathStr.endsWith('/SKILL.md')
    ) {
      const rel = pathStr.replace(/^\//, '')
      const topLevelId = topLevelSkillIdFromPath(rel)
      if (!topLevelId) return
      const entry = makeSkillEntry(rel, topLevelId)
      const existing = byCanonicalName.get(entry.name)
      byCanonicalName.set(
        entry.name,
        existing ? preferSkillEntry(entry, existing) : entry,
      )
    }
    if (node.children) {
      for (const child of node.children) walk(child)
    }
  }

  walk(tree)

  return Array.from(byCanonicalName.values()).sort(
    (a, b) => a.name.localeCompare(b.name) || a.path.localeCompare(b.path),
  )
}
