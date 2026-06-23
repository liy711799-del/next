import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ChevronDown, Loader2, Search, X } from 'lucide-react'

/** 可搜索下拉选项 */
export interface FormSearchSelectOption<T = unknown> {
  value: string
  label: string
  description?: string
  disabled?: boolean
  /** 禁用时的右侧说明（如「已添加」） */
  disabledHint?: string
  data?: T
}

interface FormSearchSelectProps<T = unknown> {
  /** 触发器占位文案 */
  placeholder?: string
  /** 下拉内搜索框占位 */
  searchPlaceholder?: string
  options: readonly FormSearchSelectOption<T>[]
  loading?: boolean
  disabled?: boolean
  /** 无关键词时的空态 */
  emptyHint?: string
  /** 有关键词但无匹配项 */
  notFoundContent?: string
  /** 搜索关键词变化（组件内防抖后触发） */
  onSearch?: (keyword: string) => void
  /** 选中某项 */
  onSelect?: (option: FormSearchSelectOption<T>) => void
  /** 选中后是否清空搜索并关闭（添加成员场景默认 true） */
  clearOnSelect?: boolean
  debounceMs?: number
  className?: string
  /** 自定义选项行渲染 */
  renderOption?: (option: FormSearchSelectOption<T>, state: { loading: boolean }) => ReactNode
  menuZIndex?: number
}

const TRIGGER_CLASS =
  'flex h-10 w-full items-center justify-between gap-2 rounded-xl border border-border/50 bg-background/60 px-4 text-left text-sm text-foreground outline-none transition hover:border-border/70 focus:border-border/70 disabled:cursor-not-allowed disabled:opacity-50'

const MENU_GAP_PX = 4

/**
 * 带搜索框的下拉选择器（交互参考 Ant Design Select showSearch）。
 * 下拉层通过 Portal 挂载，避免在弹窗内被 overflow 裁剪。
 */
export function FormSearchSelect<T = unknown>(props: FormSearchSelectProps<T>) {
  const {
    placeholder = '请选择',
    searchPlaceholder = '输入关键词搜索',
    options,
    loading = false,
    disabled = false,
    emptyHint = '请输入关键词搜索',
    notFoundContent = '暂无匹配结果',
    onSearch,
    onSelect,
    clearOnSelect = true,
    debounceMs = 350,
    className = '',
    renderOption,
    menuZIndex = 200,
  } = props

  const [open, setOpen] = useState(false)
  const [keyword, setKeyword] = useState('')
  const [debouncedKeyword, setDebouncedKeyword] = useState('')

  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const searchInputRef = useRef<HTMLInputElement>(null)
  const [menuStyle, setMenuStyle] = useState<CSSProperties>({})

  useEffect(() => {
    const timerId = window.setTimeout(() => setDebouncedKeyword(keyword), debounceMs)
    return () => window.clearTimeout(timerId)
  }, [keyword, debounceMs])

  useEffect(() => {
    if (!open) return
    onSearch?.(debouncedKeyword.trim())
  }, [debouncedKeyword, onSearch, open])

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
    const timerId = window.setTimeout(() => searchInputRef.current?.focus(), 0)
    return () => window.clearTimeout(timerId)
  }, [open])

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

  const handleOpenToggle = () => {
    if (disabled) return
    setOpen((prev) => {
      const next = !prev
      if (!next) {
        setKeyword('')
        setDebouncedKeyword('')
      }
      return next
    })
  }

  const handleSelect = (option: FormSearchSelectOption<T>) => {
    if (option.disabled) return
    onSelect?.(option)
    if (clearOnSelect) {
      setKeyword('')
      setDebouncedKeyword('')
    }
    setOpen(false)
  }

  const showEmptyHint = !debouncedKeyword.trim()
  const showNotFound = debouncedKeyword.trim().length > 0 && !loading && options.length === 0

  const defaultRenderOption = (option: FormSearchSelectOption<T>) => (
    <>
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium text-foreground">{option.label}</div>
        {option.description ? (
          <div className="truncate text-[10px] text-muted-foreground/60">{option.description}</div>
        ) : null}
      </div>
      {option.disabled && option.disabledHint ? (
        <span className="shrink-0 text-[10px] text-muted-foreground/50">{option.disabledHint}</span>
      ) : null}
    </>
  )

  const menu =
    open && !disabled ? (
      <div
        ref={menuRef}
        role="listbox"
        style={menuStyle}
        className="overflow-hidden rounded-xl border border-border/50 bg-background shadow-[0_12px_40px_rgba(0,0,0,0.14)]"
      >
        <div className="flex items-center gap-2 border-b border-border/40 px-3 py-2">
          {loading ? (
            <Loader2 size={14} className="shrink-0 animate-spin text-muted-foreground/50" />
          ) : (
            <Search size={14} className="shrink-0 text-muted-foreground/40" />
          )}
          <input
            ref={searchInputRef}
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            className="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground/30"
            placeholder={searchPlaceholder}
            disabled={disabled}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault()
                setOpen(false)
              }
            }}
          />
          {keyword ? (
            <button
              type="button"
              onClick={() => {
                setKeyword('')
                setDebouncedKeyword('')
              }}
              className="shrink-0 rounded p-0.5 text-muted-foreground/40 transition hover:text-muted-foreground"
              aria-label="清空搜索"
            >
              <X size={13} />
            </button>
          ) : null}
        </div>
        <div className="max-h-[min(220px,36dvh)] overflow-y-auto">
          {showEmptyHint ? (
            <div className="px-3 py-3 text-xs text-muted-foreground/50">{emptyHint}</div>
          ) : showNotFound ? (
            <div className="px-3 py-3 text-xs text-muted-foreground/50">{notFoundContent}</div>
          ) : (
            options.map((option) => (
              <button
                key={option.value}
                type="button"
                role="option"
                aria-selected={false}
                disabled={option.disabled}
                onClick={() => handleSelect(option)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs transition hover:bg-muted/60 disabled:cursor-default disabled:opacity-50"
              >
                {renderOption
                  ? renderOption(option, { loading })
                  : defaultRenderOption(option)}
              </button>
            ))
          )}
        </div>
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
        onClick={handleOpenToggle}
        className={`${TRIGGER_CLASS} ${className}`.trim()}
      >
        <span className="min-w-0 truncate text-muted-foreground/70">{placeholder}</span>
        <ChevronDown
          size={14}
          className={`shrink-0 text-muted-foreground transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>
      {menu ? createPortal(menu, document.body) : null}
    </>
  )
}
