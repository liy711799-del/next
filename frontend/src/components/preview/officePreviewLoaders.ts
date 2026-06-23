/** Shared dynamic import loaders — used by React.lazy and fetch-time preload. */
import type { FileKind } from '@/utils/fileKind'

export function isSelfScrollingPreview(kind: FileKind): boolean {
  return kind === 'docx' || kind === 'xlsx' || kind === 'pdf'
}

export const loadDocxViewer = () =>
  import('@/components/preview/DocxViewer').then((m) => ({ default: m.DocxViewer }))

export const loadXlsxViewer = () =>
  import('@/components/preview/XlsxViewer').then((m) => ({ default: m.XlsxViewer }))

export const loadPdfViewer = () =>
  import('@/components/preview/PdfViewer').then((m) => ({ default: m.PdfViewer }))
