import { useEffect, useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { FileViewer } from '@/components/preview/FileViewer'
import { useTheme } from '@/context/ThemeContext'
import { parsePreviewSearchParams } from '@/utils/previewUrl'

function basename(path: string): string {
  const trimmed = path.replace(/\/+$/, '')
  const idx = trimmed.lastIndexOf('/')
  return idx >= 0 ? trimmed.slice(idx + 1) || trimmed : trimmed
}

export function PreviewPage() {
  const [searchParams] = useSearchParams()
  const { isDark } = useTheme()
  const params = useMemo(() => parsePreviewSearchParams(searchParams), [searchParams])
  const title = params ? basename(params.path) : 'Preview'

  useEffect(() => {
    document.title = '预览文件'
  }, [])

  if (!params) {
    return (
      <main className="relative z-10 flex min-h-screen items-center justify-center px-6">
        <div className="max-w-md rounded-2xl border border-border/50 bg-background/80 p-6 text-center shadow-xl backdrop-blur">
          <div className="text-sm font-semibold text-foreground">无法打开预览</div>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">
            缺少有效的 projectId 或 workspace 文件路径。
          </p>
          <Link
            to="/"
            className="mt-4 inline-flex rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
          >
            返回首页
          </Link>
        </div>
      </main>
    )
  }

  return (
    <main className="relative z-10 flex h-screen flex-col overflow-hidden bg-background">
      <header className="flex shrink-0 items-center gap-3 border-b border-border/40 px-4 py-3">
        <span className="rounded bg-muted/50 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-muted-foreground">
          Preview
        </span>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-foreground" title={params.path}>
            {title}
          </div>
          <div className="truncate text-[11px] font-mono text-muted-foreground/70" title={params.path}>
            {params.path}
          </div>
        </div>
      </header>

      <section className="flex min-h-0 flex-1 flex-col">
        <FileViewer
          projectId={params.projectId}
          path={params.path}
          theme={isDark ? 'dark' : 'light'}
          variant="standalone"
        />
      </section>
    </main>
  )
}
