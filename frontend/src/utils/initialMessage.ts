export function resolveInitialMessageAfterCreate(
  fileCount: number,
  homeInput: string,
  feishuFileCount = 0,
  feishuLinkCount = 0,
): string | null {
  if (fileCount > 0 || feishuFileCount > 0) {
    const parts: string[] = []
    if (fileCount > 0) parts.push(`${fileCount} 个文件到 /input/raw`)
    if (feishuFileCount > 0) {
      parts.push(`${feishuFileCount} 个文件到 /input/feishu（来自 ${feishuLinkCount} 个飞书链接）`)
    }
    return `我已上传 ${parts.join('，')}，请你先列出目录并确认文件可读，然后告诉我接下来建议怎么分析。`
  }
  const trimmed = homeInput.trim()
  return trimmed || null
}
