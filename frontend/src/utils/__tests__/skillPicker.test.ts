import { describe, expect, it } from 'vitest'

import {
  extractSkillPickerSummary,
  formatSkillZhLabel,
  parseSkillFrontmatter,
} from '@/utils/skillPicker'

describe('formatSkillZhLabel', () => {
  it('returns Chinese name only without english id', () => {
    expect(formatSkillZhLabel('data-analysis')).toBe('工业数据分析')
  })

  it('returns chart-diagram-qa Chinese label', () => {
    expect(formatSkillZhLabel('chart-diagram-qa')).toBe('图表视觉验收')
  })

  it('falls back to canonical id when no zh label', () => {
    expect(formatSkillZhLabel('unknown-skill')).toBe('unknown-skill')
  })
})

describe('parseSkillFrontmatter', () => {
  it('parses multiline pipe description', () => {
    const text = `---
name: data-analysis
description: |
  【工业数据·深度分析】工艺还原、物理关联、领域知识提取与质量审计。适用：已了解数据结构后。
version: 3.0
---

# Title
`
    const { description } = parseSkillFrontmatter(text)
    expect(description).toContain('【工业数据·深度分析】')
    expect(description).toContain('工艺还原')
  })

  it('parses single-line description', () => {
    const text = `---
name: training
description: 机器学习/深度学习全流程编排器。按顺序调用 9 个模块化 Skill。
---
`
    const { description } = parseSkillFrontmatter(text)
    expect(description).toBe('机器学习/深度学习全流程编排器。按顺序调用 9 个模块化 Skill。')
  })

  it('returns empty description when frontmatter is missing', () => {
    expect(parseSkillFrontmatter('# No frontmatter')).toEqual({ description: '' })
  })
})

describe('extractSkillPickerSummary', () => {
  it('extracts one-liner after 【】 tag before 适用：', () => {
    const desc =
      '【工业数据·深度分析】工艺还原、物理关联、领域知识提取与质量审计。适用：已了解数据结构后的工业级深度分析。不适用：首次拿到未知数据文件。'
    expect(extractSkillPickerSummary(desc)).toBe('工艺还原、物理关联、领域知识提取与质量审计')
  })

  it('extracts first sentence when no bracket tag', () => {
    const desc = '机器学习/深度学习全流程编排器。按顺序调用 9 个模块化 Skill。'
    expect(extractSkillPickerSummary(desc)).toBe('机器学习/深度学习全流程编排器')
  })

  it('truncates long text as fallback', () => {
    const desc = '这是一段没有任何标点符号的非常长的描述文字用于测试兜底截断逻辑是否正常工作'
    const result = extractSkillPickerSummary(desc)
    expect(result.length).toBeLessThanOrEqual(37)
    expect(result.endsWith('…')).toBe(true)
  })

  it('returns empty string for empty input', () => {
    expect(extractSkillPickerSummary('')).toBe('')
  })
})
