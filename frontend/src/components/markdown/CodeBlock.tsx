import { memo, useMemo, useState } from 'react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark, oneLight } from 'react-syntax-highlighter/dist/esm/styles/prism'

import { MermaidBlock } from '@/components/markdown/MermaidBlock'

const HIGHLIGHT_MAX_CHARS = 20_000
const HIGHLIGHT_MAX_LINES = 500

type Props = {
  inline?: boolean
  className?: string
  children?: React.ReactNode
  theme: 'light' | 'dark'
  /** While true (live streaming), skip Prism highlighting (avoid re-tokenizing the whole block each update). */
  streaming?: boolean
}

function extractText(children: React.ReactNode): string {
  if (children == null) return ''
  if (typeof children === 'string') return children
  if (Array.isArray(children)) return children.map(extractText).join('')
  // react-markdown often gives: {props: {children: [...]}}
  if (typeof children === 'object' && 'props' in (children as any)) {
    return extractText((children as any).props?.children)
  }
  return String(children)
}

export const CodeBlock = memo(function CodeBlock(props: Props) {
  const { inline, className, children, theme, streaming } = props
  // All hooks must run unconditionally and in a stable order — a streaming inline `code`
  // can flip to a block (gains a newline) on the SAME element, so an early return before
  // these hooks would change the hook count and crash the subtree (blank render).
  const raw = useMemo(() => extractText(children), [children])
  const code = useMemo(() => raw.replace(/\n$/, ''), [raw])
  const lang = useMemo(() => {
    const m = /language-(\w+)/.exec(className || '')
    return m?.[1]?.toLowerCase() || ''
  }, [className])
  const [copied, setCopied] = useState(false)

  if (inline) {
    return (
      <code className="rounded bg-muted/30 px-1 py-0.5 font-mono text-[0.92em] text-foreground/90">
        {code}
      </code>
    )
  }

  const isMermaid = lang === 'mermaid'
  const isLargeBlock = code.length > HIGHLIGHT_MAX_CHARS || code.split('\n').length > HIGHLIGHT_MAX_LINES
  const renderPlainCode = streaming || isLargeBlock

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-border/60 bg-background/40">
      <div className="flex items-center justify-between gap-3 border-b border-border/50 bg-background/50 px-3 py-2">
        <div className="text-[11px] font-medium tracking-wide text-muted-foreground/70">
          {isMermaid ? 'mermaid' : lang || 'code'}
        </div>
        <button
          type="button"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(code)
              setCopied(true)
              window.setTimeout(() => setCopied(false), 900)
            } catch {
              // ignore
            }
          }}
          className="rounded-md px-2 py-1 text-[11px] font-medium text-muted-foreground/70 transition-colors hover:bg-muted/50 hover:text-muted-foreground"
        >
          {copied ? '已复制' : '复制'}
        </button>
      </div>

      <div className="max-h-[520px] overflow-auto p-3">
        {isMermaid ? (
          <MermaidBlock
            code={code}
            theme={theme}
            className="overflow-auto [&_svg]:max-w-full"
          />
        ) : renderPlainCode ? (
          // Streaming and very large blocks stay plain: Prism tokenization can block the main
          // thread for seconds when a hidden tab wakes up with a long generated code block.
          <pre className="overflow-auto whitespace-pre-wrap break-words font-mono text-[12px] leading-[1.6] text-foreground/90">
            {code}
          </pre>
        ) : (
          <SyntaxHighlighter
            language={lang || undefined}
            style={theme === 'dark' ? oneDark : oneLight}
            customStyle={{
              margin: 0,
              background: 'transparent',
              padding: 0,
              fontSize: '12px',
              lineHeight: '1.6',
              overflow: 'visible',
            }}
            codeTagProps={{
              style: { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace' },
            }}
          >
            {code}
          </SyntaxHighlighter>
        )}
      </div>
    </div>
  )
})

