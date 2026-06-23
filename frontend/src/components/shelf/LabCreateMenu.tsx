import { useState } from 'react'
import { FilePlus, FolderPlus, Plus } from 'lucide-react'
import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { NameInputDialog } from '@/components/NameInputDialog'
import { message } from '@/components/message'
import { useLabFileCreate } from '@/hooks/useLabFileCreate'

type CreateKind = 'file' | 'folder'

type LabCreateMenuProps = {
  projectId?: string | null
  onRefresh?: () => void
  buttonClassName: string
}

const DIALOG_CONFIG: Record<CreateKind, { title: string; description: string; defaultValue: string; placeholder: string }> = {
  file: {
    title: '新建文件',
    description: '请输入文件名称',
    defaultValue: 'untitled.md',
    placeholder: '例如 notes.md',
  },
  folder: {
    title: '新建文件夹',
    description: '请输入文件夹名称',
    defaultValue: 'new folder',
    placeholder: '例如 data',
  },
}

export const LabCreateMenu = ({ projectId, onRefresh, buttonClassName }: LabCreateMenuProps) => {
  const { submitFile, submitFolder } = useLabFileCreate(projectId, onRefresh)
  const [dialogKind, setDialogKind] = useState<CreateKind | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const openDialog = (kind: CreateKind) => {
    window.setTimeout(() => setDialogKind(kind), 50)
  }

  const closeDialog = () => {
    if (submitting) return
    setDialogKind(null)
  }

  const handleConfirm = async (name: string) => {
    if (!dialogKind) return
    setSubmitting(true)
    try {
      const kind = dialogKind
      const ok = kind === 'file'
        ? await submitFile(name)
        : await submitFolder(name)
      if (ok) {
        setDialogKind(null)
        message.success(kind === 'file' ? '文件创建成功' : '文件夹创建成功')
      }
    } finally {
      setSubmitting(false)
    }
  }

  const activeConfig = dialogKind ? DIALOG_CONFIG[dialogKind] : DIALOG_CONFIG.file

  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <button
            type="button"
            className={`${buttonClassName} border-none bg-transparent hover:bg-white/[0.03] outline-none focus:outline-none focus:ring-0 data-[state=open]:bg-white/[0.03]`}
            onClick={(e) => e.stopPropagation()}
            title="新建"
          >
            <Plus size={11} className="text-foreground/40 hover:text-foreground/80 transition-colors data-[state=open]:text-foreground/80" />
          </button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            className="z-[110] min-w-[140px] glass-morphism overflow-hidden rounded-xl border border-white/5 bg-zinc-950/80 p-1 shadow-2xl backdrop-blur-3xl animate-in fade-in zoom-in duration-200"
            sideOffset={5}
            align="start"
            onCloseAutoFocus={(e) => e.preventDefault()}
          >
            <DropdownMenu.Item
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
              onClick={(e) => {
                e.stopPropagation()
                openDialog('file')
              }}
            >
              <FilePlus size={13} className="opacity-50" />
              新建文件
            </DropdownMenu.Item>
            <DropdownMenu.Item
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-foreground/70 outline-none transition-all hover:bg-white/5 hover:text-foreground cursor-pointer"
              onClick={(e) => {
                e.stopPropagation()
                openDialog('folder')
              }}
            >
              <FolderPlus size={13} className="opacity-50" />
              新建文件夹
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>

      <NameInputDialog
        open={dialogKind !== null}
        title={activeConfig.title}
        description={activeConfig.description}
        defaultValue={activeConfig.defaultValue}
        placeholder={activeConfig.placeholder}
        submitting={submitting}
        onConfirm={(name) => { void handleConfirm(name) }}
        onCancel={closeDialog}
      />
    </>
  )
}
