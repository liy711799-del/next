import { useCallback } from 'react'

import type { AnalyticsPageId } from '@/types/analytics'
import { trackClick } from '@/utils/analytics'

type PageAnalyticsContext = {
  projectId?: string | null
  runId?: string | null
}

export function usePageAnalytics(page: AnalyticsPageId, context: PageAnalyticsContext = {}) {
  const { projectId, runId } = context

  const trackPageClick = useCallback(
    (event: string, params?: Record<string, unknown>) => {
      trackClick({ page, event, projectId, runId, params })
    },
    [page, projectId, runId],
  )

  return { trackClick: trackPageClick }
}
