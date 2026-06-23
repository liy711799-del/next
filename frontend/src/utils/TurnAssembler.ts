/**
 * TurnAssembler — 统一 turns/parts 模型的 hydrate 与 SSE 两条路径。
 *
 * hydrate(turnDtos)  → ChatMessage[]   从 GET /turns 结果重建完整时间线
 * applyEvent(prev, env) → ChatMessage[]  处理 SSE canonical turn/part 事件
 *
 * 两条路径输出同一种 ChatMessage，保证 refresh/live 一致。
 */

import { ChatBlock, ChatMessage, StreamEnvelope, TurnDTO, TurnPart } from '@/types/chat'
import { ToolCallStatus } from '@/components/ToolStatusItem'

/** Track and suppress LangGraph-internal turns from the public chat timeline. */
export function createInternalTurnEventFilter(): (env: StreamEnvelope) => boolean {
  const internalTurnIds = new Set<string>()

  return (env: StreamEnvelope): boolean => {
    const data = env.payload || {}
    if (env.kind === 'turn_started') {
      const turnId = typeof data.turn_id === 'string' ? data.turn_id : ''
      const turnKind = typeof data.turn_kind === 'string' ? data.turn_kind : ''
      const anchorId = typeof data.anchor_turn_id === 'string' ? data.anchor_turn_id : ''
      if (turnId && (turnKind.startsWith('orchestration_') || internalTurnIds.has(anchorId))) {
        internalTurnIds.add(turnId)
        return true
      }
    }

    const candidateIds = [data.turn_id, data.message_id, data.assistant_message_id]
    return candidateIds.some(
      (value) => typeof value === 'string' && internalTurnIds.has(value),
    )
  }
}

// ── Helpers ──────────────────────────────────────────────────────────────────

function parseState(part: TurnPart): Record<string, any> {
  if (part.state) return part.state
  if (!part.state_json) return {}
  try {
    return JSON.parse(part.state_json)
  } catch {
    return {}
  }
}

/** 后端将 error_message 写在 part state 顶层；result.ok===false 时也可能仅有 result 内字段 */
function pickToolError(state: Record<string, any>): string | undefined {
  const top = typeof state.error_message === 'string' ? state.error_message.trim() : ''
  if (top) return top
  const r = state.result
  if (r && typeof r === 'object' && (r as any).ok === false) {
    const m = typeof (r as any).error_message === 'string' ? (r as any).error_message.trim() : ''
    const hint = typeof (r as any).hint === 'string' ? (r as any).hint.trim() : ''
    if (m && hint) return `${m}\n${hint}`
    if (m) return m
  }
  return undefined
}

function partToToolCallStatus(part: TurnPart): ToolCallStatus {
  const state = parseState(part)
  return {
    tool_call_id: part.tool_call_id || part.id,
    tool_name: state.tool_name || 'Tool',
    arguments: state.arguments,
    result: state.result,
    status: mapToolStatus(state.status),
    approval_id: state.approval_id,
    preview: state.preview,
    error: pickToolError(state),
  }
}

function mapToolStatus(s: string | undefined): ToolCallStatus['status'] {
  switch (s) {
    case 'done': return 'done'
    case 'error': return 'error'
    case 'approval_required': return 'approval_required'
    case 'rejected': return 'rejected'
    case 'running': return 'running'
    case 'planned': return 'planned'
    default: return 'running'
  }
}

function mapTurnStatus(s: string): ChatMessage['status'] {
  switch (s) {
    case 'done': return 'done'
    case 'error': return 'error'
    case 'interrupted': return 'interrupted'
    case 'awaiting_approval': return 'awaiting_approval'
    case 'streaming': return 'streaming'
    default: return 'done'
  }
}

// ── Hydrate ───────────────────────────────────────────────────────────────────

/**
 * Convert a list of TurnDTOs (from GET /turns) into ChatMessage[].
 * Superseded turns are excluded by default (backend already filters them).
 */
export function hydrateTurns(turns: TurnDTO[]): ChatMessage[] {
  const out: ChatMessage[] = []

  for (const turn of turns) {
    // Skip superseded turns (backend may include them if include_superseded=true).
    if (turn.superseded_by_turn_id) continue
    // Skip system control turns (stop markers etc.) — not user-visible.
    if (turn.role === 'system') continue

    if (turn.role === 'user') {
      const textPart = turn.parts.find((p) => p.type === 'text')
      out.push({
        id: turn.id,
        role: 'user',
        content: textPart?.content_text || '',
        status: 'done',
      })
      continue
    }

    if (turn.role === 'assistant') {
      const blocks: ChatBlock[] = []
      let aggregatedText = ''

      for (const part of turn.parts) {
        if (part.type === 'reasoning') {
          blocks.push({
            type: 'thinking',
            content: part.content_text || '',
            open: false,
          })
        } else if (part.type === 'text') {
          const text = part.content_text || ''
          if (text) {
            blocks.push({ type: 'text', content: text })
            aggregatedText += text
          }
        } else if (part.type === 'tool_call') {
          blocks.push({ type: 'tool', toolCall: partToToolCallStatus(part) })
        } else if (part.type === 'control_notice') {
          const state = parseState(part)
          blocks.push({
            type: 'control_notice',
            text: part.content_text || '',
            notice_kind: state.notice_kind,
            finish_reason: state.finish_reason,
            continuable: state.continuable,
          })
        }
        // tool_group and approval_notice: skip for now (tool_calls are already individual)
      }

      out.push({
        id: turn.id,
        role: 'assistant',
        content: aggregatedText,
        blocks,
        status: mapTurnStatus(turn.status),
        finish_reason: turn.finish_reason || undefined,
        continuable: Boolean(turn.continuable),
      })
    }
  }

  return out
}

// ── SSE Event Application ─────────────────────────────────────────────────────

function findToolBlockIndex(blocks: ChatBlock[], toolCallId: string): number {
  return blocks.findIndex((b) => b.type === 'tool' && b.toolCall.tool_call_id === toolCallId)
}

function findMessageIndex(messages: ChatMessage[], turnId: string): number {
  const lastIdx = messages.length - 1
  if (lastIdx >= 0 && messages[lastIdx].id === turnId) return lastIdx
  if (lastIdx >= 1 && messages[lastIdx - 1].id === turnId) return lastIdx - 1
  return messages.findIndex((m) => m.id === turnId)
}

function upsertRunningToolBlock(
  prev: ChatMessage[],
  turnId: string,
  toolCallId: string,
  patch: Partial<ToolCallStatus>,
): ChatMessage[] {
  const msgIdx = findMessageIndex(prev, turnId)
  if (msgIdx < 0) return prev

  const msg = { ...prev[msgIdx] }
  const blocks = [...(msg.blocks || [])]
  const bi = findToolBlockIndex(blocks, toolCallId)

  if (bi >= 0) {
    const existing = (blocks[bi] as Extract<ChatBlock, { type: 'tool' }>).toolCall
    blocks[bi] = {
      type: 'tool',
      toolCall: {
        ...existing,
        ...patch,
        tool_call_id: toolCallId,
      },
    }
  } else {
    blocks.push({
      type: 'tool',
      toolCall: {
        tool_call_id: toolCallId,
        tool_name: patch.tool_name || 'Tool',
        arguments: patch.arguments,
        status: 'running',
        ...patch,
      },
    })
  }

  msg.blocks = blocks
  msg.status = 'streaming'
  const next = [...prev]
  next[msgIdx] = msg
  return next
}

/**
 * Apply a canonical SSE event to the current message list.
 * Handles: turn_started, part_added, part_delta, part_state_changed, turn_finished, turn_superseded,
 * and provisional tool_call_started/args_delta/finished during LLM argument streaming.
 */
export function applyTurnEvent(prev: ChatMessage[], env: StreamEnvelope): ChatMessage[] {
  const { kind, payload: data } = env

  // ── turn_started ────────────────────────────────────────────────────────────
  if (kind === 'turn_started') {
    const turnId = data?.turn_id
    const role = data?.role
    if (!turnId) return prev

    if (role === 'user') {
      const content = data?.content || ''
      // Optimistic merge: if a local_ placeholder with same content exists, replace it.
      const localIdx = prev.findLastIndex(
        (m) => m.role === 'user' && m.id.startsWith('local_') && m.content === content
      )
      if (localIdx >= 0) {
        const next = [...prev]
        next[localIdx] = { ...next[localIdx], id: turnId }
        return next
      }
      if (prev.some((m) => m.id === turnId)) return prev
      return [...prev, { id: turnId, role: 'user', content, status: 'done' }]
    }

    if (role === 'assistant') {
      if (prev.some((m) => m.id === turnId)) return prev
      const anchorId = data?.anchor_turn_id
      const newMsg: ChatMessage = {
        id: turnId,
        role: 'assistant',
        content: '',
        blocks: [],
        status: 'streaming',
      }
      // Insert after anchor user turn if present.
      if (anchorId) {
        const ai = prev.findLastIndex((m) => m.id === anchorId)
        if (ai >= 0) {
          const next = [...prev]
          next.splice(ai + 1, 0, newMsg)
          return next
        }
      }
      return [...prev, newMsg]
    }

    return prev
  }

  // ── part_added ──────────────────────────────────────────────────────────────
  if (kind === 'part_added') {
    const turnId = data?.turn_id
    const partId = data?.part_id
    const type = data?.type
    if (!turnId || !partId) return prev

    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev

    const msg = { ...prev[msgIdx] }
    const blocks = [...(msg.blocks || [])]

    if (type === 'reasoning') {
      blocks.push({ type: 'thinking', content: '', open: true })
    } else if (type === 'text') {
      const initial = String(data?.text || data?.delta || '')
      blocks.push({ type: 'text', content: initial })
      if (initial) {
        msg.content = (msg.content || '') + initial
      }
    } else if (type === 'tool_call') {
      const state = data?.state || {}
      const tcId = data?.tool_call_id || partId
      const existingIdx = findToolBlockIndex(blocks, tcId)
      if (existingIdx >= 0) {
        const existing = (blocks[existingIdx] as Extract<ChatBlock, { type: 'tool' }>).toolCall
        blocks[existingIdx] = {
          type: 'tool',
          toolCall: {
            ...existing,
            tool_name: state.tool_name || existing.tool_name,
            arguments: state.arguments ?? existing.arguments,
            status: mapToolStatus(state.status),
            error: pickToolError(state) ?? existing.error,
          },
        }
      } else {
        const tc: ToolCallStatus = {
          tool_call_id: tcId,
          tool_name: state.tool_name || 'Tool',
          arguments: state.arguments,
          status: mapToolStatus(state.status),
          error: pickToolError(state),
        }
        blocks.push({ type: 'tool', toolCall: tc })
      }
    } else if (type === 'control_notice') {
      blocks.push({
        type: 'control_notice',
        text: data?.text || '',
        notice_kind: data?.notice_kind,
        finish_reason: data?.finish_reason,
        continuable: data?.continuable,
      })
    }

    msg.blocks = blocks
    const next = [...prev]
    next[msgIdx] = msg
    return next
  }

  // ── part_delta ──────────────────────────────────────────────────────────────
  if (kind === 'part_delta') {
    const turnId = data?.turn_id
    const type = data?.type
    const delta = data?.delta || ''
    if (!turnId || !delta) return prev

    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev

    const msg = { ...prev[msgIdx] }
    const blocks = [...(msg.blocks || [])]

    if (type === 'reasoning') {
      // Append to last thinking block.
      const ti = findLastIndex(blocks, (b) => b.type === 'thinking')
      if (ti >= 0) {
        const tb = blocks[ti] as Extract<ChatBlock, { type: 'thinking' }>
        blocks[ti] = { ...tb, content: tb.content + delta, open: true }
      } else {
        blocks.push({ type: 'thinking', content: delta, open: true })
      }
    } else if (type === 'text') {
      // Append to last text block.
      const ti = findLastIndex(blocks, (b) => b.type === 'text')
      if (ti >= 0) {
        const tb = blocks[ti] as Extract<ChatBlock, { type: 'text' }>
        blocks[ti] = { ...tb, content: tb.content + delta }
      } else {
        blocks.push({ type: 'text', content: delta })
      }
      msg.content = (msg.content || '') + delta
    }

    msg.blocks = blocks
    msg.status = 'streaming'
    const next = [...prev]
    next[msgIdx] = msg
    return next
  }

  // ── part_state_changed ──────────────────────────────────────────────────────
  if (kind === 'part_state_changed') {
    const turnId = data?.turn_id
    const tcId = data?.tool_call_id
    const state = data?.state || {}
    if (!turnId || !tcId) return prev

    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev

    const msg = { ...prev[msgIdx] }
    const blocks = [...(msg.blocks || [])]
    const bi = blocks.findIndex((b) => b.type === 'tool' && b.toolCall.tool_call_id === tcId)

    if (bi >= 0) {
      const existing = (blocks[bi] as Extract<ChatBlock, { type: 'tool' }>).toolCall
      const err = pickToolError(state)
      blocks[bi] = {
        type: 'tool',
        toolCall: {
          ...existing,
          status: mapToolStatus(state.status),
          result: state.result ?? existing.result,
          approval_id: state.approval_id ?? existing.approval_id,
          preview: state.preview ?? existing.preview,
          error: err ?? existing.error,
        },
      }
    }

    msg.blocks = blocks
    const next = [...prev]
    next[msgIdx] = msg
    return next
  }

  // ── part_finished ───────────────────────────────────────────────────────────
  if (kind === 'part_finished') {
    const turnId = data?.turn_id
    const type = data?.type
    if (!turnId) return prev

    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev

    const msg = { ...prev[msgIdx] }
    const blocks = [...(msg.blocks || [])]

    if (type === 'reasoning') {
      // Auto-collapse finished reasoning blocks.
      const ti = findLastIndex(blocks, (b) => b.type === 'thinking')
      if (ti >= 0) {
        const tb = blocks[ti] as Extract<ChatBlock, { type: 'thinking' }>
        blocks[ti] = { ...tb, open: false }
      }
    }

    msg.blocks = blocks
    const next = [...prev]
    next[msgIdx] = msg
    return next
  }

  // ── turn_finished ───────────────────────────────────────────────────────────
  if (kind === 'turn_finished') {
    const turnId = data?.turn_id
    if (!turnId) return prev

    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev

    const msg = { ...prev[msgIdx] }
    const finishReason = data?.finish_reason || 'done'
    const status = data?.status || 'done'

    msg.status = mapTurnStatus(status)
    msg.finish_reason = finishReason
    msg.continuable = Boolean(data?.continuable)

    // Auto-collapse all thinking blocks on completion.
    if (msg.blocks) {
      msg.blocks = msg.blocks.map((b) => {
        if (b.type === 'thinking') return { ...b, open: false }
        return b
      })
    }

    // Settle any still-running tool blocks on suspension outcomes.
    if (
      finishReason === 'approval_required' ||
      finishReason === 'waiting_for_plan_confirm' ||
      finishReason === 'waiting_for_tool' ||
      finishReason === 'interrupted'
    ) {
      if (msg.blocks) {
        msg.blocks = msg.blocks.map((b) => {
          if (b.type === 'tool' && b.toolCall.status === 'running' && !b.toolCall.result) {
            return { ...b, toolCall: { ...b.toolCall, status: 'planned' as const } }
          }
          return b
        })
      }
    }

    const next = [...prev]
    next[msgIdx] = msg
    return next
  }

  // ── turn_superseded ─────────────────────────────────────────────────────────
  if (kind === 'turn_superseded') {
    const oldId = data?.old_turn_id
    if (!oldId) return prev
    // Remove the superseded assistant turn from the visible list.
    return prev.filter((m) => m.id !== oldId)
  }

  // ── tool_call_started (LLM streaming; provisional UI before part_added) ─────
  if (kind === 'tool_call_started') {
    const turnId = data?.turn_id
    const tcId = data?.tool_call_id
    if (!turnId || !tcId) return prev
    return upsertRunningToolBlock(prev, turnId, tcId, {
      tool_name: typeof data?.tool_name === 'string' ? data.tool_name : 'Tool',
      status: 'running',
    })
  }

  // ── tool_call_args_delta (LLM streaming tool arguments) ─────────────────────
  if (kind === 'tool_call_args_delta') {
    const turnId = data?.turn_id
    const tcId = data?.tool_call_id
    if (!turnId || !tcId) return prev
    const patch: Partial<ToolCallStatus> = { status: 'running' }
    if (typeof data?.tool_name === 'string' && data.tool_name) {
      patch.tool_name = data.tool_name
    }
    return upsertRunningToolBlock(prev, turnId, tcId, patch)
  }

  // ── tool_call_finished (LLM finished assembling one tool call) ──────────────
  if (kind === 'tool_call_finished') {
    const turnId = data?.turn_id
    const tcId = data?.tool_call_id
    if (!turnId || !tcId) return prev
    const patch: Partial<ToolCallStatus> = { status: 'running' }
    if (typeof data?.tool_name === 'string' && data.tool_name) {
      patch.tool_name = data.tool_name
    }
    if (data?.arguments !== undefined) {
      patch.arguments = data.arguments
    }
    return upsertRunningToolBlock(prev, turnId, tcId, patch)
  }

  // ── error_event ─────────────────────────────────────────────────────────────
  if (kind === 'error_event') {
    const turnId = data?.turn_id
    if (!turnId) return prev
    const msgIdx = findMessageIndex(prev, turnId)
    if (msgIdx < 0) return prev
    const next = [...prev]
    next[msgIdx] = { ...next[msgIdx], status: 'error' }
    return next
  }

  return prev
}

export function applyTurnEvents(prev: ChatMessage[], envs: StreamEnvelope[]): ChatMessage[] {
  if (envs.length === 0) return prev

  let next = prev
  let pendingDelta: StreamEnvelope | null = null

  const flushDelta = () => {
    if (!pendingDelta) return
    next = applyTurnEvent(next, pendingDelta)
    pendingDelta = null
  }

  for (const env of envs) {
    if (env.kind !== 'part_delta') {
      flushDelta()
      next = applyTurnEvent(next, env)
      continue
    }

    const turnId = env.payload?.turn_id
    const type = env.payload?.type
    const delta = env.payload?.delta
    if (!turnId || !type || !delta) {
      flushDelta()
      next = applyTurnEvent(next, env)
      continue
    }

    if (
      pendingDelta
      && pendingDelta.payload?.turn_id === turnId
      && pendingDelta.payload?.type === type
    ) {
      const current = pendingDelta as StreamEnvelope
      const currentPayload = current.payload as Record<string, unknown>
      pendingDelta = Object.assign({}, current, {
        payload: Object.assign({}, currentPayload, {
          delta: `${String(currentPayload.delta || '')}${String(delta)}`,
        }),
      })
    } else {
      flushDelta()
      pendingDelta = env
    }
  }

  flushDelta()
  return next
}

// ── Approval sync ─────────────────────────────────────────────────────────────

/**
 * Overlay approval snapshot onto tool blocks (same as before, but turn-aware).
 */
export function syncApprovalsIntoMessages(
  msgs: ChatMessage[],
  approvalMap: Map<string, any>
): ChatMessage[] {
  if (approvalMap.size === 0) return msgs
  return msgs.map((m) => {
    if (m.role !== 'assistant' || !m.blocks) return m
    if (!m.blocks.some((b) => b.type === 'tool')) return m
    return {
      ...m,
      blocks: m.blocks.map((b) => {
        if (b.type !== 'tool') return b
        const tc = b.toolCall
        const snap = approvalMap.get(tc.tool_call_id)
        if (!snap) return b
        return {
          ...b,
          toolCall: {
            ...tc,
            approval_id: snap.id,
            arguments: snap.arguments || tc.arguments,
            result: snap.status === 'executed' ? (snap.result || tc.result) : tc.result,
            preview: snap.preview || tc.preview,
            status: (
              snap.status === 'executed' ? 'done' :
              snap.status === 'rejected' ? 'rejected' :
              tc.status
            ) as ToolCallStatus['status'],
          },
        }
      }),
    }
  })
}

// ── Utils ─────────────────────────────────────────────────────────────────────

function findLastIndex<T>(arr: T[], pred: (item: T) => boolean): number {
  for (let i = arr.length - 1; i >= 0; i--) {
    if (pred(arr[i])) return i
  }
  return -1
}
