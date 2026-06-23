import { useEffect, useRef } from 'react'
import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'

/** 解除 Radix Dialog / react-remove-scroll 偶发残留的 body 滚动锁 */
function releaseBodyScrollLock() {
  const targets = [document.body, document.documentElement]
  for (const el of targets) {
    el.style.removeProperty('overflow')
    el.style.removeProperty('pointer-events')
    el.removeAttribute('data-scroll-locked')
  }
}

export function ConfirmDialog(props: {
  open: boolean
  title: string
  description?: string
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'danger' | 'default'
  onConfirm: () => void
  onCancel: () => void
}) {
  const {
    open,
    title,
    description,
    confirmLabel = '确认',
    cancelLabel = '取消',
    variant = 'default',
    onConfirm,
    onCancel,
  } = props

  const guardOutsideRef = useRef(false)

  useEffect(() => {
    if (!open) {
      releaseBodyScrollLock()
      // 某些浏览器下 Radix 清理顺序会滞后一个 tick，这里再兜底一次。
      const id = window.setTimeout(() => {
        releaseBodyScrollLock()
      }, 120)
      return () => window.clearTimeout(id)
    }
    guardOutsideRef.current = true
    const id = window.setTimeout(() => {
      guardOutsideRef.current = false
    }, 200)
    return () => {
      window.clearTimeout(id)
      releaseBodyScrollLock()
    }
  }, [open])

  const handleConfirm = () => {
    onConfirm()
    onCancel()
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      handleConfirm()
    } else if (e.key === 'Escape') {
      e.preventDefault()
      onCancel()
    }
  }

  const blockOpeningOutsideEvent = (e: Event) => {
    if (guardOutsideRef.current) e.preventDefault()
  }

  const confirmButtonClass =
    variant === 'danger'
      ? 'px-4 py-2 text-xs font-medium bg-red-500/10 text-red-400 hover:bg-red-500/20 rounded-lg transition-colors'
      : 'px-4 py-2 text-xs font-medium bg-emerald-500/10 text-emerald-500 hover:bg-emerald-500/20 rounded-lg transition-colors'

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) onCancel()
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay
          className="fixed inset-0 z-[220]"
          style={{
            backgroundColor: 'hsl(var(--background) / 0.18)',
            backdropFilter: 'blur(2px)',
            WebkitBackdropFilter: 'blur(2px)',
          }}
        />
        <Dialog.Content
          className="fixed left-1/2 z-[221] w-[min(400px,calc(100vw-2rem))] -translate-x-1/2"
          style={{ top: '150px' }}
          onKeyDown={handleKeyDown}
          onPointerDownOutside={blockOpeningOutsideEvent}
          onInteractOutside={blockOpeningOutsideEvent}
        >
          <div className="rounded-2xl border border-border/60 bg-background/85 backdrop-blur-xl shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between gap-4 border-b border-border/50 px-5 py-3">
              <Dialog.Title className="text-sm font-semibold text-foreground/90">
                {title}
              </Dialog.Title>
              <Dialog.Close asChild>
                <button
                  type="button"
                  onClick={onCancel}
                  className="rounded-lg p-1 text-muted-foreground/50 hover:bg-white/5 hover:text-foreground transition-colors"
                  aria-label="关闭"
                >
                  <X size={16} />
                </button>
              </Dialog.Close>
            </div>

            {description ? (
              <Dialog.Description className="px-5 py-4 text-sm text-muted-foreground">
                {description}
              </Dialog.Description>
            ) : null}

            <div className="flex items-center justify-end gap-2 px-5 pb-4 pt-2">
              <button
                type="button"
                onClick={onCancel}
                className="px-4 py-2 text-xs font-medium text-muted-foreground hover:bg-white/5 rounded-lg transition-colors"
              >
                {cancelLabel}
              </button>
              <button
                type="button"
                onClick={handleConfirm}
                className={confirmButtonClass}
              >
                {confirmLabel}
              </button>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
