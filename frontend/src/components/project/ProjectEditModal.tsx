import { useCallback, useEffect, useState } from 'react'

import { AnimatePresence, motion } from 'framer-motion'
import { Loader2, UserMinus, X } from 'lucide-react'

import { api } from '@/api/client'
import type { AuthUser, ProjectMember, TenantUser } from '@/api/client'
import { ProjectCollaboratorAdd } from '@/components/project/ProjectCollaboratorAdd'
import { ProjectFeishuDocImport } from '@/components/project/ProjectFeishuDocImport'
import { getStoredTenantId } from '@/utils/tenantStorage'

export interface ProjectEditModalProps {
  open: boolean
  projectId: string
  initialName: string
  currentUser: AuthUser | null
  onClose: () => void
  onSaved: (payload: { projectId: string; name: string }) => void
}

const ROLE_TAG_STYLE =
  'shrink-0 rounded-md bg-muted/60 px-2 py-0.5 text-[10px] text-muted-foreground'

function RoleTag({ isAdmin }: { isAdmin: boolean }) {
  return (
    <span className={ROLE_TAG_STYLE}>
      {isAdmin ? '管理员' : '成员'}
    </span>
  )
}

export const ProjectEditModal = ({
  open,
  projectId,
  initialName,
  currentUser,
  onClose,
  onSaved,
}: ProjectEditModalProps) => {
  const tenantId = currentUser?.tenant_id ?? getStoredTenantId() ?? ''

  const [name, setName] = useState(initialName)
  const [members, setMembers] = useState<ProjectMember[]>([])
  const [loadingMembers, setLoadingMembers] = useState(false)
  const [addingMemberId, setAddingMemberId] = useState<string | null>(null)

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const formatApiError = (e: unknown, fallback: string) => {
    const msg = e instanceof Error ? e.message : ''
    if (msg.includes('cannot_remove_project_admin')) return '不能移除项目管理员'
    if (msg.includes('http_403')) return '无权限管理项目成员（需项目管理员或租户管理员）'
    if (msg.includes('http_401')) return '登录已过期，请重新登录'
    return fallback
  }

  const showError = useCallback((text: string) => {
    setError(text)
  }, [])

  const loadMembers = useCallback(async () => {
    if (!tenantId) return
    setLoadingMembers(true)
    setError(null)
    try {
      const list = await api.listProjectMembers(tenantId, projectId)
      setMembers(list)
    } catch (e) {
      showError(formatApiError(e, '加载成员列表失败'))
    } finally {
      setLoadingMembers(false)
    }
  }, [tenantId, projectId, showError])

  useEffect(() => {
    if (!open) {
      setError(null)
      return
    }
    setName(initialName)
    void loadMembers()
  }, [open, initialName, loadMembers])

  const handleAdd = async (user: TenantUser) => {
    if (!tenantId) {
      showError('无法获取租户信息，请重新登录')
      return
    }
    if (members.some((m) => m.member_id === user.member_id)) {
      showError('该成员已在协作列表中')
      return
    }
    setAddingMemberId(user.member_id)
    setError(null)
    try {
      await api.addProjectMember(tenantId, projectId, user.member_id)
      await loadMembers()
    } catch (e) {
      showError(formatApiError(e, '添加成员失败，请重试'))
    } finally {
      setAddingMemberId(null)
    }
  }

  const handleRemove = async (memberId: string) => {
    if (!tenantId) {
      showError('无法获取租户信息，请重新登录')
      return
    }
    setError(null)
    try {
      await api.removeProjectMember(tenantId, projectId, memberId)
      setMembers((prev) => prev.filter((m) => m.member_id !== memberId))
    } catch (e) {
      showError(formatApiError(e, '移除成员失败，请重试'))
    }
  }

  const handleSave = async () => {
    const trimmedName = name.trim()
    if (!trimmedName) {
      setError('项目名称不能为空')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const updated =
        trimmedName !== initialName.trim()
          ? await api.patchProject(projectId, { name: trimmedName })
          : { project_id: projectId, name: trimmedName, created_at: '' }
      onSaved({ projectId, name: updated.name })
      onClose()
    } catch {
      setError('保存失败，请稍后重试')
    } finally {
      setSaving(false)
    }
  }

  const isSelf = (m: ProjectMember) => m.member_id === currentUser?.id

  const existingMemberIds = members.map((m) => m.member_id)

  return (
    <AnimatePresence>
      {open ? (
        <motion.div
          className="fixed inset-0 z-[70]"
          aria-hidden={!open}
          initial={{ opacity: 1 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 1 }}
        >
          <motion.div
            className="absolute inset-0 backdrop-blur-[2px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            style={{ backgroundColor: 'hsl(var(--background) / 0.18)', willChange: 'opacity, backdrop-filter' }}
            onClick={() => (saving ? undefined : onClose())}
          />
          <div className="absolute inset-0 z-[70] flex items-center justify-center p-4">
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-labelledby="project-edit-title"
              initial={{ opacity: 0, y: 8, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 8, scale: 0.985 }}
              transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
              className="flex max-h-[calc(100dvh-2rem)] w-[min(520px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-border/60 bg-background/85 shadow-[0_18px_80px_rgba(0,0,0,0.14)] backdrop-blur-xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between gap-4 border-b border-border/50 px-5 py-4">
                <div>
                  <div id="project-edit-title" className="text-sm font-semibold text-foreground">
                    编辑项目
                  </div>
                  <div className="mt-0.5 text-xs text-muted-foreground/60">修改名称或管理协作成员</div>
                </div>
                <button
                  type="button"
                  disabled={saving}
                  onClick={onClose}
                  className="rounded-lg px-2 py-1 text-xs text-muted-foreground/70 transition hover:bg-muted/60 hover:text-foreground disabled:opacity-40"
                  aria-label="关闭"
                >
                  <X size={14} />
                </button>
              </div>

              <div className="space-y-5 overflow-y-auto p-5">
                {error ? (
                  <div
                    role="alert"
                    className="whitespace-pre-line rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-400"
                  >
                    {error}
                  </div>
                ) : null}

                <div>
                  <div className="mb-2 text-xs font-medium text-muted-foreground/70">项目名称</div>
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="h-10 w-full rounded-xl border border-border/50 bg-background/60 px-4 text-sm text-foreground outline-none placeholder:text-muted-foreground/30 transition focus:border-border/70"
                    placeholder="输入项目名称"
                    disabled={saving}
                    autoFocus
                  />
                </div>

                <div>
                  <ProjectCollaboratorAdd
                    tenantId={tenantId}
                    disabled={saving}
                    existingMemberIds={existingMemberIds}
                    addingMemberId={addingMemberId}
                    onAdd={handleAdd}
                  />
                  <div className="mt-3">
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <div className="text-xs font-medium text-muted-foreground/70">成员列表</div>
                      {loadingMembers ? (
                        <Loader2 size={12} className="animate-spin text-muted-foreground/50" />
                      ) : null}
                    </div>
                    <ul className="max-h-44 space-y-0.5 overflow-y-auto rounded-xl border border-border/50 bg-background/40 p-1">
                      {members.length === 0 && !loadingMembers ? (
                        <li className="px-3 py-4 text-center text-xs text-muted-foreground/50">暂无成员</li>
                      ) : (
                        members.map((m) => (
                          <li
                            key={m.member_id}
                            className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="truncate font-medium text-foreground">
                                {m.display_name || m.account}
                                {isSelf(m) ? (
                                  <span className="ml-1.5 text-[10px] font-normal text-muted-foreground/60">（我）</span>
                                ) : null}
                              </div>
                              <div className="truncate text-[10px] text-muted-foreground/60">{m.account}</div>
                            </div>
                            <RoleTag isAdmin={m.is_project_admin} />
                            {!isSelf(m) && !m.is_project_admin ? (
                              <button
                                type="button"
                                onClick={() => void handleRemove(m.member_id)}
                                className="ml-1 shrink-0 rounded-md p-1 text-red-400/55 transition hover:bg-red-500/10 hover:text-red-500/85 dark:text-red-400/50"
                                aria-label={`移除 ${m.display_name || m.account}`}
                              >
                                <UserMinus size={13} />
                              </button>
                            ) : (
                              <span className="ml-1 w-[21px] shrink-0" />
                            )}
                          </li>
                        ))
                      )}
                    </ul>
                  </div>
                </div>

                <ProjectFeishuDocImport
                  projectId={projectId}
                  disabled={saving}
                  onError={showError}
                />
              </div>

              <div className="flex items-center justify-end gap-2 border-t border-border/50 px-5 py-4">
                <button
                  type="button"
                  disabled={saving}
                  onClick={onClose}
                  className="rounded-xl border border-border/50 bg-background/40 px-4 py-2 text-xs font-medium text-muted-foreground transition hover:bg-muted/60 hover:text-foreground disabled:opacity-40"
                >
                  取消
                </button>
                <button
                  type="button"
                  disabled={saving || loadingMembers}
                  onClick={() => void handleSave()}
                  className="rounded-xl bg-foreground px-5 py-2 text-xs font-medium text-background transition hover:opacity-90 disabled:opacity-40"
                >
                  {saving ? '保存中…' : '保存'}
                </button>
              </div>
            </motion.div>
          </div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  )
}
