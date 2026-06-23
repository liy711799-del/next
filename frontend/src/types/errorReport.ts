export type ErrorReportSource =
  | 'global'
  | 'promise'
  | 'api'
  | 'render'
  | 'manual'
  | 'server'
  | 'unknown'

export type ErrorReportLevel = 'error' | 'warning' | 'fatal'

export type ErrorReportItem = {
  errorId: string
  message: string
  occurredAt: string
  name?: string
  stack?: string
  source?: ErrorReportSource
  level?: ErrorReportLevel
  pageUrl?: string
  userAgent?: string
  userId?: string
  tenantId?: string
  projectId?: string
  environment?: string
  context?: Record<string, unknown>
}

export type ErrorBatchRequest = {
  errors: ErrorReportItem[]
  sentAt: string
  sdk?: {
    name: string
    version: string
  }
}

export type ErrorBatchResponse = {
  accepted: number
  dropped: number
  errors: Array<{
    errorId: string
    code: string
    message: string
  }>
}
