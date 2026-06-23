import axios, {
  type AxiosError,
  type AxiosRequestConfig,
  type InternalAxiosRequestConfig,
} from 'axios'

import {
  clearAuthSession,
  getAuthToken,
  getRefreshToken,
  isAccessTokenNearExpiry,
  notifySessionExpired,
  parseTokenFields,
  persistTokens,
} from '@/api/authSession'
import { reportApiError } from '@/utils/errorReporter'
import { recordHttpTrace } from '@/utils/traceHttp'

const REFRESH_PATH = '/api/v1/auth/token/refresh'

const AUTH_EXCLUDED_SUFFIXES = ['/auth/login', '/auth/register', '/auth/token/refresh']

type RetryableConfig = InternalAxiosRequestConfig & { _retry?: boolean }

let refreshPromise: Promise<string> | null = null

/** 独立 axios 实例，避免 refresh 请求进入业务拦截器导致递归 */
const refreshClient = axios.create({
  headers: { 'Content-Type': 'application/json' },
})

export const apiClient = axios.create({
  headers: { 'Content-Type': 'application/json' },
})

export function isAuthExcludedUrl(url: string): boolean {
  const path = url.split('?')[0] ?? url
  return AUTH_EXCLUDED_SUFFIXES.some((suffix) => path.endsWith(suffix))
}

function toHttpError(status: number, detail: string, url: string): Error {
  const err = new Error(`http_${status}:${detail || url}`)
  ;(err as Error & { __traceRecorded?: boolean }).__traceRecorded = true
  return err
}

function traceAxiosError(
  url: string,
  method: string,
  startedAt: number,
  error: unknown,
  status?: number,
): void {
  recordHttpTrace({
    url,
    method,
    status,
    durationMs: Math.round(performance.now() - startedAt),
    error,
  })
  reportApiError({
    url,
    method,
    status,
    error,
    source: 'api/httpClient',
  })
}

async function callRefreshApi(): Promise<string> {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    throw new Error('no_refresh_token')
  }

  const res = await refreshClient.post(REFRESH_PATH, { refreshToken })
  const parsed = parseTokenFields(res.data as Record<string, unknown>)
  if (!parsed) {
    throw new Error('invalid_refresh_response')
  }

  persistTokens({
    accessToken: parsed.accessToken,
    refreshToken: parsed.refreshToken ?? refreshToken,
    expiresIn: parsed.expiresIn,
  })
  return parsed.accessToken
}

/** 单飞 refresh：并发 401 共享同一 promise */
export function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = callRefreshApi()
      .catch((err) => {
        notifySessionExpired()
        throw err
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

/** 主动续期：token 接近过期时提前 refresh */
export async function proactiveRefreshIfNeeded(): Promise<string | null> {
  if (!getAuthToken() || !getRefreshToken()) return null
  if (!isAccessTokenNearExpiry()) return getAuthToken()
  try {
    return await refreshAccessToken()
  } catch {
    return null
  }
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getAuthToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetryableConfig | undefined
    const status = error.response?.status
    const url = config?.url ?? ''

    if (status !== 401 || !config || config._retry || isAuthExcludedUrl(url)) {
      return Promise.reject(error)
    }

    if (!getRefreshToken()) {
      notifySessionExpired()
      return Promise.reject(error)
    }

    config._retry = true
    try {
      const newToken = await refreshAccessToken()
      config.headers.Authorization = `Bearer ${newToken}`
      return apiClient.request(config)
    } catch (refreshErr) {
      return Promise.reject(refreshErr)
    }
  },
)

export async function http<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const startedAt = performance.now()
  const method = String(config?.method ?? 'GET').toUpperCase()
  try {
    const res = await apiClient.request<T>({ url, ...config })
    return res.data
  } catch (error) {
    if ((error as Error & { __traceRecorded?: boolean })?.__traceRecorded) {
      throw error
    }
    const axiosErr = error as AxiosError
    const status = axiosErr.response?.status
    const detail =
      typeof axiosErr.response?.data === 'string'
        ? axiosErr.response.data
        : JSON.stringify(axiosErr.response?.data ?? '')
    const httpError = toHttpError(status ?? 0, detail, url)
    traceAxiosError(url, method, startedAt, httpError, status)
    throw httpError
  }
}

/** 带 401 refresh 的二进制 GET（供文件预览/下载） */
export async function httpBlob(url: string, config?: AxiosRequestConfig): Promise<Blob> {
  const startedAt = performance.now()
  const method = String(config?.method ?? 'GET').toUpperCase()
  try {
    const res = await apiClient.request<Blob>({
      url,
      responseType: 'blob',
      ...config,
    })
    return res.data
  } catch (error) {
    const axiosErr = error as AxiosError
    const status = axiosErr.response?.status
    const detail = status ? String(status) : 'blob_request_failed'
    const httpError = toHttpError(status ?? 0, detail, url)
    traceAxiosError(url, method, startedAt, httpError, status)
    throw httpError
  }
}

/** 带 401 refresh 的 ArrayBuffer GET */
export async function httpArrayBuffer(url: string, config?: AxiosRequestConfig): Promise<ArrayBuffer> {
  const startedAt = performance.now()
  const method = String(config?.method ?? 'GET').toUpperCase()
  try {
    const res = await apiClient.request<ArrayBuffer>({
      url,
      responseType: 'arraybuffer',
      ...config,
    })
    return res.data
  } catch (error) {
    const axiosErr = error as AxiosError
    const status = axiosErr.response?.status
    const httpError = toHttpError(status ?? 0, String(status ?? ''), url)
    traceAxiosError(url, method, startedAt, httpError, status)
    throw httpError
  }
}

/** FormData POST，带 401 refresh */
export async function httpFormData<T>(url: string, form: FormData, config?: AxiosRequestConfig): Promise<T> {
  const startedAt = performance.now()
  const method = String(config?.method ?? 'POST').toUpperCase()
  try {
    const res = await apiClient.request<T>({
      url,
      method: 'POST',
      data: form,
      headers: { 'Content-Type': 'multipart/form-data' },
      ...config,
    })
    return res.data
  } catch (error) {
    const axiosErr = error as AxiosError
    const status = axiosErr.response?.status
    const httpError = toHttpError(status ?? 0, String(status ?? ''), url)
    traceAxiosError(url, method, startedAt, httpError, status)
    throw httpError
  }
}

export { clearAuthSession, getAuthToken, getRefreshToken }
