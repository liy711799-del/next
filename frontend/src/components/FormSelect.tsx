import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown } from 'lucide-react'

/** 下拉选项 */
export interface FormSelectOption {
  value: string
  label: string
  description?: string
}

interface FormSelectProps {
  value: string
  onChange: (value: string) => void
  options: readonly FormSelectOption[]
  disabled?: boolean
  className?: string
  menuZIndex?: number
}

const TRIGGER_CLASS =
  'flex h-10 w-full items-center justify-between gap-2 rounded-xl border border-border/50 bg-background/60 px-4 text-left text-sm text-foreground outline-none transition focus:border-border/70 disabled:cursor-not-allowed disabled:opacity-50'

const MENU_GAP_PX = 2

export function FormSelect(props: FormSelectProps) {
  const { value, onChange, options, disabled = false, className = '', menuZIndex = 200 } = props
  const [open, setOpen] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const [menuStyle, setMenuStyle] = useState<CSSProperties>({})

  const selected = options.find((opt) => opt.value === value)

  const updateMenuPosition = useCallback(() => {
    const el = triggerRef.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    setMenuStyle({
      position: 'fixed',
      top: rect.bottom + MENU_GAP_PX,
      left: rect.left,
      width: rect.width,
      zIndex: menuZIndex,
    })
  }, [menuZIndex])

  useEffect(() => {
    if (!open) return
    updateMenuPosition()
    const onLayout = () => updateMenuPosition()
    window.addEventListener('resize', onLayout)
    window.addEventListener('scroll', onLayout, true)
    return () => {
      window.removeEventListener('resize', onLayout)
      window.removeEventListener('scroll', onLayout, true)
    }
  }, [open, updateMenuPosition])

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node | null
      if (!t) return
      if (triggerRef.current?.contains(t) || menuRef.current?.contains(t)) return
      setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  const handleSelect = (next: string) => {
    onChange(next)
    setOpen(false)
  }

  const menu =
    open && !disabled ? (
      <div
        ref={menuRef}
        role="listbox"
        style={menuStyle}
        className="max-h-[min(280px,40dvh)] overflow-y-auto overflow-x-hidden rounded-xl border border-border/50 bg-background shadow-[0_12px_40px_rgba(0,0,0,0.12)]"
      >
        {options.map((opt) => {
          const isActive = opt.value === value
          return (
            <button
              key={opt.value}
              type="button"
              role="option"
              aria-selected={isActive}
              onClick={() => handleSelect(opt.value)}
              className={`flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-sm transition hover:bg-muted/50 ${
                isActive ? 'bg-muted/40 text-foreground' : 'text-foreground'
              }`}
            >
              <span className="flex min-w-0 flex-1 items-center gap-2">
                <span className="shrink-0 font-medium">{opt.label}</span>
                {opt.description ? (
                  <span className="min-w-0 truncate text-[11px] text-muted-foreground/70">{opt.description}</span>
                ) : null}
              </span>
              {isActive ? <Check size={14} className="shrink-0 opacity-70" /> : null}
            </button>
          )
        })}
      </div>
    ) : null

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => {
          if (disabled) return
          setOpen((prev) => {
            const next = !prev
            if (next) updateMenuPosition()
            return next
          })
        }}
        className={`${TRIGGER_CLASS} ${className}`.trim()}
      >
        <span className="min-w-0 truncate">{selected?.label ?? '请选择'}</span>
        <ChevronDown
          size={14}
          className={`shrink-0 text-muted-foreground transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>
      {menu ? createPortal(menu, document.body) : null}
    </>
  )
}
