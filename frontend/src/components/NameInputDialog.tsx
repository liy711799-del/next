import { useEffect, useRef, useState } from 'react'
import type { SyntheticEvent } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'

export function NameInputDialog(props: {
  open: boolean
  title: string
  description?: string
  defaultValue?: string
  placeholder?: string
  confirmLabel?: string
  cancelLabel?: string
  submitting?: boolean
  onConfirm: (value: string) => void
  onCancel: () => void
}) {
  const {
    open,
    title,
    description,
    defaultValue = '',
    placeholder,
    confirmLabel = '确定',
    cancelLabel = '取消',
    submitting = false,
    onConfirm,
    onCancel,
  } = props

  const [value, setValue] = useState(defaultValue)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    setValue(defaultValue)
    const timer = window.setTimeout(() => {
      inputRef.current?.focus()
      inputRef.current?.select()
    }, 50)
    return () => window.clearTimeout(timer)
  }, [open, defaultValue])

  const handleConfirm = () => {
    const trimmed = value.trim()
    if (!trimmed || submitting) return
    onConfirm(trimmed)
  }

  const stopDialogEvent = (e: SyntheticEvent) => {
    e.stopPropagation()
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      handleConfirm()
    } else if (e.key === 'Escape') {
      e.preventDefault()
    }
  }

  return (
    <Dialog.Root open={open} modal>
      <AnimatePresence>
        {open && (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild>
              <motion.div
                className="fixed inset-0 z-[200]"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                style={{
                  backgroundColor: 'hsl(var(--background) / 0.18)',
                  backdropFilter: 'blur(2px)',
                  WebkitBackdropFilter: 'blur(2px)',
                }}
                onPointerDown={stopDialogEvent}
                onClick={stopDialogEvent}
              />
            </Dialog.Overlay>
            <Dialog.Content
              className="fixed left-1/2 z-[201] w-[min(400px,calc(100vw-2rem))] -translate-x-1/2 outline-none"
              style={{ top: '150px' }}
              onOpenAutoFocus={(e) => {
                e.preventDefault()
                inputRef.current?.focus()
                inputRef.current?.select()
              }}
              onPointerDownOutside={(e) => e.preventDefault()}
              onInteractOutside={(e) => e.preventDefault()}
              onEscapeKeyDown={(e) => {
                e.preventDefault()
              }}
              onPointerDown={stopDialogEvent}
              onClick={stopDialogEvent}
              onKeyDown={handleKeyDown}
            >
              <motion.div
                initial={{ opacity: 0, scale: 0.96, y: -8 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.96, y: -8 }}
                transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
              >
                <div className="rounded-2xl border border-border/60 bg-background/85 backdrop-blur-xl shadow-2xl overflow-hidden">
                  <div className="flex items-center justify-between gap-4 border-b border-border/50 px-5 py-3">
                    <Dialog.Title className="text-sm font-semibold text-foreground/90">
                      {title}
                    </Dialog.Title>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onCancel()
                      }}
                      disabled={submitting}
                      className="rounded-lg p-1 text-muted-foreground/50 hover:bg-white/5 hover:text-foreground transition-colors disabled:opacity-40"
                      aria-label="关闭"
                    >
                      <X size={16} />
                    </button>
                  </div>

                  <div className="px-5 py-4 space-y-3">
                    {description ? (
                      <Dialog.Description className="text-sm text-muted-foreground">
                        {description}
                      </Dialog.Description>
                    ) : null}
                    <input
                      ref={inputRef}
                      type="text"
                      value={value}
                      onChange={(e) => setValue(e.target.value)}
                      placeholder={placeholder}
                      disabled={submitting}
                      className="w-full rounded-lg border border-border/60 bg-background/50 px-3 py-2 text-sm text-foreground outline-none transition-colors focus:border-emerald-500/40 focus:ring-1 focus:ring-emerald-500/20 disabled:opacity-50"
                    />
                  </div>

                  <div className="flex items-center justify-end gap-2 px-5 pb-4 pt-1">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onCancel()
                      }}
                      disabled={submitting}
                      className="px-4 py-2 text-xs font-medium text-muted-foreground hover:bg-white/5 rounded-lg transition-colors disabled:opacity-40"
                    >
                      {cancelLabel}
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleConfirm()
                      }}
                      disabled={submitting || !value.trim()}
                      className="px-4 py-2 text-xs font-medium bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20 rounded-lg transition-colors disabled:opacity-40"
                    >
                      {confirmLabel}
                    </button>
                  </div>
                </div>
              </motion.div>
            </Dialog.Content>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  )
}
