/** Standard workspace second-level folders → concise Chinese UI labels (path-keyed). */
export const WORKSPACE_FOLDER_DISPLAY_ZH: Record<string, string> = {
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

function normalizeFolderLookupPath(path: string): string {
  const trimmed = path.trim().replace(/\/+$/, '') || '/'
  const abs = trimmed.startsWith('/') ? trimmed : `/${trimmed}`
  return abs.toLowerCase()
}

/** UI display name for a workspace folder; falls back to basename when unmapped. */
export function getWorkspaceFolderDisplayName(path: string, basename: string): string {
  const key = normalizeFolderLookupPath(path)
  return WORKSPACE_FOLDER_DISPLAY_ZH[key] ?? basename
}
