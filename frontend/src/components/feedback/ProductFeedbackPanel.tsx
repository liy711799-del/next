import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { X } from 'lucide-react'

const MAX_IMAGES = 4
const MAX_IMAGE_BYTES = 5 * 1024 * 1024

type FeedbackImage = {
  id: string
  file: File
  previewUrl: string
}

const revokeImagePreviews = (images: FeedbackImage[]) => {
  for (const image of images) {
    URL.revokeObjectURL(image.previewUrl)
  }
}

const readClipboardImages = (clipboardData: DataTransfer | null): File[] => {
  if (!clipboardData) return []
  const files: File[] = []
  for (const item of Array.from(clipboardData.items)) {
    if (item.kind !== 'file' || !item.type.startsWith('image/')) continue
    const file = item.getAsFile()
    if (file) files.push(file)
  }
  return files
}

export function ProductFeedbackPanel(props: {
  open: boolean
  submitting?: boolean
  onSubmit: (content: string, images: File[]) => void
  onClose: () => void
}) {
  const { open, submitting = false, onSubmit, onClose } = props
  const [content, setContent] = useState('')
  const [images, setImages] = useState<FeedbackImage[]>([])
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const imagesRef = useRef<FeedbackImage[]>([])

  useEffect(() => {
    imagesRef.current = images
  }, [images])

  const resetForm = useCallback(() => {
    setContent('')
    setImages((prev) => {
      revokeImagePreviews(prev)
      return []
    })
  }, [])

  useEffect(() => {
    if (!open) return
    resetForm()
    const timer = window.setTimeout(() => textareaRef.current?.focus(), 50)
    return () => window.clearTimeout(timer)
  }, [open, resetForm])

  useEffect(() => {
    return () => revokeImagePreviews(imagesRef.current)
  }, [])

  useEffect(() => {
    if (!open) return
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  const addImages = useCallback((files: File[]) => {
    if (files.length === 0) return
    setImages((prev) => {
      const remaining = MAX_IMAGES - prev.length
      if (remaining <= 0) return prev

      const next = [...prev]
      for (const file of files.slice(0, remaining)) {
        if (!file.type.startsWith('image/') || file.size > MAX_IMAGE_BYTES) continue
        next.push({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
          previewUrl: URL.createObjectURL(file),
        })
      }
      return next
    })
  }, [])

  const removeImage = useCallback((id: string) => {
    setImages((prev) => {
      const target = prev.find((image) => image.id === id)
      if (target) URL.revokeObjectURL(target.previewUrl)
      return prev.filter((image) => image.id !== id)
    })
  }, [])

  const handlePaste = useCallback((e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const pastedImages = readClipboardImages(e.clipboardData)
    if (pastedImages.length === 0) return
    e.preventDefault()
    addImages(pastedImages)
  }, [addImages])

  const canSubmit = content.trim().length > 0 || images.length > 0

  const handleSubmit = () => {
    if (!canSubmit || submitting) return
    onSubmit(content.trim(), images.map((image) => image.file))
  }

  if (typeof document === 'undefined') return null

  return createPortal(
    <AnimatePresence>
      {open ? (
        <>
          <button
            type="button"
            aria-label="关闭反馈面板"
            className="fixed inset-0 z-[209] cursor-default bg-transparent"
            onClick={onClose}
          />
          <motion.div
            role="dialog"
            aria-labelledby="product-feedback-title"
            aria-modal="true"
            className="fixed bottom-6 right-6 z-[210] w-[min(360px,calc(100vw-2rem))]"
            initial={{ opacity: 0, scale: 0.96, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 12 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="overflow-hidden rounded-2xl border border-border/60 bg-background/90 shadow-2xl backdrop-blur-xl">
              <div className="flex items-center justify-between gap-3 border-b border-border/50 px-4 py-3">
                <h2 id="product-feedback-title" className="text-sm font-semibold text-foreground/90">
                  产品反馈
                </h2>
                <button
                  type="button"
                  onClick={onClose}
                  disabled={submitting}
                  className="rounded-lg p-1 text-muted-foreground/50 transition-colors hover:bg-white/5 hover:text-foreground disabled:opacity-40"
                  aria-label="关闭"
                >
                  <X size={16} />
                </button>
              </div>

              <div className="px-4 py-3">
                <textarea
                  ref={textareaRef}
                  value={content}
                  onChange={(e) => setContent(e.target.value)}
                  onPaste={handlePaste}
                  placeholder="请描述问题或建议…（支持 Ctrl+V 粘贴截图）"
                  disabled={submitting}
                  rows={5}
                  className="w-full resize-none rounded-lg border border-border/60 bg-background/50 px-3 py-2.5 text-sm leading-relaxed text-foreground outline-none transition-colors focus:border-sky-500/40 focus:ring-1 focus:ring-sky-500/20 disabled:opacity-50"
                />
                {images.length > 0 ? (
                  <ul className="mt-2.5 flex flex-wrap gap-2">
                    {images.map((image) => (
                      <li key={image.id} className="group relative">
                        <img
                          src={image.previewUrl}
                          alt={image.file.name || '反馈截图'}
                          className="h-16 w-16 rounded-lg border border-border/50 object-cover"
                        />
                        <button
                          type="button"
                          onClick={() => removeImage(image.id)}
                          disabled={submitting}
                          className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full border border-border/60 bg-background text-muted-foreground shadow-sm transition-colors hover:bg-red-500/10 hover:text-red-500 disabled:opacity-40"
                          aria-label="移除图片"
                        >
                          <X size={12} />
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>

              <div className="flex items-center justify-end gap-2 px-4 pb-4 pt-1">
                <button
                  type="button"
                  onClick={onClose}
                  disabled={submitting}
                  className="rounded-lg px-4 py-2 text-xs font-medium text-muted-foreground transition-colors hover:bg-white/5 disabled:opacity-40"
                >
                  取消
                </button>
                <button
                  type="button"
                  onClick={handleSubmit}
                  disabled={submitting || !canSubmit}
                  className="rounded-lg bg-sky-500/10 px-4 py-2 text-xs font-medium text-sky-600 transition-colors hover:bg-sky-500/20 disabled:opacity-40 dark:text-sky-400"
                >
                  {submitting ? '提交中…' : '提交'}
                </button>
              </div>
            </div>
          </motion.div>
        </>
      ) : null}
    </AnimatePresence>,
    document.body,
  )
}
