/** 飞书链接同步状态 */
export type FeishuSyncStatus = 'idle' | 'syncing' | 'failed'

/** 飞书链接下单个文件的同步状态 */
export type FeishuFileItemStatus = 'pending' | 'syncing' | 'synced'

export interface FeishuFileItem {
  token: string
  name: string
  type: string
  status: FeishuFileItemStatus
}

/** 项目已导入的飞书链接 */
export interface FeishuLink {
  link_id: string
  url: string
  title: string
  sync_status: FeishuSyncStatus
  estimated_files?: number
  estimated_seconds?: number
  timeout_seconds?: number
  files_count?: number
  file_items?: FeishuFileItem[]
  last_synced_at?: string | null
  last_error?: string | null
  added_at?: string
  /** 服务端记录的本轮同步开始时间（ISO），用于被动轮询时不重置倒计时 */
  sync_started_at?: string | null
}

export interface FeishuSyncStatusResponse {
  global_sync_status: FeishuSyncStatus
  links: FeishuLink[]
}

export interface FeishuSyncFailedLink {
  link_id: string
  error: string
}

export interface FeishuSyncResult {
  triggered: string[]
  has_diff: boolean
  changed_files: string[]
  new_files?: string[]
  updated_files?: string[]
  failed_links?: FeishuSyncFailedLink[]
}

/** @deprecated 使用 FeishuLink；保留兼容旧组件字段名 */
export interface ProjectFeishuDocument {
  id: string
  url: string
  title?: string
  created_at?: string
  sync_status?: FeishuSyncStatus
  estimated_files?: number
  estimated_seconds?: number
  timeout_seconds?: number
  files_count?: number
  last_error?: string | null
}
