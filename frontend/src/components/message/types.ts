import type { CSSProperties, ReactNode } from 'react'

export type MessageType = 'success' | 'error' | 'info' | 'warning' | 'loading'

export interface MessageConfig {
  content: ReactNode
  type?: MessageType
  duration?: number
  icon?: ReactNode
  key?: string | number
  className?: string
  style?: CSSProperties
  pauseOnHover?: boolean
  onClick?: () => void
  onClose?: () => void
}

export interface MessageGlobalConfig {
  top?: number | string
  duration?: number
  maxCount?: number
  pauseOnHover?: boolean
  getContainer?: () => HTMLElement
}

export interface MessageItem extends Required<Pick<MessageConfig, 'content'>> {
  key: string
  type: MessageType
  duration: number
  icon?: ReactNode
  className?: string
  style?: CSSProperties
  pauseOnHover: boolean
  onClick?: () => void
  onClose?: () => void
  createdAt: number
}

export type MessageCloseHandler = () => void

export interface MessageThenable extends Promise<void> {
  then: Promise<void>['then']
}
