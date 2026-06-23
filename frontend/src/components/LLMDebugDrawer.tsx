import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { X, ChevronRight, ChevronDown, Copy, Terminal, Cpu, Clock, Hash, MessageSquare, Loader2 } from 'lucide-react'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism'

function truncateText(text: string, limit: number) {
  if (text.length <= limit) return text
  return `${text.slice(0, limit)}...`
}

function sanitizeImageUrl(url: string) {
  if (!url) return url
  if (url.startsWith('data:')) {
    return `${url.slice(0, 60)}...[truncated:${url.length}]`
  }
  return url
}

function sanitizeMessageContent(content: any) {
  if (typeof content === 'string') {
    return truncateText(content, 2000)
  }
  if (Array.isArray(content)) {
    return content.map((item) => {
      if (item?.type === 'image_url' && item?.image_url?.url) {
        return {
          ...item,
          image_url: {
            ...item.image_url,
            url: sanitizeImageUrl(item.image_url.url),
          },
        }
      }
      if (item?.type === 'text' && typeof item.text === 'string') {
        return { ...item, text: truncateText(item.text, 2000) }
      }
      return item
    })
  }
  return content
}

function sanitizePayloadForDisplay(payload: any) {
  const messages = payload?.request?.messages || []
  const safeMessages = messages.map((m: any) => ({
    ...m,
    content: sanitizeMessageContent(m.content),
  }))
  return {
    ...payload,
    request: {
      ...payload.request,
      messages: safeMessages,
    },
  }
}

function extractPromptFromMessages(messages: any[]) {
  const lastUserMsg = [...messages].reverse().find((m: any) => m.role === 'user')
  if (!lastUserMsg || !lastUserMsg.content) return ''
  const content = lastUserMsg.content
  if (Array.isArray(content)) {
    const textItem = content.find((c: any) => c?.type === 'text' && typeof c.text === 'string')
    return textItem?.text || ''
  }
  return typeof content === 'string' ? content : ''
}

export interface LLMInteractionEvent {
  seq: number
  kind: 'llm_interaction'
  payload: {
    interaction_id: string
    assistant_message_id?: string
    step_index: number
    profile: {
      id: string
      model: string
      temperature?: number
      max_tokens?: number
    }
    request: {
      messages: any[]
      tools: any[] | null
      call_kind: string
    }
    response: {
      content?: string
      tool_calls?: any[]
      usage?: {
        prompt_tokens?: number
        completion_tokens?: number
        total_tokens?: number
      }
      raw?: any
    }
    stats: {
      request_bytes_est: number
      response_bytes_est: number
      tokens_est?: {
        input_total: number
        input_by_role: Record<string, number>
        input_by_type: Record<string, number>
        output_total: number
        output_by_kind: Record<string, number>
      }
      compact_config_snapshot?: {
        trigger_tokens: number
        target_tokens: number
        keep_max_tokens: number
      }
    }
    compact_signal?: {
      is_compaction_call: boolean
      reason?: string
    }
  }
  created_at: string
  created_at_ms?: number
}

interface LLMDebugPanelProps {
  interactions: LLMInteractionEvent[]
  loading?: boolean
  variant?: 'embedded' | 'drawer'
  onClose?: () => void
}

interface LLMDebugDrawerProps {
  isOpen: boolean
  onClose: () => void
  interactions: LLMInteractionEvent[]
  loading?: boolean
}

function TrendChart({ interactions }: { interactions: LLMInteractionEvent[] }) {
  const data = [...interactions].sort((a, b) => a.seq - b.seq)
  if (data.length < 2) return null

  const width = 540
  const height = 120
  const padding = 30
  
  const inputValues = data.map(d => (d.payload.stats.tokens_est?.input_total ?? 0))
  const outputValues = data.map(d => (d.payload.stats.tokens_est?.output_total ?? 0))
  const totalValues = data.map((_, i) => inputValues[i] + outputValues[i])

  const totalMax = Math.max(...totalValues, 1000)
  const triggerMax = Math.max(
    ...data.map(d => (d.payload.stats.compact_config_snapshot?.trigger_tokens ?? 0)),
    0,
  )
  // Use total tokens as main scale so "large completion" is visible.
  const thresholdOutlier = triggerMax > totalMax * 3
  const maxTokens = (thresholdOutlier ? totalMax : Math.max(totalMax, triggerMax, 1000)) * 1.1

  const xScale = (i: number) => padding + (i / (data.length - 1)) * (width - 2 * padding)
  const yScale = (t: number) => height - padding - (t / maxTokens) * (height - 2 * padding)

  // Trigger line (constant or step-wise)
  const triggerPoints = data
    .map((row, i) => `${xScale(i)},${yScale(Math.min(row.payload.stats.compact_config_snapshot?.trigger_tokens ?? 0, maxTokens))}`)
    .join(' ')
  
  const inputPoints = data
    .map((_, i) => `${xScale(i)},${yScale(inputValues[i])}`)
    .join(' ')

  // Usage line
  const totalPoints = data
    .map((_, i) => `${xScale(i)},${yScale(totalValues[i])}`)
    .join(' ')

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-[10px] font-medium text-slate-400 dark:text-slate-500 px-1">
        <span className="flex items-center gap-1.5">
          <div className="w-2 h-0.5 bg-indigo-500" /> Input Tokens
        </span>
        <span className="flex items-center gap-1.5">
          <div className="w-2 h-0.5 bg-emerald-500" /> Total Tokens
        </span>
        <span className="flex items-center gap-1.5">
          <div className="w-2 h-0.5 bg-rose-400 border-t border-dashed" /> Threshold
        </span>
      </div>
      
      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} className="overflow-visible">
        {/* Grid lines (horizontal) */}
        {[0, 0.5, 1].map(p => {
          const val = maxTokens * p
          const y = yScale(val)
          return (
            <g key={p}>
              <line x1={padding} y1={y} x2={width - padding} y2={y} stroke="currentColor" className="text-slate-100 dark:text-slate-800" strokeWidth="1" strokeDasharray="4 4" />
              <text x={padding - 5} y={y + 3} textAnchor="end" className="fill-slate-300 dark:fill-slate-600 font-mono text-[8px]">
                {(val / 1000).toFixed(0)}k
              </text>
            </g>
          )
        })}

        {/* Trigger line */}
        <polyline
          points={triggerPoints}
          fill="none"
          stroke="currentColor"
          className="text-rose-400/50 dark:text-rose-900/50"
          strokeWidth="1.5"
          strokeDasharray="4 4"
        />

        {/* Total area */}
        <path
          d={`M ${padding},${height - padding} ${data.map((_, i) => `L ${xScale(i)},${yScale(totalValues[i])}`).join(' ')} L ${width - padding},${height - padding} Z`}
          fill="url(#usageGradient)"
          className="opacity-20"
        />
        <defs>
          <linearGradient id="usageGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#6366f1" />
            <stop offset="100%" stopColor="#6366f1" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Input line */}
        <polyline
          points={inputPoints}
          fill="none"
          stroke="#6366f1aa"
          strokeWidth="1.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {/* Total line */}
        <polyline
          points={totalPoints}
          fill="none"
          stroke="#10b981"
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {/* Markers (Compaction) */}
        {data.map((d, i) => {
          if (!d.payload.compact_signal?.is_compaction_call) return null
          return (
            <circle
              key={i}
              cx={xScale(i)}
              cy={yScale(d.payload.stats.tokens_est?.input_total ?? 0)}
              r="4"
              className="fill-purple-500 stroke-white dark:stroke-slate-900"
              strokeWidth="2"
            />
          )
        })}
      </svg>
      {thresholdOutlier ? (
        <div className="text-[9px] text-rose-400/80 dark:text-rose-500/80 px-1">
          Threshold ({triggerMax.toLocaleString()}) is off-scale; chart is auto-zoomed to current usage range.
        </div>
      ) : null}
    </div>
  )
}

export function LLMDebugPanel({ interactions, loading = false, variant = 'embedded', onClose }: LLMDebugPanelProps) {
  const [expandedSeq, setExpandedSeq] = useState<number | null>(null)
  const embedded = variant === 'embedded'
  const sortedInteractions = [...interactions].sort((a, b) => b.seq - a.seq)

  const handleCopy = (text: string) => {
    navigator.clipboard.writeText(text).catch(console.error)
  }

  return (
    <div className={`flex h-full min-h-0 flex-col ${embedded ? 'bg-transparent' : 'bg-white dark:bg-slate-900'}`}>
      <div className={`flex shrink-0 items-center justify-between border-b border-slate-200/70 dark:border-slate-800/70 ${
        embedded ? 'px-3 py-2' : 'px-6 py-4 bg-slate-50/50 dark:bg-slate-900/50'
      }`}>
        <div className="flex min-w-0 items-center gap-2">
          <Terminal className={`shrink-0 text-indigo-500 ${embedded ? 'h-4 w-4' : 'h-5 w-5'}`} />
          <h2 className={`truncate font-semibold text-slate-900 dark:text-slate-100 ${embedded ? 'text-xs' : 'text-lg'}`}>
            LLM Debug
          </h2>
          <span className={`shrink-0 rounded-full bg-indigo-100 px-2 py-0.5 font-medium text-indigo-600 dark:bg-indigo-900/30 dark:text-indigo-400 ${
            embedded ? 'text-[10px]' : 'text-xs'
          }`}>
            {interactions.length}
          </span>
        </div>
        {!embedded && onClose ? (
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-200 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        ) : null}
      </div>

      {interactions.length > 0 && (
        <div className={`shrink-0 border-b border-slate-100 dark:border-slate-800 ${embedded ? 'px-3 py-3' : 'px-6 py-4'}`}>
          <TrendChart interactions={interactions} />
        </div>
      )}

      <div className={`min-h-0 flex-1 overflow-y-auto overflow-x-hidden space-y-3 custom-scrollbar ${embedded ? 'p-2' : 'p-4'}`}>
        {loading ? (
          <div className="flex flex-col items-center justify-center py-16 text-slate-400 dark:text-slate-500">
            <Loader2 className="mb-3 h-8 w-8 animate-spin text-indigo-500/70" />
            <p className="text-xs">加载 LLM 交互记录…</p>
          </div>
        ) : sortedInteractions.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-16 text-slate-400 dark:text-slate-500">
            <Cpu className="mb-4 h-10 w-10 opacity-20" />
            <p className="text-xs">暂无 LLM 交互记录</p>
          </div>
        ) : (
          sortedInteractions.map((item) => (
            <InteractionItem
              key={item.seq}
              item={item}
              isExpanded={expandedSeq === item.seq}
              onToggle={() => setExpandedSeq(expandedSeq === item.seq ? null : item.seq)}
              onCopy={handleCopy}
            />
          ))
        )}
      </div>
    </div>
  )
}

export function LLMDebugDrawer({ isOpen, onClose, interactions, loading = false }: LLMDebugDrawerProps) {
  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-[100] bg-black/40 backdrop-blur-sm"
          />
          <motion.div
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            className="fixed top-0 right-0 z-[101] flex h-full w-[600px] max-w-[90vw] flex-col border-l border-slate-200 shadow-2xl dark:border-slate-800"
          >
            <LLMDebugPanel interactions={interactions} loading={loading} variant="drawer" onClose={onClose} />
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}

function TokenBar({ 
  label, 
  data, 
  colors 
}: { 
  label: string, 
  data: Record<string, number>, 
  colors: Record<string, string> 
}) {
  const total = Object.values(data).reduce((a, b) => a + b, 0)
  if (total === 0) return null

  const entries = Object.entries(data).sort((a, b) => b[1] - a[1])

  return (
    <div className="space-y-1.5">
      <div className="flex justify-between items-center text-[10px] font-mono">
        <span className="text-slate-500 dark:text-slate-400">{label}</span>
        <span className="text-slate-400">{total.toLocaleString()} tokens</span>
      </div>
      <div className="h-2 w-full flex rounded-full overflow-hidden bg-slate-100 dark:bg-slate-900 shadow-inner">
        {entries.map(([key, val]) => (
          <motion.div
            key={key}
            initial={{ width: 0 }}
            animate={{ width: `${(val / total) * 100}%` }}
            className={colors[key] || 'bg-slate-300'}
            title={`${key}: ${val.toLocaleString()} (${((val / total) * 100).toFixed(1)}%)`}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 mt-1">
        {entries.map(([key, val]) => (
          <div key={key} className="flex items-center gap-1.5 text-[9px] font-medium text-slate-500 dark:text-slate-400">
            <div className={`w-1.5 h-1.5 rounded-full ${colors[key] || 'bg-slate-300'}`} />
            <span className="capitalize">{key}</span>
            <span className="font-mono text-[8px] opacity-70">{((val / total) * 100).toFixed(0)}%</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function getInteractionSummary(payload: any) {
  // 1. If it's a Compaction call
  if (payload.compact_signal?.is_compaction_call) {
    return { 
      title: 'Context Compaction', 
      detail: payload.compact_signal.reason || 'Token limit reached' 
    }
  }

  // 2. AnalyzeImage (vision)
  if (payload.request?.call_kind === 'analyze_image') {
    const prompt = extractPromptFromMessages(payload.request?.messages || [])
    return {
      title: `AnalyzeImage: ${truncateText(prompt || 'Image request', 120)}`,
      detail: 'Vision request',
    }
  }

  // 2. If it has Tool Calls (LLM is taking action)
  const toolCalls = payload.response?.tool_calls
  if (toolCalls && toolCalls.length > 0) {
    const names = toolCalls.map((tc: any) => tc.name).join(', ')
    return { 
      title: `Action: ${names}`, 
      detail: toolCalls.length > 1 ? `${toolCalls.length} tools called` : 'LLM is calling a tool' 
    }
  }

  // 3. Extract User Query (Look for the last user message)
  const messages = payload.request?.messages || []
  const lastUserMsg = [...messages].reverse().find((m: any) => m.role === 'user')
  if (lastUserMsg && lastUserMsg.content) {
    const content = typeof lastUserMsg.content === 'string' 
      ? lastUserMsg.content 
      : JSON.stringify(lastUserMsg.content)
    return { 
      title: `Query: ${content.slice(0, 120)}${content.length > 120 ? '...' : ''}`, 
      detail: 'Initial request' 
    }
  }

  // 4. Extract Final Answer (If no tools and has content)
  const responseContent = payload.response?.content
  if (responseContent) {
    return { 
      title: `Final Answer: ${responseContent.slice(0, 120)}${responseContent.length > 120 ? '...' : ''}`, 
      detail: 'LLM generated final response' 
    }
  }

  // Fallback
  return { 
    title: payload.request?.call_kind === 'structured_json' ? 'Structured Task' : 'Chat Interaction', 
    detail: payload.request?.call_kind 
  }
}

function InteractionItem({ 
  item, 
  isExpanded, 
  onToggle, 
  onCopy 
}: { 
  item: LLMInteractionEvent, 
  isExpanded: boolean, 
  onToggle: () => void,
  onCopy: (text: string) => void
}) {
  const { payload } = item
  const displayPayload = sanitizePayloadForDisplay(payload)
  
  const summary = getInteractionSummary(displayPayload)
  
  const getTimeStr = () => {
    // 1. Prefer precise ms timestamp
    if (item.created_at_ms) {
      return new Date(item.created_at_ms).toLocaleTimeString([], { 
        hour: '2-digit', 
        minute: '2-digit', 
        second: '2-digit',
        hour12: false 
      })
    }
    // 2. Fallback to ISO string (now with 'Z' suffix from backend)
    if (item.created_at) {
      const d = new Date(item.created_at)
      if (!isNaN(d.getTime())) {
        return d.toLocaleTimeString([], { 
          hour: '2-digit', 
          minute: '2-digit', 
          second: '2-digit',
          hour12: false 
        })
      }
    }
    // 3. Last resort
    return `#${item.seq}`
  }
  
  const tokens = payload.stats.tokens_est
  const inputTokens = tokens?.input_total ?? 0
  const outputTokens = tokens?.output_total ?? 0
  const totalTokens = inputTokens + outputTokens
  
  const trigger = payload.stats.compact_config_snapshot?.trigger_tokens ?? 0
  const ratio = trigger > 0 ? Math.min(100, (inputTokens / trigger) * 100) : 0
  
  const isCompaction = payload.compact_signal?.is_compaction_call
  const msgCount = payload.request.messages.length
  
  return (
    <div className={`border rounded-xl transition-all overflow-hidden ${
      isExpanded 
        ? 'border-indigo-300 dark:border-indigo-700 bg-white dark:bg-slate-800 shadow-md' 
        : isCompaction
          ? 'border-purple-200 dark:border-purple-900/50 bg-purple-50/30 dark:bg-purple-900/10 hover:bg-purple-50/50'
          : 'border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/50 hover:bg-white dark:hover:bg-slate-800'
    }`}>
      {/* Summary Line */}
      <div 
        onClick={onToggle}
        className="flex flex-col cursor-pointer select-none"
      >
        <div className="flex items-start gap-3 px-4 py-3">
          <div className="flex-shrink-0 mt-1">
            {isExpanded ? <ChevronDown className="w-4 h-4 text-indigo-500" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
          </div>
          
          <div className="flex-shrink-0 flex flex-col items-center gap-1 min-w-[60px] mt-0.5">
            <span className="text-[10px] font-mono text-slate-400 dark:text-slate-500">#{item.seq}</span>
            <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded uppercase leading-tight ${
              isCompaction 
                ? 'bg-purple-100 dark:bg-purple-900/40 text-purple-600 dark:text-purple-400 border border-purple-200 dark:border-purple-800'
                : 'bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300'
            }`}>
              {isCompaction ? 'COMPACT' : payload.request.call_kind.split('_')[0]}
            </span>
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-4 mb-1.5">
              <div className="flex-1 min-w-0">
                <h4 className={`text-sm font-bold truncate ${
                  isCompaction ? 'text-purple-700 dark:text-purple-300' : 'text-slate-800 dark:text-slate-100'
                }`}>
                  {summary.title}
                </h4>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 line-clamp-1 opacity-80 mt-0.5">
                  {summary.detail}
                </p>
              </div>
              
              <div className="flex-shrink-0 text-right">
                <div className="flex items-center justify-end gap-1.5 text-[11px] font-mono">
                  <span className="text-[9px] text-slate-400">IN</span>
                  <span className="text-indigo-600 dark:text-indigo-400 font-bold" title="Input Tokens">
                    {inputTokens.toLocaleString()}
                  </span>
                  <span className="text-slate-300 dark:text-slate-700">/</span>
                  <span className="text-[9px] text-slate-400">OUT</span>
                  <span className="text-emerald-600 dark:text-emerald-400 font-bold" title="Output Tokens">
                    {outputTokens.toLocaleString()}
                  </span>
                </div>
                <div className="text-[9px] text-slate-400 dark:text-slate-500 font-mono mt-0.5 opacity-70">
                  Σ {(totalTokens / 1000).toFixed(1)}k
                </div>
              </div>
            </div>

            <div className="flex items-center gap-1.5 flex-wrap text-[10px] text-slate-400 dark:text-slate-500 font-medium">
              <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200/50 dark:border-slate-700/50">
                <Cpu className="w-3 h-3 opacity-60" />
                <span className="opacity-90">{payload.profile.model}</span>
              </div>
              
              <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200/50 dark:border-slate-700/50">
                <MessageSquare className="w-3 h-3 opacity-60" />
                <span>{msgCount} msgs</span>
              </div>
              
              {payload.step_index > 0 && (
                <div className="flex items-center gap-1 bg-amber-50 dark:bg-amber-900/20 text-amber-600 dark:text-amber-400 px-1.5 py-0.5 rounded border border-amber-200/30 dark:border-amber-800/30">
                  <Hash className="w-3 h-3 opacity-60" />
                  <span>Step {payload.step_index}</span>
                </div>
              )}

              <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200/50 dark:border-slate-700/50">
                <Clock className="w-3 h-3 opacity-60" />
                <span>{getTimeStr()}</span>
              </div>

              {trigger > 0 && (
                <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-slate-200/50 dark:border-slate-700/50 opacity-80">
                  <span>Limit: {(trigger / 1000).toFixed(0)}k</span>
                </div>
              )}
            </div>
          </div>
        </div>
        
        {/* Token Usage Bar */}
        {trigger > 0 && (
          <div className="h-1.5 w-full bg-slate-100 dark:bg-slate-900/50 flex overflow-hidden">
            <motion.div 
              initial={{ width: 0 }}
              animate={{ width: `${ratio}%` }}
              className={`h-full ${
                ratio > 90 
                  ? 'bg-rose-500' 
                  : ratio > 70 
                    ? 'bg-amber-500' 
                    : 'bg-emerald-500'
              }`}
            />
          </div>
        )}
      </div>

      {/* Expanded Content */}
      <AnimatePresence>
        {isExpanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden bg-slate-50 dark:bg-slate-900/50 border-t border-slate-200 dark:border-slate-800"
          >
            <div className="p-4 space-y-4">
              {/* Token Breakdown */}
              {tokens && (
                <div className="space-y-2">
                  <h3 className="text-[10px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                    Context Breakdown (Tokens)
                  </h3>
                  <div className="flex flex-col gap-3 p-3 rounded-lg bg-white dark:bg-slate-800/50 border border-slate-200 dark:border-slate-800">
                    <TokenBar 
                      label="By Role" 
                      data={tokens.input_by_role} 
                      colors={{
                        system: 'bg-indigo-500',
                        user: 'bg-emerald-500',
                        assistant: 'bg-amber-500',
                        tool: 'bg-rose-500',
                        unknown: 'bg-slate-400'
                      }}
                    />
                    <TokenBar 
                      label="By Type" 
                      data={tokens.input_by_type} 
                      colors={{
                        text: 'bg-blue-500',
                        tool_calls: 'bg-amber-500',
                        tool_result: 'bg-rose-500'
                      }}
                    />
                  </div>
                </div>
              )}

              {/* Request */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-indigo-600 dark:text-indigo-400 flex items-center gap-1.5">
                    <div className="w-1.5 h-1.5 rounded-full bg-indigo-500" />
                    REQUEST
                  </h3>
                  <button 
                    onClick={(e) => { e.stopPropagation(); onCopy(JSON.stringify(displayPayload.request, null, 2)) }}
                    className="p-1 hover:bg-slate-200 dark:hover:bg-slate-800 rounded text-slate-400 dark:text-slate-500 transition-colors"
                    title="Copy Request JSON"
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="rounded-lg overflow-hidden border border-slate-200 dark:border-slate-800 text-[11px]">
                  <SyntaxHighlighter
                    language="json"
                    style={oneDark}
                    customStyle={{ margin: 0, padding: '12px' }}
                  >
                    {JSON.stringify(displayPayload.request, null, 2)}
                  </SyntaxHighlighter>
                </div>
              </div>

              {/* Response */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                    RESPONSE
                  </h3>
                  <button 
                    onClick={(e) => { e.stopPropagation(); onCopy(JSON.stringify(displayPayload.response, null, 2)) }}
                    className="p-1 hover:bg-slate-200 dark:hover:bg-slate-800 rounded text-slate-400 dark:text-slate-500 transition-colors"
                    title="Copy Response JSON"
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="rounded-lg overflow-hidden border border-slate-200 dark:border-slate-800 text-[11px]">
                  <SyntaxHighlighter
                    language="json"
                    style={oneDark}
                    customStyle={{ margin: 0, padding: '12px' }}
                  >
                    {JSON.stringify(displayPayload.response, null, 2)}
                  </SyntaxHighlighter>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
