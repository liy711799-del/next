import { describe, expect, it } from 'vitest'

import { applyTurnEvent, createInternalTurnEventFilter } from '@/utils/TurnAssembler'
import type { ChatMessage, StreamEnvelope } from '@/types/chat'

const TURN = 'turn_asst_1'

function env(kind: string, payload: Record<string, unknown>): StreamEnvelope {
  return {
    project_id: 'p1',
    run_id: 'r1',
    seq: 1,
    kind,
    payload,
  }
}

function seedAssistant(): ChatMessage[] {
  return applyTurnEvent([], env('turn_started', { turn_id: TURN, role: 'assistant' }))
}

describe('applyTurnEvent provisional tool streaming', () => {
  it('tool_call_started inserts a running placeholder before part_added', () => {
    let msgs = seedAssistant()
    msgs = applyTurnEvent(
      msgs,
      env('tool_call_started', { turn_id: TURN, tool_call_id: 'tc_1' }),
    )

    const blocks = msgs[0].blocks || []
    expect(blocks).toHaveLength(1)
    expect(blocks[0]).toMatchObject({
      type: 'tool',
      toolCall: { tool_call_id: 'tc_1', tool_name: 'Tool', status: 'running' },
    })
  })

  it('tool_call_args_delta updates tool_name on existing placeholder', () => {
    let msgs = seedAssistant()
    msgs = applyTurnEvent(
      msgs,
      env('tool_call_started', { turn_id: TURN, tool_call_id: 'tc_1' }),
    )
    msgs = applyTurnEvent(
      msgs,
      env('tool_call_args_delta', {
        turn_id: TURN,
        tool_call_id: 'tc_1',
        tool_name: 'CreatePlan',
        delta: '{"title":',
      }),
    )

    const tc = (msgs[0].blocks?.[0] as { type: 'tool'; toolCall: { tool_name: string } }).toolCall
    expect(tc.tool_name).toBe('CreatePlan')
    expect(msgs[0].blocks).toHaveLength(1)
  })

  it('part_added merges into placeholder instead of duplicating', () => {
    let msgs = seedAssistant()
    msgs = applyTurnEvent(
      msgs,
      env('tool_call_started', { turn_id: TURN, tool_call_id: 'tc_1' }),
    )
    msgs = applyTurnEvent(
      msgs,
      env('part_added', {
        turn_id: TURN,
        part_id: 'part_1',
        type: 'tool_call',
        tool_call_id: 'tc_1',
        state: {
          status: 'running',
          tool_name: 'WriteFile',
          arguments: { path: 'lab/foo.md', content: 'hello' },
        },
      }),
    )

    const blocks = msgs[0].blocks || []
    expect(blocks).toHaveLength(1)
    expect(blocks[0]).toMatchObject({
      type: 'tool',
      toolCall: {
        tool_call_id: 'tc_1',
        tool_name: 'WriteFile',
        status: 'running',
        arguments: { path: 'lab/foo.md', content: 'hello' },
      },
    })
  })

  it('part_state_changed upgrades placeholder to approval_required', () => {
    let msgs = seedAssistant()
    msgs = applyTurnEvent(
      msgs,
      env('tool_call_started', { turn_id: TURN, tool_call_id: 'tc_1' }),
    )
    msgs = applyTurnEvent(
      msgs,
      env('part_state_changed', {
        turn_id: TURN,
        tool_call_id: 'tc_1',
        type: 'tool_call',
        state: {
          status: 'approval_required',
          tool_name: 'WriteFile',
          approval_id: 'appr_1',
          preview: { path: 'lab/foo.md' },
        },
      }),
    )

    const tc = (msgs[0].blocks?.[0] as { type: 'tool'; toolCall: { status: string; approval_id?: string } }).toolCall
    expect(tc.status).toBe('approval_required')
    expect(tc.approval_id).toBe('appr_1')
  })
})

describe('orchestration internal turn filtering', () => {
  it('hides the internal user turn, anchored assistant, and its later events', () => {
    const shouldIgnore = createInternalTurnEventFilter()

    expect(shouldIgnore(env('turn_started', {
      turn_id: 'turn_internal_user',
      role: 'user',
      turn_kind: 'orchestration_input',
    }))).toBe(true)
    expect(shouldIgnore(env('turn_started', {
      turn_id: 'turn_internal_assistant',
      role: 'assistant',
      anchor_turn_id: 'turn_internal_user',
      turn_kind: 'orchestration_response',
    }))).toBe(true)
    expect(shouldIgnore(env('part_added', {
      turn_id: 'turn_internal_assistant',
      type: 'tool_call',
    }))).toBe(true)
    expect(shouldIgnore(env('tool_call_output', {
      message_id: 'turn_internal_assistant',
      tool_call_id: 'tc_internal',
    }))).toBe(true)
    expect(shouldIgnore(env('turn_started', {
      turn_id: 'turn_visible',
      role: 'user',
      turn_kind: 'user_input',
    }))).toBe(false)
  })
})
