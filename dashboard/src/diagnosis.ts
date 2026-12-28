import type { Span, TraceDetail } from "./types";

export type FailureClass =
  | "TOOL_TIMEOUT"
  | "HTTP_5XX"
  | "PARTIAL_PAYLOAD"
  | "STALE_PAYLOAD"
  | "DUPLICATE_DELIVERY"
  | "STALE_CACHE_FALLBACK"
  | "RETRY_EXHAUSTED"
  | "CIRCUIT_OPEN"
  | "TOOL_ERROR"
  | "NONE";

export type Outcome = "PASSED" | "RECOVERED" | "FAILED";

export type Diagnosis = {
  failure_class: FailureClass;
  outcome: Outcome;
  failing_span: {
    span_id?: string;
    name?: string;
    kind?: string;
    status?: string;
    error_message?: string | null;
    duration_ms?: number | null;
  } | null;
  retry_count: number;
  root_cause: string;
  chaos_profile: string | null;
  agent_variant: string | null;
};

export function diagnoseTrace(trace: TraceDetail | null | undefined): Diagnosis {
  if (!trace) {
    return {
      failure_class: "TOOL_ERROR",
      outcome: "FAILED",
      failing_span: null,
      retry_count: 0,
      root_cause: "The trace payload was empty or malformed.",
      chaos_profile: null,
      agent_variant: null,
    };
  }
  const spans = trace.spans ?? [];
  const profile = stringAttr(trace.attributes, "traceforge.chaos.profile");
  const variant = stringAttr(trace.attributes, "traceforge.agent.variant");
  const recovered = trace.attributes?.["traceforge.recovery.recovered"] === true;
  const toolSpans = spans.filter((span) => span.kind === "tool");
  const failing = failingSpan(spans);
  const retryCount = retryCountOf(toolSpans.length ? toolSpans : spans);
  const events = eventNames(toolSpans.length ? toolSpans : spans);
  const errorText = spans
    .map((span) => span.error_message || "")
    .join(" ")
    .toLowerCase();
  const fallback = spans.some((span) => truthy(span.attributes?.["traceforge.fallback.used"]));

  let failure: FailureClass = "NONE";
  if (events.has("circuit_open") || errorText.includes("circuit breaker")) failure = "CIRCUIT_OPEN";
  else if (fallback) failure = "STALE_CACHE_FALLBACK";
  else if (errorText.includes("timeout") || errorText.includes("timed out") || errorText.includes("deadline")) {
    failure = "TOOL_TIMEOUT";
  } else if (errorText.includes("503") || errorText.includes("returned 5")) failure = "HTTP_5XX";
  else if (errorText.includes("stale")) failure = "STALE_PAYLOAD";
  else if (errorText.includes("duplicate") || errorText.includes("mismatched order")) failure = "DUPLICATE_DELIVERY";
  else if (errorText.includes("missing status") || errorText.includes("partial") || errorText.includes("non-object")) {
    failure = "PARTIAL_PAYLOAD";
  } else if (failing) failure = "TOOL_ERROR";

  if (failure === "TOOL_ERROR" && retryCount >= 1 && trace.status === "error" && !recovered) {
    failure = "RETRY_EXHAUSTED";
  }
  if (failure === "NONE" && retryCount > 0 && trace.status === "error") failure = "RETRY_EXHAUSTED";

  const outcome = outcomeOf(trace.status, recovered, failure);
  return {
    failure_class: failure,
    outcome,
    failing_span: failing
      ? {
          span_id: failing.span_id,
          name: failing.name,
          kind: failing.kind,
          status: failing.status,
          error_message: failing.error_message,
          duration_ms: failing.duration_ms,
        }
      : null,
    retry_count: retryCount,
    root_cause: rootCause(failure, failing, retryCount, profile, variant, outcome),
    chaos_profile: profile,
    agent_variant: variant,
  };
}

function outcomeOf(status: string, recovered: boolean, failure: FailureClass): Outcome {
  if (failure === "STALE_CACHE_FALLBACK") return "FAILED";
  if (recovered) return "RECOVERED";
  if (status === "ok" && failure === "NONE") return "PASSED";
  if (status === "ok") return "PASSED";
  return "FAILED";
}

function rootCause(
  failure: FailureClass,
  failing: Span | null,
  retryCount: number,
  profile: string | null,
  variant: string | null,
  outcome: Outcome,
): string {
  const spanName = failing?.name || "the tool span";
  const detail = failing?.error_message ? ` ${failing.error_message}` : "";
  const messages: Record<FailureClass, string> = {
    TOOL_TIMEOUT: `${spanName} timed out before the order service answered.${detail}`,
    HTTP_5XX: `${spanName} received a server error from the order service.${detail}`,
    PARTIAL_PAYLOAD: `${spanName} received a payload that was missing required order fields.${detail}`,
    STALE_PAYLOAD: `${spanName} received a stale order payload and rejected it.${detail}`,
    DUPLICATE_DELIVERY: `${spanName} received a duplicate or mismatched delivery.${detail}`,
    STALE_CACHE_FALLBACK: `${spanName} exhausted live reads and returned a labelled last-known-good fallback.`,
    RETRY_EXHAUSTED: `${spanName} failed after ${retryCount} retr${retryCount === 1 ? "y" : "ies"}.${detail}`,
    CIRCUIT_OPEN: `The order-service circuit breaker opened and stopped further calls on ${spanName}.`,
    TOOL_ERROR: `${spanName} failed.${detail}`,
    NONE: "No failing span was recorded. The run completed without a classified tool fault.",
  };
  let text = messages[failure];
  if (outcome === "RECOVERED") text = `The first tool attempt failed, then a later attempt recovered. ${text}`;
  if (profile) text += ` Chaos profile ${profile}.`;
  if (variant) text += ` Agent variant ${variant}.`;
  return text.trim();
}

function failingSpan(spans: Span[]): Span | null {
  return spans.find((span) => span.status === "error") ?? spans.find((span) => truthy(span.attributes?.["traceforge.fallback.used"])) ?? null;
}

function retryCountOf(spans: Span[]): number {
  let total = 0;
  for (const span of spans) {
    const raw = span.attributes?.["traceforge.retry.count"];
    const value = typeof raw === "number" ? raw : Number(raw);
    if (Number.isFinite(value)) total = Math.max(total, value);
  }
  return total;
}

function eventNames(spans: Span[]): Set<string> {
  const names = new Set<string>();
  for (const span of spans) {
    for (const event of span.events ?? []) {
      if (event && typeof event === "object" && "name" in event) {
        names.add(String((event as { name: unknown }).name));
      }
    }
  }
  return names;
}

function stringAttr(attrs: Record<string, unknown> | undefined, key: string): string | null {
  const value = attrs?.[key];
  return typeof value === "string" && value ? value : null;
}

function truthy(value: unknown): boolean {
  return value === true || value === "true" || value === 1;
}
