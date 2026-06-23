/**
 * Live Trace 渲染层格式化：把工具参数 / 耗时 / 结构化 result 转成
 * 可读、可截断、不会撑破布局的展示数据。纯函数，便于单测。
 */

export interface TraceParamRow {
  label: string
  value: string
  /** 该行值是否为可点击的工作区路径（WriteFile/SearchReplace 等） */
  isPath?: boolean
}

export interface TraceBigField {
  label: string
  /** 已截断的预览文本（不含完整 27KB+ 原文） */
  value: string
  /** 原始字符数 */
  charCount: number
  /** 是否发生了截断 */
  truncated: boolean
}

export interface TraceParameters {
  summaryRows: TraceParamRow[]
  bigFields: TraceBigField[]
  /** 折叠在「Raw parameters」里的 JSON：大字段已被占位符替换，不含原始大文本 */
  rawJson: string
}

export interface TraceResultRow {
  label: string
  value: string
  /** 高亮（如「下一步必须 CreatePlan」） */
  emphasis?: boolean
  /** 错误态展示 */
  error?: boolean
}

/** 单个大字段的预览上限（字符）。超过则截断并标注 `…(+N chars)`。 */
export const BIG_FIELD_PREVIEW_LIMIT = 4000

/** 各工具的「大字段」名——这些字段不进 rawJson 原文，单独截断展示。 */
const BIG_FIELD_KEYS: Record<string, string[]> = {
  WriteFile: ['content'],
  Write: ['content'],
  SearchReplace: ['diff', 'old_string', 'new_string'],
  StrReplace: ['diff', 'old_string', 'new_string'],
}

/** 哪些工具的哪个字段是可点击预览的工作区路径。 */
const PATH_KEY_BY_TOOL: Record<string, string> = {
  WriteFile: 'path',
  Write: 'path',
  SearchReplace: 'path',
  StrReplace: 'path',
  ReadFile: 'path',
  ReadDocument: 'path',
}

function truncate(value: string, limit = BIG_FIELD_PREVIEW_LIMIT): { value: string; truncated: boolean } {
  if (value.length <= limit) return { value, truncated: false }
  const extra = value.length - limit
  return { value: `${value.slice(0, limit)}\n…(+${extra} chars)`, truncated: true }
}

/**
 * 把工具参数拆成：摘要行 + 大字段（独立滚动区，截断）+ rawJson（大字段占位，避免
 * 序列化 27KB 阻塞主线程）。
 */
export function formatTraceParameters(toolName: string, args: unknown): TraceParameters {
  if (!args || typeof args !== 'object') {
    return { summaryRows: [], bigFields: [], rawJson: args === undefined ? '' : JSON.stringify(args, null, 2) }
  }

  const obj = args as Record<string, unknown>
  const bigKeys = BIG_FIELD_KEYS[toolName] ?? []
  const pathKey = PATH_KEY_BY_TOOL[toolName]

  const bigFields: TraceBigField[] = []
  for (const key of bigKeys) {
    const raw = obj[key]
    if (typeof raw === 'string' && raw.length > 0) {
      const { value, truncated } = truncate(raw)
      bigFields.push({ label: key, value, charCount: raw.length, truncated })
    }
  }

  const summaryRows: TraceParamRow[] = []

  // Plan 类：渲染步骤摘要
  if ((toolName === 'CreatePlan' || toolName === 'UpdatePlan') && Array.isArray(obj.steps)) {
    if (typeof obj.title === 'string' && obj.title.trim()) {
      summaryRows.push({ label: 'Title', value: obj.title.trim() })
    }
    obj.steps.forEach((step, i) => {
      if (!step || typeof step !== 'object') return
      const s = step as Record<string, unknown>
      const title = typeof s.title === 'string' ? s.title : `Step ${i + 1}`
      const done = typeof s.done_criteria === 'string' && s.done_criteria.trim() ? ` · ${s.done_criteria.trim()}` : ''
      summaryRows.push({ label: `#${i + 1}`, value: `${title}${done}` })
    })
  }

  // 路径行（可点击预览）
  if (pathKey && typeof obj[pathKey] === 'string' && (obj[pathKey] as string).trim()) {
    summaryRows.push({ label: pathKey, value: (obj[pathKey] as string).trim(), isPath: true })
  }

  // rawJson：把大字段替换成占位符，避免把 27KB 原文塞进字符串
  const rawClone: Record<string, unknown> = { ...obj }
  for (const key of bigKeys) {
    if (typeof rawClone[key] === 'string') {
      rawClone[key] = `<${(rawClone[key] as string).length} chars>`
    }
  }
  // Plan steps 在摘要里已展示，rawJson 里压成数量占位，避免冗长
  if ((toolName === 'CreatePlan' || toolName === 'UpdatePlan') && Array.isArray(rawClone.steps)) {
    rawClone.steps = `<${(rawClone.steps as unknown[]).length} steps>`
  }

  return { summaryRows, bigFields, rawJson: JSON.stringify(rawClone, null, 2) }
}

/**
 * 工具执行时长。注意：水合（刷新）后的 startTime/endTime 是 seq 序号而非
 * 墙钟毫秒，无法换算成时间，此时返回 '' —— 只在实时会话（ms 时间戳）展示。
 */
export function formatDuration(startTime: number, endTime?: number): string {
  if (!endTime) return ''
  // seq 序号通常远小于 1e12；只有真正的 epoch ms 时间戳才计算时长
  if (startTime < 1e12) return ''
  const ms = endTime - startTime
  if (ms < 0) return ''
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

/**
 * 后端结构化 result 的可读摘要（仅实时会话可用；刷新水合不携带 result）。
 * 把 UseSkill 的 plan_trigger / CreatePlan 的 message 这类高价值证据提到 Trace。
 */
export function summarizeToolResult(toolName: string, result: unknown): TraceResultRow[] {
  if (!result || typeof result !== 'object') return []
  const r = result as Record<string, any>
  const rows: TraceResultRow[] = []

  if (toolName === 'UseSkill') {
    if (typeof r.skill === 'string' && r.skill) rows.push({ label: 'Skill', value: r.skill })
    if (Array.isArray(r.resources)) rows.push({ label: 'Resources', value: `${r.resources.length} 个` })
    const instruction = r.plan_trigger?.instruction ?? r.plan_hint
    if (typeof instruction === 'string' && instruction.trim()) {
      rows.push({ label: '下一步', value: instruction.trim(), emphasis: true })
    }
    return rows
  }

  if (toolName === 'CreatePlan' || toolName === 'UpdatePlan') {
    if (typeof r.message === 'string' && r.message.trim()) {
      rows.push({ label: '结果', value: r.message.trim() })
    }
    return rows
  }

  // 通用错误摘要
  if (r.ok === false && typeof r.error_message === 'string' && r.error_message.trim()) {
    rows.push({ label: '错误', value: r.error_message.trim(), error: true })
  }
  return rows
}
