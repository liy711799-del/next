export type NetworkFailureCategory = 'offline' | 'timeout' | 'dns_or_cors' | 'unknown'

export function classifyNetworkFailure(error: unknown): {
  isNetworkFailure: boolean
  networkFailureCategory?: NetworkFailureCategory
} {
  if (!navigator.onLine) {
    return { isNetworkFailure: true, networkFailureCategory: 'offline' }
  }
  const msg = error instanceof Error ? error.message : String(error || '')
  const lower = msg.toLowerCase()
  if (lower.includes('timeout')) {
    return { isNetworkFailure: true, networkFailureCategory: 'timeout' }
  }
  if (lower.includes('failed to fetch') || lower.includes('network error') || lower.includes('cors')) {
    return { isNetworkFailure: true, networkFailureCategory: 'dns_or_cors' }
  }
  return { isNetworkFailure: false }
}
