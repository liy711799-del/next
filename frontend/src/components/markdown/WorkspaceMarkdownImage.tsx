import { memo, useEffect, useMemo, useState } from 'react'

import { api } from '@/api/client'
import { resolveWorkspaceImagePath } from '@/utils/workspacePath'

type Props = {
  projectId: string
  src?: string
  alt?: string
  basePath?: string | null
}

export const WorkspaceMarkdownImage = memo(function WorkspaceMarkdownImage(props: Props) {
  const { projectId, src, alt, basePath } = props
  const [blobUrl, setBlobUrl] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)

  const href = typeof src === 'string' ? src : ''
  const isExternal = /^https?:/i.test(href)

  const wsRelPath = useMemo(
    () => (isExternal ? null : resolveWorkspaceImagePath(href, basePath)),
    [href, basePath, isExternal],
  )

  useEffect(() => {
    if (isExternal || !projectId || !wsRelPath) {
      setBlobUrl(null)
      setFailed(false)
      return
    }

    let url: string | null = null
    let cancelled = false
    setFailed(false)
    setBlobUrl(null)

    api.filesRawBlob(projectId, wsRelPath)
      .then((u) => {
        if (cancelled) {
          URL.revokeObjectURL(u)
          return
        }
        url = u
        setBlobUrl(u)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })

    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [projectId, wsRelPath, isExternal])

  if (isExternal) {
    return (
      <img
        src={href}
        alt={alt || ''}
        className="max-w-full rounded-lg border border-border/40 object-contain shadow-sm"
      />
    )
  }

  if (!wsRelPath || failed) {
    return (
      <span className="text-sm text-muted-foreground/70" title={href || undefined}>
        {alt || href || '图片无法加载'}
      </span>
    )
  }

  if (!blobUrl) {
    return <span className="text-sm text-muted-foreground/50">加载图片…</span>
  }

  return (
    <img
      src={blobUrl}
      alt={alt || wsRelPath}
      className="max-w-full rounded-lg border border-border/40 object-contain shadow-sm"
    />
  )
})
