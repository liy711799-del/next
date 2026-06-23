import { motion } from 'framer-motion'

export function BrandHero(props: { layoutId?: string; size?: 'hero' | 'compact' }) {
  const size = props.size || 'hero'
  const titleClass =
    size === 'hero'
      ? 'text-5xl sm:text-6xl tracking-tight'
      : 'text-2xl tracking-tight'

  return (
    <div className="relative text-center">
      <motion.div
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: 'easeOut' }}
      >
        <div className="text-[11px] font-medium tracking-[0.28em] text-muted-foreground/60">ALIGNBASE</div>
        <div className="mt-3 flex items-baseline justify-center gap-2">
          <div className={['font-semibold', titleClass].join(' ')}>
            <span className="text-foreground">ATOMS</span>
          </div>
          <div className="text-[13px] sm:text-sm font-semibold tracking-[0.22em] text-muted-foreground/60">
            NEXT
          </div>
        </div>
        <motion.div 
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.8 }}
          className="mt-4 text-sm font-medium tracking-wide text-muted-foreground/60"
        >
          工业全要素智能建模助手
        </motion.div>
      </motion.div>
    </div>
  )
}

