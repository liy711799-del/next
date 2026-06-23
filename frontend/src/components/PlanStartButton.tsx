import { Play } from 'lucide-react'

type PlanStartButtonProps = {
  variant?: 'compact' | 'inline'
  loading?: boolean
  disabled?: boolean
  title?: string
  onClick: () => void
}

const COMPACT_CLASSES =
  'group inline-flex items-center justify-center gap-1 h-7 px-2.5 rounded-lg ' +
  'bg-emerald-500/[0.06] dark:bg-emerald-500/[0.08] ' +
  'border border-emerald-500/[0.14] dark:border-emerald-500/20 ' +
  'text-[10px] font-semibold tracking-[0.08em] text-emerald-600/80 dark:text-emerald-400/70 ' +
  'hover:text-emerald-600 dark:hover:text-emerald-400 ' +
  'hover:bg-emerald-500/[0.12] dark:hover:bg-emerald-500/[0.14] ' +
  'hover:border-emerald-500/25 ' +
  'transition-colors duration-150 ' +
  'disabled:opacity-45 disabled:pointer-events-none'

const INLINE_CLASSES =
  'group inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-xl ' +
  'bg-emerald-500/[0.06] dark:bg-emerald-500/[0.08] ' +
  'border border-emerald-500/[0.14] dark:border-emerald-500/20 ' +
  'text-[11px] font-bold tracking-[0.12em] text-emerald-600/80 dark:text-emerald-400/70 ' +
  'hover:text-emerald-600 dark:hover:text-emerald-400 ' +
  'hover:bg-emerald-500/[0.12] dark:hover:bg-emerald-500/[0.14] ' +
  'hover:border-emerald-500/25 hover:shadow-[0_0_14px_rgba(16,185,129,0.12)] ' +
  'active:scale-[0.98] transition-all duration-500 ' +
  'disabled:opacity-45 disabled:pointer-events-none'

export function PlanStartButton({
  variant = 'compact',
  loading = false,
  disabled = false,
  title,
  onClick,
}: PlanStartButtonProps) {
  const isDisabled = disabled || loading
  const isCompact = variant === 'compact'
  return (
    <button
      type="button"
      className={isCompact ? COMPACT_CLASSES : INLINE_CLASSES}
      disabled={isDisabled}
      title={title}
      onClick={onClick}
    >
      <Play
        size={isCompact ? 11 : 14}
        className="text-emerald-500/60 group-hover:text-emerald-400 transition-colors duration-150"
      />
      <span>{loading ? (isCompact ? '…' : '启动中…') : '开始执行'}</span>
    </button>
  )
}
