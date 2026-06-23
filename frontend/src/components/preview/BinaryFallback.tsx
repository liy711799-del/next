import { Download, FileQuestion } from 'lucide-react'

// Empty state shown for file types we don't preview in-browser (e.g. pptx, archives).
export function BinaryFallback(props: { onDownload: () => void }) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 p-12 text-center">
      <FileQuestion size={40} className="text-muted-foreground/40" />
      <div className="text-sm text-muted-foreground/70">该文件类型暂不支持在线预览</div>
      <button
        type="button"
        onClick={props.onDownload}
        className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-[12px] font-bold text-primary-foreground transition-opacity hover:opacity-90"
      >
        <Download size={14} />
        下载文件
      </button>
    </div>
  )
}
