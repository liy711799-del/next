import { useState, useRef, useCallback, useEffect } from 'react'
import { motion } from 'framer-motion'

type PanelId = 'left' | 'center' | 'right'

interface FlexibleLayoutProps {
  leftPanel: React.ReactNode
  centerPanel: React.ReactNode
  rightPanel?: React.ReactNode
  leftCollapsed?: boolean
  rightCollapsed?: boolean
  onLeftToggle?: () => void
  onRightToggle?: () => void
  onWidthChange?: (panel: PanelId, width: number) => void
  minPanelWidth?: number
  collapsedWidth?: number
}

const DEFAULT_MIN_WIDTH = 200
const DEFAULT_COLLAPSED_WIDTH = 48

export function FlexibleLayout(props: FlexibleLayoutProps) {
  const {
    leftPanel,
    centerPanel,
    rightPanel,
    leftCollapsed = false,
    rightCollapsed = false,
    onLeftToggle,
    onRightToggle,
    onWidthChange,
    minPanelWidth = DEFAULT_MIN_WIDTH,
    collapsedWidth = DEFAULT_COLLAPSED_WIDTH,
  } = props

  const [leftWidth, setLeftWidth] = useState(280)
  const [rightWidth, setRightWidth] = useState(320)
  const [isDraggingLeft, setIsDraggingLeft] = useState(false)
  const [isDraggingRight, setIsDraggingRight] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  const leftResizerRef = useRef<HTMLDivElement>(null)
  const rightResizerRef = useRef<HTMLDivElement>(null)

  // Handle left resizer drag
  const handleLeftMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault()
    setIsDraggingLeft(true)
  }, [])

  // Handle right resizer drag
  const handleRightMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault()
    setIsDraggingRight(true)
  }, [])

  // Handle double click on resizer to toggle collapse
  const handleLeftDoubleClick = useCallback(() => {
    onLeftToggle?.()
  }, [onLeftToggle])

  const handleRightDoubleClick = useCallback(() => {
    onRightToggle?.()
  }, [onRightToggle])

  // Global mouse move handler for resizing
  useEffect(() => {
    if (!isDraggingLeft && !isDraggingRight) return

    const handleMouseMove = (e: MouseEvent) => {
      if (!containerRef.current) return

      const containerRect = containerRef.current.getBoundingClientRect()
      const newLeftWidth = e.clientX - containerRect.left

      if (isDraggingLeft) {
        if (newLeftWidth >= minPanelWidth && newLeftWidth <= containerRect.width * 0.5) {
          setLeftWidth(newLeftWidth)
          onWidthChange?.('left', newLeftWidth)
        }
      }

      if (isDraggingRight) {
        const newRightWidth = containerRect.right - e.clientX
        if (newRightWidth >= minPanelWidth && newRightWidth <= containerRect.width * 0.5) {
          setRightWidth(newRightWidth)
          onWidthChange?.('right', newRightWidth)
        }
      }
    }

    const handleMouseUp = () => {
      setIsDraggingLeft(false)
      setIsDraggingRight(false)
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)

    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [isDraggingLeft, isDraggingRight, minPanelWidth, onWidthChange])

  const leftPanelWidth = leftCollapsed ? collapsedWidth : leftWidth
  const rightPanelWidth = rightCollapsed ? collapsedWidth : rightWidth

  return (
    <div ref={containerRef} className="flex h-screen w-full overflow-hidden bg-background">
      {/* Left Panel */}
      <motion.div
        className="relative flex-shrink-0 overflow-hidden border-r border-border/20"
        style={{ width: leftPanelWidth }}
        animate={{ width: leftPanelWidth }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
      >
        {leftPanel}
      </motion.div>

      {/* Left Resizer */}
      <div
        ref={leftResizerRef}
        onMouseDown={handleLeftMouseDown}
        onDoubleClick={handleLeftDoubleClick}
        className={`relative z-10 w-1 cursor-col-resize bg-transparent transition-colors hover:bg-border/40 ${
          isDraggingLeft ? 'bg-border/60' : ''
        }`}
        title="双击折叠/展开"
      />

      {/* Center Panel */}
      <motion.div
        className="relative flex-1 overflow-hidden"
        animate={{ width: 'auto' }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
      >
        {centerPanel}
      </motion.div>

      {/* Right Resizer (only if rightPanel exists) */}
      {rightPanel && (
        <>
          <div
            ref={rightResizerRef}
            onMouseDown={handleRightMouseDown}
            onDoubleClick={handleRightDoubleClick}
            className={`relative z-10 w-1 cursor-col-resize bg-transparent transition-colors hover:bg-border/40 ${
              isDraggingRight ? 'bg-border/60' : ''
            }`}
            title="双击折叠/展开"
          />

          {/* Right Panel */}
          <motion.div
            className="relative flex-shrink-0 overflow-hidden border-l border-border/20"
            style={{ width: rightPanelWidth }}
            animate={{ width: rightPanelWidth }}
            transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
          >
            {rightPanel}
          </motion.div>
        </>
      )}
    </div>
  )
}
