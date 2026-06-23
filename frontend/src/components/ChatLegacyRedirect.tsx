import { useEffect } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { useAuth } from '@/store/auth'
import { buildChatPath } from '@/utils/chatRoute'

/** 兼容旧版 /chat/:runId，用 localStorage 中的 projectId 重定向到新路由。 */
export function ChatLegacyRedirect() {
  const { runId } = useParams()
  const navigate = useNavigate()
  const { user } = useAuth()
  const projectKey = user?.id ? `atoms:project_id:${user.id}` : 'atoms:project_id'

  useEffect(() => {
    const pid = localStorage.getItem(projectKey)
    if (!pid || !runId) {
      navigate('/', { replace: true })
      return
    }
    navigate(buildChatPath(pid, runId), { replace: true })
  }, [navigate, projectKey, runId])

  return null
}
