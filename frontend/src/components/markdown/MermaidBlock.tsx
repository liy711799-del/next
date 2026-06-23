import { useEffect, useMemo, useState } from 'react'
import mermaid from 'mermaid'

type Props = {
  code: string
  theme: 'light' | 'dark'
  className?: string
}

function stableIdFromCode(code: string) {
  // Deterministic-ish id for mermaid render cache; avoids Math.random in SSR-ish scenarios.
  let h = 0
  for (let i = 0; i < code.length; i++) h = (h * 31 + code.charCodeAt(i)) | 0
  return `mmd_${Math.abs(h)}`
}

export function MermaidBlock(props: Props) {
  const { code, theme, className } = props
  const [svg, setSvg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const id = useMemo(() => stableIdFromCode(code), [code])

  useEffect(() => {
    let cancelled = false

    ;(async () => {
      try {
        setError(null)
        setSvg(null)

        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          theme: theme === 'dark' ? 'dark' : 'default',
        })

        // Validate first for nicer error messages
        await mermaid.parse(code)
        const res = await mermaid.render(id, code)
        if (cancelled) return
        setSvg(res.svg)
      } catch (e) {
        if (cancelled) return
        setError(e instanceof Error ? e.message : 'mermaid_render_failed')
      }
    })()

    return () => {
      cancelled = true
    }
  }, [code, id, theme])

  if (error) {
    return (
      <div className={className}>
        <div className="mb-2 text-xs font-medium text-muted-foreground/70">Mermaid 渲染失败</div>
        <pre className="overflow-auto rounded-lg border border-border/50 bg-muted/30 p-3 text-xs leading-relaxed text-muted-foreground">
          {error}
        </pre>
      </div>
    )
  }

  if (!svg) {
    return (
      <div className={className}>
        <div className="text-xs text-muted-foreground/70">Mermaid 渲染中…</div>
      </div>
    )
  }

  return (
    <div
      className={className}
      // Mermaid returns full SVG markup.
      // eslint-disable-next-line react/no-danger
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  )
}

