import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

export function NamePromptDialog(props: {
  open: boolean
  title: string
  defaultValue?: string
  placeholder?: string
  confirmLabel?: string
  busy?: boolean
  onConfirm: (value: string) => void | Promise<void>
  onClose: () => void
}) {
  const {
    open,
    title,
    defaultValue = '',
    placeholder,
    confirmLabel = '确定',
    busy = false,
    onConfirm,
    onClose,
  } = props
  const [value, setValue] = useState(defaultValue)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    setValue(defaultValue)
    const t = window.setTimeout(() => {
      inputRef.current?.focus()
      inputRef.current?.select()
    }, 0)
    return () => window.clearTimeout(t)
  }, [open, defaultValue])

  const submit = () => {
    const trimmed = value.trim()
    if (!trimmed || busy) return
    void onConfirm(trimmed)
  }

  return (
    <AnimatePresence>
      {open ? (
        <motion.div
          className="fixed inset-0 z-[200] flex items-center justify-center p-4"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
        >
          <button
            type="button"
            aria-label="关闭"
            className="absolute inset-0 bg-black/40 backdrop-blur-[2px]"
            onClick={() => { if (!busy) onClose() }}
          />
          <motion.div
            initial={{ opacity: 0, y: 8, scale: 0.985 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8, scale: 0.985 }}
            className="relative z-10 w-full max-w-md overflow-hidden rounded-2xl border border-border/60 bg-background/90 shadow-2xl backdrop-blur-xl"
          >
            <div className="border-b border-border/50 px-5 py-4">
              <div className="text-sm font-semibold text-foreground">{title}</div>
            </div>
            <div className="p-5">
              <input
                ref={inputRef}
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={placeholder}
                disabled={busy}
                className="h-11 w-full rounded-xl border border-border/50 bg-background/60 px-4 text-sm text-foreground outline-none placeholder:text-muted-foreground/30 transition focus:border-border/70"
                onKeyDown={(e) => {
                  if (e.key === 'Enter') submit()
                  if (e.key === 'Escape' && !busy) onClose()
                }}
              />
            </div>
            <div className="flex items-center justify-end gap-2 border-t border-border/50 px-5 py-4">
              <button
                type="button"
                disabled={busy}
                onClick={onClose}
                className="rounded-xl border border-border/50 bg-background/40 px-4 py-2 text-xs font-medium text-muted-foreground transition hover:bg-muted/60 hover:text-foreground disabled:opacity-40"
              >
                取消
              </button>
              <button
                type="button"
                disabled={busy || !value.trim()}
                onClick={submit}
                className="rounded-xl bg-foreground px-5 py-2 text-xs font-medium text-background transition hover:opacity-90 disabled:opacity-40"
              >
                {busy ? '处理中…' : confirmLabel}
              </button>
            </div>
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  )
}
