import { useEffect, useMemo, useState } from 'react'
import * as XLSX from 'xlsx'

// Parses a .xlsx/.xls in-browser with SheetJS and renders the active sheet as an
// HTML table, with a bottom tab bar for switching sheets (read-only, no Markdown).
export function XlsxViewer(props: { buffer: ArrayBuffer }) {
  const { buffer } = props
  const [active, setActive] = useState(0)

  const wb = useMemo(() => {
    try {
      return XLSX.read(buffer, { type: 'array' })
    } catch {
      return null
    }
  }, [buffer])

  useEffect(() => {
    setActive(0)
  }, [buffer])

  if (!wb || wb.SheetNames.length === 0) {
    return <div className="p-10 text-center text-sm text-red-500">无法解析 Excel 文件</div>
  }

  const idx = Math.min(active, wb.SheetNames.length - 1)
  const sheetName = wb.SheetNames[idx]
  const html = XLSX.utils.sheet_to_html(wb.Sheets[sheetName])

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <div className="flex-1 overflow-auto p-4">
        <div
          className="text-xs text-zinc-900 [&_table]:border-collapse [&_td]:whitespace-nowrap [&_td]:border [&_td]:border-zinc-300 [&_td]:px-2.5 [&_td]:py-1"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      </div>
      {wb.SheetNames.length > 1 ? (
        <div className="flex shrink-0 items-center gap-1 overflow-x-auto border-t border-border/50 bg-zinc-100 px-3 py-1.5">
          {wb.SheetNames.map((name, i) => (
            <button
              key={name}
              type="button"
              onClick={() => setActive(i)}
              className={`whitespace-nowrap rounded px-3 py-1 text-[11px] font-bold transition-colors ${
                i === idx ? 'bg-white text-zinc-900 shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  )
}
