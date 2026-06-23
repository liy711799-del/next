import { api } from '@/api/client'
import { getErrorReportDiagnostics } from '@/utils/errorReporter'

export type DownloadRunDebugLogOptions = {
  projectId: string
  runId: string
  llmInteractions?: unknown[]
}

const triggerBlobDownload = (blob: Blob, filename: string): void => {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.rel = 'noopener noreferrer'
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

const formatDatePart = (date: Date): string => {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/** 聚合 run 事件、执行日志与 LLM 调试数据，下载为 JSON 调试包。 */
export const downloadRunDebugLog = async ({
  projectId,
  runId,
  llmInteractions = [],
}: DownloadRunDebugLogOptions): Promise<void> => {
  const normalizedProjectId = projectId.trim()
  const normalizedRunId = runId.trim()
  if (!normalizedProjectId || !normalizedRunId) {
    throw new Error('当前 run 信息缺失，无法下载日志')
  }

  const [run, events, executionLog] = await Promise.all([
    api.getRun(normalizedProjectId, normalizedRunId),
    api.listEvents(normalizedProjectId, normalizedRunId, undefined, 0, 5000),
    api.getExecutionLog(normalizedProjectId, normalizedRunId, {
      since_seq: 0,
      limit: 20000,
      include_output: true,
    }),
  ])

  const errorDiagnostics = getErrorReportDiagnostics()

  const bundle = {
    exported_at: new Date().toISOString(),
    project_id: normalizedProjectId,
    run_id: normalizedRunId,
    run,
    events,
    execution_log: executionLog,
    llm_interactions: llmInteractions,
    client_error_reports_pending_count: errorDiagnostics.pending_count,
    client_error_reports_recent: errorDiagnostics.recent,
  }

  const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' })
  const datePart = formatDatePart(new Date())
  triggerBlobDownload(blob, `debug-${datePart}-${normalizedRunId}.json`)
}
