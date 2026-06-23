import type { MessageGlobalConfig, MessageItem, MessageType } from './types'

type Listener = () => void

let messageKeySeed = 0

const nextKey = (): string => {
  messageKeySeed += 1
  return `message-${messageKeySeed}`
}

const defaultGlobalConfig: Required<Pick<MessageGlobalConfig, 'top' | 'duration' | 'pauseOnHover'>> & {
  maxCount?: number
  getContainer?: () => HTMLElement
} = {
  top: 16,
  duration: 3,
  pauseOnHover: true,
  maxCount: undefined,
  getContainer: undefined,
}

let globalConfig = { ...defaultGlobalConfig }
let items: MessageItem[] = []
const listeners = new Set<Listener>()

type StoreSnapshot = { items: MessageItem[]; globalConfig: typeof globalConfig }

let snapshot: StoreSnapshot = { items, globalConfig }

const refreshSnapshot = (): void => {
  snapshot = { items, globalConfig }
}

export const subscribe = (listener: Listener): (() => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

const emit = (): void => {
  refreshSnapshot()
  listeners.forEach((listener) => listener())
}

export const getSnapshot = (): StoreSnapshot => snapshot

export const setGlobalConfig = (config: MessageGlobalConfig): void => {
  globalConfig = {
    ...globalConfig,
    ...config,
  }
  emit()
}

export const resetGlobalConfig = (): void => {
  globalConfig = { ...defaultGlobalConfig }
  emit()
}

export const addMessage = (input: {
  content: MessageItem['content']
  type: MessageType
  duration?: number
  icon?: MessageItem['icon']
  key?: string | number
  className?: string
  style?: MessageItem['style']
  pauseOnHover?: boolean
  onClick?: () => void
  onClose?: () => void
}): string => {
  const key = input.key != null ? String(input.key) : nextKey()
  const duration = input.duration ?? globalConfig.duration ?? 3

  const item: MessageItem = {
    key,
    type: input.type,
    content: input.content,
    duration,
    icon: input.icon,
    className: input.className,
    style: input.style,
    pauseOnHover: input.pauseOnHover ?? globalConfig.pauseOnHover ?? true,
    onClick: input.onClick,
    onClose: input.onClose,
    createdAt: Date.now(),
  }

  const existingIndex = items.findIndex((m) => m.key === key)
  if (existingIndex >= 0) {
    items = items.map((m, idx) => (idx === existingIndex ? item : m))
  } else {
    items = [...items, item]
    const maxCount = globalConfig.maxCount
    if (typeof maxCount === 'number' && maxCount > 0 && items.length > maxCount) {
      const overflow = items.length - maxCount
      const removed = items.slice(0, overflow)
      items = items.slice(overflow)
      removed.forEach((m) => m.onClose?.())
    }
  }

  emit()
  return key
}

export const removeMessage = (key?: string): void => {
  if (key == null) {
    items.forEach((m) => m.onClose?.())
    items = []
    emit()
    return
  }
  const target = items.find((m) => m.key === key)
  if (!target) return
  items = items.filter((m) => m.key !== key)
  target.onClose?.()
  emit()
}
