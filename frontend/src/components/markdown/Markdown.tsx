import { memo, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import type { FileTreeNode } from '@/api/client'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'

import { CodeBlock } from '@/components/markdown/CodeBlock'
import { WorkspaceMarkdownImage } from '@/components/markdown/WorkspaceMarkdownImage'
import { WorkspacePathChip } from '@/components/WorkspacePathChip'
import { preprocessWorkspaceMentions } from '@/utils/workspaceMentions'
import { normalizeWorkspacePath } from '@/utils/workspacePath'

/** Extract workspace path from inline code text (handles `@lab/...`, `@「...」`, or bare `lab/...`). */
function extractInlineWorkspacePath(text: string): string | null {
  const raw = text.trim()
  if (!raw) return null
  if (raw.startsWith('@「')) {
    const end = raw.indexOf('」')
    if (end !== -1) return normalizeWorkspacePath(raw.slice(2, end))
    return null
  }
  if (raw.startsWith('@')) return normalizeWorkspacePath(raw.slice(1))
  return normalizeWorkspacePath(raw)
}

type Props = {
  content: string
  theme: 'light' | 'dark'
  className?: string
  onOpenFile?: (path: string, e?: React.MouseEvent) => void
  fileTree?: FileTreeNode | null
  /** FileViewer: load workspace images via authenticated files/raw API */
  projectId?: string | null
  /** Workspace path of the markdown file being previewed (for relative image src) */
  basePath?: string | null
  /** While true (live streaming), code blocks render unhighlighted to avoid re-tokenizing on each update. */
  streaming?: boolean
}

export const Markdown = memo(function Markdown(props: Props) {
  const { content, theme, className, onOpenFile, fileTree = null, projectId, basePath, streaming } = props

  const renderedContent = useMemo(
    () => (onOpenFile ? preprocessWorkspaceMentions(content) : content),
    [content, onOpenFile],
  )

  const components = useMemo(
    () => ({
      pre: ({ children }: { children?: React.ReactNode }) => <>{children}</>,
      code: ({ className, children }: { className?: string; children?: React.ReactNode }) => {
        const text = typeof children === 'string' ? children : Array.isArray(children) ? children.join('') : ''
        const isBlock = Boolean(className) || text.includes('\n')
        if (!isBlock && onOpenFile) {
          const wsPath = extractInlineWorkspacePath(text)
          if (wsPath) {
            return <WorkspacePathChip path={wsPath} onOpen={onOpenFile} fileTree={fileTree} />
          }
        }
        return (
          <CodeBlock inline={!isBlock} className={className} theme={theme} streaming={streaming}>
            {children}
          </CodeBlock>
        )
      },
      a: ({ children, href }: { children?: React.ReactNode; href?: string }) => {
        const wsPath = normalizeWorkspacePath(href ?? '')
        if (wsPath && onOpenFile) {
          return (
            <WorkspacePathChip path={wsPath} onOpen={onOpenFile} fileTree={fileTree}>
              {children}
            </WorkspacePathChip>
          )
        }
        return (
          <a href={href} target="_blank" rel="noreferrer">
            {children}
          </a>
        )
      },
      ...(onOpenFile
        ? {
            img: ({ src, alt }: { src?: string; alt?: string }) => {
              const href = typeof src === 'string' ? src : ''
              const wsPath = normalizeWorkspacePath(href)
              if (wsPath) {
                return (
                  <WorkspacePathChip path={wsPath} onOpen={onOpenFile} fileTree={fileTree}>
                    {alt || undefined}
                  </WorkspacePathChip>
                )
              }
              if (/^https?:/i.test(href)) {
                return (
                  <a href={href} target="_blank" rel="noreferrer">
                    {alt || href}
                  </a>
                )
              }
              return <span>{alt || href}</span>
            },
          }
        : projectId
          ? {
              img: ({ src, alt }: { src?: string; alt?: string }) => (
                <WorkspaceMarkdownImage
                  projectId={projectId}
                  src={src}
                  alt={alt}
                  basePath={basePath}
                />
              ),
            }
          : {}),
    }),
    [onOpenFile, fileTree, projectId, basePath, theme, streaming],
  )

  return (
    <div className={['prose prose-sm dark:prose-invert max-w-none', className].filter(Boolean).join(' ')}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={components}
      >
        {renderedContent}
      </ReactMarkdown>
    </div>
  )
})
