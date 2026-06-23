import type { ReactNode } from 'react'
import * as Tooltip from '@radix-ui/react-tooltip'
import { FileDown, MessageSquare } from 'lucide-react'

const ICON_BUTTON_CLASS =
  'flex h-8 w-8 shrink-0 items-center justify-center rounded-md border transition-colors'

const TOOLTIP_CONTENT_CLASS =
  'z-[200] max-w-[200px] rounded-md border border-border/60 bg-popover px-2.5 py-1.5 text-[11px] font-medium text-popover-foreground shadow-lg animate-in fade-in-0 zoom-in-95'

interface RailIconButtonProps {
  label: string
  ariaLabel: string
  onClick?: () => void
  className: string
  children: ReactNode
}

/** 右栏图标按钮：零延迟 Tooltip，文案显示在按钮左侧 */
export const RailIconButton = ({ label, ariaLabel, onClick, className, children }: RailIconButtonProps) => (
  <Tooltip.Root>
    <Tooltip.Trigger asChild>
      <button
        type="button"
        onClick={onClick}
        title={label}
        className={className}
        aria-label={ariaLabel}
      >
        {children}
      </button>
    </Tooltip.Trigger>
    <Tooltip.Portal>
      <Tooltip.Content side="left" align="center" sideOffset={6} className={TOOLTIP_CONTENT_CLASS}>
        <span className="whitespace-nowrap">{label}</span>
        <Tooltip.Arrow className="fill-popover" />
      </Tooltip.Content>
    </Tooltip.Portal>
  </Tooltip.Root>
)

const DOWNLOAD_BUTTON_CLASS = `${ICON_BUTTON_CLASS} border border-emerald-300/45 bg-emerald-200/30 text-emerald-700/85 hover:bg-emerald-200/45 hover:text-emerald-800 dark:border-emerald-400/35 dark:bg-emerald-500/12 dark:text-emerald-200/90 dark:hover:bg-emerald-500/20`

const FEEDBACK_BUTTON_CLASS = `${ICON_BUTTON_CLASS} border border-sky-300/45 bg-sky-200/30 text-sky-700/85 hover:bg-sky-200/45 hover:text-sky-800 dark:border-sky-400/35 dark:bg-sky-500/12 dark:text-sky-200/90 dark:hover:bg-sky-500/20`

export interface DownloadDebugLogButtonProps {
  onClick?: () => void
  className?: string
}

/** 下载调试日志按钮（带中文 hover 提示）。 */
export const DownloadDebugLogButton = ({ onClick, className = '' }: DownloadDebugLogButtonProps) => (
  <Tooltip.Provider delayDuration={0} skipDelayDuration={0}>
    <RailIconButton
      label="下载调试日志"
      ariaLabel="下载调试日志"
      onClick={onClick}
      className={`${DOWNLOAD_BUTTON_CLASS} ${className}`.trim()}
    >
      <FileDown size={15} strokeWidth={2} aria-hidden />
    </RailIconButton>
  </Tooltip.Provider>
)

export interface FeedbackButtonProps {
  onClick?: () => void
  className?: string
}

/** 产品反馈按钮（带中文 hover 提示）。 */
export const FeedbackButton = ({ onClick, className = '' }: FeedbackButtonProps) => (
  <Tooltip.Provider delayDuration={0} skipDelayDuration={0}>
    <RailIconButton
      label="产品反馈"
      ariaLabel="产品反馈"
      onClick={onClick}
      className={`${FEEDBACK_BUTTON_CLASS} ${className}`.trim()}
    >
      <MessageSquare size={15} strokeWidth={2} aria-hidden />
    </RailIconButton>
  </Tooltip.Provider>
)

export interface RightDockIconRailProps {
  onDownloadDebugLog?: () => void
  onOpenFeedback?: () => void
}

/** 右栏操作图标轨（下载调试日志、产品反馈）。 */
export const RightDockIconRail = ({ onDownloadDebugLog, onOpenFeedback }: RightDockIconRailProps) => {
  if (!onDownloadDebugLog && !onOpenFeedback) return null

  return (
    <div
      className="flex h-full shrink-0 flex-col items-center border-l border-border/40 px-1 py-2"
      style={{ width: 40 }}
      role="toolbar"
      aria-label="右栏操作"
    >
      {onDownloadDebugLog ? (
        <DownloadDebugLogButton onClick={onDownloadDebugLog} className="mt-[10px]" />
      ) : null}
      {onOpenFeedback ? (
        <FeedbackButton onClick={onOpenFeedback} className={`mt-2 ${onDownloadDebugLog ? '' : 'mt-[10px]'}`} />
      ) : null}
    </div>
  )
}
