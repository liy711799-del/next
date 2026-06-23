export function createTraceId(): string {
  return `trace_${Date.now()}_${crypto.randomUUID()}`
}

export function createEventId(): string {
  return `event_${Date.now()}_${crypto.randomUUID()}`
}
