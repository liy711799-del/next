function isAbsoluteFilesystemPath(p: string): boolean {
  if (!p) return false
  if (p.startsWith('/') || p.startsWith('\\\\')) return true
  return /^[A-Za-z]:[\\/]/.test(p)
}

/** Relative path for workspace upload (input/raw). Prefers webkitRelativePath over Electron's absolute File.path. */
export function getUploadRelativePath(file: File): string {
  if (file.webkitRelativePath) return file.webkitRelativePath
  const customPath = (file as File & { path?: string }).path
  if (customPath && !isAbsoluteFilesystemPath(customPath)) return customPath
  return file.name
}

export async function scanFiles(items: DataTransferItemList | FileList | File[]): Promise<File[]> {
  const files: File[] = []
  
  // Helper to read entries
  const readEntry = async (entry: FileSystemEntry, path = ''): Promise<void> => {
    if (entry.isFile) {
      const fileEntry = entry as FileSystemFileEntry
      return new Promise((resolve) => {
        fileEntry.file((file) => {
          // Drag-drop has no webkitRelativePath; attach a relative path for upload.
          const fullPath = path + file.name
          Object.defineProperty(file, 'path', {
            value: fullPath,
            writable: true,
            configurable: true
          })
          files.push(file)
          resolve()
        })
      })
    } else if (entry.isDirectory) {
      const dirEntry = entry as FileSystemDirectoryEntry
      const dirReader = dirEntry.createReader()
      
      const readEntries = async (): Promise<FileSystemEntry[]> => {
        return new Promise((resolve, reject) => {
          dirReader.readEntries((entries) => {
            resolve(entries)
          }, (err) => reject(err))
        })
      }

      // readEntries might not return all entries in one call
      let allEntries: FileSystemEntry[] = []
      let entries = await readEntries()
      while (entries.length > 0) {
        allEntries = allEntries.concat(entries)
        entries = await readEntries()
      }

      for (const child of allEntries) {
        await readEntry(child, path + entry.name + '/')
      }
    }
  }

  // Handle DataTransferItemList (Drag & Drop)
  if (items instanceof DataTransferItemList) {
    const queue = []
    for (let i = 0; i < items.length; i++) {
      const item = items[i]
      const entry = item.webkitGetAsEntry?.()
      if (entry) {
        queue.push(readEntry(entry, ''))
      } else {
        const file = item.getAsFile()
        if (file) files.push(file)
      }
    }
    await Promise.all(queue)
  } 
  // Handle FileList or File[] (Input change)
  else {
    const arr = Array.from(items as FileList | File[])
    for (const f of arr) {
      files.push(f)
    }
  }

  return files
}
