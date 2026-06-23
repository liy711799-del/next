import { ToolCallStatus } from '@/components/ToolStatusItem'
import { AttachmentInfo } from '@/components/AttachmentCard'

export type StreamEnvelope = {
  project_id: string
  run_id: string
  seq: number
  kind: string
  payload: any
}

export type ChatBlock =
  | { type: 'text'; content: string }
  | { type: 'thinking'; content: string; open: boolean }
  | { type: 'tool'; toolCall: ToolCallStatus }
  | {
      type: 'control_notice'
      text: string
      /** Stable taxonomy for UI/telemetry (mirrors part state_json.notice_kind). */
      notice_kind?: string
      finish_reason?: string
      continuable?: boolean
    }

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  blocks?: ChatBlock[]
  thinking?: string
  thinkingOpen?: boolean
  status?: 'streaming' | 'done' | 'error' | 'interrupted' | 'awaiting_approval'
  finish_reason?: string
  continuable?: boolean
  toolCalls?: ToolCallStatus[]
  attachments?: AttachmentInfo[]
}

// ── Canonical Turn/Part DTOs (from GET /turns) ──────────────────────────────

export type PartState = {
  status?: string
  tool_name?: string
  arguments?: any
  result?: any
  approval_id?: string
  preview?: any
  finish_reason?: string
  error_type?: string
  error_message?: string
  [key: string]: any
}

export type TurnPart = {
  id: string
  turn_id: string
  part_seq: number
  type: 'reasoning' | 'text' | 'tool_call' | 'tool_group' | 'control_notice' | 'approval_notice'
  step_id?: string
  batch_id?: string
  tool_call_id?: string
  call_index?: number
  state_json?: string
  content_text?: string
  content_json?: string
  created_at: string
  updated_at: string
  // Parsed convenience field (not from server)
  state?: PartState
}

export type TurnDTO = {
  id: string
  run_id: string
  thread_id: string
  role: 'user' | 'assistant' | 'system'
  kind: 'user_input' | 'assistant_response' | 'control'
  anchor_turn_id?: string
  superseded_by_turn_id?: string
  supersedes_turn_id?: string
  status: 'pending' | 'streaming' | 'done' | 'error' | 'interrupted' | 'awaiting_approval'
  finish_reason?: string
  continuable: number | boolean
  created_at: string
  updated_at: string
  parts: TurnPart[]
}
