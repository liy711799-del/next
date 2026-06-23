import React from 'react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'

import { api, establishSessionUser, setAuthToken } from '@/api/client'
import { LEGACY_REQUIRED_PROTOCOL, PROJECT_AGENT_OPTIONS } from '@/constants/agent'
import { HomePage } from '@/pages/HomePage'
import { AuthProvider } from '@/store/auth'
import { filterLLMProfilesByProtocol } from '@/utils/llmProfiles'

const mockNavigate = vi.fn()

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>()
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  }
})

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    establishSessionUser: vi.fn(),
    api: {
      ...actual.api,
      listProjects: vi.fn(),
      listLLMProfiles: vi.fn(),
      createProject: vi.fn(),
      patchProjectConfig: vi.fn(),
      createRun: vi.fn(),
      addProjectMember: vi.fn(),
      uploadFiles: vi.fn(),
    },
  }
})

vi.mock('@/context/ThemeContext', () => ({
  useTheme: () => ({ isDark: true, toggleTheme: vi.fn() }),
}))

const testUser = {
  id: 'u1',
  username: 'tester',
  is_admin: false,
  is_active: true,
  tenant_id: 'tenant-1',
}

function renderHomePage() {
  setAuthToken('test-token')
  localStorage.setItem('atoms:project_id:u1', 'proj-existing')
  return render(
    React.createElement(
      AuthProvider,
      null,
      React.createElement(MemoryRouter, null, React.createElement(HomePage)),
    ),
  )
}

describe('HomePage Phase 4 BDD', () => {
  beforeEach(() => {
    mockNavigate.mockReset()
    localStorage.clear()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }))
    vi.mocked(establishSessionUser).mockResolvedValue(testUser)
    vi.mocked(api.listProjects).mockResolvedValue([
      { project_id: 'proj-existing', name: 'Existing', created_at: '2026-01-01T00:00:00Z' },
    ])
    vi.mocked(api.listLLMProfiles).mockResolvedValue([
      {
        id: 'openai-1',
        label: 'GPT',
        base_url: 'https://api.openai.com',
        model: 'gpt-4',
        temperature: 0.7,
        protocol: 'openai',
      },
      {
        id: 'anthropic-1',
        label: 'Claude',
        base_url: 'https://api.anthropic.com',
        model: 'claude-3',
        temperature: 0.7,
        protocol: 'anthropic',
      },
    ])
    vi.mocked(api.createProject).mockResolvedValue({ project_id: 'proj-new' })
    vi.mocked(api.patchProjectConfig).mockResolvedValue({
      project_id: 'proj-new',
      agent_type: 'atoms-next-legacy',
      configured: true,
    })
    vi.mocked(api.createRun).mockResolvedValue({ run_id: 'run-new' })
  })

  describe('场景：Agent 选项迁移（§4.4）', () => {
    it('Given 迁移完成 When 读取 Agent 常量 Then 默认首项为 atoms-next-legacy', () => {
      expect(PROJECT_AGENT_OPTIONS[0]?.value).toBe('atoms-next-legacy')
    })

    it('Given 迁移完成 When 读取 Agent 常量 Then 不包含 atoms-next', () => {
      const values = PROJECT_AGENT_OPTIONS.map((o) => o.value)
      expect(values).not.toContain('atoms-next')
      expect(values).toContain('atoms-next-legacy')
      expect(values).toContain('codex')
      expect(values).not.toContain('claude-code')
      expect(values).not.toContain('opencode')
    })
  })

  describe('场景：模型下拉 required_protocol 过滤（§4.4 P3）', () => {
    it('Given legacy Agent When 过滤 profile 列表 Then 仅保留 openai 协议', () => {
      const all = [
        { id: 'a', label: 'A', protocol: 'openai' },
        { id: 'b', label: 'B', protocol: 'anthropic' },
        { id: 'c', label: 'C' },
      ]
      const filtered = filterLLMProfilesByProtocol(all, LEGACY_REQUIRED_PROTOCOL)
      expect(filtered.map((p) => p.id)).toEqual(['a', 'c'])
    })

    it('Given 仅有 anthropic profile When 首页检测模型配置 Then 提示未配置', async () => {
      vi.mocked(api.listLLMProfiles).mockResolvedValue([
        {
          id: 'anthropic-1',
          label: 'Claude',
          base_url: 'https://api.anthropic.com',
          model: 'claude-3',
          temperature: 0.7,
          protocol: 'anthropic',
        },
      ])
      renderHomePage()
      await waitFor(() => {
        expect(screen.getByText(/还未配置 openai 协议模型/)).toBeInTheDocument()
      })
    })
  })

  describe('场景：创建项目写 adapter config（§4.4）', () => {
    it('Given 用户新建项目 When 确认创建 Then 调用 patchProjectConfig(atoms-next-legacy)', async () => {
      const user = userEvent.setup()
      renderHomePage()

      await waitFor(() => {
        expect(screen.getByText('Existing')).toBeInTheDocument()
      })

      await user.click(screen.getByRole('button', { name: 'Existing' }))
      await user.click(screen.getByRole('button', { name: '新建项目' }))

      const createBtn = await screen.findByRole('button', { name: '创建并进入' })
      await user.click(createBtn)

      await waitFor(() => {
        expect(api.createProject).toHaveBeenCalled()
        expect(api.patchProjectConfig).toHaveBeenCalledWith('proj-new', 'atoms-next-legacy')
      })
    })
  })

  describe('场景：移除 ManageProfilesModal（§4.2）', () => {
    it('Given 未配置模型 When 渲染首页 Then 不展示 profile 管理弹窗入口', async () => {
      vi.mocked(api.listLLMProfiles).mockResolvedValue([])
      renderHomePage()
      await waitFor(() => {
        expect(screen.getByText(/还未配置 openai 协议模型/)).toBeInTheDocument()
      })
      expect(screen.queryByText('去配置')).not.toBeInTheDocument()
      expect(screen.queryByText('管理模型')).not.toBeInTheDocument()
    })
  })
})
