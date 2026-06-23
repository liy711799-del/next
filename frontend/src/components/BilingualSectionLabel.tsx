import { memo } from 'react'

export const BilingualSectionLabel = memo(function BilingualSectionLabel(props: {
  zh: string
  en: string
  className?: string
}) {
  const { zh, en, className = '' } = props
  return (
    <span className={`inline-flex items-center ${className}`}>
      <span className="text-foreground/80">{zh}</span>
      <span className="mx-1.5 text-muted-foreground/40">·</span>
      <span className="text-muted-foreground/60 tracking-wide">{en}</span>
    </span>
  )
})
