import { useEffect } from 'react'

import type { AuthUser } from '@/api/client'
import { bindAnalyticsContext } from '@/utils/analytics'
import { bindErrorReportContext } from '@/utils/errorReporter'
import { bindTraceRunContext } from '@/utils/trace'

type Args = {
  projectId?: string | null
  runId?: string | null
  user?: AuthUser | null
  model?: { profileId?: string | null; name?: string | null }
  agent?: { type?: string | null; name?: string | null }
}

export function useTraceContext(args: Args): void {
  const { projectId, runId, user, model, agent } = args

  useEffect(() => {
    bindErrorReportContext({
      projectId: projectId ?? undefined,
      userId: user?.id,
      tenantId: user?.tenant_id ?? undefined,
    })
    bindAnalyticsContext({ userId: user?.id })
    bindTraceRunContext({
      projectId: projectId ?? undefined,
      runId: runId ?? undefined,
      user: user
        ? {
            id: user.id,
            username: user.username,
            tenantId: user.tenant_id ?? undefined,
          }
        : undefined,
      model: model
        ? {
            profileId: model.profileId ?? undefined,
            name: model.name ?? undefined,
          }
        : undefined,
      agent: agent
        ? {
            type: agent.type ?? undefined,
            name: agent.name ?? undefined,
          }
        : undefined,
    })
  }, [agent, model, projectId, runId, user])
}
