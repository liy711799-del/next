import { classifyNetworkFailure } from '@/utils/apiNetworkFailure'
import { reportApiError } from '@/utils/errorReporter'
import { trackTraceEvent } from '@/utils/trace'
import { sanitizeError } from '@/utils/traceSanitize'

type TracedFetchOptions = {
  projectId?: string
  runId?: string
  source?: string
  skipStatuses?: number[]
}

export function recordHttpTrace(params: {
  url: string
  method: string
  status?: number
  durationMs: number
  error?: unknown
  projectId?: string
  runId?: string
  source?: string
}): void {
  const { url, method, status, durationMs, error, projectId, runId, source = 'api/client.ts' } = params
  if (!error && status && status < 400) return
  const networkFailure = classifyNetworkFailure(error)
  const safeError = error ? sanitizeError(error) : undefined
  trackTraceEvent({
    eventType: 'api_error',
    title: 'API Request Failed',
    projectId,
    runId,
    params: {
      isNetworkFailure: networkFailure.isNetworkFailure,
      networkFailureCategory: networkFailure.networkFailureCategory,
    },
    network: {
      url,
      method,
      status,
      durationMs,
    },
    error: safeError
      ? {
          ...safeError,
          errorType: 'http',
          source,
        }
      : undefined,
  })
}

export async function tracedFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
  options: TracedFetchOptions = {},
): Promise<Response> {
  const startedAt = performance.now()
  const url = typeof input === 'string' ? input : input.toString()
  const method = String(init?.method || 'GET').toUpperCase()

  try {
    const res = await fetch(input, init)
    if (!res.ok && !options.skipStatuses?.includes(res.status)) {
      const text = await res.clone().text().catch(() => '')
      const httpError = new Error(`http_${res.status}:${text || url}`)
      recordHttpTrace({
        url,
        method,
        status: res.status,
        durationMs: Math.round(performance.now() - startedAt),
        error: httpError,
        projectId: options.projectId,
        runId: options.runId,
        source: options.source,
      })
      reportApiError({
        url,
        method,
        status: res.status,
        error: httpError,
        projectId: options.projectId,
        source: options.source,
      })
    }
    return res
  } catch (error) {
    recordHttpTrace({
      url,
      method,
      durationMs: Math.round(performance.now() - startedAt),
      error,
      projectId: options.projectId,
      runId: options.runId,
      source: options.source,
    })
    reportApiError({
      url,
      method,
      error,
      projectId: options.projectId,
      source: options.source,
    })
    throw error
  }
}
