import type {
  FeishuLink,
  FeishuSyncResult,
  FeishuSyncStatusResponse,
} from '@/types/project'
import {
  getAuthToken,
  parseTokenFields,
  persistTokens,
  setAuthToken,
  type TokenPair,
} from '@/api/authSession'
import {
  http,
  httpArrayBuffer,
  httpBlob,
  httpFormData,
  refreshAccessToken,
} from '@/api/httpClient'

type ProjectCreateResponse = { project_id: string }
type RunCreateResponse = { run_id: string; llm_profile_id?: string | null }

export type AuthUser = {
  id: string
  username: string
  is_admin: boolean
  is_active: boolean
  tenant_id?: string | null
  account_role?: string | null
}

/** 项目成员（Gateway /api/v1/tenants/{tid}/projects/{pid}/members） */
export type ProjectMember = {
  member_id: string
  account: string
  display_name: string
  is_project_admin: boolean
  project_roles: { role_id: string; role_name: string }[]
  tenant_role: string | null
}

/** 租户用户候选人（Gateway /api/v1/tenants/{tid}/users） */
export type TenantUser = {
  member_id: string
  account: string
  display_name: string
  tenant_role: string | null
}

/** 登录请求体（与 IAM /api/auth/login 一致） */
export type AuthLoginRequest = {
  tenantId: string
  username: string
  password: string
}

export type AuthLoginResponse = {
  access_token?: string
  accessToken?: string
  refresh_token?: string
  refreshToken?: string
  expires_in?: number
  expiresIn?: number
  token_type?: string
  tokenType?: string
  user: AuthUser
}

export type AuthTokens = TokenPair

export type ProjectListItem = {
  project_id: string
  name: string
  created_at: string
}

// Global lock to prevent duplicate project creation requests
let isCreatingProject = false

export type PatchProjectRequest = {
  name?: string
}

export type ProjectConfig = {
  project_id: string
  agent_type: string
  configured: boolean
}

export type RunListItem = {
  run_id: string
  name: string
  status: string
  llm_profile_id?: string | null
  updated_at: string
}

type RunsCacheEntry = { runs: RunListItem[]; ts: number }
const _runsCache = new Map<string, RunsCacheEntry>()

export type AgentCapabilities = {
  required_protocol?: string | null
  tool_visibility?: boolean
  hitl_support?: boolean
  plans_support?: boolean
  model_override?: boolean
}

export type RunGetResponse = {
  run_id: string
  project_id: string
  name: string
  status: string
  dataset_dir?: string | null
  current_step?: string | null
  llm_profile_id?: string | null
  last_event_seq?: number | null
  created_at?: string | null
  capabilities?: AgentCapabilities | null
}

export type UploadedFileItem = {
  filename: string
  path: string
  size?: number
}

export type UploadFilesResponse = {
  files: UploadedFileItem[]
}

export type CreateFileResponse = {
  path: string
  status: string
}

export type FileTreeNode = {
  name: string
  path: string
  type: 'dir' | 'file'
  children?: FileTreeNode[]
}

export type FileContentResponse = {
  path: string
  content: string
  total_lines: number
  total_bytes: number
  is_truncated: boolean
}

export type ProgressInfo = {
  percent?: number
  current?: number
  total?: number
  unit?: string
  label?: string
}

export type ExecutionLogItem = {
  tool_call_id: string
  tool_name?: string | null
  status?: string | null
  arguments?: any
  args_text?: string | null  // Best-effort streaming args preview (from tool_call_args_delta)
  output?: string | null  // Backward compatibility: concatenated log + stderr
  log?: string | null  // Standard output channel
  stderr?: string | null  // Error output channel
  progress?: ProgressInfo | null  // Latest progress snapshot
  start_seq?: number | null
  end_seq?: number | null
}

export type ExecutionLogResponse = {
  project_id: string
  run_id: string
  since_seq: number
  limit: number
  include_output: boolean
  items: ExecutionLogItem[]
  next_seq?: number | null
  has_more?: boolean
}

export function extractLoginTokens(res: AuthLoginResponse): TokenPair {
  const parsed = parseTokenFields(res as unknown as Record<string, unknown>)
  if (!parsed) throw new Error('login_missing_access_token')
  return parsed
}

export { getAuthToken, setAuthToken }
export const api = {
  /** 登录（tenantId + 用户名 + 密码） */
  login(tenantId: string, username: string, password: string) {
    const body: AuthLoginRequest = { tenantId, username, password }
    return http<AuthLoginResponse>('/api/auth/login', {
      method: 'POST',
      data: body,
    })
  },

  me() {
    return http<AuthUser>('/api/auth/me')
  },

  getFeishuLoginUrl(params: { tenantId: string; callbackUrl: string }) {
    const qs = new URLSearchParams({
      tenantId: params.tenantId,
      callbackUrl: params.callbackUrl,
    })
    return http<{ authorize_url: string }>(`/api/auth/oauth/feishu/login?${qs.toString()}`)
  },

  listUsers() {
    return http<AuthUser[]>('/api/admin/users')
  },

  createUser(payload: { username: string; password: string; is_admin?: boolean; is_active?: boolean }) {
    return http<AuthUser>('/api/admin/users', {
      method: 'POST',
      data: payload,
    })
  },

  updateUser(userId: string, patch: { is_admin?: boolean; is_active?: boolean }) {
    return http<AuthUser>(`/api/admin/users/${userId}`, {
      method: 'PATCH',
      data: patch,
    })
  },

  listLLMProfiles() {
    return http<
      {
        id: string
        label: string
        base_url: string
        model: string
        temperature: number
        max_tokens?: number | null
        protocol?: string | null
      }[]
    >('/api/llm/profiles')
  },
  createProject(name: string) {
    if (isCreatingProject) {
      return Promise.reject(new Error('Project creation already in progress'))
    }
    isCreatingProject = true
    return http<ProjectCreateResponse>('/api/projects', { method: 'POST', data: { name } })
      .finally(() => {
        isCreatingProject = false
      })
  },

  listProjects(limit = 200) {
    return http<ProjectListItem[]>(`/api/projects?limit=${encodeURIComponent(String(limit))}`)
  },

  patchProject(projectId: string, req: PatchProjectRequest) {
    return http<ProjectListItem>(`/api/projects/${projectId}`, {
      method: 'PATCH',
      data: req,
    })
  },

  /** 获取项目 Agent 配置 */
  getProjectConfig(projectId: string) {
    return http<ProjectConfig>(`/api/projects/${projectId}/config`)
  },

  /** 更新项目 Agent 配置 */
  patchProjectConfig(projectId: string, agent_type: string) {
    return http<ProjectConfig>(`/api/projects/${projectId}/config`, {
      method: 'PATCH',
      data: { agent_type },
    })
  },

  /** 搜索租户成员候选人（支持关键词） */
  searchTenantUsers(params: { tenantId: string; keyword?: string; page?: number; pageSize?: number }) {
    const qs = new URLSearchParams({ pageSize: String(params.pageSize ?? 20) })
    if (params.keyword) qs.set('keyword', params.keyword)
    if (params.page) qs.set('page', String(params.page))
    return http<{ items: TenantUser[]; total: number }>(
      `/api/v1/tenants/${encodeURIComponent(params.tenantId)}/users?${qs.toString()}`,
    )
  },

  /** 列出项目当前成员（含角色） */
  listProjectMembers(tenantId: string, projectId: string) {
    return http<{ items: ProjectMember[] }>(
      `/api/v1/tenants/${encodeURIComponent(tenantId)}/projects/${encodeURIComponent(projectId)}/members`,
    ).then((data) => data.items)
  },

  /** 添加成员到项目（需项目管理员权限） */
  addProjectMember(tenantId: string, projectId: string, memberId: string) {
    return http<{ ok: boolean }>(
      `/api/v1/tenants/${encodeURIComponent(tenantId)}/projects/${encodeURIComponent(projectId)}/members`,
      { method: 'POST', data: { member_id: memberId } },
    )
  },

  /** 从项目移除成员（需项目管理员权限） */
  removeProjectMember(tenantId: string, projectId: string, memberId: string) {
    return http<{ ok: boolean }>(
      `/api/v1/tenants/${encodeURIComponent(tenantId)}/projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(memberId)}`,
      { method: 'DELETE' },
    )
  },

  /** 获取飞书同步状态 */
  getFeishuStatus(projectId: string) {
    return http<FeishuSyncStatusResponse>(`/api/projects/${encodeURIComponent(projectId)}/feishu/status`)
  },

  /** 添加飞书链接并触发同步 */
  addFeishuLink(projectId: string, url: string) {
    return http<FeishuLink>(`/api/projects/${encodeURIComponent(projectId)}/feishu/links`, {
      method: 'POST',
      data: { url },
    })
  },

  /** 轻量预览飞书链接标题（项目未创建时用） */
  previewFeishuLink(url: string) {
    return http<{ url: string; title: string }>(`/api/feishu/preview`, {
      method: 'POST',
      data: { url },
    })
  },

  /** 删除飞书链接 */
  deleteFeishuLink(projectId: string, linkId: string) {
    return http<void>(`/api/projects/${encodeURIComponent(projectId)}/feishu/links/${encodeURIComponent(linkId)}`, {
      method: 'DELETE',
    })
  },

  /** 触发飞书同步（diff / 增量） */
  triggerFeishuSync(projectId: string, linkId?: string, force = false) {
    return http<FeishuSyncResult>(`/api/projects/${encodeURIComponent(projectId)}/feishu/sync`, {
      method: 'POST',
      data: { link_id: linkId ?? null, force },
    })
  },

  async deleteProject(projectId: string): Promise<void> {
    await http<{ ok: boolean }>(`/api/projects/${projectId}`, { method: 'DELETE' })
  },

  createRun(projectId: string, name: string, dataset_dir: string | null = null) {
    return http<RunCreateResponse>(`/api/projects/${projectId}/runs`, {
      method: 'POST',
      data: { name, dataset_dir },
    })
  },

  listRuns(projectId: string, limit = 50) {
    return http<RunListItem[]>(`/api/projects/${projectId}/runs?limit=${encodeURIComponent(String(limit))}`)
  },

  getRunsCache(projectId: string): RunListItem[] | null {
    const ent = _runsCache.get(projectId)
    return ent?.runs || null
  },

  setRunsCache(projectId: string, runs: RunListItem[]) {
    _runsCache.set(projectId, { runs, ts: Date.now() })
  },

  async prefetchRuns(projectId: string, limit = 200, maxAgeMs = 10_000): Promise<RunListItem[]> {
    const ent = _runsCache.get(projectId)
    if (ent && Date.now() - ent.ts < maxAgeMs && ent.runs.length > 0) return ent.runs
    const runs = await api.listRuns(projectId, limit)
    _runsCache.set(projectId, { runs, ts: Date.now() })
    return runs
  },

  getRun(projectId: string, runId: string) {
    return http<RunGetResponse>(`/api/projects/${projectId}/runs/${runId}`)
  },

  patchRun(projectId: string, runId: string, patch: { llm_profile_id?: string; name?: string }) {
    return http<RunGetResponse>(`/api/projects/${projectId}/runs/${runId}`, {
      method: 'PATCH',
      data: patch,
    })
  },

  deleteRun(projectId: string, runId: string) {
    return http<{ ok: boolean }>(`/api/projects/${projectId}/runs/${runId}`, { method: 'DELETE' })
  },

  listEvents(projectId: string, runId: string, kind?: string, since_seq = 0, limit = 5000, cursor?: number, direction?: 'before' | 'after') {
    let url = `/api/projects/${projectId}/runs/${runId}/events?since_seq=${since_seq}&limit=${limit}`
    if (kind) url += `&kind=${encodeURIComponent(kind)}`
    if (typeof cursor === 'number') url += `&cursor=${cursor}`
    if (direction) url += `&direction=${direction}`
    return http<any[]>(url)
  },

  listTurns(projectId: string, runId: string, includeSuperseeded = false, limit = 200, before?: string, beforeId?: string) {
    let url = `/api/projects/${projectId}/runs/${runId}/turns?include_superseded=${includeSuperseeded}&limit=${limit}`
    if (before) url += `&before=${encodeURIComponent(before)}`
    if (beforeId) url += `&before_id=${encodeURIComponent(beforeId)}`
    return http<import('@/types/chat').TurnDTO[]>(url)
  },

  sendInput(projectId: string, runId: string, payload: { text: string; confirm_plan?: boolean }) {
    return http<{ ok: boolean; enqueued?: boolean; user_turn_id?: string; queue_position?: number }>(`/api/projects/${projectId}/runs/${runId}/input`, {
      method: 'POST',
      data: payload,
    })
  },

  stopRun(projectId: string, runId: string) {
    return http<{ ok: boolean }>(`/api/projects/${projectId}/runs/${runId}/stop`, {
      method: 'POST',
      data: {},
    })
  },

  retryRun(projectId: string, runId: string, payload?: { anchor_user_turn_id?: string }) {
    return http<{ ok: boolean; enqueued?: boolean; anchor_user_turn_id?: string; retry_supersedes_turn_id?: string; queue_position?: number }>(`/api/projects/${projectId}/runs/${runId}/retry`, {
      method: 'POST',
      data: payload || {},
    })
  },

  listRunQueue(projectId: string, runId: string) {
    return http<{ items: Array<{ user_turn_id: string; text: string; kind: 'input' | 'retry'; position: number; enqueued_at: number }> }>(
      `/api/projects/${projectId}/runs/${runId}/queue`
    )
  },

  deleteRunQueueItem(projectId: string, runId: string, userTurnId: string) {
    return http<{ ok: boolean; removed: boolean; reason: string }>(
      `/api/projects/${projectId}/runs/${runId}/queue/${encodeURIComponent(userTurnId)}`,
      { method: 'DELETE' }
    )
  },

  uploadFiles(projectId: string, files: File[], onProgress?: (percent: number) => void) {
    const form = new FormData()
    const paths: string[] = []
    files.forEach((f) => {
      form.append('files', f)
      const relativePath = (f as File & { path?: string }).path || f.webkitRelativePath || f.name
      paths.push(relativePath)
    })
    form.append('paths', JSON.stringify(paths))

    const sendUpload = (retried: boolean): Promise<UploadFilesResponse> =>
      new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest()
        xhr.open('POST', `/api/projects/${projectId}/files/upload`)
        const token = getAuthToken()
        if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)

        if (onProgress) {
          xhr.upload.onprogress = (e) => {
            if (e.lengthComputable) {
              onProgress((e.loaded / e.total) * 100)
            }
          }
        }

        xhr.onload = () => {
          if (xhr.status === 401 && !retried) {
            void refreshAccessToken()
              .then(() => sendUpload(true).then(resolve, reject))
              .catch(reject)
            return
          }
          if (xhr.status >= 200 && xhr.status < 300) {
            try {
              resolve(JSON.parse(xhr.responseText) as UploadFilesResponse)
            } catch {
              reject(new Error('Invalid JSON response'))
            }
          } else {
            reject(new Error(`http_${xhr.status}:${xhr.responseText || ''}`))
          }
        }

        xhr.onerror = () => reject(new Error('Network error'))
        xhr.send(form)
      })

    return sendUpload(false)
  },

  filesTree(projectId: string, path = '/', max_nodes = 800) {
    const qs = `path=${encodeURIComponent(path)}&max_nodes=${encodeURIComponent(String(max_nodes))}`
    return http<FileTreeNode>(`/api/projects/${projectId}/files/tree?${qs}`)
  },

  filesContent(projectId: string, path: string, opts?: { offset?: number; limit?: number }) {
    const qs = new URLSearchParams()
    qs.set('path', path)
    if (typeof opts?.offset === 'number') qs.set('offset', String(opts.offset))
    if (typeof opts?.limit === 'number') qs.set('limit', String(opts.limit))
    return http<FileContentResponse>(`/api/projects/${projectId}/files/content?${qs.toString()}`)
  },

  async filesRawBlob(projectId: string, path: string): Promise<string> {
    const qs = new URLSearchParams()
    qs.set('path', path)
    const requestUrl = `/api/projects/${projectId}/files/raw?${qs.toString()}`
    const blob = await httpBlob(requestUrl)
    return URL.createObjectURL(blob)
  },

  async filesRawArrayBuffer(projectId: string, path: string): Promise<ArrayBuffer> {
    const qs = new URLSearchParams()
    qs.set('path', path)
    const url = `/api/projects/${projectId}/files/raw?${qs.toString()}`
    return httpArrayBuffer(url)
  },

  async filesDownload(projectId: string, path: string): Promise<void> {
    const qs = new URLSearchParams()
    qs.set('path', path)
    qs.set('disposition', 'attachment')
    const url = `/api/projects/${projectId}/files/raw?${qs.toString()}`
    const blob = await httpBlob(url)
    const objectUrl = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = objectUrl
    a.download = path.split('/').pop() || 'download'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
  },

  saveFileContent(projectId: string, path: string, content: string) {
    const qs = new URLSearchParams()
    qs.set('path', path)
    return http<{ path: string; status: string }>(
      `/api/projects/${projectId}/files/content?${qs.toString()}`,
      {
        method: 'PUT',
        data: { content },
      },
    )
  },

  moveFile(projectId: string, srcPath: string, dstPath: string) {
    return http<{ src: string; dst: string; status: string }>(`/api/projects/${projectId}/files/move`, {
      method: 'POST',
      data: { src_path: srcPath, dst_path: dstPath },
    })
  },

  deleteFile(projectId: string, path: string) {
    return http<{ path: string; trash_path: string; status: string }>(`/api/projects/${projectId}/files/delete`, {
      method: 'POST',
      data: { path },
    })
  },

  /** 从回收站还原文件 */
  restoreArchiveFile(projectId: string, path: string) {
    return http<{ path: string; restored_path?: string; status: string }>(
      `/api/projects/${projectId}/files/archive/restore`,
      {
        method: 'POST',
        data: { path },
      },
    )
  },

  /** 从回收站彻底删除文件 */
  permanentlyDeleteArchiveFile(projectId: string, path: string) {
    return http<{ path: string; status: string }>(
      `/api/projects/${projectId}/files/archive/permanent_delete`,
      {
        method: 'POST',
        data: { path },
      },
    )
  },

  mkdir(projectId: string, path: string) {
    return http<{ path: string; status: string }>(`/api/projects/${projectId}/files/mkdir`, {
      method: 'POST',
      data: { path },
    })
  },

  createFile(projectId: string, path: string) {
    return http<CreateFileResponse>(`/api/projects/${projectId}/files/create`, {
      method: 'POST',
      data: { path },
    })
  },

  approveToolCall(projectId: string, runId: string, approvalId: string) {
    return http<{ ok: boolean; result?: any }>(
      `/api/projects/${projectId}/runs/${runId}/approvals/${approvalId}/approve`,
      { method: 'POST', data: {} },
    )
  },

  rejectToolCall(projectId: string, runId: string, approvalId: string) {
    return http<{ ok: boolean }>(`/api/projects/${projectId}/runs/${runId}/approvals/${approvalId}/reject`, { method: 'POST', data: {} })
  },

  listApprovals(projectId: string, runId: string) {
    return http<any[]>(`/api/projects/${projectId}/runs/${runId}/approvals`)
  },

  getExecutionLog(
    projectId: string,
    runId: string,
    opts?: { since_seq?: number; limit?: number; include_output?: boolean },
  ) {
    const qs = new URLSearchParams()
    if (typeof opts?.since_seq === 'number') qs.set('since_seq', String(opts.since_seq))
    if (typeof opts?.limit === 'number') qs.set('limit', String(opts.limit))
    if (typeof opts?.include_output === 'boolean') qs.set('include_output', String(opts.include_output))
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return http<ExecutionLogResponse>(`/api/projects/${projectId}/runs/${runId}/execution_log${suffix}`)
  },

  async submitFeedback(params: {
    content: string
    images: File[]
    projectId?: string | null
    runId?: string | null
  }): Promise<{ case_id: string }> {
    const form = new FormData()
    form.append('content', params.content)
    if (params.projectId) form.append('project_id', params.projectId)
    if (params.runId) form.append('run_id', params.runId)
    params.images.forEach((f) => form.append('images', f))
    return httpFormData<{ case_id: string }>('/api/feedback', form)
  },
}

/** 写入 token 并拉取当前用户（OAuth 回调 / bootstrap 共用） */
export async function establishSessionUser(
  accessToken: string,
  tokens?: Partial<TokenPair>,
): Promise<AuthUser> {
  persistTokens({
    accessToken,
    refreshToken: tokens?.refreshToken ?? null,
    expiresIn: tokens?.expiresIn ?? null,
  })
  return api.me()
}

