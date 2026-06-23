import { useEffect, useRef, useState } from 'react'
import { renderAsync } from 'docx-preview'

// Renders a .docx in-browser as paginated HTML (no Markdown conversion).
export function DocxViewer(props: { buffer: ArrayBuffer }) {
  const { buffer } = props
  const bodyRef = useRef<HTMLDivElement>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const el = bodyRef.current
    if (!el) return
    let cancelled = false
    el.innerHTML = ''
    setError(null)
    renderAsync(buffer, el, undefined, {
      className: 'docx',
      inWrapper: true,
      breakPages: true,
      experimental: true,
    })
      .then(() => {
        if (cancelled) return
        // docx-preview may leave wrapper/page background transparent in some themes;
        // enforce paper-like colors to prevent dark dock background bleed-through.
        el.style.backgroundColor = 'rgb(244 244 245)'
        const wrapper = el.querySelector<HTMLElement>('.docx-wrapper')
        if (wrapper) {
          wrapper.style.backgroundColor = 'rgb(244 244 245)'
        }
        el.querySelectorAll<HTMLElement>('section.docx').forEach((section) => {
          section.style.backgroundColor = '#ffffff'
          section.style.boxShadow = '0 8px 20px rgba(0, 0, 0, 0.08)'
        })
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e))
        }
      })
    return () => {
      cancelled = true
    }
  }, [buffer])

  return (
    // contain:paint creates an independent paint boundary, isolating this
    // scroll container from the backdrop-filter compositing on the parent Dock.
    // Without it, Chromium will repaint this area as black during scroll.
    <div className="h-full overflow-auto bg-zinc-100 p-6" style={{ contain: 'paint' }}>
      {error ? (
        <div className="py-10 text-center text-sm text-red-500">无法渲染 Word 文档：{error}</div>
      ) : null}
      {/* docx-preview injects pages here */}
      <div
        ref={bodyRef}
        className="mx-auto min-h-full bg-zinc-100"
      />
    </div>
  )
}
