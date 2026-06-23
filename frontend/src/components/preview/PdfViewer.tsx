export function PdfViewer(props: { url: string }) {
  const { url } = props

  return (
    <div className="flex h-full flex-col overflow-auto bg-zinc-100">
      <embed
        src={url}
        type="application/pdf"
        className="h-full min-h-[480px] w-full"
        title="PDF preview"
      />
    </div>
  )
}
