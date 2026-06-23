/**
 * Live Trace 滚底逻辑，镜像 ChatPage 的 tail-lock 范式（见 chatScroll.ts）。
 * 复用 isNearScrollEnd / TAIL_LOCK_THRESHOLD_PX 统一阈值。
 */
import type { ToolCallEvidence } from '@/components/CrystalTrace'

export { isNearScrollEnd, TAIL_LOCK_THRESHOLD_PX } from '@/utils/chatScroll'

/**
 * 滚到容器底部。instant（smooth=false）时用 rAF + 100ms 重试，覆盖
 * 首帧 scrollHeight 尚未稳定 / 异步布局（Markdown、KaTeX）的场景——与
 * ChatPage scrollToBottom 同范式。
 */
export function scrollTraceToEnd(container: HTMLElement | null, smooth = true): void {
  if (!container) return
  const doScroll = () => {
    container.scrollTo({ top: container.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  }
  doScroll()
  if (!smooth) {
    requestAnimationFrame(doScroll)
    window.setTimeout(doScroll, 100)
  }
}

/**
 * 内容指纹：流式 log/streamingArgs/stderr 增高时变化，作为滚底 effect 的 dep。
 * 这是修复「仅依赖 evidences.length、流式增高不跟随」的关键——总长度变化即触发跟随。
 * 聚合全部 evidence 以兼容并行批次（多个 running tool 同时产出）。
 */
export function traceContentFingerprint(evidences: ToolCallEvidence[]): string {
  let total = 0
  for (const e of evidences) {
    total += (e.log?.length || 0) + (e.streamingArgs?.length || 0) + (e.stderr?.length || 0)
  }
  const last = evidences[evidences.length - 1]
  return `${evidences.length}:${total}:${last?.status || ''}`
}
