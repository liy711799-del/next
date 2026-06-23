import { createTraceId } from '@/utils/traceId'

const traceMemory = new Map<string, string>()

const traceStorageKey = (projectId: string, runId: string) => `atoms:trace_id:${projectId}:${runId}`
const traceMemoryKey = (projectId: string, runId: string) => `${projectId}::${runId}`

export function readTraceIdForRun(projectId: string, runId: string): string | null {
  const mKey = traceMemoryKey(projectId, runId)
  const inMemory = traceMemory.get(mKey)
  if (inMemory) return inMemory
  try {
    const stored = window.sessionStorage.getItem(traceStorageKey(projectId, runId))
    if (stored) {
      traceMemory.set(mKey, stored)
      return stored
    }
  } catch {
    // ignore
  }
  return null
}

export function resolveTraceIdForRun(projectId: string, runId: string, preferred?: string | null): string {
  const mKey = traceMemoryKey(projectId, runId)
  const existing = preferred || readTraceIdForRun(projectId, runId)
  if (existing) {
    traceMemory.set(mKey, existing)
    try {
      window.sessionStorage.setItem(traceStorageKey(projectId, runId), existing)
    } catch {
      // ignore
    }
    return existing
  }
  const next = createTraceId()
  traceMemory.set(mKey, next)
  try {
    window.sessionStorage.setItem(traceStorageKey(projectId, runId), next)
  } catch {
    // ignore
  }
  return next
}

export function clearTraceIdForRun(projectId: string, runId: string): void {
  const mKey = traceMemoryKey(projectId, runId)
  traceMemory.delete(mKey)
  try {
    window.sessionStorage.removeItem(traceStorageKey(projectId, runId))
  } catch {
    // ignore
  }
}
