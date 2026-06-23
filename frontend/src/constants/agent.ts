import type { ProjectAgentOption } from '@/types/projectAgent'

/** 新建项目高级选项中的 Agent 可选项 */
export const PROJECT_AGENT_OPTIONS: readonly ProjectAgentOption[] = [
  {
    value: 'atoms-next-legacy',
    label: '自研 Agent',
    desc: '自研模式，为适配项目交付流程打造',
  },
  {
    value: 'codex',
    label: 'codex',
    desc: '可使用gpt 5.5模型',
  },
] as const

/** legacy 自研 Agent 仅支持 openai 协议 profile */
export const LEGACY_REQUIRED_PROTOCOL = 'openai' as const
