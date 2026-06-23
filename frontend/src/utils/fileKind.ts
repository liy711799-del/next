export type FileKind = 'text' | 'image' | 'pdf' | 'docx' | 'xlsx' | 'binary'

const IMAGE_SUFFIXES = new Set(['.png', '.jpg', '.jpeg', '.webp', '.gif'])
const TEXT_SUFFIXES = new Set([
  '.md', '.markdown', '.txt', '.py', '.js', '.ts', '.tsx', '.jsx',
  '.json', '.csv', '.sql', '.sh', '.bash', '.yml', '.yaml',
  '.mmd', '.mermaid', '.html', '.css', '.xml', '.toml', '.ini', '.log',
])
const XLSX_SUFFIXES = new Set(['.xlsx', '.xls', '.xlsm'])

export function getFileKind(path: string): FileKind {
  const p = path.toLowerCase()
  if (p.endsWith('.docx')) return 'docx'
  if (XLSX_SUFFIXES.has(p.slice(p.lastIndexOf('.')))) return 'xlsx'
  if (p.endsWith('.pdf')) return 'pdf'
  for (const ext of IMAGE_SUFFIXES) {
    if (p.endsWith(ext)) return 'image'
  }
  for (const ext of TEXT_SUFFIXES) {
    if (p.endsWith(ext)) return 'text'
  }
  return 'binary'
}

/** 左栏点击后应在独立页签预览的文档类型（pdf / Office 等），不在右栏 Dock 内嵌展示。 */
export function shouldOpenPreviewInNewTab(path: string): boolean {
  const kind = getFileKind(path)
  if (kind === 'pdf' || kind === 'docx' || kind === 'xlsx') return true
  const p = path.toLowerCase()
  return p.endsWith('.pptx') || p.endsWith('.ppt')
}

export function supportsOnlinePreview(kind: FileKind): boolean {
  return kind !== 'binary'
}

export function fileKindLabel(kind: FileKind): string {
  switch (kind) {
    case 'docx': return 'Word'
    case 'xlsx': return 'Excel'
    case 'pdf': return 'PDF'
    case 'image': return 'Image'
    case 'text': return 'Text'
    default: return 'Binary'
  }
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (bytes == null || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
