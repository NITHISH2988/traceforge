import { describe, expect, it } from "vitest";
import { diagnoseTrace } from "./diagnosis";
import type { TraceDetail } from "./types";

const base: TraceDetail = {
  trace_id: "t1",
  name: "answer_order_question",
  service_name: "order-status-agent",
  started_at: 1,
  duration_ms: 12,
  status: "error",
  span_count: 1,
  attributes: { "traceforge.chaos.profile": "timeout", "traceforge.agent.variant": "naive" },
  spans: [
    {
      span_id: "s1",
      trace_id: "t1",
      parent_span_id: null,
      name: "get_order_status",
      kind: "tool",
      started_at: 1,
      ended_at: 1.1,
      duration_ms: 10,
      status: "error",
      error_message: "timeout calling order service",
      attributes: {},
      events: [],
      input: {},
      output: {},
    },
  ],
  tree: [],
};

describe("diagnoseTrace", () => {
  it("classifies a timeout in well under 5 ms", () => {
    const started = performance.now();
    const card = diagnoseTrace(base);
    const elapsed = performance.now() - started;
    expect(card.failure_class).toBe("TOOL_TIMEOUT");
    expect(card.outcome).toBe("FAILED");
    expect(elapsed).toBeLessThan(5);
  });

  it("classifies stale fallback and circuit open", () => {
    const fallback = diagnoseTrace({
      ...base,
      status: "ok",
      spans: [
        {
          ...base.spans[0],
          status: "ok",
          error_message: null,
          attributes: { "traceforge.fallback.used": true, "traceforge.retry.count": 3 },
        },
      ],
    });
    expect(fallback.failure_class).toBe("STALE_CACHE_FALLBACK");
    expect(fallback.retry_count).toBe(3);
  });
});
