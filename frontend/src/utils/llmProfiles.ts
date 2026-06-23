export type LLMProfileWithProtocol = {
  id: string
  label: string
  protocol?: string | null
}

/** 按 Agent capabilities.required_protocol 过滤模型列表；未指定 protocol 的 profile 视为 openai */
export function filterLLMProfilesByProtocol<T extends LLMProfileWithProtocol>(
  profiles: T[],
  requiredProtocol: string | null | undefined,
): T[] {
  if (!requiredProtocol) return profiles
  return profiles.filter((p) => (p.protocol ?? 'openai') === requiredProtocol)
}
