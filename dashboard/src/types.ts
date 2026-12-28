export type TraceSummary = {
  trace_id: string;
  name: string;
  service_name: string;
  started_at: number;
  duration_ms: number | null;
  status: string;
  span_count: number;
  attributes: Record<string, unknown>;
  failure_class?: string;
  outcome?: "PASSED" | "RECOVERED" | "FAILED";
  estimated_cost_usd?: number | null;
};

export type Span = {
  span_id: string;
  trace_id: string;
  parent_span_id: string | null;
  name: string;
  kind: string;
  started_at: number;
  ended_at: number | null;
  duration_ms: number | null;
  status: string;
  error_message: string | null;
  attributes: Record<string, unknown>;
  events: unknown[];
  input: unknown;
  output: unknown;
  children?: Span[];
};

export type TraceDetail = TraceSummary & {
  spans: Span[];
  tree: Span[];
};

export type RateBlock = {
  rate: number;
  ci95: { low: number; high: number };
};

export type MetricRow = {
  answered: RateBlock;
  task_success: RateBlock;
  correct_answer: RateBlock;
  recovery: RateBlock | null;
  p95_latency_ms: number;
  p95_ci95: { low: number; high: number };
  mean_retries: number;
};

export type EvalReport = {
  config: { n_per_profile: number; llm: string; profiles: string[] };
  summary: Record<string, MetricRow>;
  by_profile: Record<string, Record<string, MetricRow>>;
};
