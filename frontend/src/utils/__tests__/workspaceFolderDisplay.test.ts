import { describe, expect, it } from 'vitest'

import {
  WORKSPACE_FOLDER_DISPLAY_ZH,
  getWorkspaceFolderDisplayName,
} from '@/utils/workspaceFolderDisplay'

describe('WORKSPACE_FOLDER_DISPLAY_ZH', () => {
  it('has 20 unique Chinese labels', () => {
    const values = Object.values(WORKSPACE_FOLDER_DISPLAY_ZH)
    expect(values).toHaveLength(20)
    expect(new Set(values).size).toBe(20)
  })

  it('maps all standard lab and products second-level paths', () => {
    const expected: Record<string, string> = {
      '/lab/knowledge': '知识',
      '/lab/scripts': '脚本',
      '/lab/data': '过程数据',
      '/lab/extracted': '初步抽取',
      '/lab/simulations': '仿真',
      '/lab/guides': '过程指南',
      '/lab/diagrams': '图表',
      '/lab/reports': '过程笔记',
      '/lab/experiments': '实验记录',
      '/lab/workflows': '工作流',
      '/products/reports': '交付报告',
      '/products/data': '数据集',
      '/products/entities': '实体',
      '/products/tools': '工具',
      '/products/models': '模型',
      '/products/configs': '配置',
      '/products/dag': '流程图',
      '/products/guides': '交付指南',
      '/products/experiments': '实验计划',
      '/products/extracted': '要素抽取',
    }
    expect(WORKSPACE_FOLDER_DISPLAY_ZH).toEqual(expected)
  })
})

describe('getWorkspaceFolderDisplayName', () => {
  it('resolves ambiguous basenames by full path', () => {
    expect(getWorkspaceFolderDisplayName('/lab/data', 'data')).toBe('过程数据')
    expect(getWorkspaceFolderDisplayName('/products/data', 'data')).toBe('数据集')
    expect(getWorkspaceFolderDisplayName('/lab/guides', 'guides')).toBe('过程指南')
    expect(getWorkspaceFolderDisplayName('/products/guides', 'guides')).toBe('交付指南')
    expect(getWorkspaceFolderDisplayName('/lab/reports', 'reports')).toBe('过程笔记')
    expect(getWorkspaceFolderDisplayName('/products/reports', 'reports')).toBe('交付报告')
    expect(getWorkspaceFolderDisplayName('/lab/experiments', 'experiments')).toBe('实验记录')
    expect(getWorkspaceFolderDisplayName('/products/experiments', 'experiments')).toBe('实验计划')
    expect(getWorkspaceFolderDisplayName('/lab/extracted', 'extracted')).toBe('初步抽取')
    expect(getWorkspaceFolderDisplayName('/products/extracted', 'extracted')).toBe('要素抽取')
  })

  it('normalizes path casing and trailing slashes', () => {
    expect(getWorkspaceFolderDisplayName('/LAB/scripts/', 'scripts')).toBe('脚本')
    expect(getWorkspaceFolderDisplayName('lab/diagrams', 'diagrams')).toBe('图表')
  })

  it('falls back to basename for unmapped folders', () => {
    expect(getWorkspaceFolderDisplayName('/lab/scripts/exp_001', 'exp_001')).toBe('exp_001')
    expect(getWorkspaceFolderDisplayName('/input/raw/订单', '订单')).toBe('订单')
    expect(getWorkspaceFolderDisplayName('/custom-folder', 'custom-folder')).toBe('custom-folder')
  })
})
