export type ToolPhase = 'natural_language' | 'preparing' | 'running' | 'approval' | 'error' | 'success'

export type ToolStatusInput = {
  tool_name?: string | null
  arguments?: any
  streamingArgs?: string | null
  phase: ToolPhase
  progress?: { percent?: number; current?: number; total?: number; unit?: string; label?: string } | null
}

export type ToolStatusOutput = {
  verb: string
  object: string
  capsuleText: string
  traceHeader: string
  detail?: string
}

function toStr(v: any): string {
  if (typeof v === 'string') return v
  if (v === null || v === undefined) return ''
  try { return String(v) } catch { return '' }
}

function truncate(s: string, max: number): string {
  const t = (s || '').trim()
  if (!t) return ''
  if (t.length <= max) return t
  return t.slice(0, Math.max(0, max - 1)).trimEnd() + '…'
}

export function toolVerb(toolNameRaw?: string | null): string {
  const toolName = toStr(toolNameRaw)
  switch (toolName) {
    case 'ReadFile': return 'Reading'
    case 'ListDir': return 'Listing'
    case 'Grep': return 'Searching'
    case 'WriteFile': return 'Writing'
    case 'SearchReplace': return 'Patching'
    case 'DeleteFile': return 'Deleting'
    case 'RestoreFile': return 'Restoring'
    case 'PermanentDeleteFile': return 'Purging'
    case 'Bash': return 'Executing'
    case 'CreatePlan': return 'Planning'
    case 'UpdatePlan': return 'Planning'
    case 'CheckPlan': return 'Checking plan'
    case 'FinishPlan': return 'Finalizing plan'
    case 'UseSkill': return '运用技能'
    case 'UseMemory': return '读取记忆'
    case 'WriteMemory': return '沉淀记忆'
    default: return toolName ? 'Working' : 'Working'
  }
}

function extractFromArgs(toolName: string, args: any): { object: string; detail?: string } {
  const a = args && typeof args === 'object' ? args : {}
  if (toolName === 'Bash') {
    const cmd = toStr(a.command)
    return { object: truncate(cmd, 80), detail: cmd }
  }
  if (toolName === 'Grep') {
    const pattern = toStr(a.pattern)
    return { object: truncate(pattern, 80), detail: pattern }
  }
  if (toolName === 'CreatePlan' || toolName === 'UpdatePlan') {
    const title = toStr(a.title)
    const step = toStr(a.step_id || a.stepId)
    const obj = title || step
    return { object: truncate(obj, 80), detail: obj }
  }
  if (toolName === 'UseSkill') {
    const skillName = toStr(a.name)
    const resource = toStr(a.resource)
    const obj = resource ? `${skillName} · ${resource}` : skillName
    return { object: truncate(obj, 120), detail: obj }
  }
  if (toolName === 'UseMemory') {
    const path = toStr(a.path)
    const skill = toStr(a.skill)
    const query = toStr(a.query)
    const obj = path || skill || query || '索引'
    return { object: truncate(obj, 120), detail: obj }
  }
  if (toolName === 'WriteMemory') {
    const title = toStr(a.title)
    const target = toStr(a.target)
    const kind = toStr(a.kind)
    const obj = title ? `${kind}: ${title}` : target
    return { object: truncate(obj, 120), detail: obj }
  }
  // Default: treat as file/path-based tool
  const path = toStr(a.path)
  const obj = path || toStr(a.pattern) || toStr(a.command)
  return { object: truncate(obj, 200), detail: obj }
}

function softExtractStreamingObject(toolName: string, streamingArgsRaw: string): { object: string; detail?: string } {
  const s = (streamingArgsRaw || '').trim()
  if (!s) return { object: '' }

  // These are intentionally "soft" regexes because streamingArgs can be partial JSON.
  const findField = (field: 'path' | 'command' | 'pattern' | 'title') => {
    const re = new RegExp(`"${field}"\\s*:\\s*"([\\s\\S]{0,4096})`)
    const m = s.match(re)
    if (!m) return ''
    // best-effort unescape for display
    return m[1].replace(/\\n/g, '\n').replace(/\\"/g, '"').replace(/\\\\/g, '\\')
  }

  if (toolName === 'Bash') {
    const cmd = findField('command')
    return { object: truncate(cmd, 80), detail: cmd }
  }
  if (toolName === 'Grep') {
    const pattern = findField('pattern')
    return { object: truncate(pattern, 80), detail: pattern }
  }
  if (toolName === 'CreatePlan' || toolName === 'UpdatePlan') {
    const title = findField('title')
    return { object: truncate(title, 80), detail: title }
  }
  if (toolName === 'UseSkill') {
    const reName = /"name"\s*:\s*"([\s\S]{0,256})/
    const reRes = /"resource"\s*:\s*"([\s\S]{0,256})/
    const nm = (s.match(reName) || [])[1]?.replace(/\\"/g, '"') || ''
    const res = (s.match(reRes) || [])[1]?.replace(/\\"/g, '"') || ''
    const obj = res ? `${nm} · ${res}` : nm
    return { object: truncate(obj, 120), detail: obj }
  }
  if (toolName === 'UseMemory') {
    const rePath = /"path"\s*:\s*"([\s\S]{0,256})/
    const reSkill = /"skill"\s*:\s*"([\s\S]{0,256})/
    const p = (s.match(rePath) || [])[1]?.replace(/\\"/g, '"') || ''
    const sk = (s.match(reSkill) || [])[1]?.replace(/\\"/g, '"') || ''
    const obj = p || sk || '索引'
    return { object: truncate(obj, 120), detail: obj }
  }
  if (toolName === 'WriteMemory') {
    const reTitle = /"title"\s*:\s*"([\s\S]{0,256})/
    const reTarget = /"target"\s*:\s*"([\s\S]{0,256})/
    const title = (s.match(reTitle) || [])[1]?.replace(/\\"/g, '"') || ''
    const target = (s.match(reTarget) || [])[1]?.replace(/\\"/g, '"') || ''
    const obj = title || target
    return { object: truncate(obj, 120), detail: obj }
  }
  const path = findField('path')
  if (path) return { object: truncate(path, 200), detail: path }
  const fallback = findField('pattern') || findField('command')
  return { object: truncate(fallback, 120), detail: fallback }
}

function formatProgress(p?: ToolStatusInput['progress']): string {
  if (!p) return ''
  const percent = typeof p.percent === 'number' ? Math.round(p.percent) : null
  const current = typeof p.current === 'number' ? p.current : null
  const total = typeof p.total === 'number' ? p.total : null
  const unit = toStr(p.unit)
  const label = toStr(p.label)

  if (percent !== null) {
    let s = `${percent}%`
    if (current !== null && total !== null && unit) s += ` (${current}/${total} ${unit})`
    else if (current !== null && total !== null) s += ` (${current}/${total})`
    if (label) s += ` · ${truncate(label, 40)}`
    return s
  }
  if (current !== null && total !== null) {
    let s = `${current}/${total}${unit ? ` ${unit}` : ''}`
    if (label) s += ` · ${truncate(label, 40)}`
    return s
  }
  if (label) return truncate(label, 60)
  return ''
}

export function formatToolStatus(input: ToolStatusInput): ToolStatusOutput {
  const toolName = toStr(input.tool_name) || ''

  // Natural language streaming (no tool)
  if (input.phase === 'natural_language') {
    return { verb: 'Composing', object: 'reply', capsuleText: 'Composing reply…', traceHeader: 'Composing reply…' }
  }

  const verb = toolVerb(toolName)

  // Prefer progress snapshot as the primary object while running.
  const progressText = input.phase === 'running' ? formatProgress(input.progress || undefined) : ''

  const fromArgs = extractFromArgs(toolName, input.arguments)
  const fromStreaming = softExtractStreamingObject(toolName, toStr(input.streamingArgs))
  const object = truncate(progressText || fromArgs.object || fromStreaming.object || '', 200)
  const detail = fromArgs.detail || fromStreaming.detail

  if (input.phase === 'preparing') {
    return {
      verb,
      object,
      capsuleText: object ? `Preparing ${verb} · ${object}` : `Preparing ${verb}`,
      traceHeader: object ? `Preparing ${verb} · ${object}` : `Preparing ${verb}`,
      detail,
    }
  }
  if (input.phase === 'approval') {
    const t = toolName || verb
    return { verb, object, capsuleText: `Waiting for you · ${t}`, traceHeader: `Waiting for you · ${t}`, detail }
  }
  if (input.phase === 'error') {
    const t = toolName || verb
    return { verb, object, capsuleText: `Needs attention · ${t}`, traceHeader: `Needs attention · ${t}`, detail }
  }
  if (input.phase === 'success') {
    const t = toolName || verb
    return { verb, object, capsuleText: `Done · ${t}`, traceHeader: `Done · ${t}`, detail }
  }

  // running
  const t = toolName || verb
  return { verb, object, capsuleText: `Running · ${t}`, traceHeader: `Running · ${t}`, detail }
}

