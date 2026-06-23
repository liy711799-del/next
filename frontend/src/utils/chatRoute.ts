export const DEFAULT_RUN_NAME = 'New Chat'

export type ChatNavState = {
  initialMessage?: string
  projectName?: string
  runName?: string
  traceId?: string
  chatEnterSource?: 'home_input' | 'new_project' | 'history' | 'context_shelf' | 'unknown'
}

export const buildChatPath = (projectId: string, runId: string): string =>
  `/chat/${encodeURIComponent(projectId)}/${encodeURIComponent(runId)}`

const PLACEHOLDER_RUN_NAMES = new Set(['New Chat', 'Chat Run', 'New Session', 'Untitled'])

export const isPlaceholderRunName = (name: string | null | undefined): boolean => {
  const n = (name ?? '').trim()
  if (!n) return true
  if (PLACEHOLDER_RUN_NAMES.has(n)) return true
  return n.toLowerCase().startsWith('new chat')
}

export const resolveRunDisplayName = (name: string | null | undefined): string => {
  const n = (name ?? '').trim()
  return n || DEFAULT_RUN_NAME
}
