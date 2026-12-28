import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const trace = {
  trace_id: "trace-1",
  name: "answer_order_question",
  service_name: "order-status-agent",
  started_at: 1,
  duration_ms: 12.5,
  status: "ok",
  span_count: 2,
  attributes: { "traceforge.agent.variant": "resilient" },
};

const detail = {
  ...trace,
  spans: [
    {
      span_id: "span-root",
      trace_id: "trace-1",
      parent_span_id: null,
      name: "answer_order_question",
      kind: "agent",
      started_at: 1,
      ended_at: 1.01,
      duration_ms: 12.5,
      status: "ok",
      error_message: null,
      attributes: {},
      events: [],
      input: { question: "status?" },
      output: { answer: "shipped" },
    },
    {
      span_id: "span-tool",
      trace_id: "trace-1",
      parent_span_id: "span-root",
      name: "get_order_status",
      kind: "tool",
      started_at: 1.001,
      ended_at: 1.008,
      duration_ms: 7,
      status: "ok",
      error_message: null,
      attributes: { "gen_ai.tool.name": "get_order_status" },
      events: [],
      input: { order_id: "ORD-1001" },
      output: { status: "shipped" },
    },
  ],
  tree: [
    {
      span_id: "span-root",
      trace_id: "trace-1",
      parent_span_id: null,
      name: "answer_order_question",
      kind: "agent",
      started_at: 1,
      ended_at: 1.01,
      duration_ms: 12.5,
      status: "ok",
      error_message: null,
      attributes: {},
      events: [],
      input: {},
      output: {},
      children: [
        {
          span_id: "span-tool",
          trace_id: "trace-1",
          parent_span_id: "span-root",
          name: "get_order_status",
          kind: "tool",
          started_at: 1.001,
          ended_at: 1.008,
          duration_ms: 7,
          status: "ok",
          error_message: null,
          attributes: {},
          events: [],
          input: {},
          output: {},
          children: [],
        },
      ],
    },
  ],
};

const evalReport = {
  config: { n_per_profile: 100, llm: "scripted-mock", profiles: ["healthy"] },
  summary: {
    naive: {
      answered: { rate: 1, ci95: { low: 1, high: 1 } },
      task_success: { rate: 0.53, ci95: { low: 0.5, high: 0.56 } },
      correct_answer: { rate: 0.53, ci95: { low: 0.5, high: 0.56 } },
      recovery: { rate: 0, ci95: { low: 0, high: 0.01 } },
      p95_latency_ms: 303.7,
      p95_ci95: { low: 303, high: 304 },
      mean_retries: 0,
    },
    resilient: {
      answered: { rate: 1, ci95: { low: 1, high: 1 } },
      task_success: { rate: 0.94, ci95: { low: 0.92, high: 0.96 } },
      correct_answer: { rate: 0.94, ci95: { low: 0.92, high: 0.96 } },
      recovery: { rate: 0.83, ci95: { low: 0.78, high: 0.87 } },
      p95_latency_ms: 366.3,
      p95_ci95: { low: 362, high: 548 },
      mean_retries: 0.57,
    },
  },
  by_profile: {
    healthy: {
      naive: {
        answered: { rate: 1, ci95: { low: 1, high: 1 } },
        task_success: { rate: 1, ci95: { low: 0.96, high: 1 } },
        correct_answer: { rate: 1, ci95: { low: 0.96, high: 1 } },
        recovery: null,
        p95_latency_ms: 4,
        p95_ci95: { low: 3.7, high: 4.3 },
        mean_retries: 0,
      },
      resilient: {
        answered: { rate: 1, ci95: { low: 1, high: 1 } },
        task_success: { rate: 1, ci95: { low: 0.96, high: 1 } },
        correct_answer: { rate: 1, ci95: { low: 0.96, high: 1 } },
        recovery: null,
        p95_latency_ms: 7.5,
        p95_ci95: { low: 7.2, high: 7.6 },
        mean_retries: 0,
      },
    },
  },
};

function mockFetch(handler: (url: string) => unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo) => {
      const url = String(input);
      const body = handler(url);
      if (body instanceof Error) {
        return { ok: false, status: 500, json: async () => ({}), text: async () => "" };
      }
      if (typeof body === "string") {
        return { ok: true, status: 200, json: async () => ({}), text: async () => body };
      }
      return { ok: true, status: 200, json: async () => body, text: async () => "" };
    }),
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("dashboard views", () => {
  it("shows a loading state before traces arrive", async () => {
    let resolveList: (value: unknown) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise((resolve) => {
            resolveList = resolve;
          }),
      ),
    );
    render(<App />);
    expect(screen.getByText("Loading traces…")).toBeTruthy();
    resolveList({ ok: true, status: 200, json: async () => ({ traces: [] }), text: async () => "" });
  });

  it("shows an empty state when the collector has no traces", async () => {
    mockFetch((url) => {
      if (url.startsWith("/v1/traces?")) return { traces: [] };
      if (url.startsWith("/v1/benchmarks") || url.startsWith("/v1/evals/latest")) return evalReport;
      if (url.includes("order-service-ops")) return "# runbook";
      return {};
    });
    render(<App />);
    expect(await screen.findByText(/No traces yet/)).toBeTruthy();
  });

  it("shows an error state when the collector fails", async () => {
    mockFetch(() => new Error("boom"));
    render(<App />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("renders the trace list, waterfall, and span detail", async () => {
    mockFetch((url) => {
      if (url.startsWith("/v1/traces?")) return { traces: [trace] };
      if (url.endsWith("/summary")) return { summary: "Trace trace-1 finished with status ok." };
      if (url.startsWith("/v1/traces/")) return detail;
      if (url.startsWith("/v1/benchmarks") || url.startsWith("/v1/evals/latest")) return evalReport;
      if (url.includes("order-service-ops")) return "# runbook";
      return {};
    });
    render(<App />);
    expect(await screen.findByText("answer_order_question")).toBeTruthy();
    expect(await screen.findByText("get_order_status")).toBeTruthy();
    await userEvent.click(screen.getByText("get_order_status"));
    await waitFor(() => {
      expect(screen.getByText("ORD-1001", { exact: false })).toBeTruthy();
    });
    expect(await screen.findByTestId("root-cause-card")).toBeTruthy();
  });

  it("renders the eval view", async () => {
    mockFetch((url) => {
      if (url.startsWith("/v1/traces?")) return { traces: [] };
      if (url.startsWith("/v1/benchmarks") || url.startsWith("/v1/evals/latest")) return evalReport;
      if (url.includes("order-service-ops")) return "# runbook";
      return {};
    });
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Recovery eval" }));
    expect(await screen.findByText("Naive vs resilient")).toBeTruthy();
    expect(screen.getByText("healthy")).toBeTruthy();
    expect(screen.getAllByText("94.0%").length).toBeGreaterThan(0);
  });
});
