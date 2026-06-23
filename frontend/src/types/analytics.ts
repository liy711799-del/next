export type AnalyticsPageId = 'home' | 'chat'

export type AnalyticsClickPayload = {
  page: AnalyticsPageId
  event: string
  projectId?: string | null
  runId?: string | null
  params?: Record<string, unknown>
}

export type AnalyticsClickEvent = AnalyticsClickPayload & {
  triggerPageUrl: string
  triggerTime: string
}

export type AnalyticsClickItem = {
  clickId: string
  page: AnalyticsPageId
  event: string
  triggerPageUrl: string
  triggerTime: string
  projectId?: string
  runId?: string
  params?: Record<string, unknown>
}

export type AnalyticsClickSdk = {
  name: string
  version: string
}

export type AnalyticsClickBatchRequest = {
  clicks: AnalyticsClickItem[]
  sentAt: string
  sdk?: AnalyticsClickSdk
}

export type AnalyticsClickBatchErrorItem = {
  clickId: string
  code: string
  message: string
}

export type AnalyticsClickBatchResponse = {
  accepted: number
  dropped: number
  errors: AnalyticsClickBatchErrorItem[]
}
