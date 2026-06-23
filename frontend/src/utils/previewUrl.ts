import { normalizeWorkspacePath } from '@/utils/workspacePath'

export type PreviewRouteParams = {
  projectId: string
  path: string
}

export function openPreviewInNewTab(projectId: string, path: string): boolean {
  const newWindow = window.open(buildPreviewUrl(projectId, path), '_blank')
  if (!newWindow) return false
  newWindow.opener = null
  return true
}

export function buildPreviewUrl(projectId: string, path: string): string {
  const normalizedPath = normalizeWorkspacePath(path)
  const normalizedProjectId = projectId.trim()
  const qs = new URLSearchParams()
  qs.set('projectId', normalizedProjectId)
  qs.set('path', normalizedPath ?? path)
  return `/preview?${qs.toString()}`
}

export function parsePreviewSearchParams(search: URLSearchParams): PreviewRouteParams | null {
  const projectId = (search.get('projectId') || '').trim()
  const rawPath = (search.get('path') || '').trim()
  if (!projectId || !rawPath) return null
  // 与 buildPreviewUrl 一致：规范化失败时仍保留原始路径（如工作区根目录文件）
  const path = normalizeWorkspacePath(rawPath) ?? (rawPath.startsWith('/') ? rawPath : `/${rawPath}`)
  return { projectId, path }
}
