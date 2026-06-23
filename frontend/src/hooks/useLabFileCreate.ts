import { useCallback } from 'react'
import { api } from '@/api/client'
import { INPUT_RAW_PATH } from '@/utils/workspaceFileView'

export const useLabFileCreate = (projectId: string | null | undefined, onRefresh?: () => void) => {
  const submitFolder = useCallback(async (folderName: string): Promise<boolean> => {
    if (!projectId || !folderName.trim()) return false
    try {
      await api.mkdir(projectId, `${INPUT_RAW_PATH}/${folderName.trim()}`)
      onRefresh?.()
      return true
    } catch (err) {
      console.error('Failed to create folder in input/raw:', err)
      return false
    }
  }, [projectId, onRefresh])

  const submitFile = useCallback(async (fileName: string): Promise<boolean> => {
    if (!projectId || !fileName.trim()) return false
    try {
      await api.createFile(projectId, `${INPUT_RAW_PATH}/${fileName.trim()}`)
      onRefresh?.()
      return true
    } catch (err) {
      console.error('Failed to create file in input/raw:', err)
      return false
    }
  }, [projectId, onRefresh])

  return { submitFile, submitFolder }
}
