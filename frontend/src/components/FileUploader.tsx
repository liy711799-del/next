import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { scanFiles } from '@/utils/file-traversal'

type Item = {
  id: string
  file: File
}

type FileGroup = {
  key: string
  label: string
  items: Item[]
}

/** 根据文件名推断文件类型（按扩展名分组）。 */
const getFileType = (fileName: string): string => {
  const segs = fileName.split('.')
  if (segs.length <= 1) return 'other'
  return segs[segs.length - 1].toLowerCase()
}

/** 生成文件类型显示文案。 */
const getFileTypeLabel = (type: string): string => {
  if (type === 'other') return '其他'
  return type.toUpperCase()
}

export function FileUploader(props: {
  files: File[]
  onFilesChange: (next: File[]) => void
  accept?: string
  multiple?: boolean
  label?: string
  hint?: string
  compact?: boolean
  enableDirectoryPick?: boolean
  directoryButtonLabel?: string
  /** 为 false 时仅展示已选文件数量，不展示分组文件列表 */
  showFileList?: boolean
}) {
  const {
    files,
    onFilesChange,
    accept,
    multiple = true,
    label,
    hint,
    compact,
    enableDirectoryPick = false,
    directoryButtonLabel = '选择文件夹',
    showFileList = true,
  } = props
  const inputRef = useRef<HTMLInputElement>(null)
  const dirInputRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)
  const [groupExpanded, setGroupExpanded] = useState<Record<string, boolean>>({})

  const isDirectoryPickSupported = useMemo(() => {
    if (typeof document === 'undefined') return false
    const input = document.createElement('input') as HTMLInputElement & { webkitdirectory?: string }
    return 'webkitdirectory' in input
  }, [])

  useEffect(() => {
    if (!enableDirectoryPick) return
    if (!dirInputRef.current) return
    // React 类型未内置 webkitdirectory 属性；通过 attribute 启用目录选择（对不支持的浏览器无副作用）
    dirInputRef.current.setAttribute('webkitdirectory', '')
  }, [enableDirectoryPick])

  const items = useMemo<Item[]>(() => {
    return files.map((f) => ({ id: `${f.name}:${f.size}:${f.lastModified}`, file: f }))
  }, [files])

  const groupedItems = useMemo<FileGroup[]>(() => {
    const groupMap = new Map<string, Item[]>()
    for (const item of items) {
      const type = getFileType(item.file.name)
      const current = groupMap.get(type) || []
      current.push(item)
      groupMap.set(type, current)
    }
    return Array.from(groupMap.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([key, groupItems]) => ({ key, label: getFileTypeLabel(key), items: groupItems }))
  }, [items])

  useEffect(() => {
    if (groupedItems.length === 0) {
      setGroupExpanded({})
      return
    }
    // 新分组默认收起；已存在分组保持用户当前展开态。
    setGroupExpanded((prev) => {
      const next: Record<string, boolean> = {}
      for (const group of groupedItems) {
        next[group.key] = prev[group.key] ?? false
      }
      return next
    })
  }, [groupedItems])

  const addFiles = useCallback(
    (incoming: FileList | File[]) => {
      const arr = Array.from(incoming)
      if (arr.length === 0) return
      const next = multiple ? [...files, ...arr] : [arr[0]]
      // de-dup by (name,size,lastModified)
      const seen = new Set<string>()
      const uniq: File[] = []
      for (const f of next) {
        const key = `${f.name}:${f.size}:${f.lastModified}`
        if (seen.has(key)) continue
        seen.add(key)
        uniq.push(f)
      }
      onFilesChange(uniq)
    },
    [files, multiple, onFilesChange],
  )

  const onPick = () => inputRef.current?.click()
  const onPickDir = () => dirInputRef.current?.click()

  return (
    <div className="w-full">
      {label ? <div className="mb-2 text-xs font-medium text-muted-foreground/70">{label}</div> : null}

      <div
        onClick={onPick}
        onDragEnter={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(true)
        }}
        onDragOver={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(true)
        }}
        onDragLeave={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(false)
        }}
        onDrop={async (e) => {
          e.preventDefault()
          e.stopPropagation()
          setDragOver(false)

          try {
            const dropped = await scanFiles(e.dataTransfer.items || e.dataTransfer.files)
            if (dropped.length > 0) addFiles(dropped)
          } catch (err) {
            console.error('Failed to scan dropped files:', err)
          }
        }}
        className={[
          'cursor-pointer rounded-2xl border border-dashed bg-background/40 backdrop-blur-xl transition-all',
          compact ? 'px-4 py-3' : 'px-5 py-4',
          dragOver ? 'border-border/80 bg-background/70' : 'border-border/50 hover:border-border/70 hover:bg-background/55',
        ].join(' ')}
      >
        <div className="flex items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="text-sm font-medium text-foreground/90">拖拽文件到这里，或点击选择</div>
            <div className="mt-1 text-xs text-muted-foreground/60">
              {hint || (multiple ? '支持多文件（CSV/Excel/PDF 等）' : '单文件')}
            </div>
          </div>
          <div className="shrink-0 flex items-center gap-2">
            {enableDirectoryPick ? (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  onPickDir()
                }}
                disabled={!isDirectoryPickSupported}
                title={isDirectoryPickSupported ? directoryButtonLabel : '当前浏览器不支持选择文件夹'}
                className="rounded-xl border border-border/50 bg-background/30 px-3 py-2 text-xs font-medium text-muted-foreground transition hover:bg-muted/60 hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
              >
                {directoryButtonLabel}
              </button>
            ) : null}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onPick()
              }}
              className="rounded-xl bg-foreground px-3 py-2 text-xs font-medium text-background transition hover:opacity-90"
            >
              选择文件
            </button>
          </div>
        </div>

        {items.length > 0 ? (
          <div
            className="mt-3 rounded-2xl border border-border/60 bg-background/45 p-3 shadow-[inset_0_1px_0_hsl(var(--background)/0.6)]"
            onClick={(e) => {
              e.stopPropagation()
            }}
          >
            <div
              className={[
                'flex items-start justify-between gap-3',
                showFileList ? 'mb-3 border-b border-border/45 pb-2' : '',
              ].join(' ')}
            >
              <div>
                <div className="text-xs font-semibold tracking-wide text-foreground/90">
                  {showFileList ? '已上传文件' : '已选择文件'}
                </div>
                <div className="mt-1 text-[11px] text-muted-foreground/65">
                  {showFileList
                    ? `共 ${items.length} 个文件，按扩展名分组`
                    : `共 ${items.length} 个文件`}
                </div>
              </div>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  onFilesChange([])
                }}
                className="rounded-full border border-border/50 bg-background/50 px-3 py-1 text-xs font-medium text-muted-foreground/75 transition hover:border-border/70 hover:bg-muted/60 hover:text-foreground"
              >
                清空
              </button>
            </div>
            {showFileList ? (
            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {groupedItems.map((group) => (
                <div key={group.key} className="rounded-xl border border-border/45 bg-background/35 px-2 py-1.5 transition hover:border-border/60">
                  <div className="flex w-full items-center justify-between gap-2 rounded-lg px-1.5 py-1">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        setGroupExpanded((prev) => ({ ...prev, [group.key]: !prev[group.key] }))
                      }}
                      className="flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg text-left text-xs font-medium text-muted-foreground/75 transition hover:bg-background/60 hover:text-foreground"
                    >
                      <span className="inline-flex min-w-0 items-center gap-2">
                        <span className="shrink-0 text-[11px] text-muted-foreground/70">{groupExpanded[group.key] ? '▾' : '▸'}</span>
                        <span className="truncate">{group.label}</span>
                        <span className="shrink-0 rounded-full border border-border/50 bg-background/60 px-1.5 py-0.5 text-[10px] text-muted-foreground/70">
                          {group.items.length}
                        </span>
                      </span>
                      <span className="shrink-0 text-[11px]">{groupExpanded[group.key] ? '收起' : '展开'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        const groupFileIds = new Set(group.items.map((item) => item.id))
                        onFilesChange(
                          files.filter((file) => {
                            const fileId = `${file.name}:${file.size}:${file.lastModified}`
                            return !groupFileIds.has(fileId)
                          }),
                        )
                      }}
                      className="shrink-0 rounded-full border border-border/50 bg-background/55 px-2 py-0.5 text-[10px] text-muted-foreground/70 transition hover:border-border/70 hover:bg-muted/60 hover:text-foreground"
                    >
                      清空
                    </button>
                  </div>
                  {groupExpanded[group.key] ? (
                    <div className="mt-1 flex flex-wrap gap-2 pb-1">
                      {group.items.map((it) => (
                        <div
                          key={it.id}
                          className="group flex max-w-full items-center gap-2 rounded-full border border-border/50 bg-background/65 px-3 py-1.5 text-xs text-foreground/85 transition hover:border-border/65 hover:bg-background/80"
                          onClick={(e) => {
                            e.stopPropagation()
                          }}
                        >
                          <span className="max-w-[260px] truncate">{it.file.name}</span>
                          <span className="text-muted-foreground/60">{Math.max(1, Math.round(it.file.size / 1024))}KB</span>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              onFilesChange(files.filter((f) => f !== it.file))
                            }}
                            className="ml-1 rounded-full px-1 text-muted-foreground/60 transition hover:bg-muted/60 hover:text-foreground"
                            title="移除"
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
            ) : null}
          </div>
        ) : null}
      </div>

      <input
        ref={inputRef}
        type="file"
        className="hidden"
        multiple={multiple}
        accept={accept}
        onChange={(e) => {
          if (e.target.files) addFiles(e.target.files)
          e.currentTarget.value = ''
        }}
      />

      <input
        ref={dirInputRef}
        type="file"
        className="hidden"
        multiple
        onChange={(e) => {
          if (e.target.files) addFiles(e.target.files)
          e.currentTarget.value = ''
        }}
      />
    </div>
  )
}
