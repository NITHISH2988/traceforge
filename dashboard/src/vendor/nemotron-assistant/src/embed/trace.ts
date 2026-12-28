export interface TraceSpan {
  name: string;
  status: string;
  latencyMs?: number;
  attempt?: number;
  error?: string;
  output?: string;
}

export interface AgentTrace {
  id: string;
  agent?: string;
  status?: string;
  question?: string;
  answer?: string;
  spans?: TraceSpan[];
  failure?: {
    kind?: string;
    reason?: string;
  };
}

export const TRACE_TOKEN_BUDGET = {
  nemotron: 2048,
  qwen: 1024,
  extractive: 4096,
} as const;

export function isAgentTrace(value: unknown): value is AgentTrace {
  if (!value || typeof value !== 'object') return false;
  const trace = value as Record<string, unknown>;
  return typeof trace.id === 'string';
}

export function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

export function summarizeTrace(
  context: unknown,
  budgetTokens: number = TRACE_TOKEN_BUDGET.nemotron,
): string {
  if (context == null) return '';
  if (typeof context === 'string') return clipToBudget(context.trim(), budgetTokens);
  if (!isAgentTrace(context)) {
    try {
      return clipToBudget(JSON.stringify(context, null, 2), budgetTokens);
    } catch {
      return clipToBudget(String(context), budgetTokens);
    }
  }

  const header = [
    `Trace ${context.id}${context.agent ? ` from agent ${context.agent}` : ''}.`,
    context.status ? `Status: ${context.status}.` : '',
    context.question ? `User question: ${context.question}` : '',
    context.answer ? `Agent answer: ${context.answer}` : '',
  ].filter(Boolean);

  const spans = [...(context.spans ?? [])];
  const retryCount = spans.filter((span) => span.status === 'retry' || (span.attempt ?? 1) > 1).length;
  const failed = spans.filter(isFailedSpan);
  const slowest = spans.reduce<TraceSpan | null>((best, span) => {
    if (span.latencyMs == null) return best;
    if (!best || (best.latencyMs ?? -1) < span.latencyMs) return span;
    return best;
  }, null);

  const preserved = uniqueSpans([
    ...failed,
    ...spans.filter((span) => span.status === 'retry' || (span.attempt ?? 1) > 1),
    ...(slowest ? [slowest] : []),
  ]);

  const lines = [
    ...header,
    context.failure?.kind || context.failure?.reason
      ? `Recorded failure: ${[context.failure.kind, context.failure.reason].filter(Boolean).join(' — ')}`
      : '',
    `Retry count: ${retryCount}.`,
    slowest ? `Slowest span: ${formatSpan(slowest)}` : '',
    'Preserved spans:',
    ...preserved.map((span) => formatSpan(span)),
  ].filter(Boolean);

  const remaining = spans
    .filter((span) => !preserved.includes(span))
    .sort(compareSpans);

  let omitted = 0;
  for (const span of remaining) {
    const next = [...lines, formatSpan(span)].join('\n');
    if (estimateTokens(next) > budgetTokens) {
      omitted += 1;
      continue;
    }
    lines.push(formatSpan(span));
  }

  if (omitted > 0) {
    lines.push(`Omitted ${omitted} successful spans to stay within the ${budgetTokens}-token budget.`);
  }

  return clipToBudget(lines.join('\n'), budgetTokens);
}

function isFailedSpan(span: TraceSpan): boolean {
  const status = span.status.toLowerCase();
  return Boolean(span.error) || ['timeout', 'error', 'failed', 'failure'].includes(status);
}

function formatSpan(span: TraceSpan): string {
  const bits = [
    `- ${span.name}: ${span.status}`,
    span.attempt != null ? `attempt ${span.attempt}` : '',
    span.latencyMs != null ? `${span.latencyMs} ms` : '',
    span.error ? `error: ${span.error}` : '',
    span.output ? `output: ${span.output}` : '',
  ].filter(Boolean);
  return bits.join(', ');
}

function compareSpans(a: TraceSpan, b: TraceSpan): number {
  return `${a.name}:${a.status}:${a.attempt ?? 0}`.localeCompare(`${b.name}:${b.status}:${b.attempt ?? 0}`);
}

function uniqueSpans(spans: TraceSpan[]): TraceSpan[] {
  const seen = new Set<TraceSpan>();
  const out: TraceSpan[] = [];
  for (const span of spans) {
    if (seen.has(span)) continue;
    seen.add(span);
    out.push(span);
  }
  return out;
}

function clipToBudget(text: string, budgetTokens: number): string {
  const maxChars = Math.max(0, budgetTokens * 4);
  if (text.length <= maxChars) return text;
  return `${text.slice(0, Math.max(0, maxChars - 24))}\n[truncated to budget]`;
}

export const SAMPLE_FAILED_TRACE: AgentTrace = {
  id: 'run_1842',
  agent: 'docs-qa',
  status: 'failed',
  question: 'What is the Harbor Lab rack inlet temperature target?',
  answer: 'The inlet target is 19 C.',
  spans: [
    { name: 'retrieve', status: 'ok', latencyMs: 38, output: 'manual cache key harbor-manual-v3' },
    {
      name: 'tool.lookup_manual',
      status: 'timeout',
      latencyMs: 8000,
      error: 'deadline exceeded after 8s',
    },
    {
      name: 'tool.lookup_manual',
      status: 'retry',
      attempt: 2,
      latencyMs: 120,
    },
    {
      name: 'tool.lookup_manual',
      status: 'ok',
      latencyMs: 54,
      output: 'stale cache hit, revision 2025-11-02, inlet target 19 C',
    },
    { name: 'generate', status: 'ok', latencyMs: 910 },
  ],
  failure: {
    kind: 'wrong_answer',
    reason:
      'The live manual lookup timed out, the retry reused a stale cached page, and the agent answered 19 C instead of the current 22 C target.',
  },
};
