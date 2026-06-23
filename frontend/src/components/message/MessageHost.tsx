import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from 'lucide-react'

import type { MessageItem, MessageType } from './types'
import { getSnapshot, removeMessage, subscribe } from './store'

const TYPE_STYLES: Record<MessageType, { icon: typeof CheckCircle2; color: string }> = {
  success: { icon: CheckCircle2, color: 'text-emerald-500' },
  error: { icon: XCircle, color: 'text-red-500' },
  info: { icon: Info, color: 'text-blue-500' },
  warning: { icon: AlertTriangle, color: 'text-amber-500' },
  loading: { icon: Loader2, color: 'text-foreground/70' },
}

const MessageCard = ({ item }: { item: MessageItem }) => {
  const timerRef = useRef<number | null>(null)
  const remainingRef = useRef(item.duration * 1000)
  const startedAtRef = useRef(Date.now())
  const [hovering, setHovering] = useState(false)

  const clearTimer = () => {
    if (timerRef.current != null) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }

  const scheduleClose = () => {
    clearTimer()
    if (item.duration <= 0) return
    timerRef.current = window.setTimeout(() => {
      removeMessage(item.key)
    }, remainingRef.current)
    startedAtRef.current = Date.now()
  }

  useEffect(() => {
    scheduleClose()
    return clearTimer
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.key, item.duration])

  useEffect(() => {
    if (item.duration <= 0) return
    if (hovering && item.pauseOnHover) {
      const elapsed = Date.now() - startedAtRef.current
      remainingRef.current = Math.max(0, remainingRef.current - elapsed)
      clearTimer()
      return
    }
    scheduleClose()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hovering, item.pauseOnHover])

  const Icon = TYPE_STYLES[item.type].icon
  const iconColor = TYPE_STYLES[item.type].color

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: -12, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -8, scale: 0.98 }}
      transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
      className={[
        'pointer-events-auto flex max-w-[min(520px,calc(100vw-2rem))] items-center gap-2 rounded-xl border border-border/60 bg-background/92 px-4 py-2.5 shadow-[0_8px_30px_rgba(0,0,0,0.12)] backdrop-blur-md',
        item.className ?? '',
      ].join(' ')}
      style={item.style}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
      onClick={item.onClick}
      role="alert"
    >
      <span className={`shrink-0 ${iconColor}`}>
        {item.icon ?? (
          item.type === 'loading' ? (
            <Loader2 size={16} className="animate-spin" />
          ) : (
            <Icon size={16} />
          )
        )}
      </span>
      <span className="min-w-0 flex-1 text-sm text-foreground/90">{item.content}</span>
    </motion.div>
  )
}

export const MessageHost = () => {
  const { items, globalConfig } = useSyncExternalStore(subscribe, getSnapshot, getSnapshot)
  const getContainer = globalConfig.getContainer
  const container = useMemo(() => {
    if (typeof document === 'undefined') return null
    return getContainer?.() ?? document.body
  }, [getContainer])

  if (!container) return null

  const top =
    typeof globalConfig.top === 'number' ? `${globalConfig.top}px` : globalConfig.top ?? '16px'

  return createPortal(
    <div
      className="pointer-events-none fixed inset-x-0 z-[9999] flex flex-col items-center gap-2 px-4"
      style={{ top }}
      aria-live="polite"
      aria-relevant="additions removals"
    >
      <AnimatePresence initial={false}>
        {items.map((item) => (
          <MessageCard key={item.key} item={item} />
        ))}
      </AnimatePresence>
    </div>,
    container,
  )
}
