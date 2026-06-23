import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/constants/errorReport', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/constants/errorReport')>()
  return {
    ...actual,
    ERROR_REPORT_ENDPOINT: 'http://test/api/errors/batch',
    ERROR_REPORT_CONSOLE: false,
    ERROR_REPORT_ENABLED: true,
  }
})

import {
  ERROR_PENDING_STORAGE_KEY,
} from '@/constants/errorReport'
import {
  bindErrorReportContext,
  createErrorId,
  flushErrors,
  getErrorReportDiagnostics,
  getPendingErrorReports,
  parseHttpStatusFromError,
  reportApiError,
  reportError,
  reportRenderError,
  resetErrorReporterForTest,
} from '@/utils/errorReporter'
import { clearErrorReporterStorage } from '@/utils/errorReporterStorage'

const originalFetch = globalThis.fetch

beforeEach(() => {
  resetErrorReporterForTest()
  clearErrorReporterStorage()
  bindErrorReportContext({ userId: 'u1', tenantId: 't1', projectId: 'p1' })
})

afterEach(() => {
  globalThis.fetch = originalFetch
  resetErrorReporterForTest()
  clearErrorReporterStorage()
  vi.restoreAllMocks()
})

describe('errorReporter', () => {
  it('maps reportError to API protocol fields', () => {
    reportError({
      errorId: 'err_test_1',
      message: 'boom',
      source: 'manual',
      level: 'warning',
      context: { action: 'sendMessage' },
    })

    const pending = getPendingErrorReports()
    expect(pending).toHaveLength(1)
    expect(pending[0]).toMatchObject({
      errorId: 'err_test_1',
      message: 'boom',
      source: 'manual',
      level: 'warning',
      userId: 'u1',
      tenantId: 't1',
      projectId: 'p1',
      environment: expect.any(String),
    })
    expect(pending[0]?.occurredAt).toMatch(/^\d{4}-\d{2}-\d{2}T/)
  })

  it('redacts sensitive context keys', () => {
    reportError({
      message: 'secret leak',
      source: 'manual',
      context: {
        token: 'abc',
        password: '123',
        api_key: 'k',
        safe: 'ok',
      },
    })

    const ctx = getPendingErrorReports()[0]?.context
    expect(ctx?.token).toBe('[redacted]')
    expect(ctx?.password).toBe('[redacted]')
    expect(ctx?.api_key).toBe('[redacted]')
    expect(ctx?.safe).toBe('ok')
  })

  it('reportRenderError uses render source and fatal level', () => {
    reportRenderError(new TypeError('render failed'), { component: 'ChatPage' })
    const item = getPendingErrorReports()[0]
    expect(item?.source).toBe('render')
    expect(item?.level).toBe('fatal')
    expect(item?.name).toBe('TypeError')
    expect(item?.context?.component).toBe('ChatPage')
  })

  it('reportApiError skips error-report endpoint to avoid loops', () => {
    reportApiError({
      url: '/api/errors/batch',
      method: 'POST',
      error: new Error('loop'),
    })
    expect(getPendingErrorReports()).toHaveLength(0)
  })

  it('reportApiError stores sanitized api path in context', () => {
    reportApiError({
      url: '/api/projects/p1/runs?token=secret',
      method: 'GET',
      status: 500,
      error: new Error('http_500'),
      projectId: 'p1',
    })
    const item = getPendingErrorReports()[0]
    expect(item?.source).toBe('api')
    expect(item?.context?.method).toBe('GET')
    expect(item?.context?.status).toBe(500)
    expect(String(item?.context?.url)).not.toContain('token=secret')
  })

  it('reportApiError infers status from http_NNN error message', () => {
    reportApiError({
      url: '/api/projects/p1/files/raw',
      method: 'GET',
      error: new Error('http_404:not found'),
      projectId: 'p1',
    })
    expect(getPendingErrorReports()[0]?.context?.status).toBe(404)
  })

  it('parseHttpStatusFromError reads standard api error prefix', () => {
    expect(parseHttpStatusFromError(new Error('http_502:bad gateway'))).toBe(502)
    expect(parseHttpStatusFromError(new Error('network failed'))).toBeUndefined()
  })

  it('flushErrors posts batch and clears pending queue on success', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ accepted: 1, dropped: 0, errors: [] }),
    })
    globalThis.fetch = fetchMock as typeof fetch

    reportError({ errorId: 'err_flush_1', message: 'x', source: 'manual' })
    await flushErrors()

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(init.method).toBe('POST')
    const body = JSON.parse(String(init.body)) as {
      errors: Array<{ errorId: string; message: string }>
      sentAt: string
      sdk: { name: string; version: string }
    }
    expect(body.errors).toHaveLength(1)
    expect(body.errors[0]?.errorId).toBe('err_flush_1')
    expect(body.sdk.name).toBe('atoms-frontend')
    expect(getPendingErrorReports()).toHaveLength(0)
    expect(getErrorReportDiagnostics().recent).toHaveLength(1)
  })

  it('retries pending queue on 429', async () => {
    vi.useFakeTimers()
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 429,
        text: async () => 'rate limited',
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ accepted: 1, dropped: 0, errors: [] }),
      })
    globalThis.fetch = fetchMock as typeof fetch

    reportError({ errorId: 'err_retry_1', message: 'retry me', source: 'manual' })
    const firstFlush = flushErrors()
    await vi.runAllTimersAsync()
    await firstFlush

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(getPendingErrorReports()).toHaveLength(0)
    vi.useRealTimers()
  })

  it('drops invalid batch items on 400 without re-queueing entire chunk', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 400,
      text: async () => 'invalid',
    })
    globalThis.fetch = fetchMock as typeof fetch

    reportError({ errorId: 'err_bad_1', message: 'bad', source: 'manual' })
    await flushErrors()

    expect(getPendingErrorReports()).toHaveLength(0)
  })

  it('persists pending queue to localStorage', () => {
    reportError({ errorId: 'err_store_1', message: 'persist', source: 'manual' })
    const raw = window.localStorage.getItem(ERROR_PENDING_STORAGE_KEY)
    expect(raw).toContain('err_store_1')
  })

  it('createErrorId generates unique ids', () => {
    const a = createErrorId()
    const b = createErrorId()
    expect(a).not.toBe(b)
    expect(a.startsWith('err_')).toBe(true)
  })

  it('diagnostics expose pending count', () => {
    reportError({ errorId: 'err_diag_1', message: 'one', source: 'manual' })
    const diagnostics = getErrorReportDiagnostics()
    expect(diagnostics.pending_count).toBe(1)
    expect(diagnostics.recent).toEqual([])
  })
})
