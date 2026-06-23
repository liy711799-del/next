import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowUp, BarChart3, Check, ChevronDown, History, Loader2, Pencil, Plus, Sparkles, Trash2, UserMinus, Zap } from 'lucide-react'

import { api, type ProjectListItem, type TenantUser } from '@/api/client'
import { BrandHero } from '@/components/BrandHero'
import { message } from '@/components/message'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { FileUploader } from '@/components/FileUploader'
import { FormSelect } from '@/components/FormSelect'
import { HistoryPopover } from '@/components/HistoryPopover'
import { FeishuSyncFileList } from '@/components/project/FeishuSyncFileList'
import { ProjectCollaboratorAdd } from '@/components/project/ProjectCollaboratorAdd'
import { ProjectEditModal } from '@/components/project/ProjectEditModal'
import { useTheme } from '@/context/ThemeContext'
import { useAuth } from '@/store/auth'
import { resolveInitialMessageAfterCreate } from '@/utils/initialMessage'
import {
  aggregateFeishuSyncState,
  applyClientTimeout,
  feishuErrorMessage,
  fetchEnrichedFeishuLinks,
  linkFromAddResponse,
  pollFeishuUntilIdle,
  retryFeishuLink,
  totalFileCount,
  validateFeishuUrlForAdd,
  type FeishuLinkUi,
} from '@/utils/feishuSync'
import { LEGACY_REQUIRED_PROTOCOL, PROJECT_AGENT_OPTIONS } from '@/constants/agent'
import { filterLLMProfilesByProtocol } from '@/utils/llmProfiles'
import type { ProjectAgentType } from '@/types/projectAgent'
import { HomeClickEvent } from '@/constants/analyticsEvents'
import { usePageAnalytics } from '@/hooks/usePageAnalytics'
import { buildChatPath, DEFAULT_RUN_NAME } from '@/utils/chatRoute'
import { getStoredTenantId } from '@/utils/tenantStorage'
import { resolveTraceIdForCurrentRun, trackTraceEvent } from '@/utils/trace'

const pageFade = {
  initial: { opacity: 0 },
  animate: { opacity: 1 },
  exit: { opacity: 0 },
  transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] as const },
}

const sharedTransition = { duration: 1.1, ease: [0.22, 1, 0.36, 1] as const }

function useOnClickOutside(
  refs: Array<React.RefObject<HTMLElement>>,
  onOutside: () => void,
  enabled: boolean,
) {
  useEffect(() => {
    if (!enabled) return
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node | null
      if (!t) return
      for (const r of refs) {
        const el = r.current
        if (el && el.contains(t)) return
      }
      onOutside()
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [enabled, onOutside, refs])
}

export function HomePage() {
  const navigate = useNavigate()
  const { user, logout } = useAuth()
  const projectKey = user?.id ? `atoms:project_id:${user.id}` : 'atoms:project_id'
  const [projectId, setProjectId] = useState<string | null>(null)
  const [projects, setProjects] = useState<ProjectListItem[]>([])
  const [projectName, setProjectName] = useState<string>('Project')
  const [projectLoading, setProjectLoading] = useState(false)
  void projectLoading
  
  const [input, setInput] = useState('')
  
  const [isHistoryOpen, setIsHistoryOpen] = useState(false)
  const historyTriggerRef = useRef<HTMLButtonElement>(null)

  const [isProjectMenuOpen, setIsProjectMenuOpen] = useState(false)
  const projectTriggerRef = useRef<HTMLButtonElement>(null)
  const projectMenuRef = useRef<HTMLDivElement>(null)
  
  const [editProject, setEditProject] = useState<{ projectId: string; name: string } | null>(null)
  const [deleteConfirmTarget, setDeleteConfirmTarget] = useState<ProjectListItem | null>(null)
  const [deleteErrorMessage, setDeleteErrorMessage] = useState<string | null>(null)

  const [createOpen, setCreateOpen] = useState(false)
  const [createName, setCreateName] = useState('New Project')
  const [createFiles, setCreateFiles] = useState<File[]>([])
  const [createCollaborators, setCreateCollaborators] = useState<TenantUser[]>([])
  const [createBusy, setCreateBusy] = useState(false)
  const [createStep, setCreateStep] = useState<'form' | 'syncing'>('form')
  const [createPendingFeishuUrls, setCreatePendingFeishuUrls] = useState<string[]>([])
  const [createPendingFeishuTitles, setCreatePendingFeishuTitles] = useState<Record<string, string>>({})
  const [createFeishuInput, setCreateFeishuInput] = useState('')
  const [createFeishuAdding, setCreateFeishuAdding] = useState(false)
  const [createSyncLinks, setCreateSyncLinks] = useState<FeishuLinkUi[]>([])
  const [createFeishuProjectId, setCreateFeishuProjectId] = useState<string | null>(null)
  const [createAgentType, setCreateAgentType] = useState<ProjectAgentType>('atoms-next-legacy')
  const [createAdvancedOpen, setCreateAdvancedOpen] = useState(false)
  const createTenantId = user?.tenant_id ?? getStoredTenantId() ?? ''

  const createAgentOptions = useMemo(
    () =>
      PROJECT_AGENT_OPTIONS.map((opt) => ({
        value: opt.value,
        label: opt.label,
        description: opt.desc,
      })),
    [],
  )

  // 首次引导：检测是否已配置模型，未配置则提示并提供入口
  const [needsModelSetup, setNeedsModelSetup] = useState(false)
  const checkProfiles = async () => {
    try {
      const list = await api.listLLMProfiles()
      const filtered = filterLLMProfilesByProtocol(list, LEGACY_REQUIRED_PROTOCOL)
      setNeedsModelSetup(filtered.length === 0)
    } catch {}
  }
  useEffect(() => { void checkProfiles() }, [])

  const { isDark, toggleTheme } = useTheme()
  const { trackClick: trackHomeClick } = usePageAnalytics('home', { projectId })

  const handleOpenAdmin = () => {
    trackHomeClick(HomeClickEvent.OPEN_ADMIN)
    navigate('/admin/users')
  }

  const handleLogout = () => {
    trackHomeClick(HomeClickEvent.LOGOUT)
    logout()
  }

  const handleSuggestionClick = (text: string) => {
    trackHomeClick(HomeClickEvent.SUGGESTION, { text })
    setInput(text)
    setTimeout(() => {
      const inputEl = document.querySelector('input')
      inputEl?.focus()
    }, 0)
  }

  useEffect(() => {
    setProjectId(localStorage.getItem(projectKey))
  }, [projectKey])

  useOnClickOutside([projectTriggerRef, projectMenuRef], () => {
    setIsProjectMenuOpen(false)
  }, isProjectMenuOpen)

  const refreshProjects = async () => {
    setProjectLoading(true)
    try {
      const list = await api.listProjects(200)
      setProjects(list)
      // Read persisted selection directly — on mount, state may still be null while
      // refreshProjects runs, which previously overwrote storage with list[0].
      const storedId = projectId ?? localStorage.getItem(projectKey)
      const cur = storedId ? list.find((p) => p.project_id === storedId) : null
      if (cur) {
        if (storedId !== projectId) setProjectId(storedId)
        setProjectName(cur.name)
        return
      }
      // auto-new if current missing
      if (storedId && !cur) {
        const { project_id } = await api.createProject('Recovered Project')
        setProjectId(project_id)
        localStorage.setItem(projectKey, project_id)
        const list2 = await api.listProjects(200)
        setProjects(list2)
        const cur2 = list2.find((p) => p.project_id === project_id)
        setProjectName(cur2?.name || 'Project')
        return
      }
      // bootstrap if no project yet
      if (!storedId) {
        if (list.length > 0) {
          const first = list[0]
          setProjectId(first.project_id)
          localStorage.setItem(projectKey, first.project_id)
          setProjectName(first.name)
        } else {
          const { project_id } = await api.createProject('Default Chat Project')
          setProjectId(project_id)
          localStorage.setItem(projectKey, project_id)
          const list2 = await api.listProjects(200)
          setProjects(list2)
          const cur2 = list2.find((p) => p.project_id === project_id)
          setProjectName(cur2?.name || 'Project')
        }
      }
    } catch (e) {
      console.error('Failed to load projects:', e)
      const storedId = projectId ?? localStorage.getItem(projectKey)
      if (!storedId) {
        try {
          const { project_id } = await api.createProject('Default Chat Project')
          setProjectId(project_id)
          localStorage.setItem(projectKey, project_id)
        } catch (e2) {
          console.error('Failed to create project:', e2)
        }
      }
    } finally {
      setProjectLoading(false)
    }
  }

  useEffect(() => {
    void refreshProjects()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Prefetch history runs early to avoid jank when opening History.
  useEffect(() => {
    if (!projectId) return
    void api.prefetchRuns(projectId, 200).catch(() => {})
  }, [projectId])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const text = input.trim()
    if (!text || !projectId) return
    try {
      const { run_id } = await api.createRun(projectId, DEFAULT_RUN_NAME)
      const traceId = resolveTraceIdForCurrentRun(projectId, run_id)
      trackHomeClick(HomeClickEvent.SEND_INPUT, { chatEnterSource: 'home_input' })
      navigate(buildChatPath(projectId, run_id), {
        state: {
          initialMessage: text,
          projectName,
          runName: DEFAULT_RUN_NAME,
          traceId,
          chatEnterSource: 'home_input',
        },
      })
    } catch (err) {
      trackTraceEvent({
        eventType: 'api_error',
        title: 'Home Create Run Failed',
        projectId,
        error: { message: err instanceof Error ? err.message : 'create_run_failed', source: 'HomePage.handleSubmit' },
      })
      const msg = err instanceof Error ? err.message : ''
      if (typeof msg === 'string' && msg.includes('project_not_found')) {
        // Clear invalid project selection and refresh
        setProjectId(null)
        localStorage.removeItem(projectKey)
        await refreshProjects()
        message.warning('当前项目不存在，请重新选择或创建项目')
        return
      }
      console.error('Failed to create run:', err)
      message.error('创建会话失败，请重试')
    }
  }

  const handleSwitchProject = (pid: string) => {
    trackHomeClick(HomeClickEvent.SWITCH_PROJECT, { projectId: pid })
    setProjectId(pid)
    localStorage.setItem(projectKey, pid)
    const cur = projects.find((p) => p.project_id === pid)
    setProjectName(cur?.name || 'Project')
    setIsProjectMenuOpen(false)
  }

  const handleNewProject = async () => {
    setIsProjectMenuOpen(false)
    setCreateName('New Project')
    setCreateFiles([])
    setCreateCollaborators([])
    setCreateStep('form')
    setCreatePendingFeishuUrls([])
    setCreatePendingFeishuTitles({})
    setCreateFeishuInput('')
    setCreateSyncLinks([])
    setCreateFeishuProjectId(null)
    setCreateAgentType('atoms-next-legacy')
    setCreateAdvancedOpen(false)
    setCreateOpen(true)
  }

  const handleCreateAddFeishuUrl = async () => {
    trackHomeClick(HomeClickEvent.CREATE_ADD_FEISHU)
    const url = createFeishuInput.trim()
    const validationError = validateFeishuUrlForAdd(url, createPendingFeishuUrls)
    if (validationError) {
      message.warning(validationError)
      return
    }
    setCreateFeishuAdding(true)
    try {
      const resp = await api.previewFeishuLink(url)
      const title = resp.title || ''
      setCreatePendingFeishuUrls((prev) => [...prev, url])
      setCreatePendingFeishuTitles((prev) => ({ ...prev, [url]: title }))
      setCreateFeishuInput('')
    } catch (e) {
      const msg = e instanceof Error ? e.message : ''
      message.error(feishuErrorMessage(msg) || '无法添加该飞书链接，请稍后重试')
    } finally {
      setCreateFeishuAdding(false)
    }
  }

  const handleCreateRemoveFeishuUrl = (url: string) => {
    trackHomeClick(HomeClickEvent.CREATE_REMOVE_FEISHU_URL)
    setCreatePendingFeishuUrls((prev) => prev.filter((u) => u !== url))
    setCreatePendingFeishuTitles((prev) => {
      const next = { ...prev }
      delete next[url]
      return next
    })
  }

  const handleCreateAddCollaborator = (candidate: TenantUser) => {
    if (user?.id && candidate.member_id === user.id) {
      message.warning('不能添加自己为成员')
      return
    }
    if (createCollaborators.some((c) => c.member_id === candidate.member_id)) {
      message.warning('该成员已在列表中')
      return
    }
    setCreateCollaborators((prev) => [...prev, candidate])
  }

  const handleCreateRemoveCollaborator = (memberId: string) => {
    trackHomeClick(HomeClickEvent.CREATE_REMOVE_COLLABORATOR, { memberId })
    setCreateCollaborators((prev) => prev.filter((c) => c.member_id !== memberId))
  }

  const finishCreateAndNavigate = async (
    projectId: string,
    feishuFileCount: number,
    feishuLinkCount: number,
  ) => {
    setProjectId(projectId)
    localStorage.setItem(projectKey, projectId)
    await refreshProjects()
    const { run_id } = await api.createRun(projectId, DEFAULT_RUN_NAME)
    const traceId = resolveTraceIdForCurrentRun(projectId, run_id)
    trackHomeClick(HomeClickEvent.CREATE_ENTER_CHAT, { chatEnterSource: 'new_project' })
    const msg = resolveInitialMessageAfterCreate(createFiles.length, input, feishuFileCount, feishuLinkCount)
    setCreateOpen(false)
    setCreateStep('form')
    setCreateFeishuProjectId(null)
    setCreateSyncLinks([])
    navigate(buildChatPath(projectId, run_id), {
      state: {
        ...(msg ? { initialMessage: msg } : {}),
        projectName: createName.trim() || 'Project',
        runName: DEFAULT_RUN_NAME,
        traceId,
        chatEnterSource: 'new_project',
      },
    })
  }

  const pollCreateFeishuSync = async (pid: string) => {
    return pollFeishuUntilIdle(pid, {
      onUpdate: (links) => setCreateSyncLinks(applyClientTimeout(links)),
    })
  }

  const handleCreateFeishuRetry = async (linkId: string) => {
    const pid = createFeishuProjectId
    if (!pid || createBusy) return
    setCreateBusy(true)
    try {
      const syncStarted = new Map<string, number>()
      await retryFeishuLink(pid, linkId, syncStarted)
      const polled = await pollCreateFeishuSync(pid)
      await finishCreateAndNavigate(pid, polled.feishuFileCount, polled.linkCount)
    } catch (syncErr) {
      const msg = syncErr instanceof Error ? syncErr.message : ''
      if (msg === 'feishu_sync_failed') {
        message.warning('仍有飞书链接同步失败，请重试或移除后点击「继续进入」')
      } else {
        reportCreateError(syncErr)
      }
    } finally {
      setCreateBusy(false)
    }
  }

  const handleCreateFeishuRemove = async (linkId: string) => {
    const pid = createFeishuProjectId
    if (!pid || createBusy) return
    setCreateBusy(true)
    try {
      await api.deleteFeishuLink(pid, linkId)
      const links = await fetchEnrichedFeishuLinks(pid)
      setCreateSyncLinks(links)
      const agg = aggregateFeishuSyncState(links)
      if (!agg.hasSyncing && !agg.hasFailed) {
        await finishCreateAndNavigate(pid, agg.feishuFileCount, agg.linkCount)
      }
    } catch (e) {
      reportCreateError(e)
    } finally {
      setCreateBusy(false)
    }
  }

  const handleCreateFeishuContinue = async () => {
    const pid = createFeishuProjectId
    if (!pid || createBusy) return
    setCreateBusy(true)
    try {
      const polled = await pollCreateFeishuSync(pid)
      await finishCreateAndNavigate(pid, polled.feishuFileCount, polled.linkCount)
    } catch (syncErr) {
      const msg = syncErr instanceof Error ? syncErr.message : ''
      if (msg === 'feishu_sync_failed') {
        message.warning('仍有飞书链接同步失败，请重试或移除失败链接')
      } else {
        reportCreateError(syncErr)
      }
    } finally {
      setCreateBusy(false)
    }
  }

  const reportCreateError = (e: unknown) => {
    console.error(e)
    message.error('新建 Project / 上传失败，请重试')
  }

  const handleCloseCreateDialog = () => {
    if (createBusy) return
    setCreateOpen(false)
  }

  const handleToggleCreateAdvanced = () => {
    trackHomeClick(HomeClickEvent.CREATE_TOGGLE_ADVANCED, { open: !createAdvancedOpen })
    setCreateAdvancedOpen((prev) => !prev)
  }

  const confirmCreate = async () => {
    if (createBusy) return
    const name = createName.trim() || 'New Project'
    setCreateBusy(true)
    try {
      const { project_id } = await api.createProject(name)
      await api.patchProjectConfig(project_id, createAgentType)
      if (createTenantId && createCollaborators.length > 0) {
        const failedNames: string[] = []
        for (const collaborator of createCollaborators) {
          try {
            await api.addProjectMember(createTenantId, project_id, collaborator.member_id)
          } catch {
            failedNames.push(collaborator.display_name || collaborator.account)
          }
        }
        if (failedNames.length > 0) {
          message.warning(`项目已创建，但以下成员添加失败：${failedNames.join('、')}`)
        }
      }
      if (createFiles.length > 0) {
        await api.uploadFiles(project_id, createFiles)
      }

      let feishuFileCount = 0
      let feishuLinkCount = 0
      if (createPendingFeishuUrls.length > 0) {
        setCreateFeishuProjectId(project_id)
        setCreateStep('syncing')
        setCreateSyncLinks([])
        const addedLinks: FeishuLinkUi[] = []
        for (const url of createPendingFeishuUrls) {
          const resp = await api.addFeishuLink(project_id, url)
          const link = linkFromAddResponse(resp)
          addedLinks.push(link)
          setCreateSyncLinks([...addedLinks])
        }
        try {
          const polled = await pollCreateFeishuSync(project_id)
          feishuFileCount = polled.feishuFileCount
          feishuLinkCount = polled.linkCount
        } catch (syncErr) {
          const msg = syncErr instanceof Error ? syncErr.message : ''
          if (msg === 'feishu_sync_failed') {
            message.warning('部分飞书文档同步失败，请重试或移除失败链接后点击「继续进入」')
            setCreateBusy(false)
            return
          }
          throw syncErr
        }
      }

      await finishCreateAndNavigate(project_id, feishuFileCount, feishuLinkCount)
    } catch (e) {
      reportCreateError(e)
    } finally {
      setCreateBusy(false)
    }
  }

  const createCollaboratorMemberIds = useMemo(() => {
    const ids = createCollaborators.map((c) => c.member_id)
    if (user?.id) ids.push(user.id)
    return ids
  }, [createCollaborators, user?.id])

  const isMac = typeof window !== 'undefined' && /Mac|iPod|iPhone|iPad/.test(navigator.platform)

  const openEditProject = (pid: string, currentName: string) => {
    setEditProject({ projectId: pid, name: currentName })
    setIsProjectMenuOpen(false)
  }

  const handleProjectEditSaved = (payload: { projectId: string; name: string }) => {
    const { projectId: pid, name } = payload
    if (pid === projectId) setProjectName(name)
    setProjects((prev) => prev.map((p) => (p.project_id === pid ? { ...p, name } : p)))
  }

  const confirmDeleteProject = async (pid: string) => {
    try {
      await api.deleteProject(pid)
      const remaining = projects.filter((p) => p.project_id !== pid)
      setProjects(remaining)
      if (pid === projectId) {
        if (remaining.length > 0) {
          const next = remaining[0]
          setProjectId(next.project_id)
          localStorage.setItem(projectKey, next.project_id)
          setProjectName(next.name)
        } else {
          const { project_id } = await api.createProject('New Project')
          setProjectId(project_id)
          localStorage.setItem(projectKey, project_id)
          await refreshProjects()
        }
      }
      if (editProject?.projectId === pid) {
        setEditProject(null)
      }
      if (remaining.length === 0) {
        setIsProjectMenuOpen(false)
      }
    } catch (e) {
      console.error(e)
      setDeleteErrorMessage('删除项目失败，请稍后重试。')
    }
  }

  const handleDeleteProject = (pid: string) => {
    if (pid === projectId) return
    const target = projects.find((p) => p.project_id === pid)
    if (!target) {
      setDeleteErrorMessage('未找到要删除的项目。')
      return
    }
    setDeleteConfirmTarget(target)
  }

  if (!projectId) {
    return <div className="flex h-screen items-center justify-center bg-background text-muted-foreground">Initializing...</div>
  }

  return (
    <motion.div className="relative flex h-screen w-screen flex-col items-center justify-center overflow-hidden" {...pageFade}>
      {/* 首次引导横幅：未配置模型时提示 */}
      <AnimatePresence>
        {needsModelSetup && (
          <motion.div
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            className="absolute left-1/2 top-5 z-30 flex -translate-x-1/2 items-center gap-3 rounded-full border border-amber-500/30 bg-amber-500/10 px-4 py-2 text-xs text-amber-200 backdrop-blur-md"
          >
            <Sparkles size={14} />
            <span>还未配置 openai 协议模型，请联系管理员在 Gateway 配置 LLM profile</span>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Theme Toggle - Top Right */}
      <button
        type="button"
        onClick={toggleTheme}
        title={isDark ? 'Light mode' : 'Dark mode'}
        className="absolute right-6 top-6 flex h-8 w-8 items-center justify-center rounded-md text-muted-foreground transition-all duration-200 hover:bg-muted/50 hover:text-foreground active:scale-95"
      >
        {isDark ? (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2" />
            <path d="M12 20v2" />
            <path d="m4.93 4.93 1.41 1.41" />
            <path d="m17.66 17.66 1.41 1.41" />
            <path d="M2 12h2" />
            <path d="M20 12h2" />
            <path d="m6.34 17.66-1.41 1.41" />
            <path d="m19.07 4.93-1.41 1.41" />
          </svg>
        ) : (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
          </svg>
        )}
      </button>

      {user && (
        <div className="absolute right-16 top-6 flex items-center gap-2 text-xs text-muted-foreground">
          <div className="flex items-center gap-2 rounded-md border border-border/50 bg-background/60 px-2 py-1">
            <span className="font-medium text-foreground">{user.username}</span>
            {user.is_admin && (
              <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] text-muted-foreground">Admin</span>
            )}
          </div>
          {user.is_admin && (
            <button
              type="button"
              onClick={handleOpenAdmin}
              className="rounded-md px-2 py-1 transition hover:text-foreground hover:bg-muted/50"
            >
              管理
            </button>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="rounded-md px-2 py-1 transition hover:text-foreground hover:bg-muted/50"
          >
            退出
          </button>
        </div>
      )}

      {/* Top Left: Navigation Capsule */}
      <div className="absolute left-6 top-6 z-50 flex flex-col items-start">
        <div className="flex items-center gap-1 rounded-full border border-border/40 bg-background/50 p-1 pl-3 pr-2 shadow-sm backdrop-blur-md transition-all hover:border-border/60 hover:bg-background/80">
          {/* Project Selector */}
          <div className="relative">
            <button
              ref={projectTriggerRef}
              onClick={() => setIsProjectMenuOpen(!isProjectMenuOpen)}
              className="group flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-foreground transition-colors hover:bg-muted/50"
            >
              {projectName}
              <ChevronDown size={12} className="text-muted-foreground transition-transform duration-200 group-hover:text-foreground" style={{ transform: isProjectMenuOpen ? 'rotate(180deg)' : 'rotate(0deg)' }} />
            </button>

            <AnimatePresence>
              {isProjectMenuOpen && (
                <>
                  {/* overlay: fade in + blur in */}
                  <motion.div
                    className="fixed inset-0 z-40 backdrop-blur-[2px]"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                    style={{ 
                      backgroundColor: 'hsl(var(--background) / 0.18)',
                      willChange: 'opacity, backdrop-filter'
                    }}
                  />
                  <motion.div
                    ref={projectMenuRef}
                    initial={{ opacity: 0, y: 6, scale: 0.985 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 6, scale: 0.985 }}
                    transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                    className="absolute left-0 top-full z-50 mt-2 w-64 overflow-hidden rounded-xl border border-border/60 bg-background/85 p-1 shadow-[0_12px_60px_rgba(0,0,0,0.12)] backdrop-blur-xl"
                    style={{ willChange: 'transform, opacity' }}
                  >
                  <div className="max-h-[320px] overflow-auto py-1">
                    <div className="px-2 pb-1 text-[11px] font-medium text-muted-foreground/50">切换项目</div>
                    {projects.map((p) => (
                      <div
                        key={p.project_id}
                        className="group flex items-center justify-between rounded-md px-2 py-1.5 transition-colors hover:bg-muted/60"
                      >
                        <button
                          onClick={() => handleSwitchProject(p.project_id)}
                          className="flex min-w-0 flex-1 items-center gap-2 text-left text-xs"
                        >
                          <span className={`truncate ${p.project_id === projectId ? 'font-medium text-foreground' : 'text-muted-foreground'}`}>
                            {p.name}
                          </span>
                          {p.project_id === projectId && <Check size={12} className="shrink-0 text-foreground" />}
                        </button>

                        <div className="flex items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100">
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              openEditProject(p.project_id, p.name)
                            }}
                            className="flex h-5 w-5 items-center justify-center rounded text-muted-foreground hover:bg-background hover:text-foreground"
                            title="编辑"
                            aria-label="编辑项目"
                          >
                            <Pencil size={11} />
                          </button>
                          <button
                            type="button"
                            disabled={p.project_id === projectId}
                            onClick={(e) => {
                              e.stopPropagation()
                              void handleDeleteProject(p.project_id)
                            }}
                            className={`flex h-5 w-5 items-center justify-center rounded ${
                              p.project_id === projectId
                                ? 'cursor-not-allowed text-muted-foreground/35'
                                : 'text-muted-foreground hover:bg-red-500/10 hover:text-red-500'
                            }`}
                            title={p.project_id === projectId ? '当前项目不可删除' : '删除'}
                            aria-label="删除项目"
                          >
                            <Trash2 size={11} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                  
                  <div className="mt-1 border-t border-border/50 pt-1">
                    <button
                      onClick={handleNewProject}
                      className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-muted-foreground transition-colors hover:bg-muted/60 hover:text-foreground"
                    >
                      <Plus size={12} />
                      新建项目
                    </button>
                  </div>
                  </motion.div>
                </>
              )}
            </AnimatePresence>
          </div>

          <span className="mx-1 h-3 w-[1px] bg-border/60" />

          {/* History Trigger */}
          <button
            ref={historyTriggerRef}
            onClick={() => setIsHistoryOpen((prev) => !prev)}
            className="group flex items-center gap-1.5 rounded-md px-2 py-1 text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground"
          >
            <History size={13} className="opacity-70 group-hover:opacity-100" />
            <span className="text-xs font-medium">历史会话</span>
          </button>
        </div>

        <HistoryPopover
          projectId={projectId}
          projectName={projectName}
          isOpen={isHistoryOpen}
          onClose={() => setIsHistoryOpen(false)}
          triggerRef={historyTriggerRef}
          onProjectIdChange={(next) => {
            setProjectId(next)
            localStorage.setItem(projectKey, next)
            void refreshProjects()
          }}
        />
      </div>

      <div className="relative flex flex-col items-center gap-10 px-6">
        <motion.div layoutId="atoms-brand" transition={sharedTransition}>
          <BrandHero layoutId="brand-hero" size="hero" />
        </motion.div>

        <motion.div layoutId="atoms-prompt" transition={sharedTransition} className="w-full max-w-2xl">
          <form onSubmit={handleSubmit} className="w-full">
            <div 
              className="relative rounded-2xl border border-border/40 bg-background/60 shadow-xl shadow-foreground/5 backdrop-blur-xl transition-all duration-200 focus-within:border-border/60 focus-within:bg-background focus-within:shadow-2xl focus-within:shadow-foreground/10 hover:border-border/50"
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                    e.preventDefault()
                    void handleSubmit(e as any)
                  }
                }}
                placeholder="Ask anything..."
                className="h-16 w-full bg-transparent px-6 pr-24 text-[15px] outline-none placeholder:text-muted-foreground/30 transition-colors"
                autoFocus
              />
              <div className="absolute right-3 top-3 flex items-center gap-2">
                <AnimatePresence>
                  {input.trim() && (
                    <motion.span
                      initial={{ opacity: 0, x: 10 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: 10 }}
                      className="text-[10px] font-medium text-muted-foreground/20 select-none tracking-tight mr-1"
                    >
                      {isMac ? '⌘↵' : 'Ctrl+↵'}
                    </motion.span>
                  )}
                </AnimatePresence>
                <button
                  type="submit"
                  disabled={!input.trim()}
                  className="flex h-10 w-10 items-center justify-center rounded-xl bg-foreground text-background shadow-md transition-all duration-200 hover:scale-105 hover:bg-foreground/90 active:scale-95 disabled:pointer-events-none disabled:opacity-0"
                  title={`Send message (${isMac ? '⌘' : 'Ctrl'} + Enter)`}
                >
                  <ArrowUp size={18} strokeWidth={2.5} />
                </button>
              </div>
            </div>
          </form>

          {/* Suggestions */}
          <motion.div 
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2, duration: 0.6 }}
            className="mt-6 flex flex-wrap justify-center gap-2.5"
          >
            {[
              { icon: Sparkles, text: '创建全要素模型' },
              { icon: BarChart3, text: '分析产线效率' },
              { icon: Zap, text: '优化工艺参数' },
            ].map((item, i) => (
              <button
                key={i}
                type="button"
                onClick={() => handleSuggestionClick(item.text)}
                className="group flex items-center gap-2 rounded-full border border-border/40 bg-background/30 px-4 py-2 text-xs font-medium text-muted-foreground/70 backdrop-blur-sm transition-all hover:-translate-y-0.5 hover:border-border/60 hover:bg-background/60 hover:text-foreground hover:shadow-sm"
              >
                <item.icon size={13} className="opacity-60 transition-colors group-hover:opacity-100 group-hover:text-primary" />
                <span>{item.text}</span>
              </button>
            ))}
          </motion.div>
        </motion.div>
      </div>

      <ProjectEditModal
        open={editProject !== null}
        projectId={editProject?.projectId ?? ''}
        initialName={editProject?.name ?? ''}
        currentUser={user}
        onClose={() => setEditProject(null)}
        onSaved={handleProjectEditSaved}
      />
      <ConfirmDialog
        open={deleteConfirmTarget !== null}
        title="确认删除项目"
        description={
          deleteConfirmTarget
            ? `确定删除项目「${deleteConfirmTarget.name}」吗？删除后该项目下的文件与会话将无法恢复。`
            : ''
        }
        confirmLabel="确认删除"
        cancelLabel="取消"
        variant="danger"
        onConfirm={() => {
          const pid = deleteConfirmTarget?.project_id
          if (!pid) return
          void confirmDeleteProject(pid)
        }}
        onCancel={() => setDeleteConfirmTarget(null)}
      />
      <ConfirmDialog
        open={deleteErrorMessage !== null}
        title="操作失败"
        description={deleteErrorMessage ?? ''}
        confirmLabel="知道了"
        cancelLabel="关闭"
        onConfirm={() => {}}
        onCancel={() => setDeleteErrorMessage(null)}
      />

      <AnimatePresence>
        {createOpen ? (
          <motion.div className="fixed inset-0 z-50" aria-hidden={!createOpen} initial={{ opacity: 1 }} animate={{ opacity: 1 }} exit={{ opacity: 1 }}>
            <motion.div
              className="absolute inset-0 backdrop-blur-[2px]"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
              style={{ backgroundColor: 'hsl(var(--background) / 0.18)', willChange: 'opacity, backdrop-filter' }}
              onClick={handleCloseCreateDialog}
            />
            <div className="absolute inset-0 z-50 flex items-center justify-center p-4">
              <motion.div
                initial={{ opacity: 0, y: 8, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.985 }}
                transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
                className="flex max-h-[calc(100dvh-2rem)] w-[min(720px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-border/60 bg-background/85 shadow-[0_18px_80px_rgba(0,0,0,0.14)] backdrop-blur-xl"
              >
                <div className="flex items-center justify-between gap-4 border-b border-border/50 px-5 py-4">
                  <div className="text-sm font-semibold text-foreground">新建项目</div>
                  <button
                    type="button"
                    disabled={createBusy}
                    onClick={handleCloseCreateDialog}
                    className="rounded-lg px-2 py-1 text-xs text-muted-foreground/70 transition hover:bg-muted/60 hover:text-foreground disabled:opacity-40"
                  >
                    关闭
                  </button>
                </div>

                <div className="space-y-4 overflow-y-auto p-5">
                  {createStep === 'syncing' ? (
                    <div className="space-y-4">
                      <div>
                        <div className="text-sm font-medium text-foreground">正在准备工作区…</div>
                        <p className="mt-1 text-[10px] text-muted-foreground/55">同步完成后将自动进入对话</p>
                      </div>
                      <ul className="space-y-1.5 text-xs text-foreground/90">
                        <li className="flex items-center gap-2">
                          <Check size={13} className="text-emerald-500/80" />
                          <span>创建项目</span>
                        </li>
                        {createFiles.length > 0 ? (
                          <li className="flex items-center gap-2">
                            <Check size={13} className="text-emerald-500/80" />
                            <span>上传 {createFiles.length} 个文件到 /input/raw</span>
                          </li>
                        ) : null}
                      </ul>
                      {createSyncLinks.length > 0 ? (
                        <div className="rounded-xl border border-border/50 bg-background/40 px-3 py-2">
                          <div className="text-[10px] font-medium text-muted-foreground/70">
                            飞书文档同步 · 共 {createSyncLinks.length} 个链接，
                            预计{' '}
                            {createSyncLinks.reduce((s, l) => s + totalFileCount(l), 0)} 个文件
                          </div>
                          <ul className="mt-2 space-y-2">
                            {createSyncLinks.map((link) => (
                              <li
                                key={link.link_id}
                                className="rounded-lg border border-border/40 bg-background/50 px-3 py-2"
                              >
                                <FeishuSyncFileList link={link} />
                                {link.sync_status === 'failed' ? (
                                  <div className="mt-1.5 flex flex-wrap items-center gap-2 border-t border-border/30 pt-2">
                                    <span className="text-[10px] text-red-500/80">{feishuErrorMessage(link.last_error)}</span>
                                    {createFeishuProjectId ? (
                                      <>
                                        <button
                                          type="button"
                                          disabled={createBusy}
                                          onClick={() => void handleCreateFeishuRetry(link.link_id)}
                                          className="text-[10px] text-blue-500/90 hover:underline disabled:opacity-40"
                                        >
                                          重试
                                        </button>
                                        <button
                                          type="button"
                                          disabled={createBusy}
                                          onClick={() => void handleCreateFeishuRemove(link.link_id)}
                                          className="text-[10px] text-red-500/80 hover:underline disabled:opacity-40"
                                        >
                                          移除
                                        </button>
                                      </>
                                    ) : null}
                                  </div>
                                ) : null}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 text-xs text-muted-foreground/60">
                          <Loader2 size={13} className="animate-spin" />
                          正在连接飞书…
                        </div>
                      )}
                    </div>
                  ) : (
                  <>
                  <div>
                    <div className="mb-2 text-xs font-medium text-muted-foreground/70">项目名</div>
                    <input
                      value={createName}
                      onChange={(e) => setCreateName(e.target.value)}
                      className="h-10 w-full rounded-xl border border-border/50 bg-background/60 px-4 text-sm text-foreground outline-none placeholder:text-muted-foreground/30 transition focus:border-border/70"
                      placeholder="例如：熔铸质量分析"
                      autoFocus
                      disabled={createBusy}
                    />
                  </div>

                  <div>
                    <ProjectCollaboratorAdd
                      label="添加成员"
                      tenantId={createTenantId}
                      disabled={createBusy}
                      existingMemberIds={createCollaboratorMemberIds}
                      onAdd={handleCreateAddCollaborator}
                    />
                    {createCollaborators.length > 0 ? (
                      <ul className="mt-3 max-h-36 space-y-0.5 overflow-y-auto rounded-xl border border-border/50 bg-background/40 p-1">
                        {createCollaborators.map((c) => (
                          <li
                            key={c.member_id}
                            className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="truncate font-medium text-foreground">
                                {c.display_name || c.account}
                              </div>
                              <div className="truncate text-[10px] text-muted-foreground/60">{c.account}</div>
                            </div>
                            <button
                              type="button"
                              disabled={createBusy}
                              onClick={() => handleCreateRemoveCollaborator(c.member_id)}
                              className="shrink-0 rounded-md p-1 text-red-400/55 transition hover:bg-red-500/10 hover:text-red-500/85 disabled:opacity-40 dark:text-red-400/50"
                              aria-label={`移除 ${c.display_name || c.account}`}
                            >
                              <UserMinus size={13} />
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>

                  <div>
                    <div className="mb-2 text-xs font-medium text-muted-foreground/70">飞书文档（可选）</div>
                    <div className="flex gap-2">
                      <input
                        value={createFeishuInput}
                        onChange={(e) => setCreateFeishuInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && !createBusy && !createFeishuAdding) {
                            e.preventDefault()
                            void handleCreateAddFeishuUrl()
                          }
                        }}
                        disabled={createBusy || createFeishuAdding}
                        placeholder="粘贴飞书链接，创建项目后自动同步"
                        className="h-10 min-w-0 flex-1 rounded-xl border border-border/50 bg-background/60 px-3 text-xs outline-none placeholder:text-muted-foreground/35 disabled:opacity-50"
                      />
                      <button
                        type="button"
                        disabled={createBusy || createFeishuAdding || !createFeishuInput.trim()}
                        onClick={() => void handleCreateAddFeishuUrl()}
                        className="shrink-0 rounded-xl border border-border/50 px-3 py-2 text-xs font-medium transition hover:bg-muted/50 disabled:opacity-40"
                      >
                        {createFeishuAdding ? (
                          <span className="inline-flex items-center gap-1">
                            <Loader2 size={12} className="animate-spin" />
                            解析中
                          </span>
                        ) : (
                          '添加'
                        )}
                      </button>
                    </div>
                    {createPendingFeishuUrls.length > 0 ? (
                      <ul className="mt-2 max-h-36 space-y-1 overflow-y-auto rounded-xl border border-border/50 bg-background/40 p-1">
                        {createPendingFeishuUrls.map((url) => {
                          const title = createPendingFeishuTitles[url]
                          return (
                            <li
                              key={url}
                              className="flex items-start gap-2 rounded-lg px-3 py-2 text-xs"
                            >
                              <div className="min-w-0 flex-1">
                                <div className="truncate font-medium text-foreground" title={title || url}>
                                  {title || '飞书文档'}
                                </div>
                                <div className="truncate text-[10px] text-muted-foreground/55" title={url}>
                                  {url}
                                </div>
                              </div>
                              <button
                                type="button"
                                disabled={createBusy}
                                onClick={() => handleCreateRemoveFeishuUrl(url)}
                                className="mt-0.5 shrink-0 text-red-400/70 hover:text-red-500 disabled:opacity-40"
                              >
                                <Trash2 size={12} />
                              </button>
                            </li>
                          )
                        })}
                      </ul>
                    ) : null}
                  </div>

                  <FileUploader
                    files={createFiles}
                    onFilesChange={setCreateFiles}
                    multiple
                    enableDirectoryPick
                    showFileList={false}
                    label="初始数据（可选）"
                    hint="拖拽 CSV/Excel/PDF 到这里，或点击选择（支持多文件/文件夹）"
                  />

                  <div className="border-t border-border/50 pt-4">
                    <button
                      type="button"
                      disabled={createBusy}
                      onClick={handleToggleCreateAdvanced}
                      className="flex w-full items-center justify-between gap-2 rounded-lg px-1 py-1.5 text-left text-xs font-medium text-muted-foreground/80 transition hover:text-foreground disabled:opacity-40"
                    >
                      <span>高级选项</span>
                      <ChevronDown
                        size={14}
                        className={`shrink-0 transition-transform ${createAdvancedOpen ? 'rotate-180' : ''}`}
                      />
                    </button>
                    {createAdvancedOpen ? (
                      <div className="mt-3 rounded-xl border border-border/50 bg-muted/20 px-4 py-3">
                        <div className="mb-2 text-xs font-medium text-muted-foreground/70">
                          Agent
                          <span className="text-[9px] font-normal text-muted-foreground/55">（选定后不可在界面更改）</span>
                        </div>
                        <FormSelect
                          value={createAgentType}
                          onChange={(next) => setCreateAgentType(next as ProjectAgentType)}
                          options={createAgentOptions}
                          disabled={createBusy}
                          menuZIndex={210}
                        />
                      </div>
                    ) : null}
                  </div>
                  </>
                  )}
                </div>

                <div className="flex flex-col gap-2 border-t border-border/50 px-5 py-4">
                  {createStep === 'form' && createFiles.length === 0 && createPendingFeishuUrls.length === 0 ? (
                    <p className="text-[10px] text-muted-foreground/60">
                      未上传文件时，首条消息使用首页输入框内容
                    </p>
                  ) : null}
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      disabled={createBusy}
                      onClick={handleCloseCreateDialog}
                      className="rounded-xl border border-border/50 bg-background/40 px-4 py-2 text-xs font-medium text-muted-foreground transition hover:bg-muted/60 hover:text-foreground disabled:opacity-40"
                    >
                      取消
                    </button>
                    {createStep === 'form' ? (
                    <button
                      type="button"
                      disabled={createBusy}
                      onClick={() => void confirmCreate()}
                      className="rounded-xl bg-foreground px-5 py-2 text-xs font-medium text-background transition hover:opacity-90 disabled:opacity-40"
                    >
                      {createBusy ? '创建中…' : '创建并进入'}
                    </button>
                    ) : createFeishuProjectId ? (
                    <button
                      type="button"
                      disabled={
                        createBusy ||
                        createSyncLinks.some((l) => l.sync_status === 'syncing' || l.sync_status === 'failed')
                      }
                      onClick={() => void handleCreateFeishuContinue()}
                      className="rounded-xl bg-foreground px-5 py-2 text-xs font-medium text-background transition hover:opacity-90 disabled:opacity-40"
                    >
                      {createBusy ? '处理中…' : '继续进入'}
                    </button>
                    ) : (
                    <button
                      type="button"
                      disabled
                      className="rounded-xl bg-foreground px-5 py-2 text-xs font-medium text-background opacity-60"
                    >
                      同步中…
                    </button>
                    )}
                  </div>
                </div>
              </motion.div>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </motion.div>
  )
}
