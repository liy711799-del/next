export type TraceEventType =
  | 'user_click'
  | 'user_input_send'
  | 'model_change'
  | 'run_start'
  | 'run_stop'
  | 'run_retry'
  | 'run_finish'
  | 'run_error'
  | 'run_interrupted'
  | 'sse_connect_start'
  | 'sse_connect_success'
  | 'sse_connect_error'
  | 'sse_disconnect'
  | 'sse_first_event'
  | 'sse_event_error'
  | 'sse_reconnect'
  | 'network_offline'
  | 'network_online'
  | 'api_error'
  | 'global_error'
  | 'unhandled_rejection'
  | 'file_upload'
  | 'context_action'
  | 'api_performance'
  | 'network_timeout'

export type TraceRunContext = {
  projectId?: string
  runId?: string
  user?: {
    id?: string
    username?: string
    tenantId?: string
  }
  agent?: {
    type?: string
    name?: string
  }
  model?: {
    profileId?: string
    name?: string
  }
}

export type TraceEvent = {
  eventId: string
  traceId: string
  eventType: TraceEventType
  title: string
  triggerPageUrl: string
  triggerTime: string
  content?: string
  projectId?: string
  runId?: string
  user?: TraceRunContext['user']
  agent?: TraceRunContext['agent']
  model?: TraceRunContext['model']
  params?: Record<string, unknown>
  network?: {
    url?: string
    method?: string
    status?: number
    durationMs?: number
    timeoutLevel?: 'none' | 'soft' | 'hard'
    retryCount?: number
  }
  sse?: {
    connectDurationMs?: number
    firstEventDurationMs?: number
    disconnectReason?: 'session_change' | 'stream_url_change' | 'effect_cleanup'
    lastSeq?: number
    readyState?: number
    recovered?: boolean
  }
  error?: {
    name?: string
    message?: string
    stack?: string
    errorType?: string
    source?: string
  }
  run?: {
    status?: string
    finishReason?: string
    tokens?: number
  }
}

export type TraceBatchRequest = {
  events: TraceEvent[]
  sentAt: string
  sdk: {
    name: 'atoms-frontend-trace'
    version: string
  }
}
