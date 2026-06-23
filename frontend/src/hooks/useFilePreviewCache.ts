import type { FileKind } from '@/utils/fileKind'

const MAX_ENTRIES = 5

export type FilePreviewCacheMeta = {
  totalLines: number
  totalBytes: number
  isTruncated: boolean
}

export type FilePreviewCacheEntry = {
  revision: number
  kind: FileKind
  content: string | null
  meta: FilePreviewCacheMeta | null
  editContent: string
  imageUrl: string | null
  pdfUrl: string | null
  docBuffer: ArrayBuffer | null
}

function cacheKey(projectId: string, path: string): string {
  return `${projectId}|${path}`
}

function revokeBlobUrls(entry: FilePreviewCacheEntry): void {
  if (entry.imageUrl) URL.revokeObjectURL(entry.imageUrl)
  if (entry.pdfUrl) URL.revokeObjectURL(entry.pdfUrl)
}

/** 模块级 LRU：切换文件 tab 时命中则跳过 API。 */
class FilePreviewCache {
  private entries = new Map<string, FilePreviewCacheEntry>()
  private order: string[] = []

  get(projectId: string, path: string, revision: number): FilePreviewCacheEntry | null {
    const key = cacheKey(projectId, path)
    const entry = this.entries.get(key)
    if (!entry || entry.revision !== revision) return null
    const idx = this.order.indexOf(key)
    if (idx >= 0) {
      this.order.splice(idx, 1)
      this.order.push(key)
    }
    return entry
  }

  set(projectId: string, path: string, entry: FilePreviewCacheEntry): void {
    const key = cacheKey(projectId, path)
    const existing = this.entries.get(key)
    if (existing) {
      if (existing.imageUrl && existing.imageUrl !== entry.imageUrl) {
        URL.revokeObjectURL(existing.imageUrl)
      }
      if (existing.pdfUrl && existing.pdfUrl !== entry.pdfUrl) {
        URL.revokeObjectURL(existing.pdfUrl)
      }
      const idx = this.order.indexOf(key)
      if (idx >= 0) this.order.splice(idx, 1)
    }
    this.entries.set(key, entry)
    this.order.push(key)
    while (this.order.length > MAX_ENTRIES) {
      const evictKey = this.order.shift()
      if (!evictKey) break
      const evicted = this.entries.get(evictKey)
      if (evicted) {
        revokeBlobUrls(evicted)
        this.entries.delete(evictKey)
      }
    }
  }

  invalidate(projectId: string, path: string): void {
    const key = cacheKey(projectId, path)
    const entry = this.entries.get(key)
    if (entry) {
      revokeBlobUrls(entry)
      this.entries.delete(key)
    }
    const idx = this.order.indexOf(key)
    if (idx >= 0) this.order.splice(idx, 1)
  }

  /** 组件卸载或切换文件时：若 URL 仍被任意 cache 条目持有则不要 revoke。 */
  ownsBlobUrl(url: string | null): boolean {
    if (!url) return false
    for (const entry of this.entries.values()) {
      if (entry.imageUrl === url || entry.pdfUrl === url) return true
    }
    return false
  }
}

export const filePreviewCache = new FilePreviewCache()
