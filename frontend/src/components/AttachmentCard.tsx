import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { FileText } from 'lucide-react'

export type AttachmentInfo = {
  filename: string
  path: string
  size: number
}

export function AttachmentCard(props: { attachments: AttachmentInfo[] }) {
  const { attachments } = props
  const [shimmer, setShimmer] = useState(true)

  useEffect(() => {
    // Trigger shimmer animation on mount
    const timer = setTimeout(() => setShimmer(false), 1200)
    return () => clearTimeout(timer)
  }, [])

  if (attachments.length === 0) return null

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className="relative mt-3 overflow-hidden rounded-xl border border-border/40 bg-background/60 p-3 backdrop-blur-sm"
    >
      {/* Shimmer effect */}
      {shimmer && (
        <motion.div
          className="absolute inset-0 bg-gradient-to-r from-transparent via-foreground/5 to-transparent"
          initial={{ x: '-100%' }}
          animate={{ x: '200%' }}
          transition={{ duration: 0.8, ease: 'easeInOut' }}
        />
      )}

      <div className="relative flex items-center gap-2">
        <div className="flex-shrink-0">
          <FileText size={16} className="text-muted-foreground/70" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-xs font-medium text-foreground/90">
            {attachments.length} {attachments.length === 1 ? 'File' : 'Files'} Added
          </div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {attachments.map((att, i) => (
              <span
                key={i}
                className="inline-flex items-center gap-1 rounded-md bg-muted/40 px-2 py-0.5 text-[11px] text-muted-foreground/80"
              >
                <span className="truncate max-w-[120px]" title={att.filename}>
                  {att.filename}
                </span>
                <span className="text-muted-foreground/50">
                  ({(att.size / 1024).toFixed(1)} KB)
                </span>
              </span>
            ))}
          </div>
        </div>
      </div>
    </motion.div>
  )
}
