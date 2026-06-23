import type { ReactNode } from 'react'

import { addMessage, removeMessage, resetGlobalConfig, setGlobalConfig } from './store'
import type {
  MessageCloseHandler,
  MessageConfig,
  MessageGlobalConfig,
  MessageThenable,
  MessageType,
} from './types'

type ContentArg = ReactNode | MessageConfig
type DurationArg = number | MessageCloseHandler | undefined
type OnCloseArg = MessageCloseHandler | undefined

const isConfig = (value: ContentArg): value is MessageConfig =>
  typeof value === 'object' && value !== null && 'content' in value

const normalizeArgs = (
  content: ContentArg,
  duration?: DurationArg,
  onClose?: OnCloseArg,
): MessageConfig => {
  if (isConfig(content)) {
    return content
  }
  const config: MessageConfig = { content }
  if (typeof duration === 'number') {
    config.duration = duration
    if (typeof onClose === 'function') config.onClose = onClose
  } else if (typeof duration === 'function') {
    config.onClose = duration
  }
  return config
}

const open = (
  type: MessageType,
  content: ContentArg,
  duration?: DurationArg,
  onClose?: OnCloseArg,
): MessageThenable => {
  const config = normalizeArgs(content, duration, onClose)
  const resolvedType = config.type ?? type

  let resolveClose: (() => void) | undefined
  const promise = new Promise<void>((resolve) => {
    resolveClose = resolve
  }) as MessageThenable

  addMessage({
    content: config.content,
    type: resolvedType,
    duration: config.duration,
    icon: config.icon,
    key: config.key,
    className: config.className,
    style: config.style,
    pauseOnHover: config.pauseOnHover,
    onClick: config.onClick,
    onClose: () => {
      config.onClose?.()
      resolveClose?.()
    },
  })

  return promise
}

const typed =
  (type: MessageType) =>
  (content: ContentArg, duration?: DurationArg, onClose?: OnCloseArg): MessageThenable =>
    open(type, content, duration, onClose)

export const message = {
  open: (config: MessageConfig) => open(config.type ?? 'info', config),
  success: typed('success'),
  error: typed('error'),
  info: typed('info'),
  warning: typed('warning'),
  loading: typed('loading'),
  config: (options: MessageGlobalConfig) => setGlobalConfig(options),
  destroy: (key?: string | number) => removeMessage(key != null ? String(key) : undefined),
  _reset: () => resetGlobalConfig(),
}
