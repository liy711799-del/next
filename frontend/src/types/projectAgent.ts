/** 项目级 Agent 类型（创建时选定，生命周期内不可在界面更改） */
export type ProjectAgentType = 'atoms-next-legacy' | 'codex'

/** Agent 选项展示项 */
export interface ProjectAgentOption {
  value: ProjectAgentType
  label: string
  desc: string
}
