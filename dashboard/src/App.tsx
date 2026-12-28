import { useEffect, useMemo, useState } from "react";
import { getLatestEval, getTrace, getTraceSummary, listTraces } from "./api";
import { formatMs, formatRate, recoveryLabel } from "./metrics";
import type { EvalReport, MetricRow, Span, TraceDetail, TraceSummary } from "./types";

const TABS = [
  { id: "traces", label: "Traces" },
  { id: "eval", label: "Recovery eval" },
] as const;

export default function App() {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("traces");
  const [traces, setTraces] = useState<TraceSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trace, setTrace] = useState<TraceDetail | null>(null);
  const [spanId, setSpanId] = useState<string | null>(null);
  const [summary, setSummary] = useState("");
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const payload = await listTraces();
        if (cancelled) return;
        setTraces(payload.traces);
        setSelectedId((current) => current ?? payload.traces[0]?.trace_id ?? null);
        setError("");
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "failed to load traces");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    const timer = setInterval(() => void load(), 4000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    async function loadTrace() {
      try {
        const [detail, summaryPayload] = await Promise.all([
          getTrace(selectedId as string),
          getTraceSummary(selectedId as string),
        ]);
        if (cancelled) return;
        setTrace(detail);
        setSummary(summaryPayload.summary);
        setSpanId(detail.spans[0]?.span_id ?? null);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "failed to load trace");
      }
    }
    void loadTrace();
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    if (tab !== "eval") return;
    getLatestEval()
      .then(setEvalReport)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "failed to load eval"));
  }, [tab]);

  const selectedSpan = useMemo(() => {
    if (!trace) return null;
    return trace.spans.find((span) => span.span_id === spanId) ?? trace.spans[0] ?? null;
  }, [trace, spanId]);

  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">TraceForge</p>
          <h1>See why the agent got it wrong</h1>
        </div>
        <nav aria-label="Dashboard sections">
          {TABS.map((item) => (
            <button
              key={item.id}
              className={tab === item.id ? "tab active" : "tab"}
              aria-pressed={tab === item.id}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      {error ? (
        <p className="banner" role="alert">
          {error}
        </p>
      ) : null}

      {tab === "traces" ? (
        <main className="layout">
          <section className="panel list" aria-labelledby="trace-list-heading">
            <h2 id="trace-list-heading">Recent traces</h2>
            {loading ? <p className="muted">Loading traces…</p> : null}
            {!loading && traces.length === 0 ? (
              <p className="muted">No traces yet. Run make demo to populate the collector.</p>
            ) : (
              <ul>
                {traces.map((item) => (
                  <li key={item.trace_id}>
                    <button
                      className={item.trace_id === selectedId ? "trace-row active" : "trace-row"}
                      onClick={() => setSelectedId(item.trace_id)}
                    >
                      <span className={`pill ${item.status}`}>{item.status}</span>
                      <strong>{item.name}</strong>
                      <span className="muted">
                        {String(item.attributes?.["traceforge.agent.variant"] ?? item.service_name)} ·{" "}
                        {formatMs(item.duration_ms)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel waterfall" aria-labelledby="waterfall-heading">
            <h2 id="waterfall-heading">Waterfall</h2>
            {trace ? (
              <Waterfall trace={trace} selectedId={spanId} onSelect={setSpanId} />
            ) : (
              <p className="muted">Select a trace to inspect spans.</p>
            )}
          </section>

          <section className="stack">
            <div className="panel">
              <h2>Span detail</h2>
              {selectedSpan ? <SpanDetail span={selectedSpan} /> : <p className="muted">No span selected.</p>}
            </div>
            <div className="panel helper">
              <h2>Trace helper</h2>
              <p className="muted">
                Phase 1 seam for the in-browser Nano helper. Today this panel shows a deterministic
                trace-to-text summary. A later module will rewrite it in plain English.
              </p>
              <pre>{summary || "Select a trace to generate a summary."}</pre>
            </div>
          </section>
        </main>
      ) : (
        <EvalView report={evalReport} />
      )}
    </div>
  );
}

function Waterfall({
  trace,
  selectedId,
  onSelect,
}: {
  trace: TraceDetail;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const start = Math.min(...trace.spans.map((span) => span.started_at));
  const end = Math.max(...trace.spans.map((span) => span.ended_at || span.started_at));
  const total = Math.max((end - start) * 1000, 1);
  const ordered = flattenTree(trace.tree);

  return (
    <div className="wf">
      <p className="muted">
        {trace.trace_id} · {formatMs(trace.duration_ms)} · {trace.span_count} spans
      </p>
      {ordered.map(({ span, depth }) => {
        const offset = ((span.started_at - start) * 1000 * 100) / total;
        const width = Math.max(((span.duration_ms || 0) * 100) / total, 1.2);
        return (
          <button
            key={span.span_id}
            className={span.span_id === selectedId ? "wf-row active" : "wf-row"}
            onClick={() => onSelect(span.span_id)}
          >
            <span className="wf-label" style={{ paddingLeft: `${depth * 14}px` }}>
              <span className={`kind ${span.kind}`}>{span.kind}</span>
              <span>{span.name}</span>
            </span>
            <span className="wf-track">
              <span
                className={`wf-bar ${span.status}`}
                style={{ marginLeft: `${offset}%`, width: `${width}%` }}
              />
            </span>
            <span className="wf-time">{formatMs(span.duration_ms)}</span>
          </button>
        );
      })}
    </div>
  );
}

function SpanDetail({ span }: { span: Span }) {
  return (
    <div className="detail">
      <p>
        <strong>{span.name}</strong> <span className={`pill ${span.status}`}>{span.status}</span>
      </p>
      <dl>
        <div>
          <dt>Kind</dt>
          <dd>{span.kind}</dd>
        </div>
        <div>
          <dt>Duration</dt>
          <dd>{formatMs(span.duration_ms)}</dd>
        </div>
        <div>
          <dt>Span id</dt>
          <dd className="mono">{span.span_id}</dd>
        </div>
      </dl>
      {span.error_message ? <p className="error-text">{span.error_message}</p> : null}
      <h3>Attributes</h3>
      <pre>{JSON.stringify(span.attributes, null, 2)}</pre>
      <h3>Input</h3>
      <pre>{JSON.stringify(span.input, null, 2)}</pre>
      <h3>Output</h3>
      <pre>{JSON.stringify(span.output, null, 2)}</pre>
      <h3>Events</h3>
      <pre>{JSON.stringify(span.events, null, 2)}</pre>
    </div>
  );
}

function EvalView({ report }: { report: EvalReport | null }) {
  if (!report) {
    return (
      <main className="panel eval-empty">
        <h2>Recovery eval</h2>
        <p className="muted">No report stored yet. Run make demo or traceforge eval.</p>
      </main>
    );
  }
  return (
    <main className="eval">
      <section className="panel">
        <h2>Naive vs resilient</h2>
        <p className="muted">
          {report.config.n_per_profile} seeded scenarios per profile · LLM {report.config.llm}
        </p>
        <MetricsTable rows={["naive", "resilient"].map((variant) => [variant, report.summary[variant]])} />
      </section>
      {report.config.profiles.map((profile) => (
        <section className="panel" key={profile}>
          <h2>{profile}</h2>
          <MetricsTable
            rows={["naive", "resilient"].map((variant) => [variant, report.by_profile[profile][variant]])}
          />
        </section>
      ))}
    </main>
  );
}

function MetricsTable({ rows }: { rows: Array<[string, MetricRow]> }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Variant</th>
          <th>Task success</th>
          <th>Correct answer</th>
          <th>Recovery</th>
          <th>p95 ms</th>
          <th>Mean retries</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([variant, row]) => (
          <tr key={variant}>
            <td>{variant}</td>
            <td>{formatRate(row.task_success)}</td>
            <td>{formatRate(row.correct_answer)}</td>
            <td>{recoveryLabel(row)}</td>
            <td>{row.p95_latency_ms.toFixed(1)}</td>
            <td>{row.mean_retries.toFixed(2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function flattenTree(nodes: Span[] | undefined, depth = 0): Array<{ span: Span; depth: number }> {
  const rows: Array<{ span: Span; depth: number }> = [];
  for (const node of nodes || []) {
    rows.push({ span: node, depth });
    rows.push(...flattenTree(node.children, depth + 1));
  }
  return rows;
}
