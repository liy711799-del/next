import { MENTION_STOP_CHARS } from '@/utils/workspaceMentions'

/**
 * 从输入框当前文本 + 光标位置推导 @mention 触发状态。纯逻辑，零 UI，便于单测。
 *
 * 规则（与原 ChatPage 内联逻辑等价）：
 * - 组字中（IME composing）一律关闭 picker。
 * - 光标前最近的 `@` 必须位于行首，或紧跟空格 / 换行，才算合法触发。
 * - query = 该 `@` 到光标之间的文本；含 MENTION_STOP_CHARS 时关闭（与 tokenize 对齐）。
 */
export interface MentionSync {
  open: boolean
  query: string
  cursorPos: number
}

export function syncMentionFromInput(val: string, cursorPos: number, isComposing: boolean): MentionSync {
  if (isComposing) return { open: false, query: '', cursorPos }

  const before = val.slice(0, cursorPos)
  const lastAt = before.lastIndexOf('@')
  const validAnchor = lastAt >= 0 && (lastAt === 0 || before[lastAt - 1] === ' ' || before[lastAt - 1] === '\n')

  if (validAnchor) {
    const query = before.slice(lastAt + 1)
    for (const ch of query) {
      if (MENTION_STOP_CHARS.has(ch)) return { open: false, query: '', cursorPos }
    }
    return { open: true, query, cursorPos }
  }
  return { open: false, query: '', cursorPos }
}
