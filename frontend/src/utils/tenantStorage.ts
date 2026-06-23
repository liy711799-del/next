import { STORAGE_KEY_TENANT_ID } from '@/constants/storage'

const TENANT_ID_PATTERN = /^\d+$/

const getStorage = (): Storage | null => {
  if (typeof window === 'undefined') return null

  try {
    return window.localStorage
  } catch {
    return null
  }
}

export const parseTenantId = (raw: string | null | undefined): string | null => {
  const tenantId = raw?.trim()
  if (!tenantId) return null

  return TENANT_ID_PATTERN.test(tenantId) ? tenantId : null
}

export const getStoredTenantId = (): string | null => {
  const storage = getStorage()
  if (!storage) return null

  try {
    return parseTenantId(storage.getItem(STORAGE_KEY_TENANT_ID))
  } catch {
    return null
  }
}

export const setStoredTenantId = (tenantId: string): void => {
  const storage = getStorage()
  const normalizedTenantId = parseTenantId(tenantId)
  if (!storage || !normalizedTenantId) return

  try {
    storage.setItem(STORAGE_KEY_TENANT_ID, normalizedTenantId)
  } catch {
    // localStorage 可能因隐私模式或配额限制失败；不影响登录主流程。
  }
}
