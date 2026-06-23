import { memo } from 'react'
import { useLocation } from 'react-router-dom'
import { motion } from 'framer-motion'

export const AtomicBackground = memo(function AtomicBackground() {
  const location = useLocation()
  const isChat = location.pathname.startsWith('/chat')

  return (
    <div className="fixed inset-0 z-0 overflow-hidden bg-background">
      {/* Layer 1: Context Field (Ambient Orbs) */}
      <div className={`absolute inset-0 transition-opacity duration-1000 ${isChat ? 'opacity-50 dark:opacity-60' : 'opacity-70 dark:opacity-90'}`}>
        {isChat ? (
          // Chat: fully static orbs — no per-frame animation, so the compositor (and the
          // backdrop-blur panels layered on top) can stay idle. Keeps the visual, drops the GPU cost.
          <>
            <div
              className="absolute -left-[10%] -top-[15%] h-[70vh] w-[70vh] rounded-full bg-green-500/70 blur-[120px]"
              style={{ transform: 'translate(5%, 8%) scale(1.1)', opacity: 0.8 }}
            />
            <div
              className="absolute -bottom-[15%] -right-[10%] h-[80vh] w-[80vh] rounded-full bg-red-500/60 blur-[120px]"
              style={{ transform: 'translate(-8%, -5%) scale(1.05)', opacity: 0.7 }}
            />
          </>
        ) : (
          <>
            <motion.div
              className="absolute -left-[10%] -top-[15%] h-[70vh] w-[70vh] bg-green-500/70 blur-[120px] will-change-transform"
              style={{ transform: 'translateZ(0)', backfaceVisibility: 'hidden' }}
              animate={{
                x: [0, '8%', '-5%', 0],
                y: [0, '12%', '5%', 0],
                scaleX: [1, 1.15, 1.05, 1],
                scaleY: [1, 1.05, 1.25, 1],
                borderRadius: [
                  "40% 60% 70% 30% / 40% 50% 60% 50%",
                  "60% 40% 30% 70% / 50% 60% 40% 60%",
                  "50% 50% 50% 50%",
                  "40% 60% 70% 30% / 40% 50% 60% 50%"
                ],
                rotate: [0, 90, -45, 0],
                opacity: [0.7, 1, 0.8, 0.7],
              }}
              transition={{ duration: 30, repeat: Infinity, ease: "linear" }}
            />
            <motion.div
              className="absolute -bottom-[15%] -right-[10%] h-[80vh] w-[80vh] bg-red-500/60 blur-[120px] will-change-transform"
              style={{ transform: 'translateZ(0)', backfaceVisibility: 'hidden' }}
              animate={{
                x: [0, '-10%', '8%', 0],
                y: [0, '-8%', '-5%', 0],
                scaleX: [1, 1.1, 1.2, 1],
                scaleY: [1, 1.2, 1.1, 1],
                borderRadius: [
                  "50% 50% 50% 50%",
                  "30% 70% 40% 60% / 60% 30% 70% 40%",
                  "60% 40% 70% 30% / 40% 60% 30% 70%",
                  "50% 50% 50% 50%"
                ],
                rotate: [0, -60, 45, 0],
                opacity: [0.6, 0.9, 0.7, 0.6],
              }}
              transition={{ duration: 40, repeat: Infinity, ease: "linear" }}
            />
          </>
        )}
      </div>

      {/* Layer 2: Causal Flow Field (Home Only) */}
      {!isChat && (
        <div className="absolute inset-0 pointer-events-none overflow-hidden">
          <svg 
            className="absolute inset-0 h-full w-full text-foreground/30 dark:text-foreground/40" 
            viewBox="0 0 1000 600" 
            fill="none" 
            xmlns="http://www.w3.org/2000/svg"
            preserveAspectRatio="xMidYMid slice"
          >
            <defs>
              <linearGradient id="fade-grad" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="currentColor" stopOpacity="0" />
                <stop offset="50%" stopColor="currentColor" stopOpacity="1" />
                <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
              </linearGradient>
            </defs>

            {/* Stream 1: Main Flow */}
            <path 
              d="M-100,500 C200,550 500,400 1100,100" 
              stroke="url(#fade-grad)" 
              strokeWidth="1" 
              className="opacity-40"
            />
            {/* Glow Halo */}
            <circle r="8" fill="url(#fade-grad)" className="opacity-20 blur-md">
              <animateMotion 
                dur="25s" 
                repeatCount="indefinite" 
                path="M-100,500 C200,550 500,400 1100,100"
                keyPoints="0;1"
                keyTimes="0;1"
                calcMode="linear"
              />
            </circle>
            <circle r="3" fill="currentColor" className="text-foreground opacity-60">
              <animateMotion 
                dur="25s" 
                repeatCount="indefinite" 
                path="M-100,500 C200,550 500,400 1100,100"
                keyPoints="0;1"
                keyTimes="0;1"
                calcMode="linear"
              />
              <animate attributeName="opacity" values="0;0.6;0" dur="25s" repeatCount="indefinite" />
            </circle>

            {/* Stream 2: Diverging Flow */}
            <path 
              d="M-100,550 C300,600 600,450 1100,200" 
              stroke="url(#fade-grad)" 
              strokeWidth="1" 
              className="opacity-30"
              strokeDasharray="4 6"
            />
            <circle r="2" fill="currentColor" className="text-foreground opacity-50">
              <animateMotion 
                dur="35s" 
                begin="2s"
                repeatCount="indefinite" 
                path="M-100,550 C300,600 600,450 1100,200"
                keyPoints="0;1"
                keyTimes="0;1"
                calcMode="linear"
              />
              <animate attributeName="opacity" values="0;0.5;0" dur="35s" repeatCount="indefinite" />
            </circle>

            {/* Stream 3: Secondary Flow */}
            <path 
              d="M-100,450 C250,500 550,350 1100,50" 
              stroke="url(#fade-grad)" 
              strokeWidth="1" 
              className="opacity-20"
            />
             <circle r="2" fill="currentColor" className="text-foreground opacity-40">
              <animateMotion 
                dur="45s" 
                begin="5s"
                repeatCount="indefinite" 
                path="M-100,450 C250,500 550,350 1100,50"
                keyPoints="0;1"
                keyTimes="0;1"
                calcMode="linear"
              />
              <animate attributeName="opacity" values="0;0.4;0" dur="45s" repeatCount="indefinite" />
            </circle>
          </svg>
        </div>
      )}
      
      {/* Layer 3: Noise Texture for Industrial Feel */}
      <div className={`absolute inset-0 mix-blend-overlay pointer-events-none transition-opacity duration-1000 ${isChat ? 'opacity-[0.04]' : 'opacity-[0.02]'}`} 
           style={{ backgroundImage: `url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noiseFilter'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.65' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noiseFilter)'/%3E%3C/svg%3E")` }} 
      />
    </div>
  )
})
